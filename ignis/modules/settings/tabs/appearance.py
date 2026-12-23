import os
import re
import threading
from gi.repository import GLib, Gtk, Pango

from ignis import widgets
from modules.m3components import Button
from scripts import Wallpaper, lockscreen
from scripts.auto_dark import setAutoDark
from user_settings import user_settings
from ..widgets import (
    CategoryLabel,
    SettingsRow,
    SwitchRow,
    make_toggle_buttons,
    _apply_amoled_css,
    _apply_settings_dict,
    _LockSettings,
    _LOCK_PREVIEW,
)
from ignis.app import IgnisApp

app = IgnisApp.get_initialized()


class WallpaperCategory(widgets.Box):
    def __init__(self):
        super().__init__(
            css_classes=["settings-category"],
            vertical=True,
            spacing=0,
            child=[
                CategoryLabel("Wallpaper", "image"),
            ],
        )

        self.wallpaper_picture = widgets.Picture(
            height=300,
            width=560,
            vexpand=False,
            hexpand=False,
            content_fit="cover",
            css_classes=["wallpaper-preview"],
            image=user_settings.appearance.wallcolors.bind("wallpaper_path"),
        )

        self.wallpaper_filename_label = widgets.Label(
            label=os.path.basename(user_settings.appearance.wallcolors.wallpaper_path)
            or "Click to set wallpaper",
            halign="start",
            valign="end",
            margin_start=10,
            margin_bottom=10,
            css_classes=["wallpaper-filename-label"],
        )

        def on_file_set_handler(dialog, file):
            path = file.get_path()
            self._set_and_update_wallpaper(path)

        file_chooser_button = widgets.FileChooserButton(
            label=widgets.Label(label=""),
            css_classes=["wallpaper-button-overlay"],
            dialog=widgets.FileDialog(
                on_file_set=on_file_set_handler,
                initial_path=user_settings.appearance.wallcolors.wallpaper_path,
                filters=[
                    widgets.FileFilter(
                        mime_types=[
                            "image/jpeg",
                            "image/png",
                            "image/webp",
                            "image/gif",
                        ],
                        default=True,
                        name="Images (PNG, JPG, WebP, GIF)",
                    )
                ],
            ),
        )

        wallpaper_overlay = widgets.Overlay(
            css_classes=["wallpaper-overlay"],
            child=self.wallpaper_picture,
        )

        wallpaper_overlay.add_overlay(file_chooser_button)
        wallpaper_overlay.add_overlay(self.wallpaper_filename_label)

        self.append(wallpaper_overlay)

    def _set_and_update_wallpaper(self, path):
        if path:
            Wallpaper.setWall(path)
            self.wallpaper_picture.image = path
            self.wallpaper_filename_label.label = os.path.basename(path)


