"""Starlight Control Center.

A floating vertical panel (nearly full height, ~400px wide) anchored to
the side the system tray lives on (top-right by default):

  - Header: user avatar + user@host + uptime, then Edit / Refresh /
    Settings / Power icon actions in a pill bubble.
  - Internet + Bluetooth tiles (click toggles, right-click opens a
    small detail popover inside the panel) plus an Airplane utility
    button.
  - Reference quick rows: Microphone | Audio output | Night Light,
    then Notifications | Dark Mode | edit/add, then inline
    volume/brightness sliders (audio details live in popovers).
  - Notification list (merged from the old CalendarPanel) with a
    silent toggle, centred count and Clear in the footer.
  - Calendar dropdown at the bottom (merged from the old
    CalendarPanel), collapsed to a date summary line by default:
    compact month grid, today highlighted, no weekday header row
    and no countdown list.

Width scales with the monitor (about 24% of its width, clamped), the
panel fills the available height, and calendar cell height adapts to
short/scaled workareas, so 1.25x and higher scaling stay usable.
"""

import getpass
import os
import socket

from gi.repository import Gdk, GLib, Gtk, Gio

from ignis import widgets, utils
from ignis.window_manager import WindowManager
from modules.m3components import Button
from modules.shell_manager import open_exclusive
from .widgets import (
    WifiSection,
    BluetoothSection,
    QuickTilesSection,
    QuickSliders,
    CcCalendarSection,
    CcNotificationsTab,
    format_uptime,
    read_uptime_seconds,
    get_airplane_mode,
    toggle_airplane_mode,
)
from user_settings import user_settings
from ignis.services.niri import NiriService


def _kids(box):
    out = []
    child = box.get_first_child()
    while child is not None:
        out.append(child)
        child = child.get_next_sibling()
    return out


def _reduced_motion() -> bool:
    import os
    if os.environ.get("STARLIGHT_REDUCED_MOTION"):
        return True
    try:
        settings = Gio.Settings.new("org.gnome.desktop.interface")
        return not settings.get_boolean("enable-animations")
    except Exception:
        return False


def _animations_enabled() -> bool:
    try:
        if not user_settings.remix.control_center.animations_enabled:
            return False
    except Exception:
        pass
    return not _reduced_motion()


def target_panel_width(monitor_width: int, scale: float = 1.0) -> int:
    """Panel width in *logical* px, derived from the logical workarea.

    GTK logical units already account for display scaling (1.25x, 2x,
    fractional...), so width must be a function of logical width only
    — no buffer-scale bonuses.  Clamped so content minimums fit.
    """
    _ = scale  # intentionally unused: logical units are scale-free
    # Floor is set by the tiles' natural widths (~440 logical px incl.
    # scroll reserves): below that, labels ellipsise instead of the
    # panel shrinking gracefully.
    desired = int(round(min(470, max(450, monitor_width * 0.27))))
    return max(300, min(desired, max(300, monitor_width - 24)))


def _distro_icon_widget():
    distro_id = ""
    logo = ""
    try:
        with open("/etc/os-release") as f:
            for line in f:
                if line.startswith("ID="):
                    distro_id = line[3:].strip().strip('"')
                elif line.startswith("ID_LOGO="):
                    logo = line[8:].strip().strip('"')
    except OSError:
        pass
    candidates = [c for c in (logo, f"distributor-logo-{distro_id}" if distro_id else "", distro_id) if c]
    try:
        display = Gdk.Display.get_default()
        theme = Gtk.IconTheme.get_for_display(display) if display else None
    except Exception:
        theme = None
    if theme is not None:
        for name in candidates:
            try:
                if theme.has_icon(name):
                    return widgets.Icon(image=name, pixel_size=20, halign="center",
                                        valign="center", css_classes=["cc-distro-icon"])
            except Exception:
                continue
    return widgets.Label(label="computer", css_classes=["m3-icon", "cc-distro-icon"],
                         halign="center", valign="center",
                         width_request=36, height_request=36)


def _user_host_label() -> str:
    try:
        user = getpass.getuser()
    except Exception:
        user = os.environ.get("USER", "user")
    host = socket.gethostname().split(".")[0] or "starlight"
    return f"{user}@{host}"


