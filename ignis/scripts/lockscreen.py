"""Starlight lock screen.

Security model: the actual session lock is performed by hyprlock, which
uses PAM authentication and the ext-session-lock Wayland protocol (it
works on both Hyprland and Niri).  Starlight never renders its own GTK
window as a fake lock screen and never leaves the session unlocked
behind an overlay.

`generate_hyprlock_config()` translates the Remix lock-screen settings
into a hyprlock configuration recreating the reference composition as
closely as hyprlock allows:

* a blurred, dimmed wallpaper background,
* a centred clock in the upper-middle of the screen (one of five
  presets; the analog faces are rendered to a PNG by Starlight and
  shown with hyprlock's `image` widget, refreshed while locked),
* a floating bottom bar: session/user/keyboard-layout label at the
  left, a pill-shaped password field in the centre (with an arrow
  glyph at its right edge; Enter submits), and power/restart/night
  glyphs at the right.

hyprlock has no clickable buttons, so the right-hand glyphs are visual
indicators only — power actions remain in Starlight's Power Menu
(Ctrl+Esc / Super+Esc by default) which is reachable again after
unlocking.  Password dots are uniform (hyprlock limitation).

Session locking on suspend/lid/idle is wired to logind
(PrepareForSleep) plus lid-state and logind idle-hint polling; see
`init_session_lock_hooks`.

The Gtk clocks in this module are used for the live Remix previews only;
they share their layout/typography with the generated hyprlock config.
"""

import getpass
import glob
import math
import os
import subprocess
import time

from gi.repository import GLib, Gio, Gtk, Pango
from ignis import widgets
from ignis.window_manager import WindowManager
from user_settings import user_settings

window_manager = WindowManager.get_default()

WEATHER_CACHE = os.path.expanduser("~/.cache/starlight/weather.txt")
HYPRLOCK_CONF = os.path.expanduser("~/.config/hypr/hyprlock.conf")
HYPR_COLORS_CONF = os.path.expanduser("~/.config/hypr/colors.conf")
CLOCK_IMAGE_PATH = os.path.expanduser("~/.cache/starlight/lock-clock.png")

# ---------------------------------------------------------------------------
# Clock presets
# ---------------------------------------------------------------------------

CLOCK_STYLES = {
    "expressive_analog": {
        "name": "Expressive Analog",
        "description": "Scalloped purple face, ticks, digital numerals and two hands",
        "preview_class": "preview-expressive-analog",
    },
    "pixel_digital": {
        "name": "Pixel Digital",
        "description": "Large stacked Pixel-style digital time",
        "preview_class": "preview-pixel-digital",
    },
    "minimal_analog": {
        "name": "Minimal Analog",
        "description": "Simple elegant analog face",
        "preview_class": "preview-minimal-analog",
    },
    "hybrid": {
        "name": "Hybrid",
        "description": "Analog face with digital time beneath",
        "preview_class": "preview-hybrid",
    },
    "minimal_digital": {
        "name": "Minimal Digital",
        "description": "Large typography, no decoration",
        "preview_class": "preview-minimal-digital",
    },
}

# Settings saved by older Starlight versions map onto the new presets.
LEGACY_STYLE_MAP = {
    "pixel_double": "expressive_analog",
    "pixel_minimal": "pixel_digital",
    "split": "pixel_digital",
    "analog": "minimal_analog",
    "lumen": "hybrid",
    "typographic": "minimal_digital",
    "minimalist": "minimal_digital",
    "information": "hybrid",
    "custom": "hybrid",
}

# Backwards-compatible alias (older code iterated the full dict).
LEGACY_CLOCK_STYLES = {k: {"name": k, "description": "", "preview_class": ""} for k in LEGACY_STYLE_MAP}

_BASE_SIZES = {
    "expressive_analog": 76,
    "pixel_digital": 88,
    "minimal_analog": 20,
    "hybrid": 52,
    "minimal_digital": 64,
    "pixel_double": 84,
    "pixel_minimal": 52,
    "split": 68,
    "analog": 20,
    "lumen": 44,
    "typographic": 60,
    "minimalist": 38,
    "information": 58,
    "custom": 58,
}

_IMAGE_STYLES = ("expressive_analog", "minimal_analog", "hybrid")

# Default expressive palette (overridable by the accent setting).
_DEFAULT_FACE_RGBA = (0.52, 0.45, 0.78, 1.0)   # muted purple
_DEFAULT_PEACH_RGBA = (0.91, 0.71, 0.60, 1.0)  # muted peach accent hand


def normalize_style(style_id) -> str:
    style_id = str(style_id or "")
    if style_id in CLOCK_STYLES:
        return style_id
    return LEGACY_STYLE_MAP.get(style_id, "expressive_analog")


def clock_image_needed(style_id) -> bool:
    return normalize_style(style_id) in _IMAGE_STYLES


def parse_hex_rgba(value: str, alpha: float = 1.0):
    """'#RRGGBB' -> (r, g, b, a) floats in 0..1, or None if invalid."""
    value = str(value or "").strip()
    if value.startswith("#"):
        value = value[1:]
    if len(value) != 6:
        return None
    try:
        r = int(value[0:2], 16) / 255.0
        g = int(value[2:4], 16) / 255.0
        b = int(value[4:6], 16) / 255.0
    except ValueError:
        return None
    return (r, g, b, max(0.0, min(1.0, alpha)))


def format_time(now: time.struct_time, use_24h: bool = False, show_seconds: bool = False) -> str:
    if use_24h:
        text = f"{now.tm_hour:02d}:{now.tm_min:02d}"
        suffix = ""
    else:
        hour = ((now.tm_hour + 11) % 12) + 1
        text = f"{hour}:{now.tm_min:02d}"
        suffix = " AM" if now.tm_hour < 12 else " PM"
    if show_seconds:
        text += f":{now.tm_sec:02d}"
    return text + suffix


def _shell_time_format(use_24h: bool, show_seconds: bool) -> str:
    fmt = "%H:%M" if use_24h else "%I:%M"
    if show_seconds:
        fmt += ":%S"
    if not use_24h:
        fmt += " %p"
    return fmt


def _settings():
    return user_settings.remix.lockscreen


def _reduced_motion() -> bool:
    if os.environ.get("STARLIGHT_REDUCED_MOTION"):
        return True
    try:
        settings = Gio.Settings.new("org.gnome.desktop.interface")
        return not settings.get_boolean("enable-animations")
    except Exception:
        return False


def _clock_scale(live: bool) -> float:
    scale = max(40, min(220, int(_settings().clock_size or 100))) / 100.0
    if not live:
        scale *= 0.32
    return scale


def _face_rgba():
    parsed = parse_hex_rgba(_settings().accent_color)
    return parsed if parsed is not None else _DEFAULT_FACE_RGBA


