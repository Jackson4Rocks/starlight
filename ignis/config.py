import os

from ignis.utils import Utils
from ignis.command_manager import CommandManager
from ignis.css_manager import CssInfoPath, CssManager
from modules import (
    OSD,
    Bar,
    CalendarPanel,
    ClipboardManager,
    Corners,
    Launcher,
    M3Test,
    NotificationPopup,
    Overview,
    PowerMenu,
    QuickCenter,
    Settings,
)
from modules.shell_manager import toggle_exclusive
from scripts import (
    BarStyles,
    Wallpaper,
    auto_dark,
    generate_hyprlock_config,
    init_lockscreen_hooks,
    lock_session,
    widget_manager,
    setup_desktop_right_click,
)
from modules.clipboard import start_clipboard
from scripts.screenshot import capture_screenshot
from user_settings import user_settings
from ignis.window_manager import WindowManager

from ignis import utils

command_manager = CommandManager.get_default()

Wallpaper.generatePreviews()

css_manager = CssManager.get_default()
css_manager.widgets_style_priority = "user"

# Use local colors.scss as fallback default, Matugen-generated one takes precedence when available
local_colors_path = os.path.join(os.path.dirname(__file__), "colors.scss")
user_colors_path = os.path.expanduser("~/.config/ignis/colors.scss")
colors_path = user_colors_path if os.path.exists(user_colors_path) else local_colors_path

css_manager.apply_css(
    CssInfoPath(
        name="main",
        path=os.path.expanduser("~/.config/ignis/styles/main.scss"),
        compiler_function=lambda path: utils.sass_compile(path=path),
        priority="user",
        # The theme pipeline in scripts/wallpaper.py owns reloads now;
        # the file watcher would double-reload (and block the UI) on
        # every Matugen write.
        autoreload=False,
    )
)
css_manager.apply_css(
    CssInfoPath(
        name="colors",
        path=colors_path,
        compiler_function=lambda path: utils.sass_compile(path=path),
        priority="user",
        autoreload=False,
    )
)
if not user_settings.appearance.wallcolors.dark_mode:
    css_manager.apply_css(
        CssInfoPath(
            name="lightthemeoverrides",
            path=os.path.expanduser("~/.config/ignis/styles/lightthemeoverrides.scss"),
            compiler_function=lambda path: utils.sass_compile(path=path),
            priority="user",
        )
    )

if user_settings.remix.theme.amoled and user_settings.appearance.wallcolors.dark_mode:
    css_manager.apply_css(
        CssInfoPath(
            name="amoledoverrides",
            path=os.path.expanduser("~/.config/ignis/styles/amoledoverrides.scss"),
            compiler_function=lambda path: utils.sass_compile(path=path),
            priority="user",
        )
    )

QuickCenter()

for i in range(Utils.get_n_monitors()):
    bar = Bar(i)
    BarStyles.add_bar_instance(bar)
    BarStyles._apply_css(bar.build(), bar_id=0)
    BarStyles._apply_css(bar.build2(), bar_id=1)

BarStyles.setFloating(user_settings.interface.bar.floating, bar_id=0)
BarStyles.setFloating(user_settings.interface.bar2.floating, bar_id=1)

if not user_settings.appearance.wallcolors.wallpaper_path:
    default_wallpaper_path = os.path.expanduser("~/Pictures/Wallpapers/default.png")
    if os.path.exists(default_wallpaper_path):
        print("No wallpaper set in user_settings, setting default wallpaper.")
        Wallpaper.setWall(default_wallpaper_path)
    else:
        print("No wallpaper set and default wallpaper file not found.")

if (
    user_settings.interface.misc.screen_corners
    or user_settings.interface.misc.shell_corners
):
    Corners.build()
Settings()
launcher = Launcher()
PowerMenu()
CalendarPanel()
ClipboardManager()
Overview()
OSD()
M3Test()

NotificationPopup(0)

# Lock screen: generate the real hyprlock config from Remix settings and
# keep it regenerated whenever those settings change.
generate_hyprlock_config()
init_lockscreen_hooks()

# Clipboard collection watchers (honors pause / session-only settings).
start_clipboard()

# Wallpaper slideshow (no-op unless enabled in Remix).
Wallpaper.start_slideshow()

# Initialize desktop widgets
widget_manager

# Initialize desktop right-click menu
setup_desktop_right_click()

# Exclusive window toggles (used by Niri/Hyprland bindings and scripts).
# Opening one surface closes the others so panels never overlap.
def _toggle_window(name: str):
    toggle_exclusive(name)


for _window_name in ["Launcher", "Settings", "PowerMenu", "QuickCenter", "CalendarPanel", "Clipboard", "Overview"]:
    command_manager.add_command(
        f"toggle-{_window_name.lower()}", lambda _name=_window_name: _toggle_window(_name)
    )


@command_manager.command(name="lock-session")
def _lock_session_command():
    lock_session()


@command_manager.command(name="toggle-calendar")
def _toggle_calendar_command():
    """Open the Control Center with the merged calendar dropdown expanded."""
    try:
        win = WindowManager.get_default().get_window("QuickCenter")
        if win is not None and hasattr(win, "open_calendar"):
            win.open_calendar()
            return
    except Exception:
        pass
    from modules.shell_manager import toggle_exclusive

    toggle_exclusive("QuickCenter")


@command_manager.command(name="screenshot")
def _screenshot_command():
    capture_screenshot()


@command_manager.command(name="launch-firefox")
def _launch_firefox():
    import shutil
    from gi.repository import GLib
    from scripts import send_notification

    firefox = shutil.which("firefox")
    if not firefox:
        send_notification("Firefox unavailable", "Firefox is not installed on this system.")
        return
    GLib.spawn_async([firefox])


# Auto Dark Mode
utils.Poll(60000, lambda _: auto_dark())
