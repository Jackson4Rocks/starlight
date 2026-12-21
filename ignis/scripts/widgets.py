"""Starlight desktop widgets.

Widgets live on the real desktop in their own bottom-layer LayerShell
windows anchored top-left and positioned with layer-shell margins.
They can be added from Remix, moved/resized in widget edit mode
(Gtk.GestureDrag), snapped to a grid, clamped inside their monitor,
kept collision-free, and every instance (type, monitor, position, size,
options) is persisted to ~/.config/ignis/widgets/layout.json.
"""

import asyncio
import glob
import json
import os
import shutil
import subprocess
import threading
import time
from gi.repository import GLib, Gtk, Gdk
from ignis import widgets, utils
from ignis.window_manager import WindowManager
from user_settings import user_settings

window_manager = WindowManager.get_default()

WIDGET_CONFIG_DIR = os.path.expanduser("~/.config/ignis/widgets")
WIDGET_CONFIG_FILE = os.path.join(WIDGET_CONFIG_DIR, "layout.json")
WEATHER_CACHE = os.path.expanduser("~/.cache/starlight/weather.txt")


def _grid() -> int:
    try:
        return max(4, int(user_settings.remix.desktop_widgets.grid_size or 20))
    except Exception:
        return 20


def _snap_enabled() -> bool:
    try:
        return bool(user_settings.remix.desktop_widgets.snap_to_grid)
    except Exception:
        return True


def _position_locked() -> bool:
    try:
        return bool(user_settings.remix.desktop_widgets.position_locked)
    except Exception:
        return False


def get_monitor_geometry(monitor: int = 0) -> dict:
    try:
        display = Gdk.Display.get_default()
        if display:
            mon = display.get_monitor(monitor) or display.get_monitor(0)
            if mon:
                g = mon.get_geometry()
                return {"x": g.x, "y": g.y, "width": g.width, "height": g.height}
    except Exception:
        pass
    return {"x": 0, "y": 0, "width": 1920, "height": 1080}


def get_n_monitors() -> int:
    try:
        display = Gdk.Display.get_default()
        if display:
            return display.get_n_monitors()
    except Exception:
        pass
    return 1


# backwards-compatible name used elsewhere
def get_monitor_workarea(monitor: int = 0) -> dict:
    return get_monitor_geometry(monitor)


def snap_to_grid(value: int, grid_size: int | None = None) -> int:
    grid_size = grid_size or _grid()
    return int(round(value / grid_size) * grid_size)


def rectangles_overlap(r1: dict, r2: dict) -> bool:
    return not (
        r1["x"] + r1["width"] <= r2["x"]
        or r2["x"] + r2["width"] <= r1["x"]
        or r1["y"] + r1["height"] <= r2["y"]
        or r2["y"] + r2["height"] <= r1["y"]
    )


def _rect_of(config: dict) -> dict:
    pos = config.get("position", {"x": 0, "y": 0})
    size = config.get("size", {"width": 200, "height": 100})
    return {"x": pos["x"], "y": pos["y"], "width": size["width"], "height": size["height"]}


def check_collision(rect: dict, widgets_list: list, exclude_id: str = None) -> bool:
    for other in widgets_list:
        if getattr(other, "widget_id", None) == exclude_id:
            continue
        if rectangles_overlap(rect, _rect_of(other.config)):
            return True
    return False


def clamp_to_monitor(rect: dict, monitor: int = 0) -> dict:
    geo = get_monitor_geometry(monitor)
    x = max(geo["x"], min(rect["x"], geo["x"] + max(0, geo["width"] - rect["width"])))
    y = max(geo["y"], min(rect["y"], geo["y"] + max(0, geo["height"] - rect["height"])))
    return {"x": int(x), "y": int(y), "width": rect["width"], "height": rect["height"]}


def find_free_position(size: dict, monitor: int = 0, existing_widgets: list = None) -> dict:
    existing_widgets = existing_widgets or []
    geo = get_monitor_geometry(monitor)
    step = 20
    try:
        spacing = int(user_settings.remix.desktop_widgets.spacing or 12)
    except Exception:
        spacing = 12
    inset_x = geo["x"] + max(24, spacing * 2)
    inset_y = geo["y"] + 56 + spacing
    max_x = geo["x"] + geo["width"] - size["width"]
    max_y = geo["y"] + geo["height"] - size["height"]
    # scan from a sensible margin, preferring top-left area below the bar
    y = inset_y
    while y <= max_y:
        x = inset_x
        while x <= max_x:
            rect = {"x": x, "y": y, "width": size["width"], "height": size["height"]}
            if not check_collision(rect, existing_widgets):
                return {"x": x, "y": y}
            x += step * 4
        y += step * 4
    clamped = clamp_to_monitor(
        {"x": inset_x, "y": inset_y, "width": size["width"], "height": size["height"]}, monitor)
    return {"x": clamped["x"], "y": clamped["y"]}


# ---------------------------------------------------------------------------
# Shared system stats (no psutil dependency; read /proc directly)
# ---------------------------------------------------------------------------