def _face_bg_rgba():
    parsed = parse_hex_rgba(_settings().background_color, alpha=0.92)
    return parsed if parsed is not None else (0.08, 0.08, 0.12, 0.92)


def read_battery_percent() -> int | None:
    for path in sorted(glob.glob("/sys/class/power_supply/BAT*/capacity")):
        try:
            with open(path) as f:
                return int(f.read().strip())
        except (OSError, ValueError):
            continue
    return None


def read_weather_cache() -> str:
    try:
        with open(WEATHER_CACHE) as f:
            return f.read().strip()
    except OSError:
        return ""


def _notification_count() -> int:
    try:
        from ignis.services.notifications import NotificationService

        return len(NotificationService.get_default().notifications)
    except Exception:
        return 0


def _time_format() -> str:
    s = _settings()
    return _shell_time_format(bool(s.use_24h), bool(s.show_seconds))


# ---------------------------------------------------------------------------
# Session / bottom-bar labels
# ---------------------------------------------------------------------------

_keyboard_layout_cache = None


def _keyboard_layout() -> str:
    global _keyboard_layout_cache
    if _keyboard_layout_cache is not None:
        return _keyboard_layout_cache
    layout = ""
    env_layout = os.environ.get("XKB_DEFAULT_LAYOUT", "")
    if env_layout:
        layout = env_layout.split(",")[0].strip()
    if not layout:
        try:
            result = subprocess.run(
                ["localectl", "get-x11-keymap-layout"],
                capture_output=True, text=True, timeout=2,
            )
            layout = (result.stdout or "").strip().split(",")[0].strip()
        except Exception:
            layout = ""
    if not layout:
        # Hyprland: active_keymap looks like "English (US)".
        try:
            import json as _json
            result = subprocess.run(
                ["hyprctl", "-j", "devices"],
                capture_output=True, text=True, timeout=2,
            )
            data = _json.loads(result.stdout or "{}")
            for kb in data.get("keyboards", []):
                keymap = str(kb.get("active_keymap") or "")
                if "(" in keymap and ")" in keymap:
                    layout = keymap[keymap.index("(") + 1:keymap.index(")")].strip()
                elif keymap:
                    layout = keymap
                if layout:
                    break
        except Exception:
            layout = ""
    _keyboard_layout_cache = layout.upper() if layout else ""
    return _keyboard_layout_cache


def session_label_text() -> str:
    """Left bottom-bar label: brand · session · keyboard layout."""
    session = (
        os.environ.get("XDG_SESSION_DESKTOP")
        or os.environ.get("XDG_CURRENT_DESKTOP")
        or ("Hyprland" if os.environ.get("HYPRLAND_INSTANCE_SIGNATURE") else "")
        or "Desktop"
    )
    session = session.split(":")[0].strip() or "Desktop"
    parts = [p for p in ("Starlight", session, _keyboard_layout()) if p]
    return "  ·  ".join(parts)


def should_lock_for_sleep_event(starting: bool, lock_on_sleep: bool) -> bool:
    """PrepareForSleep(True): lock before suspending.  On resume we lock
    too (defence in depth) when the option is enabled."""
    return bool(lock_on_sleep)


def lid_closed_from_state_text(text: str) -> bool | None:
    text = (text or "").lower()
    if "closed" in text:
        return True
    if "open" in text:
        return False
    return None


def idle_seconds_from_hint(idle_since_us: int, now_s: float) -> float:
    if not idle_since_us:
        return 0.0
    return max(0.0, now_s - (idle_since_us / 1_000_000.0))


def clock_position_offset(position: str) -> int:
    return {"upper": 70, "center": 20, "lower": -70}.get(str(position or ""), 70)


# ---------------------------------------------------------------------------
# Analog/expressive face drawing (shared by Gtk preview and hyprlock PNG)
# ---------------------------------------------------------------------------

def _draw_ticks(cr, cx, cy, radius, color, count=60, major_every=5):
    cr.set_source_rgba(*color)
    cr.set_line_cap(1)  # ROUND
    for i in range(count):
        angle = i * (2 * math.pi / count) - math.pi / 2
        major = i % major_every == 0
        inner = radius - (14 if major else 8) * (radius / 180.0)
        cr.set_line_width((2.4 if major else 1.3) * (radius / 180.0))
        cr.move_to(cx + inner * math.cos(angle), cy + inner * math.sin(angle))
        cr.line_to(cx + (radius - 3) * math.cos(angle), cy + (radius - 3) * math.sin(angle))
        cr.stroke()


def _draw_hands(cr, cx, cy, radius, now, hour_color, minute_color, with_second=False):
    hour_a = ((now.tm_hour % 12) + now.tm_min / 60.0) * math.pi / 6 - math.pi / 2
    min_sec = now.tm_min + (now.tm_sec / 60.0 if with_second else 0)
    min_a = min_sec * math.pi / 30 - math.pi / 2
    scale = radius / 180.0
    cr.set_line_cap(1)
    cr.set_source_rgba(*minute_color)
    cr.set_line_width(5 * scale)
    cr.move_to(cx, cy)
    cr.line_to(cx + radius * 0.72 * math.cos(min_a), cy + radius * 0.72 * math.sin(min_a))
    cr.stroke()
    cr.set_source_rgba(*hour_color)
    cr.set_line_width(7 * scale)
    cr.move_to(cx, cy)
    cr.line_to(cx + radius * 0.5 * math.cos(hour_a), cy + radius * 0.5 * math.sin(hour_a))
    cr.stroke()
    if with_second:
        sec_a = now.tm_sec * math.pi / 30 - math.pi / 2
        cr.set_source_rgba(1.0, 1.0, 1.0, 0.75)
        cr.set_line_width(1.6 * scale)
        cr.move_to(cx, cy)
        cr.line_to(cx + radius * 0.82 * math.cos(sec_a), cy + radius * 0.82 * math.sin(sec_a))
        cr.stroke()
    cr.set_source_rgba(0.05, 0.05, 0.08, 0.9)
    cr.arc(cx, cy, 6 * scale + 2, 0, 2 * math.pi)
    cr.fill()


def _draw_centered_text(cr, cx, y, text, size, color, family="Rubik", weight="bold"):
    cr.set_source_rgba(*color)
    cr.select_font_face(family, 0, 1 if weight == "bold" else 0)  # SLANT_NORMAL, WEIGHT
    cr.set_font_size(size)
    extents = cr.text_extents(text)
    cr.move_to(cx - extents.width / 2 - extents.x_bearing, y - extents.height / 2 - extents.y_bearing)
    cr.show_text(text)