class ColorCategory(widgets.Box):
    def __init__(self):
        super().__init__(
            css_classes=["settings-category"],
            vertical=True,
            spacing=0,
            child=[
                CategoryLabel("Colors", "palette"),
            ],
        )

        self.palettes = [
            "content",
            "expressive",
            "fidelity",
            "fruit-salad",
            "monochrome",
            "neutral",
            "rainbow",
            "tonal-spot",
        ]

        palette_selector_row = widgets.Box(
            spacing=2, vertical=False, css_classes=["palette-selector-row"]
        )

        self.palette_buttons = []

        def on_palette_selected(btn, palette_name):
            Wallpaper.setColors(palette_name)
            user_settings.appearance.wallcolors.color_scheme = palette_name
            self._update_palette_selection()

        def make_palette_button(palette_name):
            css_class = f"{palette_name}-preview"
            preview = widgets.Box(
                css_classes=["preview", css_class],
                vertical=True,
                height_request=50,
                width_request=50,
                halign="center",
                hexpand=False,
                valign="center",
                vexpand=False,
                tooltip_text=palette_name,
                child=[
                    widgets.Box(
                        css_classes=["primary"],
                        height_request=25,
                        width_request=50,
                        hexpand=False,
                        halign="start",
                    ),
                    widgets.Box(
                        vertical=False,
                        child=[
                            widgets.Box(
                                css_classes=["secondary"],
                                height_request=25,
                                width_request=25,
                            ),
                            widgets.Box(
                                css_classes=["tertiary"],
                                height_request=25,
                                width_request=25,
                            ),
                        ],
                    ),
                ],
            )

            btn = widgets.Button(
                on_click=lambda btn, p=palette_name: on_palette_selected(btn, p),
                css_classes=["palette-preview-btn"],
                hexpand=True,
                halign="fill",
                child=preview,
            )
            btn.palette_name = palette_name
            preview.set_overflow(Gtk.Overflow.HIDDEN)
            return btn

        for _, palette_name in enumerate(self.palettes):
            btn = make_palette_button(palette_name)
            self.palette_buttons.append(btn)
            palette_selector_row.append(btn)

        theme_selector_row = widgets.Box(
            vertical=False,
            spacing=10,
            vexpand=True,
            valign="fill",
            css_classes=["theme-selector-row"],
        )

        self.theme_buttons = []

        def on_theme_selected(btn, is_dark):
            Wallpaper.setDarkMode(is_dark)
            user_settings.appearance.wallcolors.dark_mode = is_dark
            self._update_theme_selection()

        def make_theme_button(label, is_dark, css_class):
            icon = "dark_mode" if is_dark else "light_mode"
            btn = widgets.Button(
                on_click=lambda btn, val=is_dark: on_theme_selected(btn, val),
                hexpand=True,
                halign="fill",
                vexpand=True,
                valign="fill",
                child=widgets.Box(
                    vertical=True,
                    css_classes=[css_class],
                    hexpand=True,
                    halign="fill",
                    vexpand=True,
                    valign="fill",
                    height_request=100,
                    child=[
                        widgets.Box(
                            vertical=True,
                            css_classes=["container"],
                            hexpand=True,
                            halign="fill",
                            vexpand=True,
                            valign="fill",
                            spacing=5,
                            child=[
                                widgets.Box(
                                    css_classes=["surface"],
                                    width_request=40,
                                    vexpand=True,
                                    valign="fill",
                                    child=[
                                        widgets.Box(
                                            halign="center",
                                            hexpand=True,
                                            valign="center",
                                            vexpand=True,
                                            spacing=2,
                                            child=[
                                                widgets.Label(
                                                    label=icon, css_classes=["icon"]
                                                ),
                                                widgets.Label(label=label),
                                            ],
                                        )
                                    ],
                                ),
                            ],
                        ),
                    ],
                ),
                css_classes=["theme-preview-btn"],
            )
            btn.is_dark = is_dark
            btn.set_overflow(Gtk.Overflow.HIDDEN)
            return btn

        light_btn = make_theme_button("Light", False, "light-preview")
        dark_btn = make_theme_button("Dark", True, "dark-preview")
        self.theme_buttons.extend([light_btn, dark_btn])
        theme_selector_row.append(light_btn)
        theme_selector_row.append(dark_btn)

        self.append(
            SettingsRow(
                title="Themes",
                description="Set your theme.",
                vertical=True,
                child=[theme_selector_row],
                css_classes=["colors-row"],
            )
        )
        self.append(widgets.Separator())
        self.append(
            SwitchRow(
                title="Auto Dark",
                description="Automatically set the dark theme based on the time of day.",
                active=user_settings.appearance.wallcolors.auto_dark.enabled,
                on_change=lambda x, active: setAutoDark(active),
            )
        )
        self.append(widgets.Separator())
        self.append(
            SettingsRow(
                title="Start Time",
                description="Time of day to enable dark mode when Auto Dark is enabled.",
                child=[
                    widgets.SpinButton(
                        min=0,
                        max=24,
                        step=1,
                        value=user_settings.appearance.wallcolors.auto_dark.start_hour,
                        on_change=lambda _,
                        value: user_settings.appearance.wallcolors.auto_dark.set_start_hour(
                            value
                        ),
                    ),
                    widgets.SpinButton(
                        min=0,
                        max=60,
                        step=1,
                        value=user_settings.appearance.wallcolors.auto_dark.start_min,
                        on_change=lambda _,
                        value: user_settings.appearance.wallcolors.auto_dark.set_start_min(
                            value
                        ),
                    ),
                ],
            )
        )
        self.append(widgets.Separator())
        self.append(
            SettingsRow(
                title="End Time",
                description="Time of day to disable dark mode when Auto Dark is enabled.",
                child=[
                    widgets.SpinButton(
                        min=0,
                        max=24,
                        step=1,
                        value=user_settings.appearance.wallcolors.auto_dark.end_hour,
                        on_change=lambda _,
                        value: user_settings.appearance.wallcolors.auto_dark.set_end_hour(
                            int(value)
                        ),
                    ),
                    widgets.SpinButton(
                        min=0,
                        max=60,
                        step=1,
                        value=user_settings.appearance.wallcolors.auto_dark.end_min,
                        on_change=lambda _,
                        value: user_settings.appearance.wallcolors.auto_dark.set_end_min(
                            int(value)
                        ),
                    ),
                ],
            )
        )
        self.append(widgets.Separator())
        self.append(
            SettingsRow(
                title="Color Schemes",
                description="Set your color scheme.",
                vertical=True,
                child=[palette_selector_row],
                css_classes=["colors-row"],
            )
        )

        self._update_palette_selection()
        self._update_theme_selection()

    def _update_palette_selection(self):
        selected_palette = user_settings.appearance.wallcolors.color_scheme
        for btn in self.palette_buttons:
            if btn.palette_name == selected_palette:
                btn.add_css_class("selected")
            else:
                btn.remove_css_class("selected")

    def _update_theme_selection(self):
        selected_dark = user_settings.appearance.wallcolors.dark_mode
        for btn in self.theme_buttons:
            if btn.is_dark == selected_dark:
                btn.add_css_class("selected")
            else:
                btn.remove_css_class("selected")