class SystemStats:
    """One shared /proc reader; every widget subscribes to its cache."""

    _cache: dict = {}
    _cpu_last: tuple | None = None

    @classmethod
    def read(cls) -> dict:
        data: dict = {"cpu": 0.0, "ram": 0.0, "disk": 0.0, "net_up": 0.0, "net_down": 0.0}
        try:
            with open("/proc/stat") as f:
                parts = f.readline().split()
            values = [int(v) for v in parts[1:]]
            total = sum(values)
            idle = values[3] + (values[4] if len(values) > 4 else 0)
            if cls._cpu_last is not None:
                dt = total - cls._cpu_last[0]
                di = idle - cls._cpu_last[1]
                if dt > 0:
                    data["cpu"] = max(0.0, min(100.0, (1 - di / dt) * 100))
            cls._cpu_last = (total, idle)
        except (OSError, ValueError, IndexError):
            pass
        try:
            mem_total = mem_avail = 0
            with open("/proc/meminfo") as f:
                for line in f:
                    if line.startswith("MemTotal:"):
                        mem_total = int(line.split()[1])
                    elif line.startswith("MemAvailable:"):
                        mem_avail = int(line.split()[1])
            if mem_total:
                data["ram"] = (1 - mem_avail / mem_total) * 100
        except (OSError, ValueError, IndexError):
            pass
        try:
            data["disk"] = shutil.disk_usage("/").percent
        except OSError:
            pass
        try:
            sent = recv = 0
            with open("/proc/net/dev") as f:
                for line in f.readlines()[2:]:
                    fields = line.split()
                    if fields and fields[0].rstrip(":") != "lo":
                        recv += int(fields[1])
                        sent += int(fields[9])
            now = time.time()
            last = cls._cache.get("_net_last")
            if last is not None:
                dt = max(now - last[0], 0.001)
                data["net_up"] = max(0.0, (sent - last[1]) / dt / 1024)
                data["net_down"] = max(0.0, (recv - last[2]) / dt / 1024)
            cls._cache["_net_last"] = (now, sent, recv)
        except (OSError, ValueError, IndexError):
            pass
        try:
            bats = glob.glob("/sys/class/power_supply/BAT*/capacity")
            if bats:
                with open(bats[0]) as f:
                    data["battery"] = int(f.read().strip())
        except (OSError, ValueError):
            pass
        cls._cache.update(data)
        return data


# ---------------------------------------------------------------------------
# Widget base with real drag / resize
# ---------------------------------------------------------------------------