def _rounded_rect(cr, x, y, w, h, r):
    cr.new_path()
    cr.arc(x + w - r, y + r, r, -math.pi / 2, 0)
    cr.arc(x + w - r, y + h - r, r, 0, math.pi / 2)
    cr.arc(x + r, y + h - r, r, math.pi / 2, math.pi)
    cr.arc(x + r, y + r, r, math.pi, 3 * math.pi / 2)
    cr.close_path()


def _date_indicator_text(now):
    return time.strftime("%a %d %b", now)


def draw_expressive_face(cr, width, height, now, settings, with_second=False):
    """Scalloped purple face + ticks + digital numerals + two hands."""
    cx, cy = width / 2, height / 2
    # Leave headroom so the scallop bumps (+5.5%), the orange badge and
    # the date pill below the face stay inside the canvas.
    radius = min(width, height) * 0.41
    face = _face_rgba()
    # Soft depth: slightly offset darker scalloped shadow.
    for dx, dy, color in ((0, 6, (0.0, 0.0, 0.0, 0.28)),):
        cr.set_source_rgba(*color)
        cr.new_path()
        steps = 144
        for i in range(steps + 1):
            theta = i * 2 * math.pi / steps
            r = radius * (1 + 0.055 * math.cos(12 * theta))
            x, y = cx + dx + r * math.cos(theta), cy + dy + r * math.sin(theta)
            if i == 0:
                cr.move_to(x, y)
            else:
                cr.line_to(x, y)
        cr.close_path()
        cr.fill()
    cr.set_source_rgba(*face)
    cr.new_path()
    steps = 144
    for i in range(steps + 1):
        theta = i * 2 * math.pi / steps
        r = radius * (1 + 0.055 * math.cos(12 * theta))
        x, y = cx + r * math.cos(theta), cy + r * math.sin(theta)
        if i == 0:
            cr.move_to(x, y)
        else:
            cr.line_to(x, y)
    cr.close_path()
    cr.fill()
    # Radial tick marks.
    _draw_ticks(cr, cx, cy, radius * 0.94, (1.0, 1.0, 1.0, 0.55))
    # Digital numerals inside the face, reference layout: large hour
    # upper-centre, smaller minutes at the bottom-right.
    s = settings
    family = s.font_family or "Rubik"
    if s.use_24h:
        hour_text = f"{now.tm_hour:02d}"
        minute_text = f"{now.tm_min:02d}"
    else:
        hour_text = str(((now.tm_hour + 11) % 12) + 1)
        minute_text = f"{now.tm_min:02d} {'AM' if now.tm_hour < 12 else 'PM'}"
    if s.show_seconds:
        minute_text += f":{now.tm_sec:02d}"
    _draw_centered_text(cr, cx, cy - radius * 0.34, hour_text, radius * 0.42,
                        (1.0, 1.0, 1.0, 0.96), family=family)
    _draw_centered_text(cr, cx + radius * 0.34, cy + radius * 0.38, minute_text,
                        radius * (0.17 if len(minute_text) > 2 else 0.20),
                        (1.0, 1.0, 1.0, 0.95), family=family)
    # Two contrasting hands (peach hour, white minute).
    _draw_hands(cr, cx, cy, radius * 0.92, now,
                _DEFAULT_PEACH_RGBA, (1.0, 1.0, 1.0, 0.95), with_second=with_second)
    # Orange badge floating at the upper-left edge (battery % when a
    # battery is present, otherwise the day of the month).
    pct = read_battery_percent()
    badge_text = str(pct) if pct is not None else str(now.tm_mday)
    badge_x, badge_y = cx - radius * 0.84, cy - radius * 0.64
    cr.save()
    cr.translate(badge_x, badge_y)
    cr.rotate(-0.18)
    cr.set_font_size(radius * 0.17)
    bext = cr.text_extents(badge_text)
    bw, bh = bext.width + 18, radius * 0.26
    cr.set_source_rgba(0.94, 0.52, 0.14, 0.95)
    _rounded_rect(cr, -bw / 2, -bh / 2, bw, bh, bh / 2)
    cr.fill()
    _draw_centered_text(cr, 0, 0, badge_text, radius * 0.17,
                        (1.0, 1.0, 1.0, 0.98), family=family)
    cr.restore()
    # Floating date indicator below the face.
    style = str(getattr(s, "date_indicator_style", "pill") or "pill")
    if getattr(s, "show_date", True) and style != "none":
        label = _date_indicator_text(now)
        pill_y = cy + radius * 1.12
        if style == "pill":
            cr.set_font_size(radius * 0.115)
            ext = cr.text_extents(label)
            pw, ph = ext.width + 28, radius * 0.115 + 20
            cr.set_source_rgba(0.05, 0.05, 0.09, 0.55)
            _rounded_rect(cr, cx - pw / 2, pill_y - ph / 2, pw, ph, ph / 2)
            cr.fill()
            _draw_centered_text(cr, cx, pill_y, label, radius * 0.115,
                                (1.0, 1.0, 1.0, 0.95), family=family, weight="normal")
        else:
            _draw_centered_text(cr, cx, pill_y, label, radius * 0.115,
                                (1.0, 1.0, 1.0, 0.85), family=family, weight="normal")


def draw_minimal_face(cr, width, height, now, settings, with_digital=False):
    cx, cy = width / 2, height / 2
    if with_digital:
        cy = height / 2 - width * 0.06
    radius = min(width, height) / 2 - 14
    if with_digital:
        radius *= 0.72
    face = _face_bg_rgba()
    accent = _face_rgba()
    cr.set_source_rgba(*face)
    cr.arc(cx, cy, radius, 0, 2 * math.pi)
    cr.fill()
    cr.set_source_rgba(accent[0], accent[1], accent[2], 0.55)
    cr.set_line_width(2)
    cr.stroke()
    _draw_ticks(cr, cx, cy, radius, (1.0, 1.0, 1.0, 0.7), count=12, major_every=1)
    _draw_hands(cr, cx, cy, radius, now, accent, (1.0, 1.0, 1.0, 0.95))
    if with_digital:
        s = settings
        text = format_time(now, bool(s.use_24h), bool(s.show_seconds))
        _draw_centered_text(cr, cx, cy + radius + radius * 0.36, text,
                            radius * 0.34, (1.0, 1.0, 1.0, 0.96),
                            family=s.font_family or "Rubik")


