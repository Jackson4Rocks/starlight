from .wallpaper import Wallpaper
from .set_bar_styles import BarStyles
from .set_launcher_layout import LauncherLayout
from .send_notification import send_notification
from .recorder import recorder
from .auto_dark import auto_dark
from .lockscreen import (
    lockscreen_module, generate_hyprlock_config, lock_session, init_lockscreen_hooks,
    normalize_style, is_session_locked, build_hyprlock_config, apply_session_lock_settings,
)
from . import keybinds as keybinds_backend
from .widgets import widget_manager, WidgetBase, WIDGET_TYPES, get_monitor_workarea, snap_to_grid, check_collision, find_free_position
from .timers import timer, stopwatch, pomodoro, TimerWidget, StopwatchWidget, PomodoroWidget
from .desktop_menu import setup_desktop_right_click, DesktopContextMenu

__all__ = [
    "Wallpaper",
    "BarStyles",
    "LauncherLayout",
    "send_notification",
    "recorder",
    "auto_dark",
    "lockscreen_module",
    "generate_hyprlock_config",
    "lock_session",
    "init_lockscreen_hooks",
    "normalize_style",
    "is_session_locked",
    "build_hyprlock_config",
    "apply_session_lock_settings",
    "keybinds_backend",
    "widget_manager",
    "WidgetBase",
    "WIDGET_TYPES",
    "get_monitor_workarea",
    "snap_to_grid",
    "check_collision",
    "find_free_position",
    "timer",
    "stopwatch",
    "pomodoro",
    "TimerWidget",
    "StopwatchWidget",
    "PomodoroWidget",
    "setup_desktop_right_click",
    "DesktopContextMenu",
]
