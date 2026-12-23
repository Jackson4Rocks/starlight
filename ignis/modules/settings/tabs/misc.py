import json
import os

from ignis import widgets
from modules.m3components import Button
from scripts import Wallpaper
from user_settings import user_settings
from ..widgets import (
    CategoryLabel,
    SettingsRow,
    SwitchRow,
    make_toggle_buttons,
    _apply_amoled_css,
    _apply_settings_dict,
    _read_settings_file,
    _sanitize_profile_name,
    PROFILES_DIR,
)


class ProfilesCategory(widgets.Box):
    def __init__(self):
        self.name_entry = widgets.Entry(
            placeholder_text="Profile name",
            text="My profile",
            width_request=220,
            hexpand=False,
        )
        self.profiles_box = widgets.Box(vertical=True, spacing=5)

        super().__init__(
            css_classes=["settings-category"],
            vertical=True,
            spacing=0,
            child=[
                CategoryLabel("Profiles", "save"),
                SettingsRow(
                    title="Save current settings",
                    description="Store the current configuration as a named profile.",
                    child=[
                        self.name_entry,
                        Button.button(
                            label="Save",
                            size="xs",
                            type="tonal",
                            on_click=lambda _: self._save_profile(),
                        ),
                    ],
                ),
                widgets.Separator(),
                SettingsRow(
                    title="Saved profiles",
                    description="Load or delete stored configuration profiles.",
                    vertical=True,
                    child=[self.profiles_box],
                ),
                widgets.Separator(),
                SettingsRow(
                    title="Export / import",
                    description="Share a profile file, or import one.",
                    child=[
                        widgets.FileChooserButton(
                            label=widgets.Label(label="Export"),
                            width_request=160,
                            hexpand=False,
                            css_classes=["tonal-button"],
                            dialog=widgets.FileDialog(
                                select_folder=True,
                                initial_path=os.path.expanduser("~/"),
                                on_file_set=self._on_export_folder,
                            ),
                        ),
                        widgets.FileChooserButton(
                            label=widgets.Label(label="Import"),
                            width_request=160,
                            hexpand=False,
                            css_classes=["tonal-button"],
                            dialog=widgets.FileDialog(
                                select_folder=False,
                                initial_path=os.path.expanduser("~/"),
                                filters=[
                                    widgets.FileFilter(
                                        mime_types=["application/json"],
                                        default=True,
                                        name="Starlight profile (JSON)",
                                    )
                                ],
                                on_file_set=self._on_import_file,
                            ),
                        ),
                    ],
                ),
            ],
        )
        self._refresh_profiles()

    def _save_profile(self):
        os.makedirs(PROFILES_DIR, exist_ok=True)
        name = _sanitize_profile_name(self.name_entry.text)
        path = os.path.join(PROFILES_DIR, f"{name}.json")
        with open(path, "w") as f:
            json.dump(_read_settings_file(), f, indent=2)
        self._refresh_profiles()

    def _load_profile(self, path):
        try:
            with open(path) as f:
                data = json.load(f)
        except (OSError, json.JSONDecodeError):
            return
        _apply_settings_dict(data)

    def _delete_profile(self, path):
        try:
            os.remove(path)
        except OSError:
            pass
        self._refresh_profiles()

    def _on_export_folder(self, _dialog, folder_file):
        folder = folder_file.get_path()
        if not folder:
            return
        path = os.path.join(folder, "starlight-profile.json")
        with open(path, "w") as f:
            json.dump(_read_settings_file(), f, indent=2)

    def _on_import_file(self, _dialog, selected_file):
        path = selected_file.get_path()
        if not path:
            return
        try:
            with open(path) as f:
                data = json.load(f)
        except (OSError, json.JSONDecodeError):
            return
        _apply_settings_dict(data)

    def _refresh_profiles(self):
        rows = []
        try:
            names = sorted(
                f for f in os.listdir(PROFILES_DIR) if f.endswith(".json")
            )
        except OSError:
            names = []

        if not names:
            rows.append(
                widgets.Label(
                    label="No saved profiles yet.",
                    css_classes=["settings-row-description"],
                    halign="start",
                )
            )
        else:
            for filename in names:
                path = os.path.join(PROFILES_DIR, filename)
                name = filename[: -len(".json")]
                rows.append(
                    widgets.Box(
                        spacing=5,
                        child=[
                            widgets.Label(
                                label=name,
                                hexpand=True,
                                halign="start",
                                css_classes=["settings-row-title"],
                            ),
                            Button.button(
                                label="Load",
                                size="xs",
                                type="tonal",
                                on_click=lambda _, p=path: self._load_profile(p),
                            ),
                            Button.button(
                                label="Delete",
                                size="xs",
                                type="text",
                                on_click=lambda _, p=path: self._delete_profile(p),
                            ),
                        ],
                    )
                )
        self.profiles_box.set_child(rows)