def generate_clock_image(path: str = CLOCK_IMAGE_PATH, style_id: str | None = None,
                         when: time.struct_time | None = None) -> bool:
    """Render the analog/expressive face PNG used by hyprlock's image widget."""
    style = normalize_style(style_id or _settings().clock_style)
    if style not in _IMAGE_STYLES:
        return False
    try:
        import cairo
    except Exception:
        return False
    size = 720
    surface = cairo.ImageSurface(cairo.FORMAT_ARGB32, size, size)
    cr = cairo.Context(surface)
    cr.set_line_cap(1)
    now = when or time.localtime()
    settings = _settings()
    try:
        if style == "expressive_analog":
            draw_expressive_face(cr, size, size, now, settings,
                                  with_second=bool(settings.show_seconds) and not _reduced_motion())
        elif style == "minimal_analog":
            draw_minimal_face(cr, size, size, now, settings)
        else:
            draw_minimal_face(cr, size, size, now, settings, with_digital=True)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        tmp = path + ".tmp"
        surface.write_to_png(tmp)
        os.replace(tmp, path)
        return True
    except Exception:
        return False


# ---------------------------------------------------------------------------
# Gtk preview clock
# ---------------------------------------------------------------------------

class LockScreenClock(widgets.Box):
    def __init__(self, style_id: str = "expressive_analog", live: bool = True, **kwargs):
        super().__init__(vertical=True, spacing=4, halign="center", valign="center", **kwargs)
        self.style_id = normalize_style(style_id)
        self.style_config = CLOCK_STYLES[self.style_id]
        self._live = live
        self._timer_id = None
        self._build_clock()
        self._apply_typography()
        self._update_labels()
        if live:
            interval = 60 if _reduced_motion() and not _settings().show_seconds else 1
            self._timer_id = GLib.timeout_add_seconds(interval, lambda: (self._update_labels(), True)[1])
            self.connect("destroy", lambda *_: GLib.source_remove(self._timer_id) if self._timer_id else None)

    def _clear(self):
        child = self.get_first_child()
        while child:
            nxt = child.get_next_sibling()
            self.remove(child)
            child = nxt

    def _canvas_size(self):
        scale = _clock_scale(self._live)
        return max(120, min(560, int(270 * scale)))

    def _build_clock(self):
        self._clear()
        for attr in ("time_label", "date_label", "hours_label", "minutes_label",
                     "weather_label", "battery_label", "info_label", "canvas"):
            if hasattr(self, attr):
                delattr(self, attr)
        s = self.style_id
        settings = _settings()

        if settings.show_clock:
            if s == "pixel_digital":
                self.time_label = widgets.Label(
                    css_classes=["lockscreen-clock", "pixel-digital-time"], halign="center")
                self.append(self.time_label)
            elif s in ("expressive_analog", "minimal_analog", "hybrid"):
                self.canvas = Gtk.DrawingArea()
                size = self._canvas_size()
                self.canvas.set_size_request(size, size)
                for cls in ("lockscreen-clock", f"{s}-canvas"):
                    self.canvas.add_css_class(cls)
                self.canvas.set_draw_func(self._draw_face)
                self.append(self.canvas)
                if s == "hybrid":
                    self.time_label = widgets.Label(
                        css_classes=["lockscreen-clock", "hybrid-digital-time"], halign="center")
                    self.append(self.time_label)
            else:
                self.time_label = widgets.Label(
                    css_classes=["lockscreen-clock", f"{s}-time"], halign="center")
                self.append(self.time_label)

        if settings.show_date and str(getattr(settings, "date_indicator_style", "pill")) != "none":
            cls = "lockscreen-date-pill" if str(settings.date_indicator_style) == "pill" else f"{s}-date"
            self.date_label = widgets.Label(css_classes=["lockscreen-clock", cls], halign="center")
            self.append(self.date_label)

        wants_info = (
            settings.show_weather or settings.show_battery or settings.show_notifications)
        if wants_info:
            self.info_label = widgets.Label(
                css_classes=["lockscreen-clock", "info-line"], halign="center")
            self.append(self.info_label)

    def _draw_face(self, area, cr, width, height):
        now = time.localtime()
        settings = _settings()
        with_second = bool(settings.show_seconds) and not _reduced_motion()
        if self.style_id == "expressive_analog":
            draw_expressive_face(cr, width, height, now, settings, with_second=with_second)
        elif self.style_id == "hybrid":
            draw_minimal_face(cr, width, height, now, settings, with_digital=False)
        else:
            draw_minimal_face(cr, width, height, now, settings)

    def _apply_typography(self):
        settings = _settings()
        scale = _clock_scale(self._live)
        base = _BASE_SIZES.get(self.style_id, 56) * scale
        family = settings.font_family or "Rubik"
        weight = (settings.font_weight or "bold").lower()
        weight_map = {
            "100": Pango.Weight.THIN, "200": Pango.Weight.LIGHT,
            "300": Pango.Weight.LIGHT, "400": Pango.Weight.NORMAL,
            "500": Pango.Weight.MEDIUM, "600": Pango.Weight.SEMIBOLD,
            "700": Pango.Weight.BOLD, "800": Pango.Weight.ULTRABOLD,
            "900": Pango.Weight.HEAVY,
            "thin": Pango.Weight.THIN, "light": Pango.Weight.LIGHT,
            "normal": Pango.Weight.NORMAL, "regular": Pango.Weight.NORMAL,
            "medium": Pango.Weight.MEDIUM, "semibold": Pango.Weight.SEMIBOLD,
            "bold": Pango.Weight.BOLD, "extrabold": Pango.Weight.ULTRABOLD,
            "black": Pango.Weight.HEAVY,
        }
        pw = weight_map.get(weight, Pango.Weight.BOLD)
        for label, size in (
            (getattr(self, "time_label", None), base),
            (getattr(self, "hours_label", None), base),
            (getattr(self, "minutes_label", None), base),
        ):
            if label is not None:
                desc = Pango.FontDescription()
                desc.set_family(family)
                desc.set_weight(pw)
                desc.set_size(int(size * Pango.SCALE))
                try:
                    attrs = Pango.AttrList()
                    attrs.insert(Pango.AttrFontDesc.new(desc))
                    label.set_attributes(attrs)
                except Exception:
                    pass

    def _update_labels(self):
        now = time.localtime()
        s = self.style_id
        settings = _settings()
        if s == "pixel_digital" and hasattr(self, "time_label"):
            fmt = "%H\n%M" if settings.use_24h else "%I\n%M"
            text = time.strftime(fmt, now).lstrip("0")
            if settings.show_seconds:
                text += time.strftime("\n%S", now)
            self.time_label.set_label(text)
        elif hasattr(self, "time_label"):
            self.time_label.set_label(
                format_time(now, bool(settings.use_24h), bool(settings.show_seconds)))

        if hasattr(self, "date_label"):
            self.date_label.set_label(_date_indicator_text(now))

        if hasattr(self, "info_label"):
            parts = []
            if settings.show_weather:
                weather = read_weather_cache()
                if weather:
                    parts.append(weather)
            if settings.show_battery:
                pct = read_battery_percent()
                if pct is not None:
                    parts.append(f"{pct}%")
            if settings.show_notifications:
                count = _notification_count()
                if count:
                    parts.append(f"{count} notification{'s' if count != 1 else ''}")
            self.info_label.set_label("  •  ".join(parts))
            self.info_label.set_visible(bool(parts))

        if hasattr(self, "canvas"):
            self.canvas.queue_draw()

    def set_style(self, style_id: str):
        self.style_id = normalize_style(style_id)
        self.style_config = CLOCK_STYLES[self.style_id]
        self._build_clock()
        self._apply_typography()
        self._update_labels()

    def refresh_typography(self):
        self._build_clock()
        self._apply_typography()
        self._update_labels()