class QuickSelectCategory(widgets.Box):
    def __init__(self, wallpaper_category_ref):
        super().__init__(
            css_classes=["settings-category"],
            vertical=True,
            spacing=0,
            child=[
                CategoryLabel("Quick Select", "image"),
            ],
        )
        self.wallpaper_category_ref = wallpaper_category_ref

        self.thumbnail_overlays = []

        quick_select_container = widgets.Box(
            vertical=True, spacing=5, vexpand=True, valign="fill"
        )

        folder_chooser_button = widgets.FileChooserButton(
            label=widgets.Label(label="Select a Folder"),
            css_classes=["folder-chooser-button"],
            dialog=widgets.FileDialog(
                select_folder=True,
                initial_path=user_settings.appearance.wallcolors.quickselect_path,
                on_file_set=self._on_quickselect_folder_selected,
            ),
        )
        quick_select_container.append(folder_chooser_button)

        self.gallery_content_container = widgets.Box(
            vertical=True,
            halign="fill",
            hexpand=True,
            valign="fill",
            vexpand=True,
            css_classes=["wallpaper-gallery-container"],
        )
        quick_select_container.append(self.gallery_content_container)

        loading_label = widgets.Label(label="Loading wallpapers...")
        self.gallery_content_container.append(loading_label)

        self._find_and_create_gallery_async()

        self.append(quick_select_container)

    def _on_quickselect_folder_selected(self, dialog, file):
        path = file.get_path()
        if path:
            user_settings.appearance.wallcolors.set_quickselect_path(path)
            self._find_and_create_gallery_async()

    def _find_and_create_gallery_async(self):
        def do_find_and_build():
            wallpaper_dir = user_settings.appearance.wallcolors.quickselect_path
            if not wallpaper_dir or not os.path.isdir(
                os.path.expanduser(wallpaper_dir)
            ):
                wallpaper_dir = os.path.expanduser("~/Pictures/Wallpapers")

            if not os.path.isdir(wallpaper_dir):
                GLib.idle_add(self._replace_gallery_content, None)
                return

            supported_extensions = (".png", ".jpg", ".jpeg", ".gif")
            image_files = []
            try:
                with os.scandir(wallpaper_dir) as entries:
                    for entry in entries:
                        if entry.is_file() and entry.name.lower().endswith(
                            supported_extensions
                        ):
                            image_files.append(entry.path)
            except Exception:
                GLib.idle_add(self._replace_gallery_content, None)
                return

            image_files.sort()
            if not image_files:
                GLib.idle_add(self._replace_gallery_content, None)
                return

            gallery_grid = widgets.Grid(
                halign="fill",
                hexpand=True,
                column_spacing=5,
                row_spacing=5,
            )
            columns = 4
            temp_thumbnails = []
            current_path = user_settings.appearance.wallcolors.wallpaper_path

            for idx, file_path in enumerate(image_files):
                is_selected = file_path == current_path
                btn = widgets.Button(
                    on_click=lambda btn, path=file_path: (
                        self.wallpaper_category_ref._set_and_update_wallpaper(path),
                        self._update_selected_icons(),
                    ),
                    child=widgets.Picture(
                        image=file_path,
                        content_fit="cover",
                        height=100,
                        width=196,
                        hexpand=True,
                        halign="fill",
                        css_classes=["wallpaper-thumbnail-image"]
                        + (["selected"] if is_selected else []),
                    ),
                    hexpand=True,
                    halign="fill",
                    css_classes=["wallpaper-thumbnail"]
                    + (["selected"] if is_selected else []),
                )
                btn.wallpaper_path = file_path
                gallery_grid.attach(btn, idx % columns, idx // columns, 1, 1)
                temp_thumbnails.append(btn)

            gallery_scroll = widgets.Scroll(
                width_request=600,
                height_request=300,
            )
            gallery_scroll.set_child(gallery_grid)
            GLib.idle_add(
                self._replace_gallery_content, gallery_scroll, temp_thumbnails
            )

        loader_thread = threading.Thread(target=do_find_and_build)
        loader_thread.daemon = True
        loader_thread.start()

    def _update_selected_icons(self):
        current_path = user_settings.appearance.wallcolors.wallpaper_path
        for btn in self.thumbnail_overlays:
            if btn.wallpaper_path == current_path:
                btn.add_css_class("selected")
                btn.get_child().add_css_class("selected")
            else:
                btn.remove_css_class("selected")
                btn.get_child().remove_css_class("selected")

    def _replace_gallery_content(self, new_child, thumbnail_buttons=None):
        while self.gallery_content_container.get_last_child():
            self.gallery_content_container.remove(
                self.gallery_content_container.get_last_child()
            )

        if new_child:
            self.gallery_content_container.append(new_child)
            if thumbnail_buttons is not None:
                self.thumbnail_overlays = thumbnail_buttons
        else:
            self.gallery_content_container.append(
                widgets.Label(
                    label="No wallpapers found in the directory.",
                    css_classes=["message"],
                )
            )


class FontCategory(widgets.Box):
    def __init__(self):
        super().__init__(css_classes=["settings-category"], vertical=True, spacing=0)
        self.append(CategoryLabel("Fonts", "custom_typography"))

        font_dialog = Gtk.FontDialog()
        font_button = Gtk.FontDialogButton(dialog=font_dialog)

        settings = Gtk.Settings.get_default()
        font_name = settings.get_property("gtk-font-name")
        font_button.set_font_desc(Pango.FontDescription.from_string(font_name))
        self.append(
            SettingsRow(
                title="Font", description="Select a system font.", child=[font_button]
            )
        )

        font_button.connect("notify::font-desc", self.on_font_set)

        self.append(font_button)

    def on_font_set(self, button, _):
        font_desc = button.get_font_desc()
        if not font_desc:
            return

        font_name = font_desc.to_string()

        settings = Gtk.Settings.get_default()
        settings.set_property("gtk-font-name", font_name)

        os.system(f"gsettings set org.gnome.desktop.interface font-name '{font_name}'")


class AppearanceTab(widgets.Box):
    def __init__(self):
        super().__init__(
            vertical=True,
            spacing=8,
            css_classes=["settings-body"],
            hexpand=False,
            halign="center",
            width_request=800,
        )
        wallpaper_category = WallpaperCategory()
        self.append(wallpaper_category)
        self.append(ColorCategory())
        self.append(ThemeCategory())
        self.append(PresetsCategory())
        self.append(FontCategory())
        self.append(QuickSelectCategory(wallpaper_category_ref=wallpaper_category))
        self.append(WallpaperExperienceCategory())
        self.append(ClockStylesCategory())
        self.append(ClockTypographyCategory())
        self.append(LockElementsCategory())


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
            # Plain Button with a custom card child (like the clock-style
            # and transition cards); Button.button() cannot take both a
            # label and a custom child.
            btn = widgets.Button(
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


class ClockStylesCategory(_LockSettings, widgets.Box):
    """Clock-style gallery (real previews) and the live preview."""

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
        _LOCK_PREVIEW["widget"] = self.preview_widget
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
                          "password pill with its arrow confirm circle (Enter submits), and the "
                          "night/power/restart pill. Every setting here regenerates the real config "
                          "immediately. Super+L locks when bound to lock-session.",
                    css_classes=["settings-row-description"], halign="start", wrap=True),
            ])

        super().__init__(
            css_classes=["settings-category"], vertical=True, spacing=0,
            child=[
                CategoryLabel("Clock Styles", "lock"),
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
            ],
        )
        self._update_selection_ui()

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