# Shared lock-screen settings behaviour: every control writes the
# persisted `remix.lockscreen` settings and regenerates the real
# hyprlock config (see scripts.lockscreen.init_lockscreen_hooks), so
# the preview here and the real lock screen stay in sync.
_LOCK_PREVIEW = {}


class ClipboardCategory(widgets.Box):
    def __init__(self):
        cb = user_settings.remix.clipboard
        self.max_spin = widgets.SpinButton(
            min=10, max=5000, value=int(cb.max_history or 750), step=50, width_request=120,
            on_change=lambda _, v: self._set_limit(int(v)))
        self.width_spin = widgets.SpinButton(
            min=320, max=900, value=int(cb.panel_width or 560), step=20, width_request=120,
            on_change=lambda _, v: setattr(cb, "panel_width", int(v)))
        self.thumb_spin = widgets.SpinButton(
            min=16, max=128, value=int(cb.thumbnail_size or 48), step=8, width_request=120,
            on_change=lambda _, v: setattr(cb, "thumbnail_size", int(v)))

        super().__init__(
            css_classes=["settings-category"], vertical=True, spacing=0,
            child=[
                CategoryLabel("Clipboard", "content_paste"),
                SwitchRow(
                    title="Pause clipboard collection",
                    description="Stops the wl-paste watchers immediately; existing history is kept.",
                    active=bool(cb.paused),
                    on_change=lambda _, active: self._set_paused(active),
                ),
                widgets.Separator(),
                SettingsRow(title="History Limit", description="Maximum stored entries (cliphist max_items).", child=[self.max_spin]),
                widgets.Separator(),
                SettingsRow(title="Panel Width (px)", child=[self.width_spin]),
                widgets.Separator(),
                SettingsRow(title="Thumbnail Size (px)", child=[self.thumb_spin]),
                widgets.Separator(),
                SettingsRow(
                    title="Entry Density",
                    description="Comfortable or compact clipboard rows.",
                    child=[make_toggle_buttons(
                        [("Comfortable", "comfortable"), ("Compact", "compact")],
                        get_value=lambda: cb.density,
                        set_value=lambda v: setattr(cb, "density", v))]),
                widgets.Separator(),
                SwitchRow(
                    title="Session-only history",
                    description="Wipe clipboard history every time Starlight starts (pinned entries are kept).",
                    active=bool(cb.session_only),
                    on_change=lambda _, active: setattr(cb, "session_only", active),
                ),
            ],
        )

    def _set_limit(self, value):
        user_settings.remix.clipboard.max_history = value
        try:
            from modules.clipboard import backend

            backend.apply_history_limit()
        except Exception:
            pass

    def _set_paused(self, active):
        user_settings.remix.clipboard.paused = bool(active)
        try:
            from modules.clipboard import backend

            backend.apply_paused_setting()
        except Exception:
            pass


class AdvancedCustomizationCategory(widgets.Box):
    def __init__(self):
        super().__init__(
            css_classes=["settings-category"],
            vertical=True,
            spacing=0,
            child=[
                CategoryLabel("Advanced", "tune"),
                SwitchRow(
                    title="Developer mode",
                    description="Enable debug logging and experimental features.",
                    active=user_settings.remix.advanced.get_developer_mode(),
                    on_change=lambda _, active: user_settings.remix.advanced.set_developer_mode(active),
                ),
                widgets.Separator(),
                SettingsRow(
                    title="Reset all Remix settings",
                    description="Restore all Remix categories to their default values.",
                    child=[
                        Button.button(
                            label="Reset",
                            size="xs",
                            type="text",
                            on_click=self._reset_remix,
                        ),
                    ],
                ),
            ],
        )

    def _reset_remix(self, _btn):
        user_settings.remix.theme.amoled = False
        user_settings.remix.theme.custom_accent = ""
        user_settings.remix.theme.custom_accent_enabled = False
        user_settings.remix.animations.workspace_switch = True
        user_settings.remix.animations.duration_scale = 1.0
        _apply_amoled_css()
        Wallpaper.cancelPreview()


class MiscTab(widgets.Box):
    """Settings that don't belong to a specific tab (profiles,
    clipboard, advanced options), in the same layout as the other
    settings tabs."""

    def __init__(self):
        super().__init__(
            vertical=True,
            spacing=8,
            css_classes=["settings-body"],
            hexpand=False,
            halign="center",
            width_request=800,
        )
        self.append(ProfilesCategory())
        self.append(ClipboardCategory())
        self.append(AdvancedCustomizationCategory())