class LockScreenPreview(widgets.Box):
    def __init__(self, style_id: str = "expressive_analog", live: bool = True, **kwargs):
        super().__init__(vertical=True, halign="center", valign="center", **kwargs)
        self.style_id = normalize_style(style_id)
        self.clock = LockScreenClock(style_id=self.style_id, live=live,
                                     css_classes=["lockscreen-preview-clock"])
        self.append(self.clock)

    def set_style(self, style_id: str):
        self.style_id = normalize_style(style_id)
        self.clock.set_style(self.style_id)


# ---------------------------------------------------------------------------
# hyprlock generation (the real lock screen)
# ---------------------------------------------------------------------------

def _hypr_colors_rgba() -> dict[str, str]:
    """Parse ~/.config/hypr/colors.conf ($name = rgb(hex)) into rgba()."""
    colors: dict[str, str] = {}
    try:
        with open(HYPR_COLORS_CONF) as f:
            for line in f:
                line = line.strip()
                if not line.startswith("$") or "=" not in line:
                    continue
                name, value = line[1:].split("=", 1)
                value = value.strip().lower()
                if value.startswith("rgb(") and value.endswith(")"):
                    hexpart = value[4:-1].strip()
                    if re_fullhex(hexpart):
                        colors[name.strip()] = f"rgba({hexpart.upper()}FF)"
                elif value.startswith("rgba(") and value.endswith(")"):
                    colors[name.strip()] = "rgba(" + value[5:-1].strip().upper() + ")"
    except OSError:
        pass
    return colors


def re_fullhex(s: str) -> bool:
    return len(s) == 6 and all(c in "0123456789abcdef" for c in s)


def _wallpaper_average_luminance(path: str) -> float | None:
    """Average relative luminance (0..1) of a scaled-down wallpaper."""
    try:
        from gi.repository import GdkPixbuf

        pixbuf = GdkPixbuf.Pixbuf.new_from_file_at_scale(path, 32, 32, True)
        if pixbuf is None:
            return None
        pixels = pixbuf.get_pixels()
        n_channels = pixbuf.get_n_channels()
        rowstride = pixbuf.get_rowstride()
        width, height = pixbuf.get_width(), pixbuf.get_height()
        total = 0.0
        count = 0
        for y in range(height):
            base = y * rowstride
            for x in range(width):
                i = base + x * n_channels
                r, g, b = pixels[i], pixels[i + 1], pixels[i + 2]
                total += (0.2126 * r + 0.7152 * g + 0.0722 * b) / 255.0
                count += 1
        return total / count if count else None
    except Exception:
        return None


def _label(text, size, y, x=0, family=None, update=None, halign="center", valign="center", color="$text_color"):
    family = family or _settings().font_family or "Rubik"
    cmd = f"cmd[update:{update}] {text}" if update else text
    return (
        "label {\n"
        f"    text = {cmd}\n"
        f"    color = {color}\n"
        f"    font_size = {int(size)}\n"
        f"    font_family = {family}\n"
        f"    position = {int(x)}, {int(y)}\n"
        f"    halign = {halign}\n"
        f"    valign = {valign}\n"
        "}\n"
    )


def _render_bottom_bar_images() -> dict[str, str]:
    """Render the reference bottom bar's pill backgrounds + icon glyphs.

    hyprlock labels cannot have backgrounds, so the right-hand segment
    pill, the keyboard circle and the submit circle are drawn here as
    PNGs (icons drawn vectorially with cairo) and shown as images.
    Returns {kind: path} for whichever rendered successfully.
    """
    try:
        import cairo
    except Exception:
        return {}
    out: dict[str, str] = {}
    cache_dir = os.path.expanduser("~/.cache/starlight")
    dark = (0.03, 0.03, 0.06, 0.85)
    edge = (1.0, 1.0, 1.0, 0.35)
    ink = (1.0, 1.0, 1.0, 0.92)

    def _save(surface, name):
        path = os.path.join(cache_dir, name)
        os.makedirs(cache_dir, exist_ok=True)
        tmp = path + ".tmp"
        surface.write_to_png(tmp)
        os.replace(tmp, path)
        return path

    try:
        # Right-hand segmented pill: night | power | restart (450x138 @3x).
        surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, 450, 138)
        cr = cairo.Context(surf)
        _rounded_rect(cr, 3, 3, 444, 132, 66)
        cr.set_source_rgba(*dark)
        cr.fill_preserve()
        cr.set_source_rgba(*edge)
        cr.set_line_width(3)
        cr.stroke()
        # Moon (crescent via destination-out bite).
        cr.set_source_rgba(*ink)
        cr.arc(75, 69, 30, 0, 2 * math.pi)
        cr.fill()
        cr.set_operator(cairo.OPERATOR_DESTINATION_OUT)
        cr.arc(90, 60, 25, 0, 2 * math.pi)
        cr.fill()
        cr.set_operator(cairo.OPERATOR_SOURCE_OVER)
        cr.set_source_rgba(*ink)
        # Power: arc gap at top + stem.
        cr.set_line_width(9)
        cr.set_line_cap(1)
        cr.arc(225, 69, 30, -math.pi / 2 + 0.65, -math.pi / 2 - 0.65 + 2 * math.pi)
        cr.stroke()
        cr.move_to(225, 36)
        cr.line_to(225, 62)
        cr.stroke()
        # Restart: arc + arrowhead.
        cr.arc(375, 69, 30, -0.55, 4.65)
        cr.stroke()
        cr.new_path()
        cr.move_to(371, 38)
        cr.line_to(399, 35)
        cr.line_to(375, 54)
        cr.close_path()
        cr.fill()
        out["segment"] = _save(surf, "lock-right-segment.png")
    except Exception:
        pass

    try:
        # Keyboard circle button (120x120 @3x of 40px).
        surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, 120, 120)
        cr = cairo.Context(surf)
        cr.set_source_rgba(*dark)
        cr.arc(60, 60, 56, 0, 2 * math.pi)
        cr.fill_preserve()
        cr.set_source_rgba(*edge)
        cr.set_line_width(3)
        cr.stroke()
        cr.set_source_rgba(*ink)
        _rounded_rect(cr, 28, 44, 64, 34, 8)
        cr.set_line_width(4)
        cr.stroke()
        for dx in (40, 54, 68, 82):
            for dy in (55, 67):
                cr.arc(dx, dy, 3.2, 0, 2 * math.pi)
                cr.fill()
        out["keyboard"] = _save(surf, "lock-keyboard.png")
    except Exception:
        pass

    try:
        # Submit circle with arrow (120x120 @3x of 40px).
        surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, 120, 120)
        cr = cairo.Context(surf)
        cr.set_source_rgba(1.0, 1.0, 1.0, 0.13)
        cr.arc(60, 60, 56, 0, 2 * math.pi)
        cr.fill_preserve()
        cr.set_source_rgba(1.0, 1.0, 1.0, 0.28)
        cr.set_line_width(3)
        cr.stroke()
        cr.set_source_rgba(*ink)
        cr.set_line_width(7)
        cr.set_line_cap(1)
        cr.move_to(42, 60)
        cr.line_to(74, 60)
        cr.stroke()
        cr.move_to(64, 48)
        cr.line_to(78, 60)
        cr.line_to(64, 72)
        cr.stroke()
        out["submit"] = _save(surf, "lock-submit.png")
    except Exception:
        pass
    return out


