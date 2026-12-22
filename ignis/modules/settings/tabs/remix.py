import json
import os
import re
import asyncio
from gi.repository import Gtk
from ignis import utils, widgets
from ignis.css_manager import CssInfoPath, CssManager
from ignis.options_manager import OptionsGroup
from modules.corners import Corners
from modules.m3components import Button
from scripts import Wallpaper, lockscreen, widgets as widget_scripts
from scripts.auto_dark import setAutoDark
from user_settings import user_settings

from ..widgets import (
    CategoryLabel,
    SettingsRow,
    SwitchRow,
    make_toggle_buttons,
)

css_manager = CssManager.get_default()

PROFILES_DIR = os.path.expanduser("~/.config/ignis/profiles")
SETTINGS_PATH = os.path.expanduser("~/.config/ignis/user_settings.json")


def _apply_amoled_css():
    Wallpaper._apply_amoled_css()


def _rebuild_corners():
    Corners.destroy_all()
    Corners.build()


def _read_settings_file():
    try:
        with open(SETTINGS_PATH) as f:
            return json.load(f)
    except (OSError, json.JSONDecodeError):
        return {}


def _apply_settings_dict(data):
    """Apply a settings dict onto the live OptionsManager groups."""

    def apply_group(group, values):
        for key, value in values.items():
            if not hasattr(group, key):
                continue
            current = getattr(group, key)
            if isinstance(current, OptionsGroup) and isinstance(value, dict):
                apply_group(current, value)
            else:
                try:
                    setattr(group, key, value)
                except Exception:
                    pass

    if isinstance(data, dict):
        apply_group(user_settings, data)

    # Regenerate the palette if a preset/profile changed the scheme.
    if isinstance(data, dict) and "appearance" in data:
        try:
            Wallpaper.setColors(user_settings.appearance.wallcolors.color_scheme)
        except Exception:
            pass

    _apply_amoled_css()
    _rebuild_corners()
    if (
        user_settings.remix.theme.custom_accent_enabled
        and user_settings.remix.theme.custom_accent
    ):
        Wallpaper.setCustomColor(user_settings.remix.theme.custom_accent)


def _sanitize_profile_name(name):
    cleaned = re.sub(r"[^\w\- ]", "", name or "").strip()
    return cleaned or "profile"


class AnimationsCategory(widgets.Box):
    def __init__(self):
        super().__init__(
            css_classes=["settings-category"],
            vertical=True,
            spacing=0,
            child=[
                CategoryLabel("Animations", "animation"),
                SwitchRow(
                    title="Workspace switch animation",
                    description="Animate the highlight traveling across bar workspaces when switching desktops.",
                    active=user_settings.remix.animations.workspace_switch,
                    on_change=lambda _, active: setattr(
                        user_settings.remix.animations, "workspace_switch", active
                    ),
                ),
                widgets.Separator(),
                SettingsRow(
                    title="Animation duration",
                    description="Scales workspace-switch animation speed.",
                    child=[
                        make_toggle_buttons(
                            [
                                ("0.5x", 0.5),
                                ("1x", 1.0),
                                ("1.5x", 1.5),
                                ("2x", 2.0),
                            ],
                            get_value=lambda: user_settings.remix.animations.duration_scale,
                            set_value=lambda v: setattr(
                                user_settings.remix.animations, "duration_scale", v
                            ),
                        )
                    ],
                ),
            ],
        )


class ThemeCategory(widgets.Box):
    def __init__(self):
        def on_amoled_changed(_, active):
            user_settings.remix.theme.amoled = active
            _apply_amoled_css()

        self.accent_entry = widgets.Entry(
            placeholder_text="#RRGGBB",
            text=user_settings.remix.theme.custom_accent,
            width_request=150,
            hexpand=False,
        )

        self._preview_active = False
        self._last_committed = user_settings.remix.theme.custom_accent

        def on_entry_change(_entry):
            value = self.accent_entry.text.strip()
            if re.fullmatch(r"#?[0-9a-fA-F]{6}", value):
                if not value.startswith("#"):
                    value = "#" + value
                if not self._preview_active:
                    self._preview_active = True
                    self._last_committed = user_settings.remix.theme.custom_accent
                Wallpaper.previewCustomColor(value)

        def apply_accent(_btn=None):
            value = self.accent_entry.text.strip()
            if re.fullmatch(r"#?[0-9a-fA-F]{6}", value):
                if not value.startswith("#"):
                    value = "#" + value
                Wallpaper.commitPreviewedColor(value)
                self._preview_active = False
                self._last_committed = value
                self.accent_entry.text = value

        def cancel_accent(_btn=None):
            Wallpaper.cancelPreview()
            self._preview_active = False
            self.accent_entry.text = self._last_committed

        self.accent_entry.connect("changed", on_entry_change)
        self.accent_entry.on_accept = lambda _entry: apply_accent()

        super().__init__(
            css_classes=["settings-category"],
            vertical=True,
            spacing=0,
            child=[
                CategoryLabel("Theme", "palette"),
                SwitchRow(
                    title="AMOLED black",
                    description="Use true-black (#000000) surfaces in dark mode.",
                    active=user_settings.remix.theme.amoled,
                    on_change=on_amoled_changed,
                ),
                widgets.Separator(),
                SettingsRow(
                    title="Custom accent color",
                    description="Generate the palette from a custom color instead of the wallpaper. Type a hex color to preview live.",
                    child=[
                        self.accent_entry,
                        Button.button(
                            label="Apply",
                            size="xs",
                            type="tonal",
                            on_click=apply_accent,
                        ),
                        Button.button(
                            label="Cancel",
                            size="xs",
                            type="text",
                            on_click=cancel_accent,
                        ),
                    ],
                ),
            ],
        )