class WidgetBase(widgets.Box):
    """Root box of a desktop widget. The owning WidgetManager sets
    `manager` so drag/resize can move the layer-shell window."""

    def __init__(self, widget_id: str, widget_type: str, **kwargs):
        super().__init__(vertical=True, spacing=6, **kwargs)
        self.widget_id = widget_id
        self.widget_type = widget_type
        self.config: dict = {}
        self.manager = None
        self.edit_mode = False
        self._drag = None
        self._resize_handle = None
        self._handle = None
        self._build_widget()

    def _build_widget(self):
        pass

    def load_config(self, config: dict):
        self.config = config
        self._apply_config()

    def _apply_config(self):
        pass

    def get_config(self) -> dict:
        return {
            "widget_id": self.widget_id,
            "widget_type": self.widget_type,
            "monitor": self.config.get("monitor", 0),
            "position": self.config.get("position", {"x": 0, "y": 0}),
            "size": self.config.get("size", {"width": 200, "height": 100}),
            "options": self.config.get("options", {}),
        }

    def set_edit_mode(self, enabled: bool):
        self.edit_mode = enabled
        if enabled:
            self.add_css_class("widget-edit-mode")
            self._install_drag()
            self._add_resize_handle()
        else:
            self.remove_css_class("widget-edit-mode")
            self._remove_resize_handle()

    def _install_drag(self):
        if self._drag is not None:
            return
        drag = Gtk.GestureDrag()
        drag.set_propagation_phase(Gtk.PropagationPhase.CAPTURE)
        drag.connect("drag-begin", self._on_drag_begin)
        drag.connect("drag-update", self._on_drag_update)
        drag.connect("drag-end", self._on_drag_end)
        self.add_controller(drag)
        self._drag = drag

    def _on_drag_begin(self, gesture, start_x, start_y):
        if _position_locked() or self.manager is None:
            return
        self._drag_start_pos = dict(self.config.get("position", {"x": 0, "y": 0}))
        self._drag_start = (start_x, start_y)

    def _on_drag_update(self, gesture, offset_x, offset_y):
        if _position_locked() or self.manager is None or not hasattr(self, "_drag_start"):
            return
        pos = self.config.setdefault("position", {"x": 0, "y": 0})
        size = self.config.get("size", {"width": 200, "height": 100})
        nx = int(self._drag_start_pos["x"] + offset_x)
        ny = int(self._drag_start_pos["y"] + offset_y)
        if _snap_enabled():
            nx = snap_to_grid(nx)
            ny = snap_to_grid(ny)
        rect = clamp_to_monitor(
            {"x": nx, "y": ny, "width": size["width"], "height": size["height"]},
            self.config.get("monitor", 0))
        pos["x"], pos["y"] = rect["x"], rect["y"]
        self.manager.apply_geometry(self)

    def _on_drag_end(self, gesture, offset_x, offset_y):
        if self.manager is None:
            return
        pos = self.config.get("position", {"x": 0, "y": 0})
        size = self.config.get("size", {"width": 200, "height": 100})
        monitor = self.config.get("monitor", 0)
        rect = {"x": pos["x"], "y": pos["y"], "width": size["width"], "height": size["height"]}
        if check_collision(rect, list(self.manager.widgets.values()), exclude_id=self.widget_id):
            # revert to where the drag started rather than overlapping
            pos["x"], pos["y"] = self._drag_start_pos["x"], self._drag_start_pos["y"]
            self.manager.apply_geometry(self)
        else:
            self.manager.apply_geometry(self)
            self.manager.save_layout()
        self._drag_start = None

    def _add_resize_handle(self):
        if self._handle is not None:
            return
        handle = widgets.Label(
            label="drag_handle", css_classes=["m3-icon", "widget-resize-handle"],
            halign="end", valign="end")
        drag = Gtk.GestureDrag()
        drag.connect("drag-begin", self._on_resize_begin)
        drag.connect("drag-update", self._on_resize_update)
        drag.connect("drag-end", self._on_resize_end)
        handle.add_controller(drag)
        self._handle = handle
        self.append(handle)

    def _remove_resize_handle(self):
        if self._handle is not None:
            self.remove(self._handle)
            self._handle = None

    def _on_resize_begin(self, gesture, start_x, start_y):
        if _position_locked():
            return
        self._resize_start_size = dict(self.config.get("size", {"width": 200, "height": 100}))
        self._resize_start_pos = dict(self.config.get("position", {"x": 0, "y": 0}))

    def _on_resize_update(self, gesture, offset_x, offset_y):
        if _position_locked() or self.manager is None or not hasattr(self, "_resize_start_size"):
            return
        size = self.config.setdefault("size", {"width": 200, "height": 100})
        pos = self.config.setdefault("position", {"x": 0, "y": 0})
        nw = max(120, int(self._resize_start_size["width"] + offset_x))
        nh = max(80, int(self._resize_start_size["height"] + offset_y))
        if _snap_enabled():
            nw = snap_to_grid(nw)
            nh = snap_to_grid(nh)
        rect = clamp_to_monitor(
            {"x": pos["x"], "y": pos["y"], "width": nw, "height": nh},
            self.config.get("monitor", 0))
        size["width"], size["height"] = rect["width"], rect["height"]
        self.set_size_request(rect["width"], rect["height"])
        self.manager.apply_geometry(self)

    def _on_resize_end(self, gesture, offset_x, offset_y):
        if self.manager is not None:
            self.manager.apply_geometry(self)
            self.manager.save_layout()
        self._resize_start_size = None


# ---------------------------------------------------------------------------
# Concrete widgets
# ---------------------------------------------------------------------------

class ClockWidget(WidgetBase):
    def _build_widget(self):
        self.time_label = widgets.Label(label="--:--", css_classes=["clock-time"], halign="center")
        self.date_label = widgets.Label(label="", css_classes=["clock-date"], halign="center")
        self.append(self.time_label)
        self.append(self.date_label)
        self._update()
        GLib.timeout_add_seconds(1, lambda: (self._update(), True)[1])

    def _update(self):
        style = self.config.get("options", {}).get("style", "digital")
        now = time.localtime()
        if style == "analog":
            self.time_label.set_label(time.strftime("%I:%M", now))
            self.date_label.set_label(time.strftime("%A", now))
        elif style == "world":
            import datetime
            try:
                import zoneinfo
                tz_name = self.config.get("options", {}).get("timezone", "UTC")
                city = datetime.datetime.now(zoneinfo.ZoneInfo(tz_name))
                self.time_label.set_label(city.strftime("%H:%M"))
                self.date_label.set_label(tz_name.replace("_", " "))
            except Exception:
                self.time_label.set_label(time.strftime("%H:%M", now))
                self.date_label.set_label("UTC unavailable")
        elif style == "seconds":
            self.time_label.set_label(time.strftime("%H:%M:%S", now))
            self.date_label.set_label(time.strftime("%A, %B %d", now))
        else:
            self.time_label.set_label(time.strftime("%H:%M", now))
            self.date_label.set_label(time.strftime("%A, %B %d", now))


