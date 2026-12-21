import os

from ignis import widgets
from ignis.services.fetch import FetchService
from ..widgets import CategoryLabel, SettingsRow
from .system_monitor import CreditsSection, SystemMonitorCards

fetch = FetchService.get_default()


def _resolve_os_logo(name):
    """Resolve FetchService's os_logo (often a short icon name) to a real
    image path, or None if we can't find one. Avoids passing a bare name to
    Picture() which would silently render nothing."""
    if not name:
        return None
    from gi.repository import Gtk

    try:
        info = Gtk.IconTheme.get_default().lookup_icon(name, 48, 0)
        if info is not None:
            return info.get_filename()
    except Exception:
        pass
    candidates = [
        os.path.expanduser(f"~/.local/share/icons/hicolor/scalable/apps/{name}.svg"),
        os.path.expanduser(f"~/.local/share/icons/hicolor/48x48/apps/{name}.png"),
        os.path.expanduser(f"~/.local/share/icons/hicolor/256x256/apps/{name}.png"),
        os.path.expanduser(f"~/.local/share/icons/{name}.svg"),
    ]
    for path in candidates:
        if os.path.exists(path):
            return path
    return None


class SoftwareCategory(widgets.Box):
    def __init__(self):
        logo_path = _resolve_os_logo(fetch.os_logo)
        self.logo = None
        if logo_path:
            self.logo = widgets.Picture(
                image=logo_path, css_classes=["settings-logo"], height=30
            )

        super().__init__(
            css_classes=["settings-category"],
            vertical=True,
            spacing=0,
            child=[
                CategoryLabel("Software"),
                SettingsRow(
                    title="Operating System",
                    description=fetch.os_name,
                    vertical=False,
                    child=[self.logo] if self.logo else None,
                ),
                widgets.Separator(),
                SettingsRow(title="Desktop", description=fetch.current_desktop),
                widgets.Separator(),
                SettingsRow(
                    title="Hostname", description=(fetch.hostname or "").replace("\n", "")
                ),  # .replace("\n", "") makes it a single line because for some reason there was an empty line under.
            ],
        )


class AppearanceCategory(widgets.Box):
    def __init__(self):
        super().__init__(
            css_classes=["settings-category"],
            vertical=True,
            spacing=0,
            child=[
                CategoryLabel("Appearance"),
                SettingsRow(title="GTK Theme", description=fetch.gtk_theme),
                widgets.Separator(),
                SettingsRow(title="Icon Theme", description=fetch.icon_theme),
            ],
        )


class HardwareCategory(widgets.Box):
    def __init__(self):
        super().__init__(
            css_classes=["settings-category"],
            vertical=True,
            spacing=0,
            child=[
                CategoryLabel("Hardware"),
                SettingsRow(title="CPU", description=fetch.cpu or "—"),
                widgets.Separator(),
                SettingsRow(title="RAM", description=_mem_gib()),
                widgets.Separator(),
                SettingsRow(title="Kernel", description=fetch.kernel or "—"),
                widgets.Separator(),
                SettingsRow(title="Uptime", description=_format_uptime(fetch.uptime)),
            ],
        )


def _format_uptime(uptime) -> str:
    """Format FetchService.uptime, which is a (days, hours, minutes, seconds)
    tuple. Falls back to parsing a plain number of seconds if given one."""
    if isinstance(uptime, (tuple, list)) and len(uptime) >= 3:
        try:
            days, hours, minutes = (int(uptime[0]), int(uptime[1]), int(uptime[2]))
        except (TypeError, ValueError, IndexError):
            return "—"
        parts = []
        if days:
            parts.append(f"{days}d")
        if hours or days:
            parts.append(f"{hours}h")
        parts.append(f"{minutes}m")
        return " ".join(parts)
    try:
        seconds = int(uptime)
    except (TypeError, ValueError):
        return "—"
    days, rem = divmod(seconds, 86400)
    hours, rem = divmod(rem, 3600)
    mins = rem // 60
    parts = []
    if days:
        parts.append(f"{days}d")
    if hours or days:
        parts.append(f"{hours}h")
    parts.append(f"{mins}m")
    return " ".join(parts)


def _mem_gib() -> str:
    """FetchService.mem_* are in kB (from /proc/meminfo)."""
    try:
        gib = fetch.mem_total / 1024 / 1024
        return f"{round(gib, 1)} GiB"
    except (TypeError, AttributeError):
        return "—"


def _banner_image():
    """Return branding/starlight-background.png when installed, else the
    bundled copy, else None so the Picture is skipped instead of broken."""
    bundled = os.path.join(
        os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
        "..", "..", "branding", "starlight-background.png",
    )
    bundled_banner = os.path.join(
        os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
        "assets", "starlight", "settings-banner-16x5.png",
    )
    for candidate in (
        "~/.config/ignis/assets/starlight-background.png",
        bundled_banner,
        bundled,
    ):
        path = os.path.expanduser(candidate)
        if os.path.exists(path):
            return path
    return None


class AboutTab(widgets.Box):
    def __init__(self):
        banner_path = _banner_image()
        banner = None
        if banner_path:
            banner = widgets.Picture(
                image=banner_path,
                content_fit="cover",
                height=140,
                hexpand=True,
                halign="fill",
                css_classes=["settings-banner"],
            )

        content = [banner] if banner is not None else []
        content.extend([
            SoftwareCategory(),
            AppearanceCategory(),
            HardwareCategory(),
            widgets.Separator(),
            SystemMonitorCards(),
            CreditsSection(),
        ])

        super().__init__(
            css_classes=["settings-body"],
            vertical=True,
            spacing=8,
            hexpand=False,
            halign="center",
            width_request=800,
            child=content,
        )