window_manager = WindowManager.get_default()


class QuickCenter(widgets.RevealerWindow):
    def open_window(self, window):
        open_exclusive(window)

    def __init__(self):
        self.wifi_section = WifiSection()
        self.bluetooth_section = BluetoothSection()
        self.quick_tiles = QuickTilesSection()
        self.quick_sliders = QuickSliders()
        self.notifications_tab = CcNotificationsTab()
        self.calendar_section = CcCalendarSection()
        # (edit anchor assigned below, once the header button exists)

        # -- header ---------------------------------------------------------
        self._uptime_label = widgets.Label(
            label=format_uptime(read_uptime_seconds()),
            css_classes=["cc-uptime"], halign="start", valign="center")
        self.edit_button = Button.button(
            icon="edit", size="s", type="text", css_classes=["cc-header-btn"],
            hexpand=False, valign="center", tooltip_text="Add options",
            on_click=lambda x: self._toggle_edit(),
        )
        refresh_button = Button.button(
            icon="refresh", size="s", type="text", css_classes=["cc-header-btn"],
            hexpand=False, valign="center", tooltip_text="Refresh system status",
            on_click=lambda x: self._refresh_all(),
        )
        settings_button = Button.button(
            icon="settings", size="s", type="text", css_classes=["cc-header-btn"],
            hexpand=False, valign="center", tooltip_text="Open Settings",
            on_click=lambda x: self.open_window("Settings"),
        )
        power_button = Button.button(
            icon="power_settings_new", size="s", type="text", css_classes=["cc-header-btn"],
            hexpand=False, valign="center", tooltip_text="Open Power Menu",
            on_click=lambda x: self.open_window("PowerMenu"),
        )
        header_bubble = widgets.Box(
            css_classes=["cc-header-bubble"], vertical=False, spacing=2,
            halign="end", valign="center",
            child=[self.edit_button, refresh_button, settings_button, power_button],
        )
        user_box = widgets.Box(
            spacing=8, valign="center", halign="start",
            child=[
                _distro_icon_widget(),
                widgets.Box(vertical=True, spacing=0, halign="start", valign="center", child=[
                    widgets.Label(label=_user_host_label(), css_classes=["cc-username"],
                                  halign="start", ellipsize="end", max_width_chars=20),
                    self._uptime_label,
                ]),
            ],
        )
        topbar = widgets.Box(
            css_classes=["quick-center-topbar"], spacing=8, hexpand=True,
            halign="fill", valign="center",
            child=[
                user_box,
                widgets.Box(hexpand=True),
                header_bubble,
            ],
        )

        # -- connectivity row -------------------------------------------------
        self._airplane_btn = widgets.Button(
            css_classes=["unset", "cc-airplane-btn"],
            child=widgets.Label(label="flight", css_classes=["m3-icon", "cc-airplane-icon"],
                                halign="center", valign="center"),
            hexpand=False, valign="center", tooltip_text="Airplane mode",
            on_click=lambda *_: self._toggle_airplane(),
        )
        self._airplane_btn.set_size_request(40, 40)
        self.quick_tiles._edit_anchor = self.edit_button
        network_row = widgets.Box(
            css_classes=["cc-network-row"], vertical=False, homogeneous=False,
            spacing=8, hexpand=True, halign="fill",
            child=[self.wifi_section, self.bluetooth_section, self._airplane_btn],
        )

        # Middle sections scroll as one region so the panel fits *any*
        # logical workarea height (small logical heights at 2x scaling
        # etc.) without clipping: header and calendar stay pinned.
        middle_box = widgets.Box(
            vertical=True, spacing=8, hexpand=True, halign="fill",
            child=[network_row, self.quick_tiles, self.quick_sliders,
                   self.notifications_tab])
        self._middle_scroll = widgets.Scroll(
            child=middle_box, vexpand=True, hexpand=True, halign="fill",
            hscrollbar_policy="never", vscrollbar_policy="automatic")
        self._middle_scroll.set_size_request(-1, 160)

        self.content_box = widgets.Box(
            vertical=True, spacing=8, hexpand=False, vexpand=False,
            halign="end", valign="center",
            css_classes=["quick-center"],
            child=[topbar, self._middle_scroll, self.calendar_section],
        )
        self._cc_monitor = 0
        self._cc_size_connected = False

        revealer = widgets.Revealer(
            child=self.content_box,
            transition_duration=250 if _animations_enabled() else 0,
        )

        close_button = widgets.Button(
            vexpand=True, hexpand=True, can_focus=False,
            on_click=lambda x: window_manager.close_window("QuickCenter"),
        )
        main_overlay = widgets.Overlay(
            css_classes=["popup-close"], child=close_button, overlays=[revealer])

        super().__init__(
            revealer=revealer, child=main_overlay, css_classes=["popup-close"],
            hide_on_close=True, visible=False, namespace="QuickCenter",
            popup=True, layer="overlay", kb_mode="exclusive",
            anchor=["left", "right", "top", "bottom"],
        )

        self.window_manager = window_manager
        self.revealer = revealer
        self.actual_content_box = revealer

        self._apply_responsive_size()
        self._connect_scale_changes()
        self._sync_airplane()

        self.niri = NiriService.get_default()
        self.connect("notify::visible", self._toggle_revealer)
        self.connect("notify::visible", self._on_visible)
        self.update_side()
        self._apply_tile_visibility()

        utils.Poll(60_000, lambda _: self._update_uptime())

    # -- actions ---------------------------------------------------------------
    def _toggle_edit(self):
        visible = self.quick_tiles.toggle_edit()
        if visible:
            self.edit_button.add_css_class("active")
        else:
            self.edit_button.remove_css_class("active")

    def _toggle_airplane(self):
        toggle_airplane_mode()
        self._sync_airplane()

    def _sync_airplane(self):
        if get_airplane_mode():
            self._airplane_btn.add_css_class("active")
        else:
            self._airplane_btn.remove_css_class("active")

    def _update_uptime(self):
        self._uptime_label.set_label(format_uptime(read_uptime_seconds()))

    def _refresh_all(self):
        self._update_uptime()
        self.wifi_section._sync()
        self.bluetooth_section._sync()
        self.quick_tiles._sync_tiles()
        self.notifications_tab.refresh()
        self._sync_airplane()
        self._apply_responsive_size()

    def open_calendar(self):
        """Open the Control Center with the calendar dropdown expanded."""
        open_exclusive("QuickCenter")
        try:
            self.calendar_section.set_visible(
                bool(user_settings.remix.control_center.show_calendar))
            self.calendar_section.set_today()
            self.calendar_section.toggle(True)
        except Exception:
            pass

    # -- responsive sizing -------------------------------------------------------
    def _get_monitor(self, monitor: int | None = None):
        try:
            display = Gdk.Display.get_default()
            if display is None:
                return None
            monitors = display.get_monitors()
            count = monitors.get_n_items()
            if count == 0:
                return None
            idx = self._cc_monitor if monitor is None else monitor
            try:
                idx = int(idx)
            except (TypeError, ValueError):
                idx = 0
            if idx < 0 or idx >= count:
                idx = 0
            return monitors.get_item(idx)
        except Exception:
            return None

    def _monitor_scale(self, monitor: int | None = None) -> float:
        try:
            mon = self._get_monitor(monitor)
            if mon is not None:
                return float(mon.get_scale_factor())
        except Exception:
            pass
        return 1.0

    def _monitor_workarea(self, monitor: int | None = None) -> tuple[int, int, int, int]:
        try:
            mon = self._get_monitor(monitor)
            if mon is not None:
                g = mon.get_geometry()
                return int(g.width), int(g.height), int(g.x), int(g.y)
        except Exception:
            pass
        return 1920, 1080, 0, 0

    def _apply_responsive_size(self, monitor: int | None = None):
        """Width follows the workarea (~24%, clamped); height fills it."""
        if monitor is not None:
            self._cc_monitor = monitor
        width, height, _x, _y = self._monitor_workarea(self._cc_monitor)
        scale = self._monitor_scale(self._cc_monitor)

        req_w = target_panel_width(width, scale)
        req_h = max(380, int(height - 24))
        self.content_box.set_size_request(req_w, req_h)
        # Compact tiers + calendar cells shrink on short (heavily
        # scaled, i.e. small logical height) workareas.
        self.content_box.remove_css_class("cc-compact")
        self.content_box.remove_css_class("cc-compact-plus")
        if req_h < 640:
            self.content_box.add_css_class("cc-compact")
        if req_h < 540:
            self.content_box.add_css_class("cc-compact-plus")
        cell_h = 32 if req_h >= 780 else 26 if req_h >= 640 else 24 if req_h >= 540 else 22
        try:
            self.calendar_section.set_cell_height(cell_h)
        except Exception:
            pass
        try:
            self.notifications_tab.set_list_max_height(
                max(110, min(340, int(req_h * 0.36))))
        except Exception:
            pass
        self._cc_req = (req_w, req_h, scale)
        for legacy in (
            "quick-center--scale-100", "quick-center--scale-125",
            "quick-center--scale-150", "quick-center--scale-175",
            "quick-center--scale-200",
        ):
            self.content_box.remove_css_class(legacy)

    def _connect_scale_changes(self):
        if self._cc_size_connected:
            return
        self._cc_size_connected = True
        try:
            display = Gtk.Display.get_default()
            if display is None:
                return
            display.connect("monitor-scale-changed", self._on_monitor_scale_changed)
            display.connect("monitor-added", self._on_monitor_changed)
            display.connect("monitor-removed", self._on_monitor_changed)
        except Exception:
            pass

    def _on_monitor_scale_changed(self, display, monitor, old_scale, new_scale):
        GLib.idle_add(self._apply_responsive_size, monitor.get_index())

    def _on_monitor_changed(self, display, monitor=None):
        GLib.idle_add(self._apply_responsive_size)

    def _on_visible(self, *_):
        self._apply_responsive_size()

    def _apply_tile_visibility(self):
        cc = user_settings.remix.control_center
        self.wifi_section.set_visible(bool(cc.show_wifi))
        self.bluetooth_section.set_visible(bool(cc.show_bluetooth))
        self.quick_tiles.set_visible(bool(cc.show_quick_actions))
        self.edit_button.set_visible(bool(cc.show_quick_actions))
        self.calendar_section.set_visible(bool(cc.show_calendar))
        self.notifications_tab.set_visible(
            bool(getattr(cc, "show_notifications", True)))
        self.quick_sliders.set_visible(
            bool(cc.show_audio_devices)
            and (getattr(self.quick_sliders, "volume_slider", None) is not None
                 or getattr(self.quick_sliders, "backlight_slider", None) is not None))

    def _toggle_revealer(self, *_):
        self.revealer.reveal_child = self.visible
        if self.visible:
            self._apply_tile_visibility()
            self._apply_responsive_size()
            self._update_uptime()
            self.wifi_section._sync()
            self.bluetooth_section._sync()
            self.quick_tiles._sync_tiles()
            self.notifications_tab.refresh()
            self._sync_airplane()
            self.calendar_section.set_today()
            try:
                self.calendar_section._revealer.set_transition_duration(
                    200 if _animations_enabled() else 0)
            except Exception:
                pass
            # Closing any detail popovers and the edit popover on open keeps
            # the panel in its reference layout.
            try:
                self.quick_tiles.close_edit()
                self.edit_button.remove_css_class("active")
            except Exception:
                pass

    def update_side(self):
        position = user_settings.interface.modules
        location = position.location.systeminfotray
        bar = (
            user_settings.interface.bar
            if position.bar_id.systeminfotray == 0
            else user_settings.interface.bar2
        )
        side = bar.side
        if side in ["left", "right"]:
            self.actual_content_box.set_halign("start" if side == "left" else "end")
            self.actual_content_box.anchor = ["top", "bottom", side]
        else:
            if location == 1:
                self.actual_content_box.set_halign("center")
                self.actual_content_box.anchor = ["top", "bottom"]
            else:
                self.actual_content_box.set_halign("start" if location == 0 else "end")
                self.actual_content_box.anchor = [
                    "top", "bottom",
                    "left" if location == 0 else "right",
                ]

        self.revealer.transition_type = "none"
        if self.niri and self.niri.is_available:
            self.revealer.transition_type = (
                "slide_right"
                if self.actual_content_box.halign == "start"
                else "slide_left"
            )
            self.content_box.set_halign(
                "end" if self.actual_content_box.halign == "start" else "end"
            )

        self.actual_content_box.queue_resize()
