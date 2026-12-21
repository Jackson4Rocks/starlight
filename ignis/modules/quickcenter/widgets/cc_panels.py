"""Control Centre tab/calendar panels: notifications, audio, calendar.

These are the merged notification + calendar surfaces that used to live
in the separate CalendarPanel window.  The calendar is a dropdown
(revealer) section: a compact month grid with no weekday header row
and no countdown-events list; today is always highlighted with the
accent colour.  Everything here is wired to the real notification and
audio services.
"""

import asyncio
import datetime
import shutil

from gi.repository import GLib, Gio, Gtk
from ignis import widgets, utils
from modules.m3components import Button


def _kids(box):
    out = []
    child = box.get_first_child()
    while child is not None:
        out.append(child)
        child = child.get_next_sibling()
    return out


def format_uptime(seconds: float) -> str:
    """'Up 13h, 44m' / 'Up 44m' / 'Up 2d, 3h' from /proc/uptime seconds."""
    total = max(0, int(seconds))
    days, rem = divmod(total, 86400)
    hours, rem = divmod(rem, 3600)
    minutes = rem // 60
    if days:
        return f"Up {days}d, {hours}h"
    if hours:
        return f"Up {hours}h, {minutes}m"
    return f"Up {minutes}m"


def read_uptime_seconds() -> float:
    try:
        with open("/proc/uptime") as f:
            return float(f.read().split()[0])
    except Exception:
        return 0.0


def calendar_month_grid(year: int, month: int) -> list[datetime.date]:
    """42 dates (6 weeks) starting on the Monday on/before the 1st.

    Pure helper so the grid alignment can be unit-tested headlessly.
    """
    first = datetime.date(year, month, 1)
    start = first - datetime.timedelta(days=first.weekday())
    return [start + datetime.timedelta(days=i) for i in range(42)]


def _shift_month(year: int, month: int, delta: int) -> tuple[int, int]:
    total = (year * 12 + (month - 1)) + delta
    return total // 12, (total % 12) + 1


# ---------------------------------------------------------------------------
# Calendar dropdown
# ---------------------------------------------------------------------------

_todo_app_cache = ...


def find_todo_launcher():
    """Return ('app', Gio.AppInfo) or ('bin', [argv]) for a real To-Do app, else None."""
    global _todo_app_cache
    if _todo_app_cache is not ...:
        return _todo_app_cache
    result = None
    try:
        for app in Gio.AppInfo.get_all():
            haystack = f"{app.get_id() or ''} {app.get_name() or ''}".lower()
            if any(k in haystack for k in ("todo", "to-do", "endeavour", "planned", "tasks")):
                result = ("app", app)
                break
    except Exception:
        result = None
    if result is None:
        for binary in ("gnome-todo", "endeavour", "planned"):
            path = shutil.which(binary)
            if path:
                result = ("bin", [path])
                break
    _todo_app_cache = result
    return result


def _launch_todo():
    found = find_todo_launcher()
    if found is None:
        return
    kind, target = found
    try:
        if kind == "app":
            target.launch([], None)
        else:
            GLib.spawn_async(target)
    except Exception:
        pass


def _shortcut_button(icon, label, on_click, tooltip):
    btn = widgets.Button(
        css_classes=["unset", "cc-shortcut-btn"],
        tooltip_text=tooltip,
        on_click=on_click,
        child=widgets.Box(vertical=True, spacing=2, halign="center", child=[
            widgets.Label(label=icon, css_classes=["m3-icon", "cc-shortcut-icon"], halign="center"),
            widgets.Label(label=label, css_classes=["cc-shortcut-label"], halign="center"),
        ]),
    )
    btn.set_size_request(54, -1)
    return btn