class CountdownWidget(WidgetBase):
    def _build_widget(self):
        self.title_label = widgets.Label(label="Countdown", css_classes=["countdown-title"], halign="center")
        self.time_label = widgets.Label(label="No date set", css_classes=["countdown-time"], halign="center")
        self.date_label = widgets.Label(label="", css_classes=["countdown-date"], halign="center")
        self.append(self.title_label)
        self.append(self.time_label)
        self.append(self.date_label)
        self._update()
        GLib.timeout_add_seconds(30, lambda: (self._update(), True)[1])

    def _apply_config(self):
        opts = self.config.get("options", {})
        self.title_label.set_label(opts.get("title", "Countdown"))
        self._update()

    def _target(self):
        import datetime

        opts = self.config.get("options", {})
        raw = (opts.get("target_date") or "").strip()
        if not raw:
            return None
        try:
            target = datetime.datetime.fromisoformat(raw)
        except ValueError:
            return None
        now = datetime.datetime.now()
        if target <= now and opts.get("recurring"):
            # yearly recurrence: roll to next occurrence
            try:
                target = target.replace(year=now.year)
            except ValueError:
                target = target.replace(year=now.year, day=28)
            if target <= now:
                try:
                    target = target.replace(year=now.year + 1)
                except ValueError:
                    target = target.replace(year=now.year + 1, day=28)
        return target

    def _update(self):
        import datetime

        target = self._target()
        if target is None:
            self.time_label.set_label("No date set")
            self.date_label.set_label("Set a date in Remix › Desktop Widgets")
            return
        self.date_label.set_label(target.strftime("%A, %B %d, %Y"))
        diff = target - datetime.datetime.now()
        if diff.total_seconds() <= 0:
            self.time_label.set_label("Event reached!")
            return
        days = diff.days
        hours, rem = divmod(diff.seconds, 3600)
        minutes, secs = divmod(rem, 60)
        if days > 0:
            self.time_label.set_label(f"{days}d {hours:02d}h {minutes:02d}m")
        elif hours > 0:
            self.time_label.set_label(f"{hours}h {minutes:02d}m {secs:02d}s")
        else:
            self.time_label.set_label(f"{minutes}m {secs:02d}s")


class MusicWidget(WidgetBase):
    def _build_widget(self):
        self.art = widgets.Picture(
            css_classes=["music-art"], width_request=96, height_request=96, content_fit="cover")
        self.title_label = widgets.Label(label="No music playing", css_classes=["music-title"],
                                         halign="center", ellipsize="end", max_width_chars=28)
        self.artist_label = widgets.Label(label="", css_classes=["music-artist"],
                                          halign="center", ellipsize="end", max_width_chars=28)
        self.progress = widgets.Scale(min=0, max=100, value=0, hexpand=True, sensitive=False,
                                      css_classes=["music-progress"])
        self.status_label = widgets.Label(label="", css_classes=["music-status"], halign="center")
        controls = widgets.Box(vertical=False, spacing=6, halign="center", child=[
            widgets.Button(label="⏮", css_classes=["music-control-btn"], on_click=lambda *_: self._player_call("previous")),
            widgets.Button(label="⏯", css_classes=["music-control-btn", "play-pause"], on_click=lambda *_: self._player_call("play_pause")),
            widgets.Button(label="⏭", css_classes=["music-control-btn"], on_click=lambda *_: self._player_call("next")),
        ])
        self._controls = controls
        for w in (self.art, self.title_label, self.artist_label, self.progress, self.status_label, controls):
            self.append(w)
        self._mpris = None
        try:
            from ignis.services.mpris import MprisService
            self._mpris = MprisService.get_default()
            self._mpris.connect("player-added", lambda *_: self._update())
            self._mpris.connect("player-removed", lambda *_: self._update())
        except Exception:
            self._mpris = None
        self._update()
        GLib.timeout_add_seconds(2, lambda: (self._update(), True)[1])

    def _active_player(self):
        if not self._mpris or not self._mpris.players:
            return None
        for p in self._mpris.players:
            if p.playback_status == "Playing":
                return p
        return self._mpris.players[0]

    def _player_call(self, method):
        p = self._active_player()
        if p is None:
            return
        fn = getattr(p, method, None)
        if fn:
            fn()

    def _update(self):
        p = self._active_player()
        if p is None:
            self.title_label.set_label("No music playing")
            self.artist_label.set_label("")
            self.status_label.set_label("")
            return
        try:
            self.title_label.set_label(p.title or "Unknown title")
            self.artist_label.set_label(p.artist or "")
            self.status_label.set_label(f"{p.identity or ''} · {p.playback_status or ''}".strip(" ·"))
            if p.art_url:
                try:
                    self.art.image = p.art_url
                except Exception:
                    pass
            length = p.length or 0
            if length > 0:
                self.progress.set_value(min(100, max(0, p.position / length * 100)))
        except Exception:
            pass


