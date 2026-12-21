"""Calendar and notifications panel opened by the bar clock/date.

Notifications + calendar now primarily live merged inside the Control
Center (see modules.quickcenter); this panel is kept for the legacy
`toggle-calendarpanel` command / bindings.  It is intentionally slim:
no weekday label line and no countdown-events list — just the actual
notification list and a calendar with today highlighted.  Its width
adapts to the monitor (including at 1.25x+ scaling) the same way the
Control Center's does.
"""

import datetime

from gi.repository import GLib
from ignis import widgets, utils
from ignis.window_manager import WindowManager
from ignis.services.niri import NiriService
from modules.quickcenter.widgets.cc_panels import CcNotificationsTab
from user_settings import user_settings

window_manager = WindowManager.get_default()


def _target_width(monitor_width: int) -> int:
    desired = int(round(min(440, max(340, monitor_width * 0.24))))
    return max(300, min(desired, max(300, monitor_width - 48)))


class CalendarPanel(widgets.RevealerWindow):
    def __init__(self):
        self.calendar = widgets.Calendar(css_classes=["calendar-panel-calendar"])

        header = widgets.Box(spacing=8, css_classes=["calendar-heading"], child=[
            widgets.Label(label="calendar_month", css_classes=["m3-icon"]),
            widgets.Label(label="Calendar & Notifications", css_classes=["calendar-heading-label"]),
        ])

        self._notif_tab = CcNotificationsTab()
        self._notif_tab.set_list_max_height(240)
        notif_column = widgets.Box(
            vertical=True, spacing=8, css_classes=["notifications-column"],
            hexpand=True, vexpand=True, child=[self._notif_tab])

        calendar_column = widgets.Box(
            vertical=True, spacing=8, hexpand=True,
            css_classes=["calendar-column"], child=[self.calendar])

        self.content_box = widgets.Box(
            vertical=True, spacing=10, css_classes=["calendar-panel"],
            child=[header, notif_column, calendar_column])
        self._apply_responsive_size()

        revealer = widgets.Revealer(child=self.content_box, transition_duration=280)
        close_button = widgets.Button(
            vexpand=True, hexpand=True, can_focus=False,
            on_click=lambda x: window_manager.close_window("CalendarPanel"))
        main_overlay = widgets.Overlay(css_classes=["popup-close"], child=close_button, overlays=[revealer])

        super().__init__(
            revealer=revealer, child=main_overlay, css_classes=["popup-close"],
            hide_on_close=True, visible=False, namespace="CalendarPanel",
            popup=True, layer="overlay", kb_mode="exclusive",
            anchor=["left", "right", "top", "bottom"])

        self.revealer = revealer
        self._notif_column = notif_column
        self.connect("notify::visible", self._on_visible)
        self.niri = NiriService.get_default()
        self._update_side()
        self._select_today()

    # -- responsive sizing (adapts to scaling via logical workarea) ----------
    def _apply_responsive_size(self):
        try:
            from gi.repository import Gdk
            display = Gdk.Display.get_default()
            monitors = display.get_monitors() if display else None
            if monitors and monitors.get_n_items():
                width = monitors.get_item(0).get_geometry().width
            else:
                width = 1920
        except Exception:
            width = 1920
        self.content_box.set_size_request(_target_width(int(width)), -1)

    # -- placement (anchored near the bar clock) ----------------------------
    def _update_side(self):
        position = user_settings.interface.modules
        location = position.location.clock
        bar = (user_settings.interface.bar if position.bar_id.clock == 0
               else user_settings.interface.bar2)
        side = bar.side
        box = self.revealer
        if side in ["left", "right"]:
            box.set_halign("start" if side == "left" else "end")
            box.set_valign("center")
            box.anchor = ["top", "bottom", side]
        else:
            if location == 1:
                box.set_halign("center")
                box.anchor = ["top", "bottom"]
            else:
                box.set_halign("start" if location == 0 else "end")
                box.anchor = ["top", "bottom", "left" if location == 0 else "right"]
        self.revealer.transition_type = "none"
        if self.niri and self.niri.is_available:
            self.revealer.transition_type = (
                "slide_right" if box.halign == "start" else "slide_left")
        box.queue_resize()

    def _select_today(self):
        today = datetime.date.today()
        self.calendar.select_day(GLib.DateTime.new_local(
            today.year, today.month, today.day, 0, 0, 0))

    def _on_visible(self, *_):
        self.revealer.reveal_child = self.visible
        if self.visible:
            self._update_side()
            self._apply_responsive_size()
            self._notif_tab.refresh()
            self._select_today()

    def focus_notifications(self):
        """Open the panel (exclusively) and highlight the notification section."""
        from modules.shell_manager import open_exclusive

        open_exclusive("CalendarPanel")
        self._notif_column.add_css_class("focused")
        utils.Timeout(1200, lambda: self._notif_column.remove_css_class("focused"))
