from warnings import showwarning
from ignis import widgets
from modules.m3components import Button
from scripts import BarStyles, send_notification
from scripts import widgets as widget_scripts
from user_settings import user_settings
from ..widgets import (
    CategoryLabel,
    make_toggle_buttons,
    make_independent_toggle_buttons,
    SwitchRow,
    SettingsRow,
)
from ignis.app import IgnisApp

app = IgnisApp.get_initialized()


class BarCategory(widgets.Box):
    def __init__(self):
        bar = user_settings.interface.bar
        super().__init__(
            css_classes=["settings-category"],
            vertical=True,
            spacing=0,
        )

        self.append(CategoryLabel("Bar", "toolbar"))

        self.append(
            SettingsRow(
                title="Position",
                description="Pick a side for the bar to be located.",
                child=[
                    make_toggle_buttons(
                        [
                            ("Top", "top", "align_vertical_top"),
                            ("Bottom", "bottom", "align_vertical_bottom"),
                            ("Left", "left", "align_horizontal_left"),
                            ("Right", "right", "align_horizontal_right"),
                        ],
                        lambda: bar.side,
                        BarStyles.setSide,
                        on_any_click=None,
                    )
                ],
            )
        )

        self.append(widgets.Separator())

        self.append(
            SettingsRow(
                title="Density",
                description="Pick between 4 different density options.",
                child=[
                    make_toggle_buttons(
                        [
                            ("Cozy", 0, "density_large"),
                            ("Comfortable", 1, "density_medium"),
                            ("Compact", 2, "density_small"),
                            ("Condensed", 3, "list"),
                        ],
                        lambda: bar.density,
                        BarStyles.setCompact,
                        on_any_click=None,
                    )
                ],
            )
        )

        self.append(widgets.Separator())

        self.append(
            SettingsRow(
                title="Extra Modifiers",
                description="Add extra modifiers to the bar (You can select multiple).",
                child=[
                    make_independent_toggle_buttons(
                        [
                            (
                                "Floating",
                                bar.get_floating,
                                BarStyles.setFloating,
                                "page_header",
                            ),
                            (
                                "Separated",
                                bar.get_separation,
                                BarStyles.setSeparation,
                                "more_horiz",
                            ),
                            (
                                "Centered",
                                bar.get_centered,
                                BarStyles.setBarCenter,
                                "code",
                            ),
                        ]
                    )
                ],
            )
        )

        self.append(widgets.Separator())

        self.append(
            SettingsRow(
                title="Backgrounds",
                description="Add or remove the backgrounds of the Bar/Modules.",
                child=[
                    make_independent_toggle_buttons(
                        [
                            (
                                "Bar",
                                bar.get_bar_background,
                                BarStyles.setBarBackground,
                                "toolbar",
                            ),
                            (
                                "Modules",
                                bar.get_module_backgrounds,
                                BarStyles.setModuleBackgrounds,
                                "more_horiz",
                            ),
                        ]
                    )
                ],
            )
        )


class Bar2Category(widgets.Box):
    def __init__(self):
        bar = user_settings.interface.bar2
        super().__init__(
            css_classes=["settings-category"],
            vertical=True,
            spacing=0,
        )

        self.append(CategoryLabel("Second Bar", "bottom_navigation"))

        self.append(
            SettingsRow(
                description="The second bar will be automatically enabled if any modules are located in it.\nIt will automatically be disabled if there are no modules located in it.\nNote: If any disabled modules are located in the second bar, it will still be enabled.",
            )
        )

        self.append(widgets.Separator())

        self.append(
            SettingsRow(
                title="Position",
                description="Pick a side for the bar to be located.",
                child=[
                    make_toggle_buttons(
                        [
                            ("Top", "top", "align_vertical_top"),
                            ("Bottom", "bottom", "align_vertical_bottom"),
                            ("Left", "left", "align_horizontal_left"),
                            ("Right", "right", "align_horizontal_right"),
                        ],
                        lambda: bar.side,
                        BarStyles.setSide,
                        on_any_click=None,
                        bar_id=1,
                    )
                ],
            )
        )

        self.append(widgets.Separator())

        self.append(
            SettingsRow(
                title="Density",
                description="Pick between 4 different density options.",
                child=[
                    make_toggle_buttons(
                        [
                            ("Cozy", 0, "density_large"),
                            ("Comfortable", 1, "density_medium"),
                            ("Compact", 2, "density_small"),
                            ("Condensed", 3, "list"),
                        ],
                        lambda: bar.density,
                        BarStyles.setCompact,
                        on_any_click=None,
                        bar_id=1,
                    )
                ],
            )
        )

        self.append(widgets.Separator())

        self.append(
            SettingsRow(
                title="Extra Modifiers",
                description="Add extra modifiers to the bar (You can select multiple).",
                child=[
                    make_independent_toggle_buttons(
                        [
                            (
                                "Floating",
                                bar.get_floating,
                                BarStyles.setFloating,
                                "page_header",
                            ),
                            (
                                "Separated",
                                bar.get_separation,
                                BarStyles.setSeparation,
                                "more_horiz",
                            ),
                            (
                                "Centered",
                                bar.get_centered,
                                BarStyles.setBarCenter,
                                "code",
                            ),
                        ],
                        bar_id=1,
                    )
                ],
            )
        )

        self.append(widgets.Separator())

        self.append(
            SettingsRow(
                title="Backgrounds",
                description="Add or remove the backgrounds of the Bar/Modules.",
                child=[
                    make_independent_toggle_buttons(
                        [
                            (
                                "Bar",
                                bar.get_bar_background,
                                BarStyles.setBarBackground,
                                "toolbar",
                            ),
                            (
                                "Modules",
                                bar.get_module_backgrounds,
                                BarStyles.setModuleBackgrounds,
                                "more_horiz",
                            ),
                        ],
                        bar_id=1,
                    )
                ],
            )
        )