class VisualizerWidget(WidgetBase):
    """Real audio spectrum via cava (raw ascii output). No fake animation:
    if cava is unavailable the widget says so instead of drawing noise."""

    def _build_widget(self):
        self.audio_data = [0.0] * 32
        self.mode = "bars"
        self.sensitivity = 1.0
        self.canvas = Gtk.DrawingArea()
        self.canvas.set_size_request(280, 90)
        self.canvas.set_hexpand(True)
        self.canvas.add_css_class("visualizer-canvas")
        self.canvas.set_draw_func(self._draw)
        self.note_label = widgets.Label(label="", css_classes=["visualizer-note"], halign="center")
        self.append(self.canvas)
        self.append(self.note_label)
        self._proc = None
        if shutil.which("cava"):
            threading.Thread(target=self._cava_reader, daemon=True).start()
        else:
            self.note_label.set_label("Install cava for a live audio visualizer")

    def _apply_config(self):
        opts = self.config.get("options", {})
        try:
            self.sensitivity = float(opts.get("sensitivity", user_settings.remix.visualizer.sensitivity))
        except Exception:
            self.sensitivity = 1.0
        self.mode = opts.get("mode") or user_settings.remix.visualizer.mode or "bars"

    def _cava_reader(self):
        cfg_path = os.path.expanduser("~/.cache/starlight/cava.conf")
        try:
            os.makedirs(os.path.dirname(cfg_path), exist_ok=True)
            with open(cfg_path, "w") as f:
                f.write("[general]\nframerate=30\nbars=32\n[output]\nmethod=raw\ntarget=/dev/stdout\ndata_format=ascii\nascii_max_range=100\n[input]\nmethod=pipewire\n")
        except OSError:
            pass
        try:
            self._proc = subprocess.Popen(
                ["cava", "-p", cfg_path], stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL, text=True)
            assert self._proc.stdout is not None
            for line in self._proc.stdout:
                parts = line.strip().split(";")
                values = []
                for p in parts:
                    try:
                        values.append(float(p) / 100.0)
                    except ValueError:
                        pass
                if values:
                    GLib.idle_add(self._set_data, values)
        except Exception:
            GLib.idle_add(lambda: self.note_label.set_label("cava failed to start"), None)

    def _set_data(self, values):
        self.audio_data = [max(0.0, min(1.0, v * self.sensitivity)) for v in values]
        self.canvas.queue_draw()
        return False

    def _draw(self, area, cr, width, height):
        import math

        data = self.audio_data or [0.0] * 32
        opts_mode = self.mode or "bars"
        if opts_mode == "wave":
            cr.move_to(0, height / 2)
            for i, v in enumerate(data):
                x = width * i / max(1, len(data) - 1)
                y = height / 2 - v * height * 0.45
                cr.line_to(x, y)
            cr.set_source_rgba(0.35, 0.8, 1.0, 0.95)
            cr.set_line_width(2)
            cr.stroke()
        elif opts_mode == "circular":
            cx, cy = width / 2, height / 2
            radius = min(width, height) / 2 - 12
            for i, v in enumerate(data):
                a = i / len(data) * 2 * math.pi - math.pi / 2
                r1 = radius * 0.55
                r2 = r1 + max(2.0, v * radius * 0.45)
                cr.move_to(cx + r1 * math.cos(a), cy + r1 * math.sin(a))
                cr.line_to(cx + r2 * math.cos(a), cy + r2 * math.sin(a))
                cr.set_source_rgba(0.35, 0.8, 1.0, 0.9)
                cr.set_line_width(2)
                cr.stroke()
        else:
            bw = width / len(data)
            for i, v in enumerate(data):
                bh = max(2.0, v * height)
                cr.rectangle(i * bw + 1, height - bh, max(1, bw - 3), bh)
                cr.set_source_rgba(0.35, 0.8, 1.0, 0.85)
                cr.fill()


class CalendarWidget(WidgetBase):
    def _build_widget(self):
        self.month_label = widgets.Label(label="", css_classes=["calendar-month"], halign="center")
        self.grid = widgets.Grid(css_classes=["calendar-grid"], row_spacing=2, column_spacing=2, halign="center")
        self.append(self.month_label)
        self.append(self.grid)
        self._update_calendar()
        GLib.timeout_add_seconds(60, lambda: (self._update_calendar(), True)[1])

    def _update_calendar(self):
        import calendar as calmod
        import datetime

        now = datetime.datetime.now()
        self.month_label.set_label(now.strftime("%B %Y"))
        while self.grid.get_first_child():
            self.grid.remove(self.grid.get_first_child())
        for i, day in enumerate(["Mo", "Tu", "We", "Th", "Fr", "Sa", "Su"]):
            self.grid.attach(widgets.Label(label=day, css_classes=["calendar-day-header"],
                                           halign="center", width_request=30), i, 0, 1, 1)
        for wi, week in enumerate(calmod.monthcalendar(now.year, now.month)):
            for di, day in enumerate(week):
                if day:
                    lbl = widgets.Label(
                        label=str(day), halign="center", width_request=30,
                        css_classes=["calendar-day"] + (["today"] if day == now.day else []))
                    self.grid.attach(lbl, di, wi + 1, 1, 1)


_WEATHER_CODES = {
    0: ("Clear", "wb_sunny"), 1: ("Mainly clear", "wb_sunny"), 2: ("Partly cloudy", "partly_cloudy_day"),
    3: ("Overcast", "cloud"), 45: ("Fog", "foggy"), 48: ("Fog", "foggy"),
    51: ("Drizzle", "rainy"), 53: ("Drizzle", "rainy"), 55: ("Drizzle", "rainy"),
    61: ("Rain", "rainy"), 63: ("Rain", "rainy"), 65: ("Heavy rain", "rainy"),
    71: ("Snow", "snowing"), 73: ("Snow", "snowing"), 75: ("Heavy snow", "snowing"),
    80: ("Showers", "rainy"), 81: ("Showers", "rainy"), 82: ("Violent showers", "thunderstorm"),
    95: ("Thunderstorm", "thunderstorm"), 96: ("Thunderstorm", "thunderstorm"), 99: ("Thunderstorm", "thunderstorm"),
}