class ClockTypographyCategory(_LockSettings, widgets.Box):
    """Font, size, format, accent and position of the lock clock."""

    def __init__(self):
        settings = user_settings.remix.lockscreen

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
                CategoryLabel("Typography & Position", "custom_typography"),
                SettingsRow(title="Font Family", child=[self.font_entry]),
                widgets.Separator(),
                SettingsRow(title="Font Weight", child=[self.font_weight_combo]),
                widgets.Separator(),
                SettingsRow(title="Clock Size (%)", child=[self.clock_size_spin]),
                widgets.Separator(),
                SettingsRow(title="Vertical Offset (px)", child=[self.offset_spin]),
                widgets.Separator(),
                SettingsRow(title="Time Format", child=[make_toggle_buttons(
                    [("12-hour", False), ("24-hour", True)],
                    get_value=lambda: bool(settings.use_24h),
                    set_value=lambda v: self._set_and_refresh("use_24h", bool(v)))]),
                widgets.Separator(),
                SwitchRow(
                    title="Show Seconds",
                    description="Include seconds in the lock-screen time.",
                    active=bool(settings.show_seconds),
                    on_change=lambda _, active: self._set_and_refresh("show_seconds", active)),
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
                    get_value=lambda: str(settings.clock_position or "center"),
                    set_value=lambda v: self._set_and_refresh("clock_position", str(v)))]),
                widgets.Separator(),
                SettingsRow(title="Wallpaper Dimming (%)", description="Dimming applied behind the lock screen clock.", child=[self.dimming_spin]),
                widgets.Separator(),
                SettingsRow(title="Wallpaper Blur Passes", description="Blur applied behind the lock screen clock.", child=[self.blur_spin]),
            ],
        )

    def _on_font_changed(self, entry):
        value = entry.text.strip()
        if value:
            self._set_and_refresh("font_family", value)

    def _on_weight_changed(self, *args):
        weights = ["thin", "light", "normal", "medium", "semibold", "bold", "extrabold"]
        idx = self.font_weight_combo.get_selected()
        if 0 <= idx < len(weights):
            self._set_and_refresh("font_weight", weights[idx])


class LockElementsCategory(_LockSettings, widgets.Box):
    """Optional extra lines shown under the lock-screen clock."""

    def __init__(self):
        settings = user_settings.remix.lockscreen

        def toggle(title, desc, attr):
            return SwitchRow(
                title=title, description=desc,
                active=bool(getattr(settings, attr)),
                on_change=lambda _, active, a=attr: self._set_and_refresh(a, active))

        super().__init__(
            css_classes=["settings-category"], vertical=True, spacing=0,
            child=[
                CategoryLabel("Lock Screen Elements", "widgets"),
                toggle("Show Date", "Always-visible date under the clock.", "show_date"),
                widgets.Separator(),
                toggle("Show Weather", "Current weather line (requires the Weather widget cache; shows temperature and conditions).", "show_weather"),
                widgets.Separator(),
                toggle("Show Battery", "Battery percentage when a battery is present.", "show_battery"),
                widgets.Separator(),
                toggle("Show Notifications", "Unread notification count line.", "show_notifications"),
            ],
        )