def _image_block(path, size, x, y, halign="center", valign="center"):
    return (
        "image {\n"
        "    monitor =\n"
        f"    path = {path}\n"
        f"    size = {size}\n"
        "    rounding = 0\n"
        "    border_size = 0\n"
        "    border_color = rgba(00000000)\n"
        "    rotate = 0\n"
        f"    position = {int(x)}, {int(y)}\n"
        f"    halign = {halign}\n"
        f"    valign = {valign}\n"
        "}\n"
    )


def build_hyprlock_config() -> tuple[str, str]:
    """Build the hyprlock config text from current Remix settings.

    Returns (config_text, normalized_style).  Pure string building (plus
    rendering the analog face PNG when needed) so it can be verified
    without launching hyprlock.
    """
    settings = _settings()
    style = normalize_style(settings.clock_style)
    scale = max(40, min(220, int(settings.clock_size or 100))) / 100.0
    offset = int(settings.vertical_offset or 0)
    pos_y = clock_position_offset(getattr(settings, "clock_position", "upper")) + offset
    wallpaper = user_settings.appearance.wallcolors.wallpaper_path or \
        os.path.expanduser("~/Pictures/Wallpapers/default.png")
    brightness = max(0.05, min(1.0, 1.0 - (int(settings.dimming or 60) / 100.0)))
    # Very dark wallpapers go near-black at the configured dimming; lift
    # the floor so the blurred background stays visible (reference look).
    lum = _wallpaper_average_luminance(wallpaper)
    if lum is not None and lum < 0.08:
        brightness = max(brightness, 0.55)
    blur_size = max(0, int(settings.blur_size or 0))
    blur_passes = max(0, int(settings.blur_passes or 0))

    colors = _hypr_colors_rgba()
    parsed_accent = parse_hex_rgba(getattr(settings, "accent_color", ""))
    if parsed_accent is not None:
        r, g, b, _a = (int(c * 255) for c in parsed_accent)
        primary = f"rgba({r:02X}{g:02X}{b:02X}FF)"
    else:
        primary = colors.get("primary", "rgba(94CDF7FF)")
    error = colors.get("error", "rgba(FFB4ABFF)")
    text_color = colors.get("on_surface", colors.get("on_background", "rgba(FFFFFFDD)"))
    if not text_color.endswith("DD") and len(text_color) == 13:
        text_color = text_color[:-2] + "DD"

    big = _BASE_SIZES.get(style, 56) * scale
    date_size = max(12, int(18 * scale))
    show_clock = bool(getattr(settings, "show_clock", True))
    show_date = bool(settings.show_date) and str(getattr(settings, "date_indicator_style", "pill")) != "none"

    labels = ""
    info_y = pos_y - int(big * 0.9)

    if show_clock:
        if style in _IMAGE_STYLES and generate_clock_image(style_id=style):
            # hyprlock 0.9 image size is a single value (pair syntax is
            # ignored and renders tiny); units are surface pixels here.
            # Base 330 -> ~285px face on a 1920-wide display (reference).
            img_size = max(140, min(700, int(330 * scale)))
            reload_time = 1 if settings.show_seconds else 60
            labels += (
                "image {\n"
                "    monitor =\n"
                f"    path = {CLOCK_IMAGE_PATH}\n"
                f"    size = {img_size}\n"
                "    rounding = 0\n"
                "    border_size = 0\n"
                "    border_color = rgba(00000000)\n"
                "    rotate = 0\n"
                f"    reload_time = {reload_time}\n"
                f"    position = 0, {pos_y}\n"
                "    halign = center\n"
                "    valign = center\n"
                "}\n"
            )
            # Date floats above the face (the PNG face already contains
            # the expressive date pill; for minimal/hybrid show it here).
            if show_date and style != "expressive_analog":
                labels += _label('date +"%a %d %b"', date_size, pos_y + img_size // 2 + 34, update=60000)
                info_y = pos_y - img_size // 2 - 30
            elif show_date:
                info_y = pos_y - img_size // 2 - 30
            else:
                info_y = pos_y - img_size // 2 - 30
        elif style == "pixel_digital":
            hour_fmt = "%H" if settings.use_24h else "%I"
            labels += _label(f'date +"{hour_fmt}"', big, pos_y + int(big * 0.55), update=1000)
            labels += _label('date +"%M"', big, pos_y - int(big * 0.45), update=1000)
            if settings.show_seconds:
                labels += _label('date +"%S"', max(14, int(big * 0.35)),
                                 pos_y - int(big * 1.25), update=1000)
            info_y = pos_y - int(big * 1.35)
        else:  # minimal_digital (and image fallback)
            labels += _label(f'date +"{_time_format()}"', big, pos_y, update=1000)
            info_y = pos_y - int(big * 0.85)

    y = info_y
    if show_date and not (show_clock and style in _IMAGE_STYLES):
        labels += _label('date +"%a %d %b"', date_size, y, update=60000)
        y -= int(date_size * 1.8) + 6

    if settings.show_weather:
        labels += _label(
            f'cat "{WEATHER_CACHE}" 2>/dev/null || echo ""',
            date_size, y, update=60000)
        y -= int(date_size * 1.8) + 6
    if settings.show_battery:
        labels += _label(
            'for f in /sys/class/power_supply/BAT*/capacity; '
            'do [ -f "$f" ] && echo "$(cat $f)% battery" && break; done',
            date_size, y, update=60000)
        y -= int(date_size * 1.8) + 6
    if settings.show_notifications:
        notif_cache = os.path.expanduser("~/.cache/starlight/notifications.txt")
        labels += _label(
            f'cat "{notif_cache}" 2>/dev/null || echo ""',
            date_size, y, update=5000)
        y -= int(date_size * 1.8) + 6

    # --- Floating bottom bar -------------------------------------------------
    # Bottom-anchored widgets use *positive* offsets above the screen
    # bottom in hyprlock (negative puts them off-screen).  The pill's
    # bottom edge sits 36px above the bottom (centre line at 64px), so
    # side labels' bottoms sit just below that centre line.
    glyph_family = "Noto Sans Symbols 2, DejaVu Sans"
    session_text = session_label_text()
    if session_text:
        labels += _label(session_text, 15, 57, x=36, halign="left", valign="bottom")
    # Right segment: pill background + night/power/restart icons drawn
    # as an image (labels cannot carry backgrounds in hyprlock); falls
    # back to plain glyphs if rendering is unavailable.
    bar_images = _render_bottom_bar_images()
    if bar_images.get("segment"):
        labels += _image_block(bar_images["segment"], 150, -58, 42,
                               halign="right", valign="bottom")
    else:
        labels += _label("☾   ⏻   ↻", 19, 57, x=-36, halign="right", valign="bottom",
                         family=glyph_family)
    if bar_images.get("keyboard"):
        labels += _image_block(bar_images["keyboard"], 40, -16, 42,
                               halign="right", valign="bottom")
    if bar_images.get("submit"):
        labels += _image_block(bar_images["submit"], 40, 182, 44,
                               halign="center", valign="bottom")
    # Submit arrow at the right edge of the password pill (Enter submits).
    labels += _label("→", 22, 53, x=182, halign="center", valign="bottom",
                     family=glyph_family)

    config = (
        "# Generated by Starlight (Remix lock-screen settings). "
        "Regenerated on theme/style changes.\n"
        f"$primary = {primary}\n"
        f"$error = {error}\n"
        f"$text_color = {text_color}\n"
        "\n"
        "background {\n"
        "    monitor =\n"
        f"    path = {wallpaper}\n"
        f"    blur_size = {blur_size}\n"
        f"    blur_passes = {blur_passes}\n"
        f"    brightness = {brightness:.2f}\n"
        "    contrast = 1.0\n"
        "}\n"
        "\n"
        "input-field {\n"
        "    monitor =\n"
        "    size = 420, 56\n"
        "    rounding = 28\n"
        "    outline_thickness = 2\n"
        "    dots_size = 0.12\n"
        "    dots_spacing = 0.3\n"
        "    dots_center = true\n"
        "    outer_color = $primary\n"
        "    inner_color = rgba(0A0A1280)\n"
        "    font_color = $text_color\n"
        "    placeholder_text = Enter password\n"
        f"    font_family = {settings.font_family or 'Rubik'}\n"
        f"    fail_color = $error\n"
        "    fade_on_empty = false\n"
        "    position = 0, 36\n"
        "    halign = center\n"
        "    valign = bottom\n"
        "}\n"
        "\n"
        + labels
    )
    return config, style


def generate_hyprlock_config() -> bool:
    """Write ~/.config/hypr/hyprlock.conf from Remix lock-screen settings."""
    try:
        config, style = build_hyprlock_config()
    except Exception as e:
        print(f"[starlight-lockscreen] hyprlock config generation failed: {e}", flush=True)
        return False
    try:
        os.makedirs(os.path.dirname(HYPRLOCK_CONF), exist_ok=True)
        tmp = HYPRLOCK_CONF + ".tmp-starlight"
        with open(tmp, "w") as f:
            f.write(config)
        os.replace(tmp, HYPRLOCK_CONF)
        if user_settings.remix.advanced.developer_mode:
            print(f"[starlight-lockscreen] generated {HYPRLOCK_CONF} (style={style})", flush=True)
        return True
    except OSError as e:
        print(f"[starlight-lockscreen] hyprlock config generation failed: {e}", flush=True)
        return False


def write_notification_cache():
    """Keep ~/.cache/starlight/notifications.txt in sync for hyprlock."""
    count = _notification_count()
    path = os.path.expanduser("~/.cache/starlight/notifications.txt")
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w") as f:
            f.write(f"{count} notification{'s' if count != 1 else ''}" if count else "")
    except OSError:
        pass


# ---------------------------------------------------------------------------
# Locking (manual + sleep/lid/idle)
# ---------------------------------------------------------------------------

_lock_proc = None
_clock_timer_id = None
_watch_timer_id = None
_lid_timer_id = None
_idle_timer_id = None
_login1_subscribed = False
_prev_lid_closed = None
_hooks_initialized = False


def is_session_locked() -> bool:
    return _lock_proc is not None and _lock_proc.poll() is None


def _stop_lock_timers():
    global _clock_timer_id, _watch_timer_id
    for attr in ("_clock_timer_id", "_watch_timer_id"):
        timer_id = globals().get(attr)
        if timer_id:
            try:
                GLib.source_remove(timer_id)
            except Exception:
                pass
            globals()[attr] = None


def _start_lock_timers(proc):
    global _clock_timer_id, _watch_timer_id
    _stop_lock_timers()
    style = normalize_style(_settings().clock_style)
    if clock_image_needed(style):
        interval = 1000 if _settings().show_seconds else 60000

        def _refresh_clock():
            if proc.poll() is not None:
                return False
            generate_clock_image(style_id=style)
            return True

        _clock_timer_id = GLib.timeout_add(interval, _refresh_clock)

    def _watch():
        global _watch_timer_id, _clock_timer_id
        if proc.poll() is not None:
            _watch_timer_id = None
            if _clock_timer_id:
                try:
                    GLib.source_remove(_clock_timer_id)
                except Exception:
                    pass
                _clock_timer_id = None
            return False
        return True

    _watch_timer_id = GLib.timeout_add(500, _watch)


def lock_session(wait: bool = False) -> bool:
    """Lock the session with hyprlock (PAM + ext-session-lock).

    With wait=True, briefly wait until hyprlock is running — used on
    the suspend path so the session is locked before the system sleeps.
    """
    global _lock_proc
    if is_session_locked():
        return True
    generate_hyprlock_config()
    if not os.path.exists("/usr/bin/hyprlock") and not _which("hyprlock"):
        try:
            from .send_notification import send_notification

            send_notification("Lock screen unavailable", "hyprlock is not installed.")
        except Exception:
            pass
        return False
    try:
        args = ["hyprlock"]
        if _reduced_motion():
            args.append("--no-fade-in")
        proc = subprocess.Popen(
            args, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL, start_new_session=True)
    except OSError as e:
        print(f"[starlight-lockscreen] failed to launch hyprlock: {e}", flush=True)
        return False
    _lock_proc = proc
    try:
        _start_lock_timers(proc)
    except Exception:
        pass
    if wait:
        deadline = time.time() + 2.0
        while time.time() < deadline and proc.poll() is None:
            # hyprlock taking the ext-session-lock happens shortly after
            # launch; a short grace period is enough before suspend.
            if time.time() > deadline - 1.7:
                break
            time.sleep(0.05)
    return True


def _which(cmd: str) -> str | None:
    for p in os.environ.get("PATH", "").split(":"):
        cand = os.path.join(p, cmd)
        if os.path.isfile(cand) and os.access(cand, os.X_OK):
            return cand
    return None


def _on_prepare_for_sleep(_conn, _sender, _path, _iface, _signal, params, _data):
    try:
        starting = bool(params.get_child_value(0).get_boolean())
    except Exception:
        return
    settings = _settings()
    if not should_lock_for_sleep_event(starting, bool(settings.lock_on_sleep)):
        return
    if starting:
        # Lock *before* the suspend transition completes.
        lock_session(wait=True)
    elif not is_session_locked():
        # Resumed without a lock (e.g. lock-on-sleep was toggled while
        # suspended is impossible, but logind ordering varies): lock now.
        lock_session()


def _init_login1():
    global _login1_subscribed
    if _login1_subscribed:
        return
    _login1_subscribed = True

    def _on_bus(conn, res):
        try:
            conn = Gio.bus_get_finish(res)
        except Exception:
            return
        try:
            conn.signal_subscribe(
                "org.freedesktop.login1",
                "org.freedesktop.login1.Manager",
                "PrepareForSleep",
                "/org/freedesktop/login1",
                None,
                Gio.DBusSignalFlags.NONE,
                _on_prepare_for_sleep,
                None,
            )
        except Exception:
            pass

    try:
        Gio.bus_get(Gio.BusType.SYSTEM, None, _on_bus)
    except Exception:
        pass


def _read_lid_closed() -> bool | None:
    for path in glob.glob("/proc/acpi/button/lid/*/state"):
        try:
            with open(path) as f:
                state = lid_closed_from_state_text(f.read())
                if state is not None:
                    return state
        except OSError:
            continue
    return None


def _lid_poll():
    global _prev_lid_closed
    current = _read_lid_closed()
    if current is None:
        return True
    if _prev_lid_closed is None:
        _prev_lid_closed = current
        return True
    if current and not _prev_lid_closed and _settings().lock_on_lid_close:
        lock_session()
    _prev_lid_closed = current
    return True


def _read_idle_seconds() -> float | None:
    session_id = os.environ.get("XDG_SESSION_ID") or "self"
    try:
        result = subprocess.run(
            ["loginctl", "show-session", session_id,
             "-p", "IdleHint", "-p", "IdleSinceHint"],
            capture_output=True, text=True, timeout=2,
        )
    except Exception:
        return None
    values = {}
    for line in (result.stdout or "").splitlines():
        if "=" in line:
            key, value = line.split("=", 1)
            values[key.strip()] = value.strip()
    if values.get("IdleHint", "").lower() != "yes":
        return 0.0
    try:
        since_us = int(values.get("IdleSinceHint") or 0)
    except ValueError:
        return None
    return idle_seconds_from_hint(since_us, time.time())


def _idle_poll():
    settings = _settings()
    if not settings.lock_after_inactivity:
        return True
    idle = _read_idle_seconds()
    if idle is None:
        return True  # logind idle hint unavailable: never guess-lock
    timeout_s = max(1, int(settings.inactivity_timeout_minutes or 10)) * 60
    if idle >= timeout_s:
        lock_session()
    return True


def apply_session_lock_settings():
    """(Re)start the lid/idle poll timers to match current settings."""
    global _lid_timer_id, _idle_timer_id, _prev_lid_closed
    settings = _settings()
    if settings.lock_on_lid_close and not _lid_timer_id:
        _prev_lid_closed = _read_lid_closed()
        _lid_timer_id = GLib.timeout_add_seconds(2, _lid_poll)
    elif not settings.lock_on_lid_close and _lid_timer_id:
        GLib.source_remove(_lid_timer_id)
        _lid_timer_id = None
    if settings.lock_after_inactivity and not _idle_timer_id:
        _idle_timer_id = GLib.timeout_add_seconds(15, _idle_poll)
    elif not settings.lock_after_inactivity and _idle_timer_id:
        GLib.source_remove(_idle_timer_id)
        _idle_timer_id = None


def init_session_lock_hooks():
    """Wire logind PrepareForSleep + lid/idle polling (once)."""
    _init_login1()
    apply_session_lock_settings()
    settings = _settings()
    for option in ("lock_on_sleep", "lock_on_lid_close", "lock_after_inactivity",
                   "inactivity_timeout_minutes"):
        try:
            settings.connect_option(option, lambda *a: apply_session_lock_settings())
        except Exception:
            pass


class LockScreenModule:
    """Backwards-compatible handle used by older Remix code."""

    def __init__(self):
        self.current_style = normalize_style(user_settings.remix.lockscreen.clock_style)

    def set_style(self, style_id: str):
        style_id = normalize_style(style_id)
        self.current_style = style_id
        user_settings.remix.lockscreen.clock_style = style_id
        generate_hyprlock_config()


lockscreen_module = LockScreenModule()


def init_lockscreen_hooks():
    """Regenerate the hyprlock config whenever lock-screen settings change."""
    global _hooks_initialized
    if _hooks_initialized:
        return
    _hooks_initialized = True
    group = user_settings.remix.lockscreen
    # "Remember last clock style" off: next session returns to the default.
    style_reset = False
    if not getattr(group, "remember_clock_style", True):
        try:
            if normalize_style(group.clock_style) != "expressive_analog":
                style_reset = True
            group.clock_style = "expressive_analog"
        except Exception:
            pass
    for option in ("clock_style", "clock_size", "font_family", "font_weight",
                   "vertical_offset", "dimming", "blur_size", "blur_passes",
                   "show_date", "show_weather", "show_battery", "show_notifications",
                   "show_clock", "use_24h", "show_seconds", "clock_position",
                   "accent_color", "background_color", "date_indicator_style"):
        try:
            group.connect_option(option, lambda *a: generate_hyprlock_config())
        except Exception:
            pass
    try:
        from ignis.services.notifications import NotificationService

        svc = NotificationService.get_default()
        svc.connect("notified", lambda *a: write_notification_cache())
    except Exception:
        pass
    write_notification_cache()
    if style_reset:
        generate_hyprlock_config()
    init_session_lock_hooks()