class WeatherWidget(WidgetBase):
    def _build_widget(self):
        self.icon_label = widgets.Label(label="cloud", css_classes=["m3-icon", "weather-icon"],
                                        halign="center", font_size=40)
        self.temp_label = widgets.Label(label="--°C", css_classes=["weather-temp"], halign="center")
        self.desc_label = widgets.Label(label="Fetching weather…", css_classes=["weather-desc"], halign="center")
        self.details_label = widgets.Label(label="", css_classes=["weather-details"], halign="center")
        for w in (self.icon_label, self.temp_label, self.desc_label, self.details_label):
            self.append(w)
        self.location = "auto"
        self._fetch()
        GLib.timeout_add_seconds(1800, lambda: (self._fetch(), True)[1])

    def _apply_config(self):
        self.location = self.config.get("options", {}).get("location", "auto") or "auto"
        self._fetch()

    def _fetch(self):
        utils.ThreadTask(self._fetch_sync, self._apply_weather).run()

    def _fetch_sync(self) -> dict:
        import urllib.request
        import urllib.parse

        location = self.location
        city = ""
        lat = lon = None
        try:
            if location and location != "auto":
                url = "https://geocoding-api.open-meteo.com/v1/search?name=" + \
                    urllib.parse.quote(location) + "&count=1&language=en&format=json"
                with urllib.request.urlopen(url, timeout=8) as resp:
                    data = json.load(resp)
                if data.get("results"):
                    r = data["results"][0]
                    lat, lon, city = r["latitude"], r["longitude"], r.get("name", location)
            else:
                with urllib.request.urlopen("http://ip-api.com/json/", timeout=8) as resp:
                    geo = json.load(resp)
                lat, lon, city = geo.get("lat"), geo.get("lon"), geo.get("city", "")
            if lat is None or lon is None:
                return {"ok": False, "error": "Location unavailable"}
            url = (f"https://api.open-meteo.com/v1/forecast?latitude={lat}&longitude={lon}"
                   "&current_weather=true&daily=temperature_2m_max,temperature_2m_min,weather_code&timezone=auto")
            with urllib.request.urlopen(url, timeout=8) as resp:
                data = json.load(resp)
            current = data.get("current_weather", {})
            daily = data.get("daily", {})
            return {
                "ok": True,
                "temp": current.get("temperature"),
                "code": current.get("weather_code", current.get("weathercode", 0)),
                "high": (daily.get("temperature_2m_max") or [None])[0],
                "low": (daily.get("temperature_2m_min") or [None])[0],
                "city": city,
            }
        except Exception as e:
            return {"ok": False, "error": str(e)[:80]}

    def _apply_weather(self, result):
        if not result or not result.get("ok"):
            self.desc_label.set_label("Weather unavailable")
            self.temp_label.set_label("--°C")
            return
        desc, icon = _WEATHER_CODES.get(result["code"], ("Unknown", "cloud"))
        temp = result.get("temp")
        self.icon_label.set_label(icon)
        self.temp_label.set_label(f"{temp:.0f}°C" if temp is not None else "--°C")
        self.desc_label.set_label(f"{desc} · {result.get('city', '')}".strip(" ·"))
        high, low = result.get("high"), result.get("low")
        self.details_label.set_label(
            f"H {high:.0f}°  L {low:.0f}°" if high is not None and low is not None else "")
        try:
            os.makedirs(os.path.dirname(WEATHER_CACHE), exist_ok=True)
            with open(WEATHER_CACHE, "w") as f:
                f.write(f"{temp:.0f}°C · {desc} · {result.get('city', '')}".strip(" ·"))
        except OSError:
            pass


class SystemWidget(WidgetBase):
    def _build_widget(self):
        self.cpu_label = widgets.Label(label="CPU 0%", css_classes=["system-line"], halign="start")
        self.ram_label = widgets.Label(label="RAM 0%", css_classes=["system-line"], halign="start")
        self.disk_label = widgets.Label(label="Disk 0%", css_classes=["system-line"], halign="start")
        self.net_label = widgets.Label(label="", css_classes=["system-line"], halign="start")
        self.bat_label = widgets.Label(label="", css_classes=["system-line"], halign="start")
        for w in (self.cpu_label, self.ram_label, self.disk_label, self.net_label, self.bat_label):
            self.append(w)
        self._update()
        GLib.timeout_add_seconds(2, lambda: (self._update(), True)[1])

    def _update(self):
        opts = self.config.get("options", {})
        stats = SystemStats.read()
        self.cpu_label.set_visible(opts.get("show_cpu", True))
        self.ram_label.set_visible(opts.get("show_ram", True))
        self.disk_label.set_visible(opts.get("show_disk", True))
        self.net_label.set_visible(opts.get("show_net", True))
        self.cpu_label.set_label(f"CPU {stats['cpu']:.0f}%")
        self.ram_label.set_label(f"RAM {stats['ram']:.0f}%")
        self.disk_label.set_label(f"Disk {stats['disk']:.0f}%")
        self.net_label.set_label(f"↓ {stats['net_down']:.0f} KB/s   ↑ {stats['net_up']:.0f} KB/s")
        if "battery" in stats:
            self.bat_label.set_visible(True)
            self.bat_label.set_label(f"Battery {stats['battery']}%")
        else:
            self.bat_label.set_visible(False)