class BarModuleSettings(SettingsRow):
    def __init__(self, name: str, widget_name: str, description: str):
        self._widget_name = widget_name

        super().__init__(
            title=f"{name} Widget",
            description=description,
            css_classes=["module-options"],
            child=[
                widgets.Box(
                    vertical=False,
                    child=[
                        make_toggle_buttons(
                            [
                                (None, 0, "timer_1"),
                                (None, 1, "timer_2"),
                            ],
                            lambda: getattr(
                                user_settings.interface.modules.bar_id,
                                self._widget_name,
                            ),
                            self._set_widget_bar_id,
                            on_any_click=None,
                            widget=self._widget_name,
                        ),
                    ],
                ),
                widgets.Separator(),
                widgets.Box(
                    vertical=False,
                    child=[
                        make_toggle_buttons(
                            [
                                ("Start", 0),
                                ("Center", 1),
                                ("End", 2),
                            ],
                            lambda: getattr(
                                user_settings.interface.modules.location,
                                self._widget_name,
                            ),
                            self._set_widget_location,
                            on_any_click=None,
                            widget=self._widget_name,
                        ),
                    ],
                ),
                widgets.Separator(),
                widgets.Switch(
                    vexpand=False,
                    valign="center",
                    active=getattr(
                        user_settings.interface.modules.visibility,
                        self._widget_name,
                    ),
                    on_change=self._set_widget_visibility,
                ),
            ],
        )

    def _set_widget_location(self, _, value):
        BarStyles.setWidgetLocation(self._widget_name, value)

    def _set_widget_visibility(self, _, active: bool):
        BarStyles.setWidgetVisibility(self._widget_name, active)

    def _set_widget_bar_id(self, _, value):
        BarStyles.setWidgetBarID(self._widget_name, value)


class BarModulesCategory(widgets.Box):
    def __init__(self):
        super().__init__(
            css_classes=["settings-category"],
            vertical=True,
            spacing=0,
            child=[
                CategoryLabel("Bar Modules", "dashboard_2"),
            ],
        )

        modules = {
            "launcher": {
                "name": "Launcher",
                "widget": "launcher",
                "description": "Button to open the Launcher.",
            },
            "window_info": {
                "name": "Window Info",
                "widget": "window_info",
                "description": "Shows information about the active window.",
            },
            "media": {
                "name": "Media",
                "widget": "media",
                "description": "Shows the currently playing media with controls.",
            },
            "workspaces": {
                "name": "Workspaces",
                "widget": "workspaces",
                "description": "Shows a list of workspaces.",
            },
            "tasks": {
                "name": "Tasks",
                "widget": "tasks",
                "description": "Shows pinned and currently running applications.",
            },
            "recording_indicator": {
                "name": "Recording Indicator",
                "widget": "recording_indicator",
                "description": "Shows the current recording status.",
            },
            "systeminfotray": {
                "name": "System Tray",
                "widget": "systeminfotray",
                "description": "Shows system tray icons.",
            },
            "clock": {
                "name": "Clock",
                "widget": "clock",
                "description": "Shows the current time and date.",
            },
        }

        for module in modules.values():
            name = module["name"]
            widget_name = module["widget"]
            description = module["description"]

            self.append(BarModuleSettings(name, widget_name, description))
            if module != list(modules.values())[-1]:
                self.append(widgets.Separator())


