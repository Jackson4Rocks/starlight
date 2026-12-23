import os
from ignis import utils
from ignis.app import IgnisApp
from ignis.options_manager import OptionsGroup, OptionsManager, TrackedList
from ignis.window_manager import WindowManager

window_manager = WindowManager.get_default()


class UserSettings(OptionsManager):
    def __init__(self):
        super().__init__(file=os.path.expanduser("~/.config/ignis/user_settings.json"))

    class Appearance(OptionsGroup):
        class WallpaperColors(OptionsGroup):
            # Wallpaper / Colours
            quickselect_path: str = ""
            wallpaper_path: str = ""
            color_scheme: str = "tonal-spot"
            dark_mode: bool = True

            class AutoDark(OptionsGroup):
                enabled: bool = False
                start_hour: int = 22
                start_min: int = 0
                end_hour: int = 6
                end_min: int = 0

            auto_dark = AutoDark()

        wallcolors = WallpaperColors()

    class Interface(OptionsGroup):
        class Modules(OptionsGroup):
            class Locations(OptionsGroup):
                launcher: int = 0
                window_info: int = 0
                media: int = 0
                workspaces: int = 1
                tasks: int = 1
                recording_indicator: int = 2
                systeminfotray: int = 2
                clock: int = 2

            class Visibility(OptionsGroup):
                window_info: bool = True
                media: bool = True
                workspaces: bool = True
                recording_indicator: bool = True
                systeminfotray: bool = True
                clock: bool = True
                tasks: bool = False
                launcher: bool = True

            class BarID(OptionsGroup):
                launcher: int = 0
                window_info: int = 0
                media: int = 0
                workspaces: int = 0
                tasks: int = 0
                recording_indicator: int = 0
                systeminfotray: int = 0
                clock: int = 0

            class ModuleOptions(OptionsGroup):
                show_date: bool = True
                day_month_swapped: bool = False
                military_time: bool = False
                recording_indicator: str = "recording"
                workspaces_style: str = "numbers"
                fixed_workspaces_enabled: bool = True
                fixed_workspaces_amount: int = 5

            location = Locations()
            visibility = Visibility()
            bar_id = BarID()
            options = ModuleOptions()

        class Bar(OptionsGroup):
            side: str = "bottom"
            vertical: bool = False
            density: int = 0
            floating: bool = False
            separation: bool = False
            centered: bool = False
            bar_background: bool = True
            module_backgrounds: bool = True

        class Bar2(OptionsGroup):
            enabled: bool = True
            side: str = "top"
            vertical: bool = False
            density: int = 0
            floating: bool = False
            separation: bool = False
            centered: bool = False
            bar_background: bool = True
            module_backgrounds: bool = True

        class Notifications(OptionsGroup):
            anchor: list = ["top", "right"]
            compact_popup: bool = False

        class Launcher(OptionsGroup):
            layout: str = "grid"

        class Misc(OptionsGroup):
            shell_corners: bool = True
            screen_corners: str = "not_fullscreen"

        modules = Modules()
        bar = Bar()
        bar2 = Bar2()
        notifications = Notifications()
        launcher = Launcher()
        misc = Misc()

    class Services(OptionsGroup):
        class Recorder(OptionsGroup):
            start_notification: bool = True
            stop_notification: bool = True
            record_audio: bool = True

        class OSD(OptionsGroup):
            anchor: list = ["bottom", "right"]
            vertical: bool = False

        recorder = Recorder()
        osd = OSD()

    class Remix(OptionsGroup):
        class Animations(OptionsGroup):
            workspace_switch: bool = True
            duration_scale: float = 1.0

        class Theme(OptionsGroup):
            amoled: bool = False
            custom_accent: str = ""
            custom_accent_enabled: bool = False

        class LockScreen(OptionsGroup):
            clock_style: str = "expressive_analog"
            # 100% = upstream CookieClock implicitSize (230 logical units).
            clock_size: int = 100
            font_family: str = "Rubik"
            font_weight: str = "bold"
            vertical_offset: int = 0
            dimming: int = 0
            blur_size: int = 0
            blur_passes: int = 0
            show_date: bool = True
            show_weather: bool = False
            show_battery: bool = False
            show_notifications: bool = False
            # Behaviour (applied immediately, persisted across reboots)
            lock_on_sleep: bool = True
            lock_on_lid_close: bool = True
            lock_after_inactivity: bool = False
            inactivity_timeout_minutes: int = 10
            # Clock appearance
            show_clock: bool = True
            remember_clock_style: bool = True
            use_24h: bool = True
            show_seconds: bool = False
            # Upstream locked layout centres the clock column
            # (CookieClock 230 + status pill); see clock_position_offset.
            clock_position: str = "center"
            accent_color: str = ""
            background_color: str = ""
            date_indicator_style: str = "pill"

        class WallpaperExperience(OptionsGroup):
            transition: str = "fade"
            duration: float = 1.0
            slideshow_enabled: bool = False
            slideshow_interval_minutes: int = 30

        class DesktopWidgets(OptionsGroup):
            snap_to_grid: bool = True
            grid_size: int = 20
            spacing: int = 12
            position_locked: bool = False

        class WallpaperGallery(OptionsGroup):
            layout: str = "grid"
            directory: str = ""
            favourites: list[str] = []
            display_index: int = 0

        class Visualizer(OptionsGroup):
            mode: str = "bars"
            sensitivity: float = 1.0

        class Clipboard(OptionsGroup):
            max_history: int = 750
            paused: bool = False
            panel_width: int = 560
            thumbnail_size: int = 48
            density: str = "comfortable"
            session_only: bool = False

        class ControlCenter(OptionsGroup):
            show_wifi: bool = True
            show_bluetooth: bool = True
            show_media: bool = True
            show_system_info: bool = True
            show_quick_actions: bool = True
            show_audio_devices: bool = True
            show_timers: bool = True
            show_calendar: bool = True
            show_notifications: bool = True
            animations_enabled: bool = True
            night_light_temperature: int = 4000
            tile_columns: int = 2
            # Comma-separated list of extra quick tiles enabled from the
            # Control Center's edit (pencil) button.
            extra_tiles: str = ""

        class Advanced(OptionsGroup):
            developer_mode: bool = False

        animations = Animations()
        theme = Theme()
        lockscreen = LockScreen()
        wallpaper_experience = WallpaperExperience()
        wallpaper_gallery = WallpaperGallery()
        desktop_widgets = DesktopWidgets()
        visualizer = Visualizer()
        clipboard = Clipboard()
        control_center = ControlCenter()
        advanced = Advanced()

    appearance = Appearance()
    interface = Interface()
    services = Services()
    remix = Remix()


user_settings = UserSettings()
