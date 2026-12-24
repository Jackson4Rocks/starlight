"""Shared shell surface manager.

All major Starlight panels/popups are mutually exclusive: opening one
closes the others so panels can never overlap each other or cover their
own triggers. Notification popups and the OSD are intentionally *not*
managed here (they stack independently).
"""

from ignis.window_manager import WindowManager

window_manager = WindowManager.get_default()

# Namespaces of mutually-exclusive major shell surfaces.
SURFACES = [
    "Launcher",
    "Settings",
    "QuickCenter",
    "CalendarPanel",
    "Clipboard",
    "PowerMenu",
    "Overview",
]


def _close(name: str):
    try:
        window_manager.close_window(name)
    except Exception:
        pass


def _is_open(name: str) -> bool:
    try:
        return bool(window_manager.get_window(name).get_visible())
    except Exception:
        return False


def open_exclusive(name: str):
    """Open `name`, closing every other managed surface first."""
    for other in SURFACES:
        if other == name:
            continue
        # Settings is a persistent regular window: activating the
        # Control Center must not close it (it just vanished, which
        # looked like a crash). The CC overlays Settings instead and
        # Settings is still there underneath when the CC closes.
        # Opening Settings itself still closes the CC (and the other
        # surfaces) via this same loop.
        if name == "QuickCenter" and other == "Settings":
            continue
        _close(other)
    try:
        window_manager.open_window(name)
    except Exception as e:
        print(f"[starlight-shell] open_exclusive({name}) failed: {e}", flush=True)


def toggle_exclusive(name: str):
    """Toggle `name`; when opening, close every other managed surface."""
    if _is_open(name):
        _close(name)
    else:
        open_exclusive(name)


def close_all_except(name: str | None = None):
    for other in SURFACES:
        if other != name:
            _close(other)


def is_open(name: str) -> bool:
    return _is_open(name)
