import os
import re
import shutil
import asyncio
import json
import threading
from gi.repository import GdkPixbuf, GLib
from ignis import utils
from user_settings import user_settings
from .send_notification import send_notification
from ignis.css_manager import CssManager, CssInfoPath
from ignis.command_manager import CommandManager

css_manager = CssManager.get_default()
command_manager = CommandManager.get_default()

COLORS_PATH = os.path.expanduser("~/.config/ignis/colors.scss")
COLORS_BACKUP_PATH = COLORS_PATH + ".bak"
PREVIEW_PATH = os.path.expanduser("~/.config/ignis/styles/preview-colors.scss")

_SCHEMES = [
    "content",
    "expressive",
    "fidelity",
    "fruit-salad",
    "monochrome",
    "neutral",
    "rainbow",
    "tonal-spot",
]

_pending_theme_cmd = None
_theme_worker_running = False
_preview_task = None
_custom_color_debounce_task = None
_custom_color_pending = None
_current_custom_color = None


class Wallpaper:
    @staticmethod
    def _prefer_for_mode(mode: str) -> str:
        return "darkness" if mode == "dark" else "lightness"

    @staticmethod
    def _unwrap_color(value) -> str:
        if isinstance(value, dict):
            return str(value.get("color") or value.get("hex") or "")
        return str(value)

    @staticmethod
    def _image_command(path, scheme, mode):
        return (
            f"matugen image -t scheme-{scheme} '{path}' -m '{mode}' "
            f"--prefer={Wallpaper._prefer_for_mode(mode)}"
        )

    @staticmethod
    def _mode() -> str:
        return "dark" if user_settings.appearance.wallcolors.dark_mode else "light"

    @staticmethod
    def _valid_scheme(scheme) -> str:
        return scheme if scheme in _SCHEMES else "tonal-spot"

    @staticmethod
    def _reload_colors_async():
        def _do_reload():
            try:
                if "colors" in css_manager.list_css_info_names():
                    css_manager.reload_css("colors")
            except Exception as e:
                print(f"[starlight-theme] colors reload failed: {e}", flush=True)
            try:
                if "main" in css_manager.list_css_info_names():
                    css_manager.reload_css("main")
            except Exception as e:
                print(f"[starlight-theme] main css reload failed: {e}", flush=True)
            return False

        GLib.idle_add(_do_reload)

    @staticmethod
    def _reload_main_css_async():
        def _do_reload():
            try:
                if "main" in css_manager.list_css_info_names():
                    css_manager.reload_css("main")
            except Exception as e:
                print(f"[starlight-theme] main css reload failed: {e}", flush=True)
            return False

        GLib.idle_add(_do_reload)

    @staticmethod
    def _restore_colors():
        try:
            if os.path.exists(COLORS_BACKUP_PATH):
                shutil.copy2(COLORS_BACKUP_PATH, COLORS_PATH)
        except OSError as e:
            print(f"[starlight-theme] colors restore failed: {e}", flush=True)
        Wallpaper._reload_colors_async()

    @staticmethod
    def _apply_amoled_css():
        active = (
            user_settings.remix.theme.amoled
            and user_settings.appearance.wallcolors.dark_mode
        )
        names = css_manager.list_css_info_names()
        if active and "amoledoverrides" not in names:
            css_manager.apply_css(
                CssInfoPath(
                    name="amoledoverrides",
                    path=os.path.expanduser(
                        "~/.config/ignis/styles/amoledoverrides.scss"
                    ),
                    compiler_function=lambda path: utils.sass_compile(path=path),
                    priority="user",
                )
            )
        elif not active and "amoledoverrides" in names:
            css_manager.remove_css("amoledoverrides")

    @staticmethod
    async def _run_theme_command(cmd: str, apply_custom_color: str = None) -> bool:
        """Run one Matugen command; validate output; apply or roll back."""
        try:
            if os.path.exists(COLORS_PATH):
                shutil.copy2(COLORS_PATH, COLORS_BACKUP_PATH)
        except OSError:
            pass

        result = await utils.exec_sh_async(cmd)
        if result.returncode != 0:
            print(
                f"[starlight-theme] matugen failed (rc={result.returncode}): "
                f"{(result.stderr or '').strip()[:400]}",
                flush=True,
            )
            Wallpaper._restore_colors()
            return False

        try:
            await asyncio.to_thread(utils.sass_compile, path=COLORS_PATH)
        except Exception as e:
            print(f"[starlight-theme] colors validation failed, rolling back: {e}", flush=True)
            Wallpaper._restore_colors()
            return False

        Wallpaper._reload_colors_async()

        if apply_custom_color is not None:
            user_settings.remix.theme.custom_accent = apply_custom_color
            user_settings.remix.theme.custom_accent_enabled = True

        try:
            from scripts.lockscreen import generate_hyprlock_config

            generate_hyprlock_config()
        except Exception as e:
            print(f"[starlight-theme] hyprlock regen failed: {e}", flush=True)

        return True

    @staticmethod
    async def _theme_worker():
        global _pending_theme_cmd, _theme_worker_running, _current_custom_color
        try:
            while _pending_theme_cmd is not None:
                cmd, previews_mode, apply_custom_color, _pending_theme_cmd = (
                    _pending_theme_cmd[0],
                    _pending_theme_cmd[1],
                    _pending_theme_cmd[2] if len(_pending_theme_cmd) > 2 else None,
                    None,
                )
                if await Wallpaper._run_theme_command(cmd, apply_custom_color):
                    if previews_mode is not None:
                        Wallpaper._schedule_previews(full=previews_mode)
        finally:
            _theme_worker_running = False

    @staticmethod
    def _schedule_theme(cmd: str, previews_mode=True, apply_custom_color: str = None):
        """Queue a Matugen run; rapid calls coalesce to the latest only."""
        global _pending_theme_cmd, _theme_worker_running
        _pending_theme_cmd = (cmd, previews_mode, apply_custom_color)
        if not _theme_worker_running:
            _theme_worker_running = True
            asyncio.create_task(Wallpaper._theme_worker())

    @staticmethod
    def _schedule_previews(full=True):
        """Debounced preview regeneration + single main-CSS reload."""
        global _preview_task
        if _preview_task is not None and not _preview_task.done():
            _preview_task.cancel()

        async def _run():
            try:
                await asyncio.sleep(0.6)
                task = Wallpaper._generate_previews_now(full=full)
                changed = await task if task is not None else False
                if changed:
                    Wallpaper._reload_main_css_async()
            except asyncio.CancelledError:
                pass

        _preview_task = asyncio.create_task(_run())

    @staticmethod
    def _debounced_set_custom_color(hex_color: str):
        """Debounced custom color application (300ms)."""
        global _custom_color_debounce_task, _custom_color_pending

        _custom_color_pending = hex_color

        if _custom_color_debounce_task is not None:
            _custom_color_debounce_task.cancel()

        async def _run():
            try:
                await asyncio.sleep(0.3)
                color = _custom_color_pending
                if color:
                    Wallpaper._apply_custom_color_now(color)
            except asyncio.CancelledError:
                pass

        _custom_color_debounce_task = asyncio.create_task(_run())

    @staticmethod
    def _apply_custom_color_now(hex_color: str):
        """Apply custom color immediately (called after debounce)."""
        global _current_custom_color

        if hex_color == _current_custom_color:
            return

        scheme = Wallpaper._valid_scheme(
            user_settings.appearance.wallcolors.color_scheme
        )
        _current_custom_color = hex_color

        Wallpaper._schedule_theme(
            f"matugen color hex '{hex_color}' -t scheme-{scheme} "
            f"-m '{Wallpaper._mode()}'",
            previews_mode=None,
            apply_custom_color=hex_color,
        )

    @command_manager.command(name="set-wallpaper")
    def setWall(path):
        if not path or not os.path.exists(path):
            print(f"[starlight-theme] setWall: wallpaper not found: {path!r}", flush=True)
            return
        try:
            GdkPixbuf.Pixbuf.new_from_file(path)
        except Exception:
            print(f"[starlight-theme] setWall: not a valid image: {path!r}", flush=True)
            return

        scheme = Wallpaper._valid_scheme(
            user_settings.appearance.wallcolors.color_scheme
        )
        Wallpaper._schedule_theme(
            Wallpaper._image_command(path, scheme, Wallpaper._mode())
        )
        Wallpaper._apply_swww(path)

        send_notification("Wallpaper Set!", str(os.path.basename(path)))
        user_settings.appearance.wallcolors.set_wallpaper_path(path)

    @staticmethod
    def _apply_swww(path):
        """Display the wallpaper via swww honoring transition settings.

        Fire-and-forget so the UI never blocks; failures are logged."""
        try:
            exp = user_settings.remix.wallpaper_experience
            transition = exp.transition or "fade"
            if transition not in ("fade", "left", "right", "top", "bottom", "wipe", "grow", "center", "any", "outer", "inner", "wave", "random"):
                transition = "fade"
            duration = float(exp.duration or 1.0)
        except Exception:
            transition, duration = "fade", 1.0

        async def _run():
            try:
                await utils.exec_sh_async(
                    f"swww img '{path}' --transition-type {transition} "
                    f"--transition-duration {duration}"
                )
            except Exception as e:
                print(f"[starlight-theme] swww failed: {e}", flush=True)

        asyncio.create_task(_run())

    @staticmethod
    def start_slideshow():
        """Rotate wallpapers from ~/Pictures/Wallpapers when enabled."""
        exp = user_settings.remix.wallpaper_experience
        if not exp.slideshow_enabled:
            return
        wall_dir = os.path.expanduser("~/Pictures/Wallpapers")

        def _tick():
            try:
                interval_min = max(1, int(exp.slideshow_interval_minutes or 30))
            except Exception:
                interval_min = 30
            GLib.timeout_add_seconds(interval_min * 60, _advance)
            return False

        def _advance():
            try:
                files = sorted(
                    os.path.join(wall_dir, f)
                    for f in os.listdir(wall_dir)
                    if f.lower().endswith((".png", ".jpg", ".jpeg", ".webp"))
                )
            except OSError:
                files = []
            if files:
                current = user_settings.appearance.wallcolors.wallpaper_path
                try:
                    idx = files.index(current)
                except ValueError:
                    idx = -1
                Wallpaper.setWall(files[(idx + 1) % len(files)])
            _tick()
            return False

        _tick()

    def setColors(colorScheme):
        path = user_settings.appearance.wallcolors.wallpaper_path
        if not path or not os.path.exists(path):
            print("[starlight-theme] setColors: no wallpaper set, skipping", flush=True)
            return

        scheme = Wallpaper._valid_scheme(colorScheme)
        user_settings.appearance.wallcolors.set_color_scheme(scheme)
        Wallpaper._schedule_theme(
            Wallpaper._image_command(path, scheme, Wallpaper._mode()),
            previews_mode=False,
        )

    @staticmethod
    def setCustomColor(hex_color: str):
        """Generate a palette from a custom accent color via Matugen (debounced)."""
        hex_color = (hex_color or "").strip()
        if not re.fullmatch(r"#?[0-9a-fA-F]{6}", hex_color):
            print(f"[starlight-theme] setCustomColor: invalid hex {hex_color!r}", flush=True)
            return
        if not hex_color.startswith("#"):
            hex_color = "#" + hex_color

        Wallpaper._debounced_set_custom_color(hex_color)

    @staticmethod
    def previewCustomColor(hex_color: str):
        """Preview a custom color without persisting (for live preview in settings)."""
        hex_color = (hex_color or "").strip()
        if not re.fullmatch(r"#?[0-9a-fA-F]{6}", hex_color):
            return
        if not hex_color.startswith("#"):
            hex_color = "#" + hex_color

        scheme = Wallpaper._valid_scheme(
            user_settings.appearance.wallcolors.color_scheme
        )
        Wallpaper._schedule_theme(
            f"matugen color hex '{hex_color}' -t scheme-{scheme} "
            f"-m '{Wallpaper._mode()}'",
            previews_mode=None,
            apply_custom_color=None,
        )

    @staticmethod
    def commitPreviewedColor(hex_color: str):
        """Commit a previously previewed color to settings."""
        hex_color = (hex_color or "").strip()
        if not re.fullmatch(r"#?[0-9a-fA-F]{6}", hex_color):
            return
        if not hex_color.startswith("#"):
            hex_color = "#" + hex_color

        user_settings.remix.theme.custom_accent = hex_color
        user_settings.remix.theme.custom_accent_enabled = True

    @staticmethod
    def cancelPreview():
        """Revert to the last committed custom color (or the wallpaper palette)."""
        committed = user_settings.remix.theme.custom_accent
        if committed and user_settings.remix.theme.custom_accent_enabled:
            Wallpaper.setCustomColor(committed)
        else:
            # No committed custom color: regenerate from the wallpaper.
            path = user_settings.appearance.wallcolors.wallpaper_path
            if path and os.path.exists(path):
                scheme = Wallpaper._valid_scheme(
                    user_settings.appearance.wallcolors.color_scheme
                )
                Wallpaper._schedule_theme(
                    Wallpaper._image_command(path, scheme, Wallpaper._mode()),
                    previews_mode=None,
                    apply_custom_color=None,
                )

    def setDarkMode(active):
        path = user_settings.appearance.wallcolors.wallpaper_path
        if not path or not os.path.exists(path):
            print("[starlight-theme] setDarkMode: no wallpaper set, skipping", flush=True)
            return

        user_settings.appearance.wallcolors.set_dark_mode(active)

        if active:
            if "lightthemeoverrides" in css_manager.list_css_info_names():
                css_manager.remove_css("lightthemeoverrides")
        else:
            if "lightthemeoverrides" not in css_manager.list_css_info_names():
                css_manager.apply_css(
                    CssInfoPath(
                        name="lightthemeoverrides",
                        path=os.path.expanduser(
                            "~/.config/ignis/styles/lightthemeoverrides.scss"
                        ),
                        compiler_function=lambda path: utils.sass_compile(path=path),
                        priority="user",
                    )
                )
        Wallpaper._apply_amoled_css()

        scheme = Wallpaper._valid_scheme(
            user_settings.appearance.wallcolors.color_scheme
        )
        mode = Wallpaper._mode()
        Wallpaper._schedule_theme(Wallpaper._image_command(path, scheme, mode))
        asyncio.create_task(
            utils.exec_sh_async(
                f"gsettings set org.gnome.desktop.interface color-scheme 'prefer-{mode}'"
            )
        )

    @staticmethod
    def generatePreviews():
        Wallpaper._schedule_previews()

    @staticmethod
    def _generate_previews_now(full=True):
        async def do_generate():
            schemes = [
                "content",
                "expressive",
                "fidelity",
                "fruit-salad",
                "monochrome",
                "neutral",
                "rainbow",
                "tonal-spot",
            ]
            path = user_settings.appearance.wallcolors.wallpaper_path
            if not path or not os.path.exists(path):
                return

            current_mode = (
                "dark" if user_settings.appearance.wallcolors.dark_mode else "light"
            )
            current_scheme = user_settings.appearance.wallcolors.color_scheme
            if current_scheme not in schemes:
                current_scheme = "tonal-spot"

            scss_content = ""

            _sem = asyncio.Semaphore(2)

            async def _limited(cmd):
                async with _sem:
                    return await utils.exec_sh_async(cmd)

            tasks_palette = []
            if full:
                for scheme in schemes:
                    command = f"matugen image -t scheme-{scheme} '{path}' -m {current_mode} --json hex --dry-run --prefer={Wallpaper._prefer_for_mode(current_mode)}"
                    tasks_palette.append(_limited(command))

            tasks_theme = []
            for mode in ["light", "dark"]:
                command = f"matugen image -t scheme-{current_scheme} '{path}' -m {mode} --json hex --dry-run --prefer={Wallpaper._prefer_for_mode(mode)}"
                tasks_theme.append(_limited(command))

            all_results = await asyncio.gather(*(tasks_palette + tasks_theme))

            results_palette = all_results[: len(tasks_palette)]
            results_theme = all_results[len(tasks_palette) :]

            if not full:
                try:
                    with open(PREVIEW_PATH) as f:
                        scss_content += "".join(
                            line for line in f if line.startswith("$palette-")
                        )
                except OSError:
                    pass

            for i, result in enumerate(results_palette):
                scheme = schemes[i]
                if result.stdout:
                    try:
                        data = json.loads(result.stdout)
                        if current_mode in data.get("colors", {}):
                            for color_name, raw_value in data["colors"][
                                current_mode
                            ].items():
                                color_value = Wallpaper._unwrap_color(raw_value)
                                if not color_value:
                                    continue
                                variable_name = (
                                    f"palette-{scheme}-{color_name.replace('_', '-')}"
                                )
                                scss_content += f"${variable_name}: {color_value};\n"
                        else:
                            for color_name, values in data["colors"].items():
                                if current_mode in values:
                                    color_value = Wallpaper._unwrap_color(
                                        values[current_mode]
                                    )
                                    if not color_value:
                                        continue
                                    variable_name = f"palette-{scheme}-{color_name.replace('_', '-')}"
                                    scss_content += (
                                        f"${variable_name}: {color_value};\n"
                                    )
                    except json.JSONDecodeError as e:
                        stderr = result.stderr if result.stderr else ""
                        print(
                            f"Failed to decode json for palette {scheme}: {stderr} | {e}"
                        )
                        pass

            for i, result in enumerate(results_theme):
                mode = ["light", "dark"][i]
                if result.stdout:
                    try:
                        data = json.loads(result.stdout)
                        if mode in data.get("colors", {}):
                            for color_name, raw_value in data["colors"][mode].items():
                                color_value = Wallpaper._unwrap_color(raw_value)
                                if not color_value:
                                    continue
                                variable_name = (
                                    f"theme-{mode}-{color_name.replace('_', '-')}"
                                )
                                scss_content += f"${variable_name}: {color_value};\n"
                        else:
                            for color_name, values in data["colors"].items():
                                if mode in values:
                                    color_value = Wallpaper._unwrap_color(values[mode])
                                    if not color_value:
                                        continue
                                    variable_name = (
                                        f"theme-{mode}-{color_name.replace('_', '-')}"
                                    )
                                    scss_content += (
                                        f"${variable_name}: {color_value};\n"
                                    )
                    except json.JSONDecodeError as e:
                        stderr = result.stderr if result.stderr else ""
                        print(
                            f"Failed to decode json for theme preview {mode}: {stderr} | {e}"
                        )
                        pass
            if not scss_content:
                return False
            try:
                with open(PREVIEW_PATH) as f:
                    if f.read() == scss_content:
                        return False
            except OSError:
                pass
            os.makedirs(os.path.dirname(PREVIEW_PATH), exist_ok=True)
            tmp_path = PREVIEW_PATH + ".tmp"
            with open(tmp_path, "w") as f:
                f.write(scss_content)
            os.replace(tmp_path, PREVIEW_PATH)
            return True

        return asyncio.create_task(do_generate())