class NotesWidget(WidgetBase):
    def _build_widget(self):
        self.title = widgets.Label(label="Notes", css_classes=["notes-title"], halign="start")
        self.entry = widgets.Entry(
            placeholder_text="Type a reminder…", hexpand=True,
            css_classes=["notes-entry"])
        self.entry.connect("changed", self._on_changed)
        self.body = widgets.Label(label="", css_classes=["notes-body"], halign="start", wrap=True)
        self.append(self.title)
        self.append(self.body)
        self.append(self.entry)
        self._save_source = None

    def _apply_config(self):
        opts = self.config.get("options", {})
        self.title.set_label(opts.get("title", "Notes"))
        self.body.set_label(opts.get("text", ""))

    def _on_changed(self, entry):
        if self._save_source:
            GLib.source_remove(self._save_source)
        def save():
            self.config.setdefault("options", {})["text"] = entry.get_text()
            self.body.set_label(entry.get_text())
            if self.manager:
                self.manager.save_layout()
            return False
        self._save_source = GLib.timeout_add(600, save)


class TimerDesktopWidget(WidgetBase):
    def _build_widget(self):
        from .timers import TimerWidget

        self.append(TimerWidget())


WIDGET_TYPES = {
    "clock": {"name": "Clock", "class": ClockWidget, "category": "Clock",
              "description": "Digital clock with date — styles: digital, seconds, world",
              "default_size": {"width": 230, "height": 110}},
    "countdown": {"name": "Countdown to Day", "class": CountdownWidget, "category": "Calendar",
                  "description": "Days/hours/minutes until a target date (optional yearly recurrence)",
                  "default_size": {"width": 260, "height": 130}},
    "calendar": {"name": "Calendar", "class": CalendarWidget, "category": "Calendar",
                 "description": "Current month with today highlighted",
                 "default_size": {"width": 260, "height": 220}},
    "notes": {"name": "Notes", "class": NotesWidget, "category": "Productivity",
              "description": "A persistent desktop note",
              "default_size": {"width": 250, "height": 130}},
    "timer": {"name": "Timer", "class": TimerDesktopWidget, "category": "Productivity",
              "description": "Countdown timer with presets",
              "default_size": {"width": 280, "height": 190}},
    "music": {"name": "Music", "class": MusicWidget, "category": "Music",
              "description": "Now playing with album art and transport controls",
              "default_size": {"width": 280, "height": 260}},
    "visualizer": {"name": "Music Visualizer", "class": VisualizerWidget, "category": "Music",
                   "description": "Live spectrum from cava (bars, wave or circular)",
                   "default_size": {"width": 300, "height": 140}},
    "weather": {"name": "Weather", "class": WeatherWidget, "category": "Weather",
                "description": "Current conditions for auto-detected or chosen location",
                "default_size": {"width": 220, "height": 190}},
    "system": {"name": "System Monitor", "class": SystemWidget, "category": "System",
               "description": "CPU, RAM, disk, network and battery",
               "default_size": {"width": 230, "height": 170}},
}