class ExtraBarCategory(widgets.Box):
    options = user_settings.interface.modules.options

    def __init__(self):
        super().__init__(
            css_classes=["settings-category"],
            vertical=True,
            spacing=0,
            child=[
                CategoryLabel("Extra Module Options", "settings"),
                SettingsRow(
                    title="Workspace Indicator Style",
                    description="Pick between 3 different Workspace Indicator styles.",
                    child=[
                        make_toggle_buttons(
                            [
                                ("Icons", "windows", "photo"),
                                ("Numbers", "numbers", "counter_1"),
                                ("Dots", "dots", "more_horiz"),
                            ],
                            lambda: self.options.workspaces_style,
                            BarStyles.setWorkspacesStyle,
                            on_any_click=None,
                        )
                    ],
                ),
                widgets.Separator(),
                SwitchRow(
                    title="Fixed Workspaces",
                    description="Show a specific amount of workspaces",
                    active=self.options.fixed_workspaces_enabled,
                    on_change=lambda x,
                    active: self.options.set_fixed_workspaces_enabled(active),
                ),
                widgets.Separator(),
                SettingsRow(
                    title="Fixed Workspaces Amount",
                    description="How many workspaces to show.",
                    child=[
                        widgets.SpinButton(
                            min=1,
                            max=20,
                            step=1,
                            value=self.options.fixed_workspaces_amount,
                            on_change=lambda x,
                            value: self.options.set_fixed_workspaces_amount(int(value)),
                        )
                    ],
                ),
                widgets.Separator(),
                SwitchRow(
                    title="Use 24 hour time",
                    description="Toggle between 12-hour (AM/PM) and 24-hour time formats.",
                    active=self.options.military_time,
                    on_change=lambda x, active: BarStyles.setMilitaryTime(active),
                ),
                widgets.Separator(),
                SwitchRow(
                    title="Show the date",
                    description="Toggle the visibility of the date in the bar.",
                    active=self.options.show_date,
                    on_change=lambda x, active: BarStyles.setDateVisibility(active),
                ),
                widgets.Separator(),
                SwitchRow(
                    title="Swap the day and month",
                    description="Use the American date format.",
                    active=self.options.day_month_swapped,
                    on_change=lambda x, active: BarStyles.setDayMonthSwapped(active),
                ),
            ],
        )


class MiscCategory(widgets.Box):
    screen_corners = user_settings.interface.misc.screen_corners

    def __init__(self):
        super().__init__(
            css_classes=["settings-category"],
            vertical=True,
            spacing=0,
            child=[
                CategoryLabel("Miscellaneous", "more_horiz"),
                SwitchRow(
                    title="Rounded Shell Corners",
                    description="Add a curve outside the shell that warps around the screen.",
                    active=user_settings.interface.misc.shell_corners,
                    on_change=lambda x, active: BarStyles.setShellCorners(active),
                ),
                widgets.Separator(),
                SettingsRow(
                    title="Rounded Screen Corners",
                    description="Round the corners of the screen.",
                    child=[
                        make_toggle_buttons(
                            [
                                ("Disabled", "disabled", "close"),
                                (
                                    "When not fullscreen",
                                    "not_fullscreen",
                                    "fullscreen_exit",
                                ),
                                ("Always", "always", "check"),
                            ],
                            lambda: user_settings.interface.misc.screen_corners,
                            BarStyles.setScreenCorners,
                            on_any_click=None,
                        ),
                    ],
                ),
            ],
        )


class InterfaceTab(widgets.Box):
    def __init__(self):
        super().__init__(
            vertical=True,
            spacing=8,
            css_classes=["settings-body"],
            hexpand=False,
            halign="center",
            width_request=800,
        )
        self.append(BarCategory())
        self.append(Bar2Category())
        self.append(BarModulesCategory())
        self.append(ExtraBarCategory())
        self.append(BarDockCategory())
        self.append(AnimationsCategory())
        self.append(DesktopWidgetsCategory())
        self.append(WidgetLayoutCategory())
        self.append(MusicVisualizerCategory())
        self.append(MiscCategory())
        self.hexpand = True
        self.vexpand = True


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