class PresetsCategory(widgets.Box):
    def __init__(self):
        self.presets = [
            ("Default", "default", "Balanced Material 3 Expressive theme"),
            ("Minimal", "minimal", "Clean, reduced visual noise"),
            ("Productivity", "productivity", "Focus-oriented layout"),
            ("AMOLED", "amoled", "True black surfaces for OLED"),
            ("Music", "music", "Media-centric layout"),
            ("Widget-heavy", "widget_heavy", "Rich desktop widget experience"),
        ]

        self.preset_buttons = []

        def make_preset_card(name, preset_id, desc):
            btn = Button.button(
                label=name,
                type="outlined",
                size="m",
                on_click=lambda _: self._apply_preset(preset_id),
                hexpand=True,
                halign="fill",
                css_classes=["preset-card"],
                child=widgets.Box(
                    vertical=True,
                    spacing=4,
                    child=[
                        widgets.Label(
                            label=name,
                            css_classes=["preset-name"],
                            halign="start",
                        ),
                        widgets.Label(
                            label=desc,
                            css_classes=["preset-desc"],
                            halign="start",
                        ),
                    ],
                ),
            )
            btn.preset_id = preset_id
            return btn

        grid = widgets.Grid(
            halign="fill",
            hexpand=True,
            column_spacing=12,
            row_spacing=12,
            column_homogeneous=True,
        )

        for idx, (name, pid, desc) in enumerate(self.presets):
            btn = make_preset_card(name, pid, desc)
            self.preset_buttons.append(btn)
            grid.attach(btn, idx % 3, idx // 3, 1, 1)

        super().__init__(
            css_classes=["settings-category"],
            vertical=True,
            spacing=0,
            child=[
                CategoryLabel("Presets", "auto_awesome"),
                SettingsRow(
                    title="Desktop Presets",
                    description="Quickly switch between curated desktop configurations.",
                    vertical=True,
                    child=[grid],
                ),
            ],
        )

    def _apply_preset(self, preset_id):
        presets_config = {
            "default": {
                "remix": {
                    "theme": {"amoled": False, "custom_accent_enabled": False},
                    "animations": {"workspace_switch": True, "duration_scale": 1.0},
                },
                "appearance": {"wallcolors": {"dark_mode": True, "color_scheme": "tonal-spot"}},
                "interface": {
                    "modules": {"options": {"workspaces_style": "numbers"}},
                    "misc": {"shell_corners": True, "screen_corners": "not_fullscreen"},
                },
            },
            "minimal": {
                "remix": {
                    "theme": {"amoled": False, "custom_accent_enabled": False},
                    "animations": {"workspace_switch": False, "duration_scale": 0.5},
                },
                "appearance": {"wallcolors": {"dark_mode": True, "color_scheme": "monochrome"}},
                "interface": {
                    "modules": {"options": {"workspaces_style": "dots"}},
                    "misc": {"shell_corners": True, "screen_corners": "not_fullscreen"},
                },
            },
            "productivity": {
                "remix": {
                    "theme": {"amoled": False, "custom_accent_enabled": False},
                    "animations": {"workspace_switch": True, "duration_scale": 1.0},
                },
                "appearance": {"wallcolors": {"dark_mode": True, "color_scheme": "fidelity"}},
                "interface": {
                    "modules": {"options": {"workspaces_style": "numbers"}},
                    "misc": {"shell_corners": True, "screen_corners": "not_fullscreen"},
                },
            },
            "amoled": {
                "remix": {
                    "theme": {"amoled": True, "custom_accent_enabled": False},
                    "animations": {"workspace_switch": True, "duration_scale": 1.0},
                },
                "appearance": {"wallcolors": {"dark_mode": True, "color_scheme": "tonal-spot"}},
                "interface": {
                    "modules": {"options": {"workspaces_style": "numbers"}},
                    "misc": {"shell_corners": True, "screen_corners": "always"},
                },
            },
            "music": {
                "remix": {
                    "theme": {"amoled": False, "custom_accent_enabled": False},
                    "animations": {"workspace_switch": True, "duration_scale": 1.5},
                },
                "appearance": {"wallcolors": {"dark_mode": True, "color_scheme": "expressive"}},
                "interface": {
                    "modules": {"options": {"workspaces_style": "dots"}},
                    "misc": {"shell_corners": True, "screen_corners": "not_fullscreen"},
                },
            },
            "widget_heavy": {
                "remix": {
                    "theme": {"amoled": False, "custom_accent_enabled": False},
                    "animations": {"workspace_switch": True, "duration_scale": 1.0},
                },
                "appearance": {"wallcolors": {"dark_mode": True, "color_scheme": "rainbow"}},
                "interface": {
                    "modules": {"options": {"workspaces_style": "windows"}},
                    "misc": {"shell_corners": True, "screen_corners": "not_fullscreen"},
                },
            },
        }

        config = presets_config.get(preset_id)
        if config:
            _apply_settings_dict(config)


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


class LockScreenCategory(widgets.Box):
    """Clock-style gallery (real previews) + typography + appearance.

    Every control writes the persisted `remix.lockscreen` settings; the
    hyprlock config regenerates from those settings (see
    scripts.lockscreen.init_lockscreen_hooks), so the preview here and
    the real lock screen stay in sync.
    """

    def __init__(self):
        settings = user_settings.remix.lockscreen
        self.style_cards = []
        self.selected_style = lockscreen.normalize_style(settings.clock_style)

        def make_style_card(style_id, name, desc):
            mini = lockscreen.LockScreenPreview(style_id=style_id, live=False,
                                                css_classes=["clock-card-preview"])
            mini.set_size_request(-1, 84)
            card = widgets.Button(
                on_click=lambda _: self._select_style(style_id),
                css_classes=["clock-style-card"],
                hexpand=True,
                halign="fill",
                child=widgets.Box(
                    vertical=True,
                    spacing=6,
                    child=[
                        widgets.Box(css_classes=["lockscreen-preview-inner"], height_request=84,
                                    hexpand=True, halign="fill", child=[mini]),
                        widgets.Label(label=name, css_classes=["clock-style-name"], halign="start"),
                        widgets.Label(label=desc, css_classes=["clock-style-desc"], halign="start", wrap=True),
                    ],
                ),
            )
            card.style_id = style_id
            self.style_cards.append(card)
            return card

        grid = widgets.Grid(halign="fill", hexpand=True, column_spacing=12,
                            row_spacing=12, column_homogeneous=True)
        for idx, (sid, info) in enumerate(lockscreen.CLOCK_STYLES.items()):
            card = make_style_card(sid, info["name"], info["description"])
            grid.attach(card, idx % 2, idx // 2, 1, 1)

        self.preview_widget = lockscreen.LockScreenPreview(
            style_id=self.selected_style, css_classes=["lockscreen-preview-clock"])
        self.preview_box = widgets.Box(
            css_classes=["lockscreen-preview"], vertical=True, spacing=10,
            child=[
                widgets.Label(label="Lock Screen Preview", css_classes=["preview-title"], halign="start"),
                widgets.Box(css_classes=["lockscreen-preview-inner"], height_request=280,
                            hexpand=True, halign="fill", child=[self.preview_widget]),
                widgets.Label(
                    label="The real lock screen uses hyprlock (PAM + ext-session-lock) and copies the "
                          "end-4 illogical-impulse lock: bundled reference wallpaper, the selected clock "
                          "(Expressive Analog is their CookieClock with date bubbles and the Locked pill), "
                          "and the floating bottom toolbar group — account + keyboard-layout pill, centred "
                          "password pill with its arrow confirm circle (Enter submits), night/power/restart "
                          "pill and keyboard circle. Every setting here regenerates the real config "
                          "immediately. Super+L locks when bound to lock-session.",
                    css_classes=["settings-row-description"], halign="start", wrap=True),
            ])

        self.font_entry = widgets.Entry(
            placeholder_text="Font family (e.g. Rubik, Inter, Roboto)",
            text=settings.font_family or "Rubik", width_request=280, hexpand=False)
        self.font_entry.connect("changed", self._on_font_changed)

        self.font_weight_combo = widgets.DropDown(
            model=Gtk.StringList.new(["thin", "light", "normal", "medium", "semibold", "bold", "extrabold"]),
            width_request=140)
        weights = ["thin", "light", "normal", "medium", "semibold", "bold", "extrabold"]
        current_weight = (settings.font_weight or "bold").lower()
        if current_weight in weights:
            self.font_weight_combo.set_selected(weights.index(current_weight))
        self.font_weight_combo.connect("notify::selected", self._on_weight_changed)

        self.clock_size_spin = widgets.SpinButton(
            min=40, max=220, value=int(settings.clock_size or 100), step=5, width_request=100,
            on_change=lambda _, v: self._set_and_refresh("clock_size", int(v)))
        self.offset_spin = widgets.SpinButton(
            min=-300, max=300, value=int(settings.vertical_offset or 0), step=10, width_request=100,
            on_change=lambda _, v: self._set_and_refresh("vertical_offset", int(v)))
        self.dimming_spin = widgets.SpinButton(
            min=0, max=95, value=int(settings.dimming or 0), step=5, width_request=100,
            on_change=lambda _, v: self._set_and_refresh("dimming", int(v)))
        self.blur_spin = widgets.SpinButton(
            min=0, max=8, value=int(settings.blur_passes or 0), step=1, width_request=100,
            on_change=lambda _, v: self._set_and_refresh("blur_passes", int(v)))

        def toggle_row(title, desc, attr):
            return SwitchRow(title=title, description=desc, active=getattr(settings, attr),
                             on_change=lambda _, active, a=attr: self._set_and_refresh(a, active))

        self.inactivity_spin = widgets.SpinButton(
            min=1, max=120, value=int(settings.inactivity_timeout_minutes or 10), step=1, width_request=100,
            on_change=lambda _, v: self._set_behaviour("inactivity_timeout_minutes", int(v)))

        self.accent_entry = widgets.Entry(
            placeholder_text="#RRGGBB (blank = theme)", text=settings.accent_color or "",
            width_request=210, hexpand=False)
        self.accent_entry.connect("changed", lambda e: self._on_colour_changed(e, "accent_color"))
        self.background_entry = widgets.Entry(
            placeholder_text="#RRGGBB (blank = default)", text=settings.background_color or "",
            width_request=210, hexpand=False)
        self.background_entry.connect("changed", lambda e: self._on_colour_changed(e, "background_color"))

        date_styles = ["pill", "text", "none"]
        self.date_indicator_combo = widgets.DropDown(
            model=Gtk.StringList.new(["Pill", "Text", "Hidden"]), width_request=140)
        current_date_style = str(getattr(settings, "date_indicator_style", "pill") or "pill")
        if current_date_style in date_styles:
            self.date_indicator_combo.set_selected(date_styles.index(current_date_style))
        self.date_indicator_combo.connect(
            "notify::selected", lambda *_: self._set_and_refresh(
                "date_indicator_style", date_styles[self.date_indicator_combo.get_selected()]))

        super().__init__(
            css_classes=["settings-category"], vertical=True, spacing=0,
            child=[
                CategoryLabel("Lock Screen & Clock Styles", "lock"),
                CategoryLabel("Lock Behaviour", "security"),
                SwitchRow(
                    title="Lock when sleeping",
                    description="Lock the session as the system suspends, so the desktop is never reachable on wake. Applies immediately and persists across reboots.",
                    active=bool(settings.lock_on_sleep),
                    on_change=lambda _, active: self._set_behaviour("lock_on_sleep", active)),
                widgets.Separator(),
                SwitchRow(
                    title="Lock on lid close",
                    description="Lock the session when the laptop lid is closed (where a lid switch is exposed).",
                    active=bool(settings.lock_on_lid_close),
                    on_change=lambda _, active: self._set_behaviour("lock_on_lid_close", active)),
                widgets.Separator(),
                SwitchRow(
                    title="Lock after inactivity",
                    description="Lock after the configured idle period (uses the logind idle hint; never locks blind when idle state is unavailable).",
                    active=bool(settings.lock_after_inactivity),
                    on_change=lambda _, active: self._set_behaviour("lock_after_inactivity", active)),
                widgets.Separator(),
                SettingsRow(title="Inactivity Timeout (minutes)", child=[self.inactivity_spin]),
                widgets.Separator(),
                SettingsRow(
                    title="Manual Lock",
                    description="Lock now. The Super+L shortcut also locks when your compositor binds it to lock-session (Starlight defaults do).",
                    child=[Button.button(
                        label="Lock Now", icon="lock", size="s", type="tonal",
                        on_click=lambda _: self._lock_now())]),
                widgets.Separator(),
                SwitchRow(
                    title="Show Lock-Screen Clock",
                    description="Show the clock face/typography on the lock screen.",
                    active=bool(settings.show_clock),
                    on_change=lambda _, active: self._set_and_refresh("show_clock", active)),
                widgets.Separator(),
                SwitchRow(
                    title="Remember Last Clock Style",
                    description="Keep the selected clock design between sessions. When off, the next start returns to Expressive Analog.",
                    active=bool(settings.remember_clock_style),
                    on_change=lambda _, active: self._set_and_refresh("remember_clock_style", active)),
                widgets.Separator(),
                SettingsRow(
                    title="Clock Style Gallery",
                    description="Real previews. Click a card to preview; the choice applies to the actual lock screen immediately.",
                    vertical=True, child=[grid]),
                widgets.Separator(),
                SettingsRow(title="Live Preview", description="Current wallpaper theme with the selected clock.",
                            vertical=True, child=[self.preview_box]),
                widgets.Separator(),
                SettingsRow(title="Typography & Position", description="Font, size and offsets used by the real lock screen.", vertical=True, child=[
                    SettingsRow(title="Font Family", child=[self.font_entry]),
                    SettingsRow(title="Font Weight", child=[self.font_weight_combo]),
                    SettingsRow(title="Clock Size (%)", child=[self.clock_size_spin]),
                    SettingsRow(title="Vertical Offset (px)", child=[self.offset_spin]),
                    SettingsRow(title="Time Format", child=[make_toggle_buttons(
                        [("12-hour", False), ("24-hour", True)],
                        get_value=lambda: bool(settings.use_24h),
                        set_value=lambda v: self._set_and_refresh("use_24h", bool(v)))]),
                ]),
                widgets.Separator(),
                toggle_row("Show Seconds", "Include seconds in the lock-screen time.", "show_seconds"),
                widgets.Separator(),
                SettingsRow(
                    title="Clock Accent Colour",
                    description="Hex colour for the clock face/rim and password outline. Blank uses the theme accent.",
                    child=[self.accent_entry]),
                widgets.Separator(),
                SettingsRow(
                    title="Clock Background Colour",
                    description="Hex colour behind analog faces. Blank uses the default dark face.",
                    child=[self.background_entry]),
                widgets.Separator(),
                SettingsRow(title="Date Indicator", description="Floating date pill (or plain text) around the clock.", child=[self.date_indicator_combo]),
                widgets.Separator(),
                SettingsRow(title="Clock Position", child=[make_toggle_buttons(
                    [("Upper", "upper"), ("Centre", "center"), ("Lower", "lower")],
                    get_value=lambda: str(settings.clock_position or "upper"),
                    set_value=lambda v: self._set_and_refresh("clock_position", str(v)))]),
                widgets.Separator(),
                SettingsRow(title="Wallpaper", description="Dimming and blur applied behind the lock screen clock.", vertical=True, child=[
                    SettingsRow(title="Dimming (%)", child=[self.dimming_spin]),
                    SettingsRow(title="Blur Passes", child=[self.blur_spin]),
                ]),
                widgets.Separator(),
                CategoryLabel("Elements", "widgets"),
                toggle_row("Show Date", "Always-visible date under the clock.", "show_date"),
                widgets.Separator(),
                toggle_row("Show Weather", "Current weather line (requires the Weather widget cache; shows temperature and conditions).", "show_weather"),
                widgets.Separator(),
                toggle_row("Show Battery", "Battery percentage when a battery is present.", "show_battery"),
                widgets.Separator(),
                toggle_row("Show Notifications", "Unread notification count line.", "show_notifications"),
            ],
        )
        self._update_selection_ui()

    def _set_and_refresh(self, attr, value):
        setattr(user_settings.remix.lockscreen, attr, value)
        self.preview_widget.clock.refresh_typography()
        # Persist immediately so a restart cannot drop the change, and
        # regenerate the real hyprlock config from the new settings.
        try:
            user_settings.remix.lockscreen.save()
        except Exception:
            pass
        try:
            from scripts.lockscreen import generate_hyprlock_config
            generate_hyprlock_config()
        except Exception:
            pass

    def _set_behaviour(self, attr, value):
        """Apply a lock-behaviour toggle immediately and persist it."""
        setattr(user_settings.remix.lockscreen, attr, value)
        try:
            user_settings.remix.lockscreen.save()
        except Exception:
            pass
        try:
            lockscreen.apply_session_lock_settings()
        except Exception:
            pass
        try:
            lockscreen.generate_hyprlock_config()
        except Exception:
            pass

    def _on_colour_changed(self, entry, attr):
        value = entry.text.strip()
        if value == "":
            self._set_and_refresh(attr, "")
        elif re.fullmatch(r"#?[0-9a-fA-F]{6}", value):
            if not value.startswith("#"):
                value = "#" + value
            self._set_and_refresh(attr, value)

    def _lock_now(self):
        try:
            lockscreen.lock_session()
        except Exception:
            pass

    def _on_font_changed(self, entry):
        value = entry.text.strip()
        if value:
            self._set_and_refresh("font_family", value)

    def _on_weight_changed(self, *args):
        weights = ["thin", "light", "normal", "medium", "semibold", "bold", "extrabold"]
        idx = self.font_weight_combo.get_selected()
        if 0 <= idx < len(weights):
            self._set_and_refresh("font_weight", weights[idx])

    def _select_style(self, style_id):
        style_id = lockscreen.normalize_style(style_id)
        self.selected_style = style_id
        user_settings.remix.lockscreen.clock_style = style_id
        try:
            user_settings.remix.lockscreen.save()
        except Exception:
            pass
        # setting the option regenerates hyprlock via the hooks in
        # scripts.lockscreen.init_lockscreen_hooks
        self._update_selection_ui()
        self.preview_widget.set_style(style_id)

    def _update_selection_ui(self):
        for card in self.style_cards:
            if card.style_id == self.selected_style:
                card.add_css_class("selected")
            else:
                card.remove_css_class("selected")


class DesktopWidgetsCategory(widgets.Box):
    def __init__(self):
        self.widget_manager = widget_scripts.widget_manager

        super().__init__(
            css_classes=["settings-category"],
            vertical=True,
            spacing=0,
            child=[
                CategoryLabel("Desktop Widgets", "widgets"),
                SettingsRow(
                    title="Widget Catalogue",
                    description="Add a widget to create a real instance on your desktop (bottom layer, below app windows). Move and resize it in Widget Layout edit mode.",
                    vertical=True,
                    child=[self._build_widget_gallery()],
                ),
                widgets.Separator(),
                SettingsRow(
                    title="Active Widgets",
                    description="Widgets currently on the desktop, with per-widget settings.",
                    vertical=True,
                    child=[self._build_active_widgets()],
                ),
            ],
        )

    def _build_widget_gallery(self):
        grid = widgets.Grid(halign="fill", hexpand=True, column_spacing=12,
                            row_spacing=12, column_homogeneous=True)
        from_category = {}
        types = widget_scripts.WIDGET_TYPES
        for wtype, info in types.items():
            from_category.setdefault(info["category"], []).append(wtype)

        icons = {
            "clock": "schedule", "countdown": "event_busy", "calendar": "calendar_month",
            "notes": "edit_note", "timer": "timer", "music": "music_note",
            "visualizer": "equalizer", "weather": "cloud", "system": "memory",
        }

        row = 0
        for cat_name in sorted(from_category):
            grid.attach(widgets.Label(label=cat_name, css_classes=["widget-gallery-category"],
                                      halign="start"), 0, row, 3, 1)
            row += 1
            col = 0
            for wtype in from_category[cat_name]:
                info = types[wtype]
                card = widgets.Box(
                    vertical=True, spacing=6, css_classes=["widget-catalog-card"],
                    child=[
                        widgets.Label(label=icons.get(wtype, "widgets"),
                                      css_classes=["m3-icon", "widget-preview-icon"], halign="center"),
                        widgets.Label(label=info["name"], css_classes=["widget-preview-name"], halign="center"),
                        widgets.Label(label=info.get("description", ""), css_classes=["widget-preview-category"],
                                      halign="center", wrap=True),
                        Button.button(label="Add to Desktop", icon="add", size="s", type="tonal",
                                      halign="center", on_click=lambda _, t=wtype: self._add_widget(t)),
                    ],
                )
                grid.attach(card, col, row, 1, 1)
                col += 1
                if col >= 3:
                    col = 0
                    row += 1
            if col > 0:
                row += 1
                col = 0
        return grid

    def _build_active_widgets(self):
        self.active_widgets_box = widgets.Box(vertical=True, spacing=8)
        self._refresh_active_widgets()
        return self.active_widgets_box

    def _refresh_active_widgets(self):
        while self.active_widgets_box.get_first_child():
            self.active_widgets_box.remove(self.active_widgets_box.get_first_child())

        active = self.widget_manager.get_widget_list()
        if not active:
            self.active_widgets_box.append(widgets.Label(
                label="No widgets on the desktop yet. Add one from the catalogue above.",
                css_classes=["settings-row-description"], halign="start"))
            return

        for w in active:
            controls = [
                widgets.Label(label=w["name"], css_classes=["settings-row-title"], halign="start", hexpand=True),
                widgets.Label(label=f"{w['category']} · monitor {w['monitor'] + 1}",
                              css_classes=["settings-row-description"], halign="end"),
            ]
            opts = w.get("options", {}) or {}
            if w["type"] == "countdown":
                controls.append(self._countdown_controls(w, opts))
            elif w["type"] == "weather":
                controls.append(self._weather_controls(w, opts))
            elif w["type"] == "clock":
                controls.append(self._clock_controls(w, opts))
            controls.append(Button.button(
                label="Remove", size="xs", type="text",
                on_click=lambda _, wid=w["id"]: self._remove_widget(wid)))
            self.active_widgets_box.append(widgets.Box(vertical=True, spacing=4, css_classes=["active-widget-row"],
                                                       child=[widgets.Box(spacing=8, child=controls)]))

    def _countdown_controls(self, w, opts):
        title_entry = widgets.Entry(text=opts.get("title", "Countdown"), placeholder_text="Title", width_request=140, hexpand=False)
        date_entry = widgets.Entry(text=opts.get("target_date", ""), placeholder_text="YYYY-MM-DD [HH:MM]", width_request=170, hexpand=False)

        def save(_):
            self.widget_manager.update_widget_options(w["id"], {
                "title": title_entry.text.strip() or "Countdown",
                "target_date": date_entry.text.strip(),
            })

        # recurring toggle via small switch row button state
        rec_btn = Button.button(label="Yearly: on" if opts.get("recurring") else "Yearly: off",
                                size="xs", type="text",
                                on_click=lambda _, wid=w["id"]: self.widget_manager.update_widget_options(
                                    wid, {"recurring": not opts.get("recurring")}))
        return widgets.Box(spacing=6, child=[
            title_entry, date_entry, rec_btn,
            Button.button(label="Save", size="xs", type="tonal", on_click=save)])

    def _weather_controls(self, w, opts):
        loc_entry = widgets.Entry(text=opts.get("location", "auto"), placeholder_text="City or auto", width_request=180, hexpand=False)

        def save(_):
            self.widget_manager.update_widget_options(w["id"], {"location": loc_entry.text.strip() or "auto"})

        return widgets.Box(spacing=6, child=[
            loc_entry, Button.button(label="Save", size="xs", type="tonal", on_click=save)])

    def _clock_controls(self, w, opts):
        current = opts.get("style", "digital")

        def set_style(v):
            self.widget_manager.update_widget_options(w["id"], {"style": v})

        return make_toggle_buttons(
            [("Digital", "digital"), ("Seconds", "seconds"), ("Analog", "analog"), ("World", "world")],
            get_value=lambda: current, set_value=set_style)

    def _add_widget(self, widget_type: str):
        self.widget_manager.create_widget(widget_type)
        self._refresh_active_widgets()

    def _remove_widget(self, widget_id: str):
        self.widget_manager.remove_widget(widget_id)
        self._refresh_active_widgets()


class WidgetLayoutCategory(widgets.Box):
    def __init__(self):
        dw = user_settings.remix.desktop_widgets
        self.grid_spin = widgets.SpinButton(
            min=4, max=80, value=int(dw.grid_size or 20), step=2, width_request=100,
            on_change=lambda _, v: setattr(dw, "grid_size", int(v)))
        self.spacing_spin = widgets.SpinButton(
            min=0, max=64, value=int(dw.spacing or 12), step=2, width_request=100,
            on_change=lambda _, v: setattr(dw, "spacing", int(v)))

        super().__init__(
            css_classes=["settings-category"], vertical=True, spacing=0,
            child=[
                CategoryLabel("Widget Layout", "grid_on"),
                SwitchRow(
                    title="Edit mode",
                    description="Show drag/resize handles on desktop widgets. Drag to move (snaps to the grid when enabled); drag the handle to resize. Positions save automatically.",
                    active=widget_scripts.widget_manager.edit_mode,
                    on_change=lambda _, active: widget_scripts.widget_manager.set_edit_mode(active),
                ),
                widgets.Separator(),
                SwitchRow(
                    title="Snap to grid",
                    description="Snap widget positions and sizes to the grid size below.",
                    active=bool(dw.snap_to_grid),
                    on_change=lambda _, active: setattr(dw, "snap_to_grid", active),
                ),
                widgets.Separator(),
                SettingsRow(title="Grid Size (px)", description="Snap distance used while dragging and resizing.", child=[self.grid_spin]),
                widgets.Separator(),
                SettingsRow(title="Widget Spacing (px)", description="Minimum inset used when placing new widgets.", child=[self.spacing_spin]),
                widgets.Separator(),
                SwitchRow(
                    title="Lock widget positions",
                    description="Prevent accidental movement/resizing in edit mode.",
                    active=bool(dw.position_locked),
                    on_change=lambda _, active: setattr(dw, "position_locked", active),
                ),
            ],
        )


class MusicVisualizerCategory(widgets.Box):
    def __init__(self):
        viz = user_settings.remix.visualizer
        import shutil as _shutil

        cava_note = ("cava is installed — the visualizer shows the real audio spectrum."
                     if _shutil.which("cava") else
                     "cava is not installed: the visualizer widget reports that instead of faking animation. "
                     "Install cava to enable the live spectrum.")

        def set_mode(mode):
            viz.mode = mode
            for w in widget_scripts.widget_manager.widgets.values():
                if w.widget_type == "visualizer":
                    w.config.setdefault("options", {})["mode"] = mode
                    w._apply_config()

        self.sensitivity_spin = widgets.SpinButton(
            min=0.1, max=3.0, value=float(viz.sensitivity or 1.0), step=0.1, width_request=100,
            on_change=self._on_sensitivity)

        super().__init__(
            css_classes=["settings-category"], vertical=True, spacing=0,
            child=[
                CategoryLabel("Music & Visualizer", "music_note"),
                SettingsRow(
                    title="Visualizer Style",
                    description="Bars, waveform or circular rendering of the live spectrum.",
                    child=[make_toggle_buttons(
                        [("Bars", "bars"), ("Wave", "wave"), ("Circular", "circular")],
                        get_value=lambda: viz.mode, set_value=set_mode)]),
                widgets.Separator(),
                SettingsRow(title="Sensitivity", description="Scales the spectrum amplitude.", child=[self.sensitivity_spin]),
                widgets.Separator(),
                SettingsRow(title="Audio Source", description=cava_note, vertical=True, child=[]),
                widgets.Separator(),
                SettingsRow(
                    title="Music Widget",
                    description="The Music desktop widget (Remix › Desktop Widgets) shows album art and transport controls from the active MPRIS player.",
                    vertical=True, child=[]),
            ],
        )

    def _on_sensitivity(self, _, value):
        user_settings.remix.visualizer.sensitivity = float(value)
        for w in widget_scripts.widget_manager.widgets.values():
            if w.widget_type == "visualizer":
                w.config.setdefault("options", {})["sensitivity"] = float(value)
                w._apply_config()


class BarDockCategory(widgets.Box):
    def __init__(self):
        options = user_settings.interface.modules.options
        self.amount_spin = widgets.SpinButton(
            min=1, max=10, value=int(options.fixed_workspaces_amount or 5), step=1, width_request=100,
            on_change=lambda _, v: setattr(options, "fixed_workspaces_amount", int(v)))

        super().__init__(
            css_classes=["settings-category"], vertical=True, spacing=0,
            child=[
                CategoryLabel("Bar & Dock", "view_agenda"),
                SettingsRow(
                    title="Workspace Indicator Style",
                    description="Numbers, dots, or app-window icons. Clicking a workspace switches to it; mouse wheel cycles.",
                    child=[make_toggle_buttons(
                        [("Numbers", "numbers"), ("Dots", "dots"), ("Windows", "windows")],
                        get_value=lambda: options.workspaces_style,
                        set_value=lambda v: setattr(options, "workspaces_style", v))]),
                widgets.Separator(),
                SwitchRow(
                    title="Fixed workspace count",
                    description="Always show this many workspace buttons (paging when you switch beyond them).",
                    active=bool(options.fixed_workspaces_enabled),
                    on_change=lambda _, active: setattr(options, "fixed_workspaces_enabled", active),
                ),
                widgets.Separator(),
                SettingsRow(title="Fixed Workspace Amount", child=[self.amount_spin]),
                widgets.Separator(),
                SettingsRow(
                    title="More bar options",
                    description="Bar position, density, floating and module placement live in the Interface tab.",
                    vertical=True, child=[]),
            ],
        )


class WallpaperExperienceCategory(widgets.Box):
    def __init__(self):
        exp = user_settings.remix.wallpaper_experience
        self.transitions = [
            ("fade", "Fade", "Simple crossfade"),
            ("left", "Slide Left", "Slide reveal from the left"),
            ("right", "Slide Right", "Slide reveal from the right"),
            ("wipe", "Wipe", "Directional wipe"),
            ("grow", "Grow", "Grow from center"),
            ("wave", "Wave", "Wave reveal"),
        ]
        self.transition_cards = []

        def make_transition_card(trans_id, name, desc):
            card = widgets.Button(
                on_click=lambda _: self._select_transition(trans_id),
                css_classes=["transition-card"], hexpand=True, halign="fill",
                child=widgets.Box(vertical=True, spacing=6, child=[
                    widgets.Label(label=name, css_classes=["transition-name"], halign="start"),
                    widgets.Label(label=desc, css_classes=["transition-desc"], halign="start", wrap=True),
                    widgets.Label(label="swww: " + trans_id, css_classes=["transition-desc"], halign="start"),
                ]))
            card.trans_id = trans_id
            self.transition_cards.append(card)
            return card

        grid = widgets.Grid(halign="fill", hexpand=True, column_spacing=12,
                            row_spacing=12, column_homogeneous=True)
        for idx, (tid, name, desc) in enumerate(self.transitions):
            grid.attach(make_transition_card(tid, name, desc), idx % 3, idx // 3, 1, 1)

        self.duration_spin = widgets.SpinButton(
            min=0.1, max=5.0, value=float(exp.duration or 1.0), step=0.1, width_request=100,
            on_change=lambda _, v: setattr(exp, "duration", float(v)))
        self.interval_spin = widgets.SpinButton(
            min=1, max=1440, value=int(exp.slideshow_interval_minutes or 30), step=1, width_request=100,
            on_change=lambda _, v: setattr(exp, "slideshow_interval_minutes", int(v)))

        super().__init__(
            css_classes=["settings-category"], vertical=True, spacing=0,
            child=[
                CategoryLabel("Wallpaper Experience", "wallpaper"),
                SettingsRow(title="Wallpaper Transitions", description="Applied via swww when the wallpaper changes.", vertical=True, child=[grid]),
                widgets.Separator(),
                SettingsRow(title="Transition Duration (seconds)", child=[self.duration_spin]),
                widgets.Separator(),
                SwitchRow(
                    title="Slideshow",
                    description="Cycle through ~/Pictures/Wallpapers automatically (restart Starlight to apply interval changes).",
                    active=bool(exp.slideshow_enabled),
                    on_change=self._on_slideshow_changed),
                widgets.Separator(),
                SettingsRow(title="Slideshow Interval (minutes)", child=[self.interval_spin]),
            ],
        )
        self._update_transition_selection()

    def _select_transition(self, trans_id):
        user_settings.remix.wallpaper_experience.transition = trans_id
        self._update_transition_selection()

    def _on_slideshow_changed(self, _, active):
        user_settings.remix.wallpaper_experience.slideshow_enabled = bool(active)
        if active:
            Wallpaper.start_slideshow()

    def _update_transition_selection(self):
        current = user_settings.remix.wallpaper_experience.transition
        for card in self.transition_cards:
            if card.trans_id == current:
                card.add_css_class("selected")
            else:
                card.remove_css_class("selected")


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


class ControlCenterCategory(widgets.Box):
    def __init__(self):
        cc = user_settings.remix.control_center
        self.rows = []
        super().__init__(
            css_classes=["settings-category"], vertical=True, spacing=0,
            child=[
                CategoryLabel("Control Center", "tune"),
                self._switch("Wi-Fi tile", "Show Wi-Fi status, switch and network list.", "show_wifi"),
                widgets.Separator(),
                self._switch("Bluetooth tile", "Show Bluetooth status, switch and device list.", "show_bluetooth"),
                widgets.Separator(),
                self._switch("Now Playing card", "Show the MPRIS media player card when a player is active.", "show_media"),
                widgets.Separator(),
                self._switch("Audio devices", "Show the Audio tab with output/input selectors and per-app streams.", "show_audio_devices"),
                widgets.Separator(),
                self._switch("Notifications tab", "Show the Notifications tab in the Control Center.", "show_notifications"),
                widgets.Separator(),
                self._switch("Calendar dropdown", "Show the merged calendar at the bottom of the Control Center (today highlighted).", "show_calendar"),
                widgets.Separator(),
                self._switch("Panel animations", "Slide/fade transitions for the Control Center and its calendar (reduced-motion system settings are always respected).", "animations_enabled"),
                widgets.Separator(),
                self._switch("System info", "Compact CPU/RAM/battery/power-profile lines.", "show_system_info"),
                widgets.Separator(),
                self._switch("Quick actions", "Screenshot, record, color picker, lock, clipboard and power menu shortcuts.", "show_quick_actions"),
                widgets.Separator(),
                SettingsRow(
                    title="Tile Columns",
                    description="Columns used by Focus & Power and Quick Actions tiles. Applies the next time the Control Center opens.",
                    child=[make_toggle_buttons(
                        [("2", 2), ("3", 3)],
                        get_value=lambda: int(cc.tile_columns or 2),
                        set_value=lambda v: setattr(cc, "tile_columns", int(v)))]),
            ],
        )

    def _switch(self, title, desc, attr):
        return SwitchRow(title=title, description=desc,
                         active=bool(getattr(user_settings.remix.control_center, attr)),
                         on_change=lambda _, active, a=attr: setattr(user_settings.remix.control_center, a, active))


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


class RemixTab(widgets.Box):
    def __init__(self):
        self.categories = [
            ("overview", "Overview", "dashboard", self._build_overview),
            ("theme", "Themes & Colors", "palette", lambda: ThemeCategory()),
            ("presets", "Presets", "auto_awesome", lambda: PresetsCategory()),
            ("lockscreen", "Lock Screen & Clocks", "lock", lambda: LockScreenCategory()),
            ("widgets", "Desktop Widgets", "widgets", lambda: DesktopWidgetsCategory()),
            ("layout", "Widget Layout", "grid_on", lambda: WidgetLayoutCategory()),
            ("music", "Music & Visualizer", "music_note", lambda: MusicVisualizerCategory()),
            ("bar_dock", "Bar & Dock", "view_agenda", lambda: BarDockCategory()),
            ("animations", "Animations", "animation", lambda: AnimationsCategory()),
            ("wallpaper_exp", "Wallpaper Experience", "wallpaper", lambda: WallpaperExperienceCategory()),
            ("clipboard", "Clipboard", "content_paste", lambda: ClipboardCategory()),
            ("control_center", "Control Center", "tune", lambda: ControlCenterCategory()),
            ("advanced", "Advanced Customization", "tune", lambda: AdvancedCustomizationCategory()),
            ("profiles", "Profiles", "save", lambda: ProfilesCategory()),
        ]

        self.nav_rail = widgets.Box(vertical=True, spacing=0, css_classes=["remix-nav"])
        self.content_area = widgets.Box(vertical=True, vexpand=True, hexpand=True)
        self.nav_buttons = {}

        for cat_id, label, icon, builder in self.categories:
            btn = widgets.Button(
                on_click=lambda _, cid=cat_id, b=builder: self._switch_category(cid, b),
                css_classes=["remix-nav-btn"],
                hexpand=True,
                halign="fill",
                child=widgets.Box(
                    vertical=False,
                    spacing=10,
                    child=[
                        widgets.Label(label=icon, css_classes=["m3-icon", "remix-nav-icon"]),
                        widgets.Label(label=label, css_classes=["remix-nav-label"]),
                    ],
                ),
            )
            self.nav_buttons[cat_id] = btn
            self.nav_rail.append(btn)

        self.nav_rail.append(widgets.Box(vexpand=True))

        super().__init__(
            css_classes=["settings-body", "remix-tab"],
            vertical=False,
            spacing=0,
            hexpand=True,
            halign="fill",
            child=[
                self.nav_rail,
                widgets.Separator(orientation="vertical", css_classes=["remix-separator"]),
                widgets.Scroll(
                    hexpand=True,
                    vexpand=True,
                    halign="fill",
                    valign="fill",
                    child=self.content_area,
                ),
            ],
        )

        self._switch_category("overview", self._build_overview)

    def _switch_category(self, cat_id, builder):
        for cid, btn in self.nav_buttons.items():
            if cid == cat_id:
                btn.add_css_class("active")
            else:
                btn.remove_css_class("active")

        while self.content_area.get_first_child():
            self.content_area.remove(self.content_area.get_first_child())

        self.content_area.append(builder())

    def _build_overview(self):
        return widgets.Box(
            css_classes=["settings-body", "remix-overview"],
            vertical=True,
            spacing=8,
            hexpand=False,
            halign="center",
            width_request=800,
            child=[
                CategoryLabel("Remix Overview", "dashboard"),
                SettingsRow(
                    title="Current Configuration",
                    description="Summary of your active Remix settings.",
                    vertical=True,
                    child=[
                        widgets.Box(
                            vertical=True,
                            spacing=8,
                            child=[
                                self._overview_item("Theme", "Material 3 Expressive"),
                                self._overview_item("Accent Color", user_settings.remix.theme.custom_accent or "Wallpaper-based"),
                                self._overview_item("AMOLED Mode", "Enabled" if user_settings.remix.theme.amoled else "Disabled"),
                                self._overview_item("Lock Screen Clock", user_settings.remix.lockscreen.get_clock_style() or "pixel_double"),
                                self._overview_item("Active Desktop Widgets", str(len(widget_scripts.widget_manager.get_widget_list()))),
                                self._overview_item("Clipboard Paused", "Yes" if user_settings.remix.clipboard.paused else "No"),
                                self._overview_item("Animation Profile", f"{user_settings.remix.animations.duration_scale}x"),
                                self._overview_item("Wallpaper", os.path.basename(user_settings.appearance.wallcolors.wallpaper_path) or "None"),
                            ],
                        ),
                    ],
                ),
                widgets.Separator(),
                SettingsRow(
                    title="Quick Actions",
                    description="Jump to commonly used Remix sections.",
                    vertical=True,
                    child=[
                        widgets.Box(
                            vertical=False,
                            spacing=8,
                            child=[
                                Button.button(
                                    label="Themes & Colors",
                                    icon="palette",
                                    type="tonal",
                                    size="s",
                                    on_click=lambda _: self._switch_category("theme", lambda: ThemeCategory()),
                                ),
                                Button.button(
                                    label="Lock Screen",
                                    icon="lock",
                                    type="tonal",
                                    size="s",
                                    on_click=lambda _: self._switch_category("lockscreen", lambda: LockScreenCategory()),
                                ),
                                Button.button(
                                    label="Presets",
                                    icon="auto_awesome",
                                    type="outlined",
                                    size="s",
                                    on_click=lambda _: self._switch_category("presets", lambda: PresetsCategory()),
                                ),
                                Button.button(
                                    label="Profiles",
                                    icon="save",
                                    type="outlined",
                                    size="s",
                                    on_click=lambda _: self._switch_category("profiles", lambda: ProfilesCategory()),
                                ),
                            ],
                        ),
                    ],
                ),
            ],
        )

    def _overview_item(self, label, value):
        return widgets.Box(
            vertical=False,
            spacing=12,
            css_classes=["overview-item"],
            child=[
                widgets.Label(
                    label=label,
                    css_classes=["overview-label"],
                    halign="start",
                    width_request=180,
                ),
                widgets.Label(
                    label=value,
                    css_classes=["overview-value"],
                    halign="end",
                    hexpand=True,
                ),
            ],
        )