class WidgetManager:
    def __init__(self):
        self.widgets: dict[str, WidgetBase] = {}
        self.widget_windows: dict[str, widgets.Window] = {}
        self.edit_mode = False
        self._counter = 0
        self._load_layout()

    # -- persistence --------------------------------------------------------
    def _load_layout(self):
        os.makedirs(WIDGET_CONFIG_DIR, exist_ok=True)
        try:
            with open(WIDGET_CONFIG_FILE) as f:
                data = json.load(f)
        except (OSError, json.JSONDecodeError):
            return
        for entry in data.get("widgets", []):
            self._create_from_config(entry)

    def save_layout(self):
        data = {"widgets": [w.get_config() for w in self.widgets.values()]}
        try:
            os.makedirs(WIDGET_CONFIG_DIR, exist_ok=True)
            tmp = WIDGET_CONFIG_FILE + ".tmp"
            with open(tmp, "w") as f:
                json.dump(data, f, indent=2)
            os.replace(tmp, WIDGET_CONFIG_FILE)
        except OSError as e:
            print(f"[starlight-widgets] save failed: {e}", flush=True)

    # backwards-compatible alias
    _save_layout = save_layout

    # -- geometry -------------------------------------------------------------
    def apply_geometry(self, widget: WidgetBase):
        """Apply a widget's config position/size to its layer-shell window."""
        window = self.widget_windows.get(widget.widget_id)
        if window is None:
            return
        pos = widget.config.get("position", {"x": 0, "y": 0})
        monitor = widget.config.get("monitor", 0)
        try:
            window.monitor = monitor
        except Exception:
            pass
        window.margin_left = int(pos["x"])
        window.margin_top = int(pos["y"])

    def _make_window(self, widget: WidgetBase):
        size = widget.config.get("size", {"width": 200, "height": 100})
        window = widgets.Window(
            namespace=f"desktop-widget-{widget.widget_id}",
            monitor=widget.config.get("monitor", 0),
            layer="bottom",
            anchor=["top", "left"],
            exclusivity="none",
            visible=True,
            margin_left=int(widget.config.get("position", {}).get("x", 0)),
            margin_top=int(widget.config.get("position", {}).get("y", 0)),
            kb_mode="none",
            child=widget,
        )
        widget.manager = self
        widget.set_size_request(size["width"], size["height"])
        if self.edit_mode:
            widget.set_edit_mode(True)
        return window

    def _create_from_config(self, config: dict):
        wtype = config.get("widget_type")
        if wtype not in WIDGET_TYPES:
            return None
        widget_id = config.get("widget_id") or f"{wtype}_{int(time.time())}"
        monitor = config.get("monitor", 0)
        if monitor >= get_n_monitors():
            monitor = 0
        size = config.get("size", WIDGET_TYPES[wtype]["default_size"])
        pos = config.get("position", {"x": 100, "y": 100})
        rect = clamp_to_monitor(
            {"x": pos.get("x", 100), "y": pos.get("y", 100),
             "width": size["width"], "height": size["height"]}, monitor)
        config = {
            **config,
            "widget_id": widget_id,
            "monitor": monitor,
            "position": {"x": rect["x"], "y": rect["y"]},
            "size": {"width": rect["width"], "height": rect["height"]},
            "options": config.get("options", {}),
        }
        widget = WIDGET_TYPES[wtype]["class"](widget_id, wtype)
        widget.load_config(config)
        window = self._make_window(widget)
        self.widgets[widget_id] = widget
        self.widget_windows[widget_id] = window
        return widget_id

    def create_widget(self, widget_type: str, monitor: int = 0, x: int = None, y: int = None, options: dict = None):
        if widget_type not in WIDGET_TYPES:
            return None
        if monitor >= get_n_monitors():
            monitor = 0
        self._counter += 1
        widget_id = f"{widget_type}_{int(time.time())}_{self._counter}"
        size = dict(WIDGET_TYPES[widget_type]["default_size"])
        if x is None or y is None:
            pos = find_free_position(size, monitor, list(self.widgets.values()))
        else:
            pos = {"x": snap_to_grid(x) if _snap_enabled() else x,
                   "y": snap_to_grid(y) if _snap_enabled() else y}
            rect = clamp_to_monitor({"x": pos["x"], "y": pos["y"],
                                     "width": size["width"], "height": size["height"]}, monitor)
            pos = {"x": rect["x"], "y": rect["y"]}
            if check_collision({**pos, **size}, list(self.widgets.values())):
                pos = find_free_position(size, monitor, list(self.widgets.values()))
        defaults = {
            "clock": {"style": "digital"},
            "countdown": {"title": "Countdown", "target_date": "", "recurring": False},
            "weather": {"location": "auto"},
            "notes": {"title": "Notes", "text": ""},
        }
        opts = {**defaults.get(widget_type, {}), **(options or {})}
        config = {
            "widget_id": widget_id,
            "widget_type": widget_type,
            "monitor": monitor,
            "position": pos,
            "size": size,
            "options": opts,
        }
        widget = WIDGET_TYPES[widget_type]["class"](widget_id, widget_type)
        widget.load_config(config)
        window = self._make_window(widget)
        self.widgets[widget_id] = widget
        self.widget_windows[widget_id] = window
        self.save_layout()
        return widget_id

    def remove_widget(self, widget_id: str):
        widget = self.widgets.pop(widget_id, None)
        window = self.widget_windows.pop(widget_id, None)
        if window is not None:
            try:
                window.visible = False
                window.destroy()
            except Exception:
                pass
        if widget is not None:
            self.save_layout()

    def update_widget_options(self, widget_id: str, options: dict):
        widget = self.widgets.get(widget_id)
        if widget is None:
            return False
        widget.config.setdefault("options", {}).update(options)
        widget._apply_config()
        self.save_layout()
        return True

    def set_edit_mode(self, enabled: bool):
        self.edit_mode = enabled
        if enabled and _position_locked():
            # locked positions: show the mode but drag/resize refuse to move
            pass
        for widget in self.widgets.values():
            widget.set_edit_mode(enabled)
        if not enabled:
            self.save_layout()

    def get_widget_list(self):
        return [
            {
                "id": w.widget_id,
                "type": w.widget_type,
                "name": WIDGET_TYPES.get(w.widget_type, {}).get("name", w.widget_type),
                "category": WIDGET_TYPES.get(w.widget_type, {}).get("category", "Other"),
                "description": WIDGET_TYPES.get(w.widget_type, {}).get("description", ""),
                "monitor": w.config.get("monitor", 0),
                "options": w.config.get("options", {}),
            }
            for w in self.widgets.values()
        ]

    def get_available_types(self):
        return WIDGET_TYPES


widget_manager = WidgetManager()