class CcCalendarSection(widgets.Box):
    """Compact month calendar as a dropdown section of the Control Centre."""

    def __init__(self, cell_height: int = 32, **kwargs):
        super().__init__(
            vertical=True, spacing=6, hexpand=True, halign="fill",
            css_classes=["cc-cal-dropdown"], **kwargs)
        today = datetime.date.today()
        self._display = today.replace(day=1)
        self._selected = today
        self._open = False  # collapsed dropdown line by default (reference)
        self._cell_height = int(cell_height)
        self._timer_popover = None

        self._month_label = widgets.Label(
            label="", css_classes=["cc-cal-month"], halign="start", hexpand=True)
        prev_btn = Button.button(
            icon="chevron_left", size="xs", type="text", tooltip_text="Previous month",
            on_click=lambda *_: self._shift(-1))
        next_btn = Button.button(
            icon="chevron_right", size="xs", type="text", tooltip_text="Next month",
            on_click=lambda *_: self._shift(1))
        self._toggle_btn = Button.button(
            icon="expand_more", size="xs", type="text", tooltip_text="Show calendar",
            on_click=lambda *_: self.toggle())
        header = widgets.Box(spacing=4, hexpand=True, halign="fill", child=[
            widgets.Label(label="calendar_month", css_classes=["m3-icon", "cc-cal-icon"], valign="center"),
            self._month_label,
            prev_btn, next_btn, self._toggle_btn,
        ])
        self.append(header)

        self._grid = widgets.Grid(column_spacing=4, row_spacing=4, column_homogeneous=True)
        self._grid.set_hexpand(True)
        self._grid.set_halign("fill")

        shortcuts = widgets.Box(vertical=True, spacing=6, halign="center", valign="start")
        shortcuts.append(_shortcut_button(
            "calendar_month", "Calendar", lambda *_: self.toggle(), "Show or hide the calendar"))
        self._todo_btn = _shortcut_button(
            "checklist", "To Do", lambda *_: _launch_todo(), "Open your to-do app")
        if find_todo_launcher() is None:
            self._todo_btn.set_visible(False)
        shortcuts.append(self._todo_btn)
        self._timer_btn = _shortcut_button(
            "timer", "Timer", lambda *_: self._open_timer_popover(), "Open the timer")
        shortcuts.append(self._timer_btn)

        body = widgets.Box(vertical=False, spacing=8, hexpand=True, halign="fill",
                           child=[shortcuts, self._grid])
        self._revealer = widgets.Revealer(child=body, transition_duration=200, reveal_child=False)
        self.append(self._revealer)

        self._rebuild_grid()

    # -- state ---------------------------------------------------------------
    def is_open(self) -> bool:
        return bool(self._open)

    def _update_header_label(self):
        if self._open:
            self._month_label.set_label(self._display.strftime("%B %Y"))
        else:
            # Collapsed summary line (reference): today's full date.
            self._month_label.set_label(datetime.date.today().strftime("%A, %d %B"))

    def toggle(self, open_: bool | None = None):
        self._open = (not self._open) if open_ is None else bool(open_)
        self._revealer.reveal_child = self._open
        self._update_header_label()
        try:
            self._toggle_btn.set_icon("expand_less" if self._open else "expand_more")
            self._toggle_btn.set_tooltip_text("Hide calendar" if self._open else "Show calendar")
        except Exception:
            pass
        callback = getattr(self, "_on_toggle", None)
        if callback is not None:
            try:
                callback(self._open)
            except Exception:
                pass

    def set_cell_height(self, height: int):
        height = int(height)
        if height != self._cell_height:
            self._cell_height = height
            self._rebuild_grid()

    def set_today(self):
        today = datetime.date.today()
        self._display = today.replace(day=1)
        self._selected = today
        self._rebuild_grid()

    def _shift(self, delta: int):
        year, month = _shift_month(self._display.year, self._display.month, delta)
        self._display = datetime.date(year, month, 1)
        self._rebuild_grid()

    def _select(self, day: datetime.date):
        self._selected = day
        if (day.year, day.month) != (self._display.year, self._display.month):
            self._display = day.replace(day=1)
        self._rebuild_grid()

    def _rebuild_grid(self):
        self._update_header_label()
        for child in _kids(self._grid):
            self._grid.remove(child)
        today = datetime.date.today()
        # Only as many week rows as the month needs (5 when it fits).
        import calendar as _calendar
        lead = self._display.weekday()
        weeks = -(-(lead + _calendar.monthrange(self._display.year, self._display.month)[1]) // 7)
        dates = calendar_month_grid(self._display.year, self._display.month)[:weeks * 7]
        for i, day in enumerate(dates):
            classes = ["unset", "cc-cal-day"]
            if day.month != self._display.month:
                classes.append("other-month")
            if day == today:
                classes.append("today")
            elif day == self._selected:
                classes.append("selected")
            btn = widgets.Button(
                label=str(day.day),
                css_classes=classes,
                hexpand=True, halign="fill",
                height_request=self._cell_height,
                tooltip_text=day.strftime("%B %d, %Y"),
                on_click=lambda _b, d=day: self._select(d),
            )
            self._grid.attach(btn, i % 7, i // 7, 1, 1)

    # -- timer popover (real TimerWidget from scripts.timers) ------------------
    def _open_timer_popover(self):
        if self._timer_popover is not None:
            try:
                if self._timer_popover.get_visible():
                    self._timer_popover.popdown()
                    return
                self._timer_popover.popdown()
            except Exception:
                pass
            self._timer_popover = None
        try:
            from scripts.timers import TimerWidget
            content = TimerWidget()
        except Exception:
            return
        wrapper = widgets.Box(
            vertical=True, spacing=6, css_classes=["cc-detail-popover"],
            width_request=320, child=[content])
        pop = Gtk.Popover()
        pop.set_parent(self._timer_btn)
        pop.set_position(Gtk.PositionType.BOTTOM)
        pop.set_child(wrapper)
        pop.add_css_class("cc-detail-popover-window")
        self._timer_popover = pop
        if self._timer_btn.get_root() is not None:
            try:
                pop.popup()
            except Exception:
                pass


# ---------------------------------------------------------------------------
# Notifications tab
# ---------------------------------------------------------------------------

class _CcNotifRow(widgets.Box):
    def __init__(self, notification):
        from modules.notifications.notifications import relative_time

        self._notif = notification
        self._timestamp = notification.time
        self._expanded = False

        self._time_label = widgets.Label(
            label=relative_time(self._timestamp), css_classes=["cc-notif-time"],
            halign="end", valign="start")

        info_children = [
            widgets.Box(spacing=6, hexpand=True, child=[
                widgets.Label(label=notification.app_name or "",
                              css_classes=["cc-notif-app"], halign="start",
                              hexpand=True, ellipsize="end", max_width_chars=18),
                self._time_label,
            ]),
            widgets.Label(label=notification.summary or "",
                          css_classes=["cc-notif-summary"], halign="start",
                          hexpand=True, ellipsize="end", max_width_chars=26),
        ]
        self._body_label = None
        if notification.body:
            self._body_label = widgets.Label(
                label=notification.body, css_classes=["cc-notif-body"],
                halign="start", ellipsize="end", max_width_chars=26)
            info_children.append(self._body_label)
        if notification.actions:
            info_children.append(widgets.Box(spacing=4, child=[
                Button.button(
                    label=action.label, size="xs", type="text",
                    css_classes=["cc-notif-action"],
                    on_click=lambda _b, a=action: a.invoke())
                for action in notification.actions
            ]))

        right_children = [
            Button.button(
                icon="close", size="xs", type="text", css_classes=["cc-notif-close"],
                tooltip_text="Dismiss notification",
                on_click=lambda *_: notification.close()),
        ]
        self._expand_btn = None
        if self._body_label:
            self._expand_btn = Button.button(
                icon="expand_more", size="xs", type="text", css_classes=["cc-notif-expand"],
                tooltip_text="Expand notification",
                on_click=lambda *_: self._toggle_expand())
            right_children.append(self._expand_btn)

        super().__init__(
            vertical=False, spacing=8, hexpand=True, halign="fill",
            css_classes=["cc-notif-row"],
            child=[
                widgets.Icon(image=notification.icon or "dialog-information-symbolic",
                             pixel_size=20, halign="start", valign="start",
                             css_classes=["cc-notif-icon"]),
                widgets.Box(vertical=True, spacing=2, hexpand=True, halign="fill", child=info_children),
                widgets.Box(vertical=True, spacing=2, halign="end", child=right_children),
            ],
        )
        self._poll = utils.Poll(timeout=60_000, callback=self._on_poll)

    def _toggle_expand(self):
        self._expanded = not self._expanded
        if self._body_label:
            self._body_label.set_ellipsize("none" if self._expanded else "end")
            self._body_label.set_wrap(self._expanded)
        if self._expand_btn is not None:
            try:
                self._expand_btn.set_icon("expand_less" if self._expanded else "expand_more")
            except Exception:
                pass

    def _on_poll(self, poll=None):
        try:
            from modules.notifications.notifications import relative_time
            self._time_label.set_label(relative_time(self._timestamp))
        except Exception:
            pass
        if poll is not None and self._timestamp and __import__("time").time() - self._timestamp >= 86400:
            poll.cancel()


class CcNotificationsTab(widgets.Box):
    def __init__(self, **kwargs):
        super().__init__(
            vertical=True, spacing=6, hexpand=True, halign="fill", vexpand=True,
            css_classes=["cc-notif-tab"], **kwargs)
        from ignis.services.notifications import NotificationService
        self._svc = NotificationService.get_default()

        self._list = widgets.Box(vertical=True, spacing=6, hexpand=True, halign="fill",
                                 css_classes=["cc-notif-list"])
        self._empty = widgets.Label(
            label="No notifications", css_classes=["cc-empty"], halign="center", valign="center")
        inner = widgets.Box(vertical=True, spacing=2, hexpand=True, halign="fill",
                            child=[self._list, self._empty])
        self._scroll = widgets.Scroll(
            child=inner, vexpand=True, hexpand=True, halign="fill",
            propagate_natural_height=True, max_content_height=260,
            hscrollbar_policy="never", vscrollbar_policy="automatic")
        self.append(self._scroll)

        self._count_label = widgets.Label(
            label="0 notifications", css_classes=["cc-footer-count"],
            halign="center", hexpand=True)
        self._silent_btn = Button.button(
            icon="notifications", size="xs", type="text", css_classes=["cc-silent-btn"],
            tooltip_text="Silent mode (do not disturb)",
            on_click=lambda *_: self._toggle_silent())
        self._clear_btn = Button.button(
            label="Clear", size="xs", type="text", css_classes=["cc-clear-btn"],
            tooltip_text="Clear all notifications",
            on_click=lambda *_: self._svc.clear_all())
        footer = widgets.Box(spacing=8, hexpand=True, halign="fill", css_classes=["cc-notif-footer"],
                             child=[self._silent_btn, self._count_label, self._clear_btn])
        self.append(footer)

        self._svc.connect("notified", lambda *a: self.refresh())
        self.refresh()

    def set_list_max_height(self, height: int):
        """Cap the list's natural height (scaled to the workarea)."""
        try:
            self._scroll.set_max_content_height(max(80, int(height)))
        except Exception:
            pass

    def set_min_list_height(self, height: int):
        """Backwards-compatible alias for set_list_max_height."""
        self.set_list_max_height(height)

    # -- silent (DND) ----------------------------------------------------------
    def _dnd_options(self):
        try:
            from ignis.options import options as ignis_options
            return ignis_options.notifications
        except Exception:
            return None

    def _toggle_silent(self):
        opts = self._dnd_options()
        if opts is not None:
            opts.dnd = not bool(opts.dnd)
        self._sync_silent()

    def _sync_silent(self):
        opts = self._dnd_options()
        active = bool(opts.dnd) if opts is not None else False
        try:
            self._silent_btn.set_icon("notifications_off" if active else "notifications")
        except Exception:
            pass
        if active:
            self._silent_btn.add_css_class("active")
        else:
            self._silent_btn.remove_css_class("active")
        self._silent_btn.set_sensitive(opts is not None)

    # -- list --------------------------------------------------------------------
    def refresh(self):
        for child in _kids(self._list):
            self._list.remove(child)
        items = list(self._svc.notifications)
        # Group by originating application, newest first.
        groups: dict[str, list] = {}
        order: list[str] = []
        for notif in reversed(items):
            app = notif.app_name or "Notifications"
            if app not in groups:
                groups[app] = []
                order.append(app)
            groups[app].append(notif)
            if not getattr(notif, "_cc_panel_connected", False):
                notif._cc_panel_connected = True
                notif.connect("closed", lambda *a: self.refresh())
                notif.connect("dismissed", lambda *a: self.refresh())
        for app in order:
            group = groups[app]
            if len(group) == 1:
                self._list.append(_CcNotifRow(group[0]))
            else:
                self._list.append(self._group_header(app, group))
        self._empty.set_visible(len(items) == 0)
        self._count_label.set_label(
            f"{len(items)} notification{'s' if len(items) != 1 else ''}")
        self._clear_btn.set_sensitive(len(items) > 0)
        self._sync_silent()

    def _group_header(self, app, group):
        latest = group[0]
        chevron = widgets.Label(label="expand_more", css_classes=["m3-icon", "cc-notif-chevron"], valign="center")
        badge = widgets.Label(label=str(len(group)), css_classes=["cc-notif-count-badge"], valign="center")
        header_row = widgets.Box(spacing=8, hexpand=True, child=[
            widgets.Icon(image=latest.icon or "dialog-information-symbolic",
                         pixel_size=18, halign="start", valign="center",
                         css_classes=["cc-notif-icon"]),
            widgets.Label(label=app, css_classes=["cc-notif-app"], halign="start",
                          hexpand=True, ellipsize="end", valign="center", max_width_chars=40),
            badge, chevron,
        ])
        children = widgets.Box(vertical=True, spacing=2, visible=False,
                               css_classes=["cc-notif-group-children"],
                               child=[_CcNotifRow(n) for n in group])

        def _toggle(*_):
            visible = not children.get_visible()
            children.set_visible(visible)
            chevron.set_label("expand_less" if visible else "expand_more")

        btn = widgets.Button(
            child=header_row, css_classes=["unset", "cc-notif-group"],
            hexpand=True, halign="fill",
            tooltip_text=f"{len(group)} notifications from {app}",
            on_click=_toggle)
        return widgets.Box(vertical=True, spacing=0, hexpand=True, halign="fill", child=[btn, children])


# ---------------------------------------------------------------------------
# Audio tab
# ---------------------------------------------------------------------------

class CcAudioTab(widgets.Box):
    def __init__(self, **kwargs):
        super().__init__(
            vertical=True, spacing=0, hexpand=True, halign="fill", vexpand=True,
            css_classes=["cc-audio-tab"], **kwargs)
        from ignis.services.audio import AudioService
        from ignis.window_manager import WindowManager
        self._audio = AudioService.get_default()
        self._wm = WindowManager.get_default()

        # Content scrolls internally so a tall audio tab can never push
        # the calendar (below the tab area) off the bottom of the panel.
        inner = widgets.Box(vertical=True, spacing=8, hexpand=True, halign="fill")
        self._scroll = widgets.Scroll(
            child=inner, vexpand=True, hexpand=True, halign="fill",
            hscrollbar_policy="never", vscrollbar_policy="automatic")
        self._scroll.set_size_request(-1, 120)
        self.append(self._scroll)

        # Output
        inner.append(widgets.Label(label="Output", css_classes=["cc-list-title"], halign="start"))
        self._out_name = widgets.Label(label="", css_classes=["cc-device-name"],
                                       halign="start", hexpand=True, ellipsize="end", max_width_chars=40)
        self._out_mute = Button.button(
            icon="volume_up", size="xs", type="tonal", css_classes=["cc-audio-mute"],
            tooltip_text="Mute output", on_click=lambda *_: self._toggle_mute(self._audio.speaker))
        inner.append(widgets.Box(spacing=8, hexpand=True, child=[self._out_name, self._out_mute]))
        self._out_scale = widgets.Scale(min=0, max=100, step=1.0, hexpand=True,
                                        on_change=lambda s: self._on_scale(s, self._audio.speaker))
        inner.append(widgets.Box(css_classes=["cc-slider"], hexpand=True, child=[self._out_scale]))

        self._out_selector_label = widgets.Label(
            label="Output device", css_classes=["cc-list-title"], halign="start", visible=False)
        self._out_selector = widgets.DropDown(
            model=Gtk.StringList.new([]), hexpand=True, visible=False)
        inner.append(self._out_selector_label)
        inner.append(self._out_selector)
        try:
            self._out_selector.connect("notify::selected", self._on_output_selected)
        except Exception:
            pass

        # Input
        inner.append(widgets.Label(label="Input", css_classes=["cc-list-title"], halign="start"))
        self._in_name = widgets.Label(label="", css_classes=["cc-device-name"],
                                      halign="start", hexpand=True, ellipsize="end", max_width_chars=40)
        self._in_mute = Button.button(
            icon="mic", size="xs", type="tonal", css_classes=["cc-audio-mute"],
            tooltip_text="Mute microphone", on_click=lambda *_: self._toggle_mute(self._audio.microphone))
        inner.append(widgets.Box(spacing=8, hexpand=True, child=[self._in_name, self._in_mute]))
        self._in_scale = widgets.Scale(min=0, max=100, step=1.0, hexpand=True,
                                       on_change=lambda s: self._on_scale(s, self._audio.microphone))
        inner.append(widgets.Box(css_classes=["cc-slider"], hexpand=True, child=[self._in_scale]))
        self._in_empty = widgets.Label(
            label="No microphone available.", css_classes=["cc-empty"], halign="start", visible=False)
        inner.append(self._in_empty)

        # Per-application streams
        inner.append(widgets.Label(label="App audio", css_classes=["cc-list-title"], halign="start"))
        self._apps_box = widgets.Box(vertical=True, spacing=4, hexpand=True, halign="fill")
        self._apps_empty = widgets.Label(
            label="No app audio playing.", css_classes=["cc-empty"], halign="start")
        inner.append(self._apps_box)
        inner.append(self._apps_empty)

        # Live sync
        try:
            spk = self._audio.speaker
            if spk is not None:
                spk.connect("notify::volume", lambda *_: self._sync_output())
                spk.connect("notify::is-muted", lambda *_: self._sync_output())
                spk.connect("notify::description", lambda *_: self._sync_output())
                spk.connect("notify::name", lambda *_: self._sync_output())
        except Exception:
            pass
        try:
            mic = self._audio.microphone
            if mic is not None:
                mic.connect("notify::volume", lambda *_: self._sync_input())
                mic.connect("notify::is-muted", lambda *_: self._sync_input())
                mic.connect("notify::description", lambda *_: self._sync_input())
                mic.connect("notify::name", lambda *_: self._sync_input())
        except Exception:
            pass
        for signal, cb in (("app-added", lambda *_: self._rebuild_apps()),
                           ("speaker-added", lambda *_: self._sync_output_devices()),
                           ("microphone-added", lambda *_: self._sync_input())):
            try:
                self._audio.connect(signal, cb)
            except Exception:
                pass
        self.refresh()

    # -- helpers -----------------------------------------------------------------
    def _suppress_osd(self):
        try:
            self._wm.suppress_osd = True
            asyncio.get_running_loop().create_task(self._unsuppress())
        except Exception:
            pass

    async def _unsuppress(self):
        await asyncio.sleep(0.1)
        try:
            self._wm.suppress_osd = False
        except Exception:
            pass

    def _on_scale(self, slider, stream):
        if stream is None:
            return
        self._suppress_osd()
        try:
            stream.volume = slider.get_value()
        except Exception:
            pass

    def _toggle_mute(self, stream):
        if stream is None:
            return
        try:
            stream.is_muted = not bool(stream.is_muted)
        except Exception:
            pass
        self.refresh()

    def _mic_present(self):
        mic = self._audio.microphone
        if mic is None:
            return False
        try:
            return bool(mic.name or mic.description or (mic.volume is not None and mic.volume >= 0))
        except Exception:
            return False

    def _sync_output(self):
        spk = self._audio.speaker
        if spk is None:
            self._out_name.set_label("No output device")
            self._out_scale.set_sensitive(False)
            self._out_mute.set_sensitive(False)
            return
        self._out_scale.set_sensitive(True)
        self._out_mute.set_sensitive(True)
        self._out_name.set_label(spk.description or spk.name or "Output")
        try:
            self._out_mute.set_icon("volume_off" if spk.is_muted else "volume_up")
        except Exception:
            pass
        if spk.is_muted:
            self._out_mute.add_css_class("active")
            self._out_scale.set_value(0)
        else:
            self._out_mute.remove_css_class("active")
            self._out_scale.set_value(max(0.0, float(spk.volume or 0)))
        self._sync_output_devices()

    def _sync_output_devices(self):
        try:
            speakers = list(self._audio.speakers or [])
        except Exception:
            speakers = []
        self._speakers = speakers
        show = len(speakers) > 1
        self._out_selector.set_visible(show)
        self._out_selector_label.set_visible(show)
        if not show:
            return
        names = [(s.description or s.name or "Output") for s in speakers]
        if getattr(self, "_out_selector_names", None) == names:
            return
        self._out_selector_names = names
        current = self._audio.speaker
        idx = 0
        for i, s in enumerate(speakers):
            if current is not None and (s is current or (s.name and s.name == current.name)):
                idx = i
                break
        model = Gtk.StringList.new(names)
        self._out_selector.set_model(model)
        self._out_selector.set_selected(idx)

    def _on_output_selected(self, *_):
        speakers = getattr(self, "_speakers", [])
        idx = self._out_selector.get_selected()
        if idx < 0 or idx >= len(speakers):
            return
        stream = speakers[idx]
        try:
            control = self._audio.control
            sink = getattr(stream, "stream", None)
            if sink is not None and hasattr(control, "set_default_sink"):
                control.set_default_sink(sink)
        except Exception:
            pass

    def _sync_input(self):
        present = self._mic_present()
        self._in_empty.set_visible(not present)
        self._in_scale.set_visible(present)
        self._in_mute.set_visible(present)
        if not present:
            self._in_name.set_label("")
            return
        mic = self._audio.microphone
        self._in_name.set_label(mic.description or mic.name or "Microphone")
        try:
            self._in_mute.set_icon("mic_off" if mic.is_muted else "mic")
        except Exception:
            pass
        if mic.is_muted:
            self._in_mute.add_css_class("active")
            self._in_scale.set_value(0)
        else:
            self._in_mute.remove_css_class("active")
            self._in_scale.set_value(max(0.0, float(mic.volume or 0)))

    def _rebuild_apps(self):
        for child in _kids(self._apps_box):
            self._apps_box.remove(child)
        try:
            apps = list(self._audio.apps or [])
        except Exception:
            apps = []
        self._apps_empty.set_visible(len(apps) == 0)
        for app in apps:
            name = app.description or app.name or app.application_id or "App"
            scale = widgets.Scale(
                min=0, max=100, step=1.0, hexpand=True,
                value=0 if app.is_muted else max(0.0, float(app.volume or 0)),
                on_change=lambda s, a=app: self._on_scale(s, a))
            mute = Button.button(
                icon="volume_off" if app.is_muted else "volume_up", size="xs", type="text",
                tooltip_text="Mute app",
                on_click=lambda _b, a=app: self._toggle_mute(a))
            row = widgets.Box(spacing=8, hexpand=True, child=[
                widgets.Icon(image=getattr(app, "icon_name", "") or "dialog-information-symbolic",
                             pixel_size=16, valign="center", css_classes=["cc-notif-icon"]),
                widgets.Label(label=name, css_classes=["cc-device-name"], halign="start",
                              ellipsize="end", valign="center", max_width_chars=24),
                widgets.Box(css_classes=["cc-slider"], hexpand=True, child=[scale]), mute,
            ])
            self._apps_box.append(widgets.Box(css_classes=["cc-device-row"], child=[row]))

    def refresh(self):
        self._sync_output()
        self._sync_input()
        self._rebuild_apps()
