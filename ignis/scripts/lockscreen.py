"""Starlight lock screen.

Security model: the actual session lock is performed by hyprlock, which
uses PAM authentication and the ext-session-lock Wayland protocol (it
works on both Hyprland and Niri).  Starlight never renders its own GTK
window as a fake lock screen and never leaves the session unlocked
behind an overlay.

`generate_hyprlock_config()` translates the Remix lock-screen settings
into a hyprlock configuration recreating, copy-for-copy, the end-4
dots-hyprland (illogical-impulse Quickshell) lock screen:

* the bundled reference background (the end-4 wallpaper gradient) at
  full brightness; the dynamic desktop wallpaper is used only if the
  bundled asset is missing,
* the centred CookieClock (MaterialCookie, 14 sides): a plum
  primary-container face with full dial lines, the stacked HH/MM
  time-indicator numerals, a filled pill hour hand (primary), a medium
  minute hand (tertiary), the day pentagon + month pill date bubbles,
  and the "Locked" status pill beneath it — one of five presets; the
  analog faces are rendered to a PNG by Starlight and shown with
  hyprlock's `image` widget, refreshed while locked, honouring the
  font/size/24h/seconds/accent/position settings,
* the floating bottom toolbar group (Toolbar, height 56, bottom margin
  20): a left pill with account icon + username and keyboard icon +
  layout code, the centred main pill holding the password field and its
  filled primary confirm circle (arrow; Enter submits), and a right
  pill with battery (when present), sleep, power and restart icons.
  Sizes here are
  upstream logical units multiplied by the output scale, because
  hyprlock widget units are buffer (physical) pixels.

hyprlock has no clickable buttons, so the right-hand glyphs are visual
indicators only — power actions remain in Starlight's Power Menu
(Ctrl+Esc / Super+Esc by default) which is reachable again after
unlocking.  Stock Hyprlock uses uniform password dots. The optional Starlight Hyprlock
build retains PAM and ext-session-lock while varying each indicator's
Material-inspired shape, in upstream PasswordChars order:
clover, arrow, pill, soft burst, diamond, clam shell, pentagon.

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
CUSTOM_HYPRLOCK_BIN = "starlight-hyprlock"
LOCKSCREEN_BACKGROUND_PATH = os.path.join(
    os.path.dirname(os.path.dirname(__file__)), "assets", "lockscreen-background.png"
)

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

# Default expressive palette: the reference (dots-hyprland) plum scheme,
# sampled from the reference lock screen.  `accent_color` overrides the
# face (primary_container) and derives primary from it.
def _hex_rgba(hexstr):
    h = hexstr.lstrip("#")
    return (int(h[0:2], 16) / 255.0, int(h[2:4], 16) / 255.0,
            int(h[4:6], 16) / 255.0, 1.0)


_PHOTO_PALETTE = {
    "primary": _hex_rgba("#D9B0E8"),            # hour hand, password shapes
    "primary_container": _hex_rgba("#5A3568"),  # cookie face
    "secondary": _hex_rgba("#CBB8DC"),          # dial lines, second hand
    "tertiary": _hex_rgba("#EFB7A5"),           # minute hand
    "tertiary_container": _hex_rgba("#7A4638"),  # day bubble
    "on_tertiary_container": _hex_rgba("#F6DCCB"),
    "secondary_container": _hex_rgba("#2E2733"),  # month bubble, Locked pill
    "on_secondary_container": _hex_rgba("#E9E1F2"),
    "on_primary": _hex_rgba("#3B2547"),         # confirm-button arrow
    "surface_container": _hex_rgba("#211D26"),  # toolbar pills
    "layer1": _hex_rgba("#16131B"),             # password field inset
    "on_surface_variant": _hex_rgba("#CFC8DA"),  # toolbar icons/text
    "on_layer1": _hex_rgba("#E9E1F2"),
    "error": _hex_rgba("#FFB4AB"),
}


def _mix(c1, c2, pct):
    """Upstream ColorUtils.mix(c1, c2, pct): pct*c1 + (1-pct)*c2."""
    return tuple(pct * a + (1 - pct) * b for a, b in zip(c1, c2))


def _hls(h, l, s):
    import colorsys

    r, g, b = colorsys.hls_to_rgb(h % 1.0, max(0.0, min(1.0, l)), max(0.0, min(1.0, s)))
    return (r, g, b, 1.0)


def _palette_from_accent(accent) -> dict:
    """Derive the full upstream M3 role palette from one accent colour.

    Tonal roles follow the reference photo's lightness steps (dark
    containers, light primaries) with the accent's hue/saturation, so
    any accent -- plum, cyan, or the grey of a monochrome scheme --
    stays readable on the cookie and toolbar.  Tertiary is the M3
    hue+60 complement.  Achromatic accents (saturation ~0, e.g. a
    monochrome theme) stay neutral instead of picking up a hue.
    """
    import colorsys

    h, l, s = colorsys.rgb_to_hls(accent[0], accent[1], accent[2])
    chromatic = s >= 0.08

    def sat(factor, lo=0.0, hi=1.0):
        if not chromatic:
            return s * factor
        return max(lo, min(hi, s * factor))

    face_l = max(0.25, min(0.36, l))
    return {
        "primary": _hls(h, 0.82, sat(0.85, 0.15, 0.80)),
        "primary_container": _hls(h, face_l, sat(1.0, 0.0, 0.85)),
        "secondary": _hls(h, 0.80, sat(0.45, 0.08, 0.40)),
        "tertiary": _hls(h + 60 / 360, 0.78, sat(0.70, 0.15, 0.70)),
        "tertiary_container": _hls(h + 60 / 360, 0.34, sat(0.45, 0.10, 0.50)),
        "on_tertiary_container": _hls(h + 60 / 360, 0.88, sat(0.40, 0.10, 0.50)),
        "secondary_container": _hls(h, 0.20, sat(0.30, 0.05, 0.30)),
        "on_secondary_container": _hls(h, 0.88, sat(0.35, 0.08, 0.40)),
        "on_primary": _hls(h, 0.16, sat(1.0, 0.20, 0.75)),
        "surface_container": _hls(h, 0.13, sat(0.25, 0.03, 0.20)),
        "layer1": _hls(h, 0.09, sat(0.25, 0.03, 0.20)),
        "on_surface_variant": _hls(h, 0.82, sat(0.30, 0.05, 0.30)),
        # Upstream Appearance: colOnLayer1 = m3onSurfaceVariant
        "on_layer1": _hls(h, 0.82, sat(0.30, 0.05, 0.30)),
        "error": _PHOTO_PALETTE["error"],
    }


def _theme_accent_rgba():
    """Accent source, in priority order: the lock-screen accent setting,
    then the live theme palette (~/.config/hypr/colors.conf
    $primary_container, regenerated by matugen on wallpaper/accent
    changes), then the Remix custom accent."""
    accent = parse_hex_rgba(getattr(_settings(), "accent_color", ""))
    if accent is not None:
        return accent
    colors = _hypr_colors_rgba()
    raw = colors.get("primary_container", "")
    if raw.startswith("rgba(") and len(raw) >= 10:
        try:
            return _hex_rgba(raw[5:11])
        except Exception:
            pass
    theme = getattr(getattr(user_settings, "remix", None), "theme", None)
    if theme is not None and getattr(theme, "custom_accent_enabled", False):
        return parse_hex_rgba(getattr(theme, "custom_accent", ""))
    return None


def _palette() -> dict:
    """Lock-screen palette adapted to the accent colour (see
    _theme_accent_rgba); falls back to the reference photo palette."""
    accent = _theme_accent_rgba()
    if accent is not None:
        return _palette_from_accent(accent)
    return dict(_PHOTO_PALETTE)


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
    return _palette()["primary_container"]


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
    # Upstream HyprlandXkb.currentLayoutCode is the xkb code ("us").
    _keyboard_layout_cache = layout.lower() if layout else ""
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
    """Logical-unit offset of the clock centre above screen centre.

    "center" (default) is the upstream locked layout copied exactly:
    ClockWidget centres the whole column (cookie 230 + spacing 10 +
    status pill 32) on screen when locked (lock.centerClock), so the
    cookie centre sits (10 + 32) / 2 = 21 units above centre -- this
    is also where the cookie sits in LOCKSCREEN.jpg.  "upper"/"lower"
    are Starlight additions that shift the column from there.
    """
    return {"upper": 54, "center": 21, "lower": -30}.get(str(position or ""), 21)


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
    # cairo toy API weights: NORMAL=0, BOLD=1 (there is no Black); upstream
    # bubble text is Font.Black (900), which therefore maps to bold here.
    cw = {"bold": 1, "black": 1, "normal": 0}.get(str(weight).lower(), 1)
    cr.select_font_face(family, 0, cw)  # SLANT_NORMAL, WEIGHT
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


# ---------------------------------------------------------------------------
# Upstream CookieClock geometry (dots-hyprland, copied values)
# ---------------------------------------------------------------------------
# CookieClock.qml: implicitSize 230; Config defaults sides=14,
# dialNumberStyle="full", hourHandStyle="fill", minuteHandStyle="medium",
# secondHandStyle="dot", dateStyle="bubble", timeIndicators=true,
# hourMarks=false, useSineCookie=false -> MaterialCookie:
# RoundedPolygon.star(14, 1, 0.8, CornerRounding(1.5/14)), rotated 30deg,
# normalized.  BubbleDate: 64px pentagon (day) / pill (month), 30px black
# text.  TimeColumn: 68px bold numerals (26px AM/PM), spacing -16.

_COOKIE = 230.0            # CookieClock.implicitSize (logical units)
_BUBBLE = 64.0             # DateIndicator.dateSquareSize
_CANVAS = _COOKIE + _BUBBLE  # 294: bubbles protrude 32 units past the face

_cookie_star_cache = None


def _rounded_polygon_path(cr, pts, radius, sample_arcs=True):
    """Trace a polygon with Material corner rounding (smoothing=0).

    Port of RoundedCorner.getCubics with CornerRounding(radius): each
    corner is cut by `radius * (1+cosA)/sinA` along both edges (scaled
    down proportionally when adjacent corners would overlap a side)
    and replaced by the circular arc of that radius tangent to both
    edges.  `pts` are (x, y) in the target coordinate space; `radius`
    is in the same units and may be a per-vertex sequence (the
    upstream per-vertex rounding of the pentagon/pill bubbles).
    """
    n = len(pts)
    if n < 3:
        return
    radii = list(radius) if isinstance(radius, (list, tuple)) else [radius] * n
    expected = []
    dirs = []
    for i in range(n):
        p0, p1, p2 = pts[i - 1], pts[i], pts[(i + 1) % n]
        v1 = (p0[0] - p1[0], p0[1] - p1[1])
        v2 = (p2[0] - p1[0], p2[1] - p1[1])
        l1 = math.hypot(*v1) or 1.0
        l2 = math.hypot(*v2) or 1.0
        d1 = (v1[0] / l1, v1[1] / l1)
        d2 = (v2[0] / l2, v2[1] / l2)
        dirs.append((d1, d2))
        cosang = max(-1.0, min(1.0, d1[0] * d2[0] + d1[1] * d2[1]))
        sinang = math.sqrt(max(0.0, 1.0 - cosang * cosang))
        expected.append(radii[i] * (1.0 + cosang) / sinang if sinang > 1e-3 else 0.0)
    ratios = []
    for i in range(n):
        side = math.hypot(pts[(i + 1) % n][0] - pts[i][0], pts[(i + 1) % n][1] - pts[i][1])
        total = expected[i] + expected[(i + 1) % n]
        ratios.append(side / total if total > side else 1.0)
    corners = []
    for i in range(n):
        p1 = pts[i]
        d1, d2 = dirs[i]
        cut = min(expected[i] * ratios[i - 1], expected[i] * ratios[i], expected[i])
        if cut <= 1e-6 or radii[i] <= 1e-6:
            corners.append((p1, None, 0.0, p1))
            continue
        r_act = radii[i] * cut / expected[i]
        bis = (d1[0] + d2[0], d1[1] + d2[1])
        bl = math.hypot(*bis)
        bis = (bis[0] / bl, bis[1] / bl) if bl > 1e-9 else d1
        cdist = math.hypot(r_act, cut)
        center = (p1[0] + bis[0] * cdist, p1[1] + bis[1] * cdist)
        t0 = (p1[0] + d1[0] * cut, p1[1] + d1[1] * cut)
        t1 = (p1[0] + d2[0] * cut, p1[1] + d2[1] * cut)
        corners.append((t0, center, r_act, t1))
    cr.new_path()
    cr.move_to(*corners[0][3])
    for i in range(n):
        nxt = corners[(i + 1) % n]
        cr.line_to(*nxt[0])
        t0, center, r_act, t1 = nxt
        if center is not None and r_act > 0:
            a0 = math.atan2(t0[1] - center[1], t0[0] - center[0])
            a1 = math.atan2(t1[1] - center[1], t1[0] - center[0])
            amid = math.atan2(pts[(i + 1) % n][1] - center[1], pts[(i + 1) % n][0] - center[0])
            # Walk from a0 to a1 through amid (the corner side).
            while amid < a0:
                amid += 2 * math.pi
            while a1 < a0:
                a1 += 2 * math.pi
            if amid <= a1:
                total, steps = a1 - a0, 10
            else:
                total, steps = a1 - a0 - 2 * math.pi, 10
            for s_i in range(1, steps + 1):
                a = a0 + total * s_i / steps
                cr.line_to(center[0] + r_act * math.cos(a), center[1] + r_act * math.sin(a))
        else:
            cr.line_to(*t1)
    cr.close_path()


def _normalized_rounded(pts, radii):
    """RoundedPolygon.normalized(): transform sharp vertices (and the
    per-vertex radii) by the bounds of the *rounded* outline, so the
    rounded shape's bounds become [0,1]^2."""
    import cairo as _cairo

    surf = _cairo.ImageSurface(_cairo.FORMAT_ARGB32, 4, 4)
    probe = _cairo.Context(surf)
    _rounded_polygon_path(probe, pts, radii)
    sampled = []
    for seg in probe.copy_path():
        if seg[0] == _cairo.PATH_MOVE_TO or seg[0] == _cairo.PATH_LINE_TO:
            sampled.append(tuple(seg[1]))
        elif seg[0] == _cairo.PATH_CURVE_TO:
            sampled.append((seg[1][4], seg[1][5]))
        elif seg[0] == _cairo.PATH_CLOSE_PATH:
            break
    xs = [p[0] for p in sampled] or [p[0] for p in pts]
    ys = [p[1] for p in sampled] or [p[1] for p in pts]
    minx, maxx, miny, maxy = min(xs), max(xs), min(ys), max(ys)
    side = max(maxx - minx, maxy - miny) or 1.0
    offx = (side - (maxx - minx)) / 2 - minx
    offy = (side - (maxy - miny)) / 2 - miny
    npts = [((x + offx) / side, (y + offy) / side) for x, y in pts]
    nradii = [r / side for r in radii]
    return npts, nradii


def _cookie_star():
    """(points, corner_radius) of MaterialCookie(14), normalized to [0,1]^2."""
    global _cookie_star_cache
    if _cookie_star_cache is not None:
        return _cookie_star_cache
    sides, inner, rot = 14, 0.8, math.radians(30)
    raw = []
    for i in range(sides):
        a = rot + 2 * math.pi * i / sides
        raw.append((math.cos(a), math.sin(a)))
        a2 = rot + math.pi * (2 * i + 1) / sides
        raw.append((inner * math.cos(a2), inner * math.sin(a2)))
    radius_raw = 1.5 / sides
    # Bounds of the rounded shape (sampled), as in RoundedPolygon cubics.
    import cairo as _cairo  # noqa: F401  (only for the type of `cr`)
    surf = _cairo.ImageSurface(_cairo.FORMAT_ARGB32, 4, 4)
    probe = _cairo.Context(surf)
    _rounded_polygon_path(probe, raw, radius_raw)
    sampled = []
    # Rebuild the same outline as points by stroking the probe path.
    path = probe.copy_path()
    for seg in path:
        if seg[0] == _cairo.PATH_MOVE_TO or seg[0] == _cairo.PATH_LINE_TO:
            sampled.append(tuple(seg[1]))
        elif seg[0] == _cairo.PATH_CURVE_TO:
            sampled.append((seg[1][4], seg[1][5]))
        elif seg[0] == _cairo.PATH_CLOSE_PATH:
            break
    xs = [p[0] for p in sampled] or [p[0] for p in raw]
    ys = [p[1] for p in sampled] or [p[1] for p in raw]
    minx, maxx, miny, maxy = min(xs), max(xs), min(ys), max(ys)
    side = max(maxx - minx, maxy - miny) or 1.0
    offx = (side - (maxx - minx)) / 2 - minx
    offy = (side - (maxy - miny)) / 2 - miny
    pts = [((x + offx) / side, (y + offy) / side) for x, y in raw]
    _cookie_star_cache = (pts, radius_raw / side)
    return _cookie_star_cache


_pentagon_cache = None


def _pentagon_points():
    """MaterialShape.Pentagon (material-shapes.js pentagon()), verbatim:
    customPolygon(points, 1).normalized() with per-vertex rounding."""
    global _pentagon_cache
    if _pentagon_cache is not None:
        return _pentagon_cache
    raw = [(0.828, 0.970), (0.172, 0.970), (-0.030, 0.365), (0.500, -0.009), (1.030, 0.365)]
    radii = [0.169, 0.169, 0.164, 0.172, 0.164]
    _pentagon_cache = _normalized_rounded(raw, radii)
    return _pentagon_cache


_pill_cache = None


def _pill_points():
    """MaterialShape.Pill (material-shapes.js pill()), verbatim:
    customPolygon(4 points, reps=2 rotated 180 about (0.5, 0.5)),
    then rotate180, then normalized."""
    global _pill_cache
    if _pill_cache is not None:
        return _pill_cache
    base = [(0.428, -0.001), (0.961, 0.039), (1.001, 0.428), (1.000, 0.609)]
    base_radii = [0.426, 0.426, 0.0, 1.0]
    raw, radii = [], []
    for rep in range(2):
        for (x, y), r in zip(base, base_radii):
            if rep:
                x, y = 1.0 - x, 1.0 - y
            raw.append((x, y))
            radii.append(r)
    # .transformed(rotate180) about the polygon centre (0.5, 0.5)
    raw = [(1.0 - x, 1.0 - y) for x, y in raw]
    _pill_cache = _normalized_rounded(raw, radii)
    return _pill_cache


def _pill_segment(cr, x0, y0, x1, y1, width, color):
    """Filled pill (stadium) between two outer endpoints, like the QML
    Rectangle { radius: height/2 } hands/dial lines."""
    dx, dy = x1 - x0, y1 - y0
    length = math.hypot(dx, dy)
    cr.set_source_rgba(*color)
    cr.set_line_width(width)
    cr.set_line_cap(1)  # ROUND
    if length <= width:
        cr.move_to((x0 + x1) / 2, (y0 + y1) / 2)
        cr.line_to((x0 + x1) / 2 + 0.01, (y0 + y1) / 2)
    else:
        inset = width / 2
        ux, uy = dx / length, dy / length
        cr.move_to(x0 + ux * inset, y0 + uy * inset)
        cr.line_to(x1 - ux * inset, y1 - uy * inset)
    cr.stroke()


def draw_expressive_face(cr, width, height, now, settings, with_second=False):
    """Upstream CookieClock face (see geometry notes above)."""
    pal = _palette()
    s = settings
    family = s.font_family or "Rubik"
    u = min(width, height) / _CANVAS
    ox = (width - _CANVAS * u) / 2
    oy = (height - _CANVAS * u) / 2

    def P(x, y):
        return (ox + x * u, oy + y * u)

    cx, cy = P(_CANVAS / 2, _CANVAS / 2)
    face = pal["primary_container"]
    star_pts, star_radius = _cookie_star()

    def star_path(grow=1.0, dy=0.0):
        size = _COOKIE * u * grow
        pts = [(cx + (px - 0.5) * size, cy + (py - 0.5) * size + dy * u)
               for px, py in star_pts]
        _rounded_polygon_path(cr, pts, star_radius * size)

    # Soft drop shadow (StyledDropShadow: DropShadow radius 8, no offset):
    # a centred halo, approximated with layered scaled copies.
    for grow, dy, alpha in ((1.055, 0.0, 0.05), (1.028, 0.0, 0.09), (1.0, 0.0, 0.16)):
        cr.set_source_rgba(0.0, 0.0, 0.0, alpha)
        star_path(grow, dy)
        cr.fill()
    # Face.
    cr.set_source_rgba(*face)
    star_path()
    cr.fill()
    # Dial lines ("full"), copied from MinuteMarks.qml + Lines.qml:
    # MinuteMarks loader inset 10, Lines margins 46-34=12 at full opacity,
    # so the 18x4 hour / 7x2 minute rectangles start 22 units in from the
    # 230 cookie edge: outer end at r=93, hour inner r=75, minute r=86
    # (radius = width/2, i.e. stadiums). Colour is colOnBackground =
    # mix(colSecondary, colPrimaryContainer, 0.15) (CookieClock.qml).
    dial_color = _mix(pal["secondary"], face, 0.15)
    for i in range(60):
        ang = math.pi + i * math.pi / 30.0
        ca, sa = math.cos(ang), math.sin(ang)
        if i % 5 == 0:
            r0, r1, wdt = 93.0, 75.0, 4.0
        else:
            r0, r1, wdt = 93.0, 86.0, 2.0
        _pill_segment(cr, cx + r0 * u * ca, cy + r0 * u * sa,
                      cx + r1 * u * ca, cy + r1 * u * sa, wdt * u, dial_color)
    # Time-indicator numerals (TimeColumn): stacked HH/MM(/SS/AMPM),
    # 68px bold (26px AM/PM), spacing -16, behind the hands.
    if s.use_24h:
        rows = [(f"{now.tm_hour:02d}", 68.0), (f"{now.tm_min:02d}", 68.0)]
        if s.show_seconds:
            rows.append((f"{now.tm_sec:02d}", 68.0))
    else:
        rows = [(f"{((now.tm_hour + 11) % 12) + 1:02d}", 68.0), (f"{now.tm_min:02d}", 68.0)]
        if s.show_seconds:
            rows.append((f"{now.tm_sec:02d}", 68.0))
        rows.append(("AM" if now.tm_hour < 12 else "PM", 26.0))
    num_color = _mix(pal["primary"], face, 0.55)
    total_h = (sum(sz for _t, sz in rows) - 16.0 * (len(rows) - 1)) * u
    y_cur = cy - total_h / 2
    for text, sz in rows:
        _draw_centered_text(cr, cx, y_cur + sz * u / 2, text, sz * u,
                            num_color, family=family)
        y_cur += (sz - 16.0) * u
    # Minute hand ("medium": 95 long, 12 wide, tertiary) — z above numbers.
    min_ang = math.radians(6 * now.tm_min - 90)
    mdx, mdy = math.cos(min_ang), math.sin(min_ang)
    _pill_segment(cr, cx - 6 * u * mdx, cy - 6 * u * mdy,
                  cx + 89 * u * mdx, cy + 89 * u * mdy, 12 * u, pal["tertiary"])
    # Hour hand ("fill": 72 long, 20 wide, primary).
    hour_a = math.radians(30 * ((now.tm_hour % 12) + now.tm_min / 60.0) - 90)
    hdx, hdy = math.cos(hour_a), math.sin(hour_a)
    _pill_segment(cr, cx - 10 * u * hdx, cy - 10 * u * hdy,
                  cx + 62 * u * hdx, cy + 62 * u * hdy, 20 * u, pal["primary"])
    # Second hand ("dot": 20px dot 75 units out). Colour is colPrimary:
    # CookieClock.colSecondHand = colPrimary (SecondHand.qml, style dot).
    if with_second:
        sec_ang = math.radians(6 * now.tm_sec - 90)
        sx, sy = cx + 75 * u * math.cos(sec_ang), cy + 75 * u * math.sin(sec_ang)
        cr.set_source_rgba(*pal["primary"])
        cr.arc(sx, sy, 10 * u, 0, 2 * math.pi)
        cr.fill()
    # Centre dot (6px, face colour for the medium minute hand).
    cr.set_source_rgba(*face)
    cr.arc(cx, cy, 3 * u, 0, 2 * math.pi)
    cr.fill()
    # Date indicator.
    style = str(getattr(s, "date_indicator_style", "pill") or "pill")
    if getattr(s, "show_date", True) and style == "pill":
        # Day bubble: 64px MaterialShape.Pentagon at the cookie's
        # top-left corner (DateIndicator/BubbleDate.qml), day number
        # in 30px Black expressive. Colour tertiary_container.
        dbx, dby = P(32 + 32, 32 + 32)
        bsize = _BUBBLE * u
        pent_pts, pent_radii = _pentagon_points()
        pts = [(dbx + (px - 0.5) * bsize, dby + (py - 0.5) * bsize)
               for px, py in pent_pts]
        cr.set_source_rgba(*pal["tertiary_container"])
        _rounded_polygon_path(cr, pts, [r * bsize for r in pent_radii])
        cr.fill()
        _draw_centered_text(cr, dbx, dby, str(now.tm_mday), 30 * u,
                            pal["on_tertiary_container"], family=family,
                            weight="black")
        # Month bubble: 64px MaterialShape.Pill at the bottom-right
        # corner, MM month number (BubbleDate.qml, isMonth). Colour
        # secondary_container, text on_secondary_container.
        mbx, mby = P(32 + 198, 32 + 198)
        pill_pts, pill_radii = _pill_points()
        pts = [(mbx + (px - 0.5) * bsize, mby + (py - 0.5) * bsize)
               for px, py in pill_pts]
        cr.set_source_rgba(*pal["secondary_container"])
        _rounded_polygon_path(cr, pts, [r * bsize for r in pill_radii])
        cr.fill()
        _draw_centered_text(cr, mbx, mby, f"{now.tm_mon:02d}", 30 * u,
                            pal["on_secondary_container"], family=family,
                            weight="black")
    elif getattr(s, "show_date", True) and style == "text":
        _draw_centered_text(cr, cx, cy + 128 * u, _date_indicator_text(now),
                            22 * u, pal["on_secondary_container"],
                            family=family, weight="normal")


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
    size = 882  # 294 logical canvas units at 3x supersampling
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
        for attr in ("time_label", "date_label", "locked_label", "hours_label", "minutes_label",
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

        if s == "expressive_analog":
            # The canvas carries the date bubbles; beneath it the real
            # lock screen shows the upstream "Locked" status pill.
            if settings.show_clock:
                self.locked_label = widgets.Label(
                    label="Locked",
                    css_classes=["lockscreen-clock", "lockscreen-locked-pill"],
                    halign="center")
                self.append(self.locked_label)
        elif settings.show_date and str(getattr(settings, "date_indicator_style", "pill")) != "none":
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


_BAR_SS = 3  # supersampling for bar PNGs (logical units -> device px)


def _bar_surface(cr, w, h):
    cr.scale(_BAR_SS, _BAR_SS)


def _draw_text_left(cr, x, cy, text, size, color, family, weight="normal"):
    cr.set_source_rgba(*color)
    cr.select_font_face(family, 0, 1 if weight == "bold" else 0)
    cr.set_font_size(size)
    extents = cr.text_extents(text)
    cr.move_to(x - extents.x_bearing, cy - extents.height / 2 - extents.y_bearing)
    cr.show_text(text)


def _text_width(cr, text, size, family, weight="normal"):
    cr.select_font_face(family, 0, 1 if weight == "bold" else 0)
    cr.set_font_size(size)
    return cr.text_extents(text).width


def _pill_fill(cr, w, h, color, radius=None):
    """Toolbar pill background with its soft rectangular shadow."""
    radius = h / 2 if radius is None else radius
    for grow, dy, alpha in ((1.0, 2.5, 0.22), (1.0, 1.0, 0.12)):
        cr.set_source_rgba(0.0, 0.0, 0.0, alpha)
        _rounded_rect(cr, 0, dy, w, h, radius)
        cr.fill()
    cr.set_source_rgba(*color)
    _rounded_rect(cr, 0, 0, w, h, radius)
    cr.fill()


def _icon_account(cr, cx, cy, color, bg):
    # "account_circle" (fill 1) at 22px: glyph ink is ~18.6px diameter
    # centred in the 22px slot (measured from Material Symbols Rounded).
    r = 9.3
    cr.set_source_rgba(*color)
    cr.arc(cx, cy, r, 0, 2 * math.pi)
    cr.fill()
    cr.save()
    cr.arc(cx, cy, r, 0, 2 * math.pi)
    cr.clip()
    cr.set_source_rgba(*bg)
    cr.arc(cx, cy - 2.9, 3.0, 0, 2 * math.pi)
    cr.fill()
    cr.arc(cx, cy + 8.0, 4.7, math.pi, 2 * math.pi)
    cr.fill()
    cr.restore()


def _icon_keyboard(cr, cx, cy, color, w=22.0, filled=False):
    # MaterialSymbol "keyboard_alt", iconSize huge = 22 (LockSurface.qml).
    # Proportions measured from the actual glyph (Material Symbols
    # Rounded): body ink is 20.3 x 14.8 in the 22px slot, with two rows
    # of four round keys and a centred spacebar pill.  The body is
    # centred exactly on (cx, cy) -- its slot centre -- so it lines up
    # with the account icon and the text row beside it.  Upstream uses
    # the FILLED glyph (fill: 1) in the left pill and the outline glyph
    # in icon buttons; both share this geometry.
    body_w = w * 0.923
    body_h = body_w * 0.729
    x0, y0 = cx - body_w / 2, cy - body_h / 2
    dot_r = body_w * 0.033
    dot_xs = [cx + body_w * f for f in (-0.285, -0.093, 0.093, 0.285)]
    row_ys = [cy + body_h * f for f in (-0.195, 0.019)]
    space_w = body_w * 0.30
    space_h = body_h * 0.077
    space_y = cy + body_h * 0.263

    def draw_keys(cutout):
        if cutout:
            cr.set_operator(9)  # OPERATOR_DEST_OUT: keys cut out of body
        for yy in row_ys:
            for xx in dot_xs:
                cr.arc(xx, yy, dot_r, 0, 2 * math.pi)
                cr.fill()
        _rounded_rect(cr, cx - space_w / 2, space_y - space_h / 2,
                      space_w, space_h, space_h / 2)
        cr.fill()
        if cutout:
            cr.set_operator(2)  # OPERATOR_OVER

    cr.set_source_rgba(*color)
    if filled:
        _rounded_rect(cr, x0, y0, body_w, body_h, body_w * 0.09)
        cr.fill()
        draw_keys(cutout=True)
    else:
        cr.set_line_width(max(1.0, w * 0.059))
        _rounded_rect(cr, x0, y0, body_w, body_h, body_w * 0.09)
        cr.stroke()
        draw_keys(cutout=False)


def _icon_moon(cr, cx, cy, color):
    # "dark_mode" OUTLINE glyph (IconToolbarButton fill=0) at 22px:
    # ink is ~16.5px across, centred on the slot.  Drawn as the stroked
    # crescent outline: outer arc the long way round from the top tip
    # to the right tip, inner arc back through the crescent's waist.
    r = 8.25
    tip1 = (cx + r * math.cos(-1.15), cy + r * math.sin(-1.15))
    tip2 = (cx + r * math.cos(0.35), cy + r * math.sin(0.35))
    cr.set_source_rgba(*color)
    cr.set_line_width(1.5)
    cr.set_line_cap(1)
    cr.set_line_join(1)
    cr.new_path()
    steps = 28
    for i in range(steps + 1):
        a = -1.15 + (-5.93 + 1.15) * i / steps  # long way round (decreasing angle)
        x, y = cx + r * math.cos(a), cy + r * math.sin(a)
        cr.move_to(x, y) if i == 0 else cr.line_to(x, y)
    # inner arc: circle through both tips bulging toward the centre
    mx, my = (tip1[0] + tip2[0]) / 2, (tip1[1] + tip2[1]) / 2
    ci = (mx + 3.01, my - 1.26)
    ri = 6.46
    a1 = math.atan2(tip2[1] - ci[1], tip2[0] - ci[0])
    a2 = math.atan2(tip1[1] - ci[1], tip1[0] - ci[0])
    if a2 < a1:
        a2 += 2 * math.pi
    for i in range(1, 17):
        a = a1 + (a2 - a1) * i / 16
        cr.line_to(ci[0] + ri * math.cos(a), ci[1] + ri * math.sin(a))
    cr.close_path()
    cr.stroke()


def _icon_power(cr, cx, cy, color):
    # "power_settings_new" OUTLINE glyph at 22px: ink ~18.6 x 18.4,
    # centred on (cx, cy) (measured from Material Symbols Rounded).
    cr.set_source_rgba(*color)
    cr.set_line_width(1.7)
    cr.set_line_cap(1)
    cr.arc(cx, cy + 0.8, 8.45, -math.pi / 2 + 0.65, -math.pi / 2 - 0.65 + 2 * math.pi)
    cr.stroke()
    cr.move_to(cx, cy - 8.3)
    cr.line_to(cx, cy - 1.2)
    cr.stroke()


def _icon_restart(cr, cx, cy, color):
    # "restart_alt" OUTLINE glyph at 22px: ink ~14.9 x 16.7 centred on
    # the slot; arc from the arrowhead at the top, clockwise through
    # right/bottom/left, arrowhead pointing left at the top.
    cr.set_source_rgba(*color)
    cr.set_line_width(1.6)
    cr.set_line_cap(1)
    cr.arc(cx, cy + 0.3, 6.7, -1.65, 2.6)
    cr.stroke()
    cr.new_path()
    cr.move_to(cx - 7.4, cy - 6.5)
    cr.line_to(cx - 1.6, cy - 9.3)
    cr.line_to(cx - 2.6, cy - 3.6)
    cr.close_path()
    cr.fill()


def _icon_lock(cr, cx, cy, color):
    # "lock" OUTLINE glyph at 22px (StatusRow icon, fill=0): ink
    # ~14.9 x 19.4 centred on the slot -- stroked shackle and body
    # with a filled centre dot.
    cr.set_source_rgba(*color)
    cr.set_line_width(1.7)
    cr.set_line_cap(1)
    cr.arc(cx, cy - 1.5, 4.6, math.pi, 2 * math.pi)
    cr.stroke()
    _rounded_rect(cr, cx - 7.45, cy - 1.5, 14.9, 11.2, 2.0)
    cr.stroke()
    cr.arc(cx, cy + 4.1, 1.7, 0, 2 * math.pi)
    cr.fill()


def _icon_battery(cr, cx, cy, color, pct):
    # "battery_android_full" ink is ~20.5 x 11.1 in the 22px slot
    # (body + nub); we keep the level-proportional fill inside it.
    cr.set_source_rgba(*color)
    cr.set_line_width(1.8)
    _rounded_rect(cr, cx - 10.25, cy - 5.55, 17.5, 11.1, 3.0)
    cr.stroke()
    _rounded_rect(cr, cx + 8.1, cy - 2.5, 2.15, 5.0, 1.0)
    cr.fill()
    fill_w = max(0.0, min(100.0, pct)) / 100.0 * 13.5
    if fill_w > 2:
        _rounded_rect(cr, cx - 8.0, cy - 3.2, fill_w, 6.4, 1.8)
        cr.fill()


def _icon_bolt(cr, cx, cy, color):
    cr.set_source_rgba(*color)
    cr.new_path()
    for i, (dx, dy) in enumerate(((-2.5, -10.5), (6.0, -10.5), (1.5, -1.0),
                                  (6.5, -1.0), (-4.5, 10.5), (-0.5, 1.0), (-6.0, 1.0))):
        if i == 0:
            cr.move_to(cx + dx, cy + dy)
        else:
            cr.line_to(cx + dx, cy + dy)
    cr.close_path()
    cr.fill()


def _icon_arrow_right(cr, cx, cy, color):
    # "arrow_right_alt" (confirm button, 24px): glyph ink is ~16 x 11.5
    # centred on (cx, cy) (measured from Material Symbols Rounded).
    cr.set_source_rgba(*color)
    cr.set_line_width(2.4)
    cr.set_line_cap(1)
    cr.set_line_join(1)
    cr.move_to(cx - 6.8, cy)
    cr.line_to(cx + 2.0, cy)
    cr.stroke()
    cr.move_to(cx + 1.8, cy - 5.0)
    cr.line_to(cx + 7.2, cy)
    cr.line_to(cx + 1.8, cy + 5.0)
    cr.stroke()


def _battery_charging() -> bool:
    for path in sorted(glob.glob("/sys/class/power_supply/BAT*/status")):
        try:
            with open(path) as f:
                return f.read().strip().lower() == "charging"
        except OSError:
            continue
    return False


def _render_lock_bar_images() -> dict:
    """Render the upstream lock-screen toolbar pills as PNGs.

    hyprlock labels/fields cannot draw the Toolbar backgrounds or
    icons, so each pill (Toolbar: surface-container, radius full,
    padding 8, height 56) is drawn here at 3x with cairo, in upstream
    logical units.  Returns {kind: (path, width, height)} with the
    logical size, so the caller can place the group exactly like
    LockSurface.qml: left pill 10 left of the centred main pill, right
    pill 10 right of it, all with their bottoms 20 above the screen
    bottom.
    """
    try:
        import cairo
    except Exception:
        return {}
    pal = _palette()
    settings = _settings()
    family = settings.font_family or "Rubik"
    surface_c = pal["surface_container"]
    on_variant = pal["on_surface_variant"]
    out: dict[str, tuple] = {}
    cache_dir = os.path.expanduser("~/.cache/starlight")

    def _new(w, h):
        surf = cairo.ImageSurface(cairo.FORMAT_ARGB32,
                                  max(1, int(round(w * _BAR_SS))),
                                  max(1, int(round(h * _BAR_SS))))
        cr = cairo.Context(surf)
        cr.scale(_BAR_SS, _BAR_SS)
        return surf, cr

    def _save(surf, name, w, h):
        path = os.path.join(cache_dir, name)
        os.makedirs(cache_dir, exist_ok=True)
        tmp = path + ".tmp"
        surf.write_to_png(tmp)
        os.replace(tmp, path)
        key = name[len("lock-"):] if name.startswith("lock-") else name
        out[key.rsplit(".", 1)[0]] = (path, float(w), float(h))

    def _probe():
        surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, 4, 4)
        return cairo.Context(surf)

    # Main toolbar backing pill (password field + confirm sit on top).
    try:
        surf, cr = _new(260, 56)
        _pill_fill(cr, 260, 56, surface_c)
        _save(surf, "lock-mainbar.png", 260, 56)
    except Exception:
        pass

    # Confirm button: ToolbarButton toggled (colPrimary, no shadow in
    # upstream), 40px filled circle, on-primary arrow_right_alt at 24px.
    try:
        surf, cr = _new(40, 40)
        cr.set_source_rgba(*pal["primary"])
        cr.arc(20, 20, 20, 0, 2 * math.pi)
        cr.fill()
        _icon_arrow_right(cr, 20, 20, pal["on_primary"])
        _save(surf, "lock-confirm.png", 40, 40)
    except Exception:
        pass

    # Left pill: account icon + username, keyboard icon + layout code.
    try:
        cr0 = _probe()
        username = getpass.getuser() or "user"
        layout = _keyboard_layout() or "us"
        w_user = _text_width(cr0, username, 15, family)
        w_layout = _text_width(cr0, layout, 15, family)
        w = 16 + 10 + 22 + 4 + w_user + 4 + 22 + 8 + w_layout + 8
        surf, cr = _new(w, 56)
        _pill_fill(cr, w, 56, surface_c)
        x = 8 + 10
        _icon_account(cr, x + 11, 28, on_variant, surface_c)
        x += 22 + 4
        _draw_text_left(cr, x, 28, username, 15, on_variant, family)
        x += w_user + 4
        _icon_keyboard(cr, x + 11, 28, on_variant, filled=True)
        x += 22 + 8
        _draw_text_left(cr, x, 28, layout, 15, on_variant, family)
        _save(surf, "lock-leftbar.png", w, 56)
    except Exception:
        pass

    # Right pill: battery pair (when present), sleep, power, restart.
    try:
        cr0 = _probe()
        pct = read_battery_percent()
        charging = _battery_charging() if pct is not None else False
        bat_w = 0.0
        bat_color = on_variant
        if pct is not None:
            bat_w = 10 + 22 + 4 + _text_width(cr0, str(round(pct)), 15, family)
            if pct < 20 and not charging:
                bat_color = pal["error"]
        w = 16 + bat_w + (4 if bat_w else 0) + 3 * 40 + 2 * 4
        surf, cr = _new(w, 56)
        _pill_fill(cr, w, 56, surface_c)
        x = 8.0
        if pct is not None:
            x += 10
            if charging:
                _icon_bolt(cr, x + 11, 28, bat_color)
            else:
                _icon_battery(cr, x + 11, 28, bat_color, pct)
            x += 22 + 4
            _draw_text_left(cr, x, 28, str(round(pct)), 15, bat_color, family)
            x += _text_width(cr0, str(round(pct)), 15, family) + 4
        for icon in (_icon_moon, _icon_power, _icon_restart):
            icon(cr, x + 20, 28, on_variant)
            x += 44
        _save(surf, "lock-rightbar.png", w, 56)
    except Exception:
        pass

    # "Locked" status pill shown beneath the clock (ClockWidget
    # StatusRow, copied exactly): Rectangle radius small=12, colour
    # secondary_container, implicit size = row size + 5*2 padding.
    # RowLayout spacing 14 with 1px fill spacers either side of the
    # status row (icon huge=22, spacing 4, text large=17 normal):
    # width = 5 + 1 + 14 + 22 + 4 + text + 14 + 1 + 5.
    try:
        cr0 = _probe()
        w_text = _text_width(cr0, "Locked", 17, family)
        w = 5 + 1 + 14 + 22 + 4 + w_text + 14 + 1 + 5
        h = 32.0  # row height (max(icon 22, text)) + 5*2 padding
        surf, cr = _new(w, h)
        cr.set_source_rgba(0.0, 0.0, 0.0, 0.20)
        _rounded_rect(cr, 0, 1, w, h, 12)
        cr.fill()
        cr.set_source_rgba(*pal["secondary_container"])
        _rounded_rect(cr, 0, 0, w, h, 12)
        cr.fill()
        _icon_lock(cr, 5 + 1 + 14 + 11, h / 2, pal["on_secondary_container"])
        _draw_text_left(cr, 5 + 1 + 14 + 22 + 4, h / 2, "Locked", 17,
                        pal["on_secondary_container"], family)
        _save(surf, "lock-locked.png", w, h)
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


_output_scale_cache = None


def _output_scale() -> float:
    """Scale of the focused output (hyprlock units are buffer pixels,
    so upstream logical units must be multiplied by this)."""
    global _output_scale_cache
    if _output_scale_cache is not None:
        return _output_scale_cache
    _output_scale_cache = 1.0
    try:
        import json as _json

        result = subprocess.run(
            ["hyprctl", "-j", "monitors"], capture_output=True, text=True, timeout=3)
        monitors = _json.loads(result.stdout or "[]")
        for mon in monitors:
            if mon.get("focused"):
                _output_scale_cache = float(mon.get("scale") or 1.0)
                break
        else:
            if monitors:
                _output_scale_cache = float(monitors[0].get("scale") or 1.0)
    except Exception:
        pass
    if not (0.5 <= _output_scale_cache <= 4.0):
        _output_scale_cache = 1.0
    return _output_scale_cache


def _rgba_str(color) -> str:
    r, g, b, a = (max(0, min(1, c)) for c in color)
    return f"rgba({int(round(r * 255)):02X}{int(round(g * 255)):02X}{int(round(b * 255)):02X}{int(round(a * 255)):02X})"


def build_hyprlock_config() -> tuple[str, str]:
    """Build the hyprlock config text from current Remix settings.

    Returns (config_text, normalized_style).  Geometry is upstream
    LockSurface/CookieClock logical units scaled by the output scale
    (hyprlock widget units are physical pixels) and, for the clock
    column, by the clock-size setting.  Pure string building (plus
    rendering the analog face / bar PNGs when needed) so it can be
    verified without launching hyprlock.
    """
    settings = _settings()
    style = normalize_style(settings.clock_style)
    size_scale = max(40, min(220, int(settings.clock_size or 100))) / 100.0
    out_scale = _output_scale()
    k = out_scale * size_scale  # clock-column scale (physical px per logical unit)
    offset = int(settings.vertical_offset or 0)
    pos_y = int(round(clock_position_offset(getattr(settings, "clock_position", "center")) * k
                      + offset * out_scale))

    configured_wp = user_settings.appearance.wallcolors.wallpaper_path or ""
    # The reference lock screen (and LOCKSCREEN.jpg) uses the bundled
    # gradient background at full brightness.  Substituting the dynamic
    # desktop wallpaper changes the look, so prefer the bundled asset.
    if os.path.exists(LOCKSCREEN_BACKGROUND_PATH):
        wallpaper = LOCKSCREEN_BACKGROUND_PATH
    elif configured_wp and os.path.exists(configured_wp):
        wallpaper = configured_wp
    else:
        wallpaper = configured_wp or os.path.expanduser("~/Pictures/Wallpapers/default.png")
    dimming = int(settings.dimming if settings.dimming is not None else 0)
    brightness = max(0.05, min(1.0, 1.0 - (dimming / 100.0)))
    # Very dark wallpapers go near-black at the configured dimming; lift
    # the floor a little so the blurred background stays visible.
    lum = _wallpaper_average_luminance(wallpaper)
    if lum is not None and lum < 0.08:
        brightness = max(brightness, 0.35)
    blur_size = max(0, int(settings.blur_size or 0))
    blur_passes = max(0, int(settings.blur_passes or 0))

    pal = _palette()
    colors = _hypr_colors_rgba()
    primary = _rgba_str(pal["primary"])
    error = colors.get("error_container", "rgba(93000AFF)")
    text_color = _rgba_str(pal["on_layer1"])

    big = _BASE_SIZES.get(style, 56) * k
    date_size = max(12, int(18 * k))
    show_clock = bool(getattr(settings, "show_clock", True))
    show_date = bool(settings.show_date) and str(getattr(settings, "date_indicator_style", "pill")) != "none"
    custom_hyprlock = _which(CUSTOM_HYPRLOCK_BIN) is not None
    bar_images = _render_lock_bar_images()

    labels = ""
    info_y = pos_y - int(big * 0.9)

    if show_clock:
        if style in _IMAGE_STYLES and generate_clock_image(style_id=style):
            # hyprlock image `size` is a single value: the texture is
            # scaled so its height (the smaller side for wide images,
            # both sides for square ones) equals `size` physical px.
            if style == "expressive_analog":
                img_size = int(round(_CANVAS * k))
            else:
                img_size = int(round(330 * k))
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
            if style == "expressive_analog":
                # Upstream StatusRow: "Locked" pill 10 below the cookie,
                # centred under it (cookie centre + half cookie + spacing
                # + half pill).
                locked = bar_images.get("locked")
                if locked:
                    locked_size = int(round(locked[2] * k))
                    locked_y = pos_y - int(round((115 + 10 + locked[2] / 2) * k))
                    labels += _image_block(locked[0], locked_size, 0, locked_y,
                                           halign="center", valign="center")
                info_y = pos_y - img_size // 2 - int(round(28 * out_scale))
            elif show_date:
                labels += _label('date +"%a %d %b"', date_size,
                                 pos_y + img_size // 2 + int(round(34 * out_scale)),
                                 update=60000)
                info_y = pos_y - img_size // 2 - int(round(30 * out_scale))
            else:
                info_y = pos_y - img_size // 2 - int(round(30 * out_scale))
        elif style == "pixel_digital":
            hour_fmt = "%H" if settings.use_24h else "%I"
            labels += _label(f'date +"{hour_fmt}"', int(big), pos_y + int(big * 0.55), update=1000)
            labels += _label('date +"%M"', int(big), pos_y - int(big * 0.45), update=1000)
            if settings.show_seconds:
                labels += _label('date +"%S"', max(14, int(big * 0.35)),
                                 pos_y - int(big * 1.25), update=1000)
            info_y = pos_y - int(big * 1.35)
        else:  # minimal_digital (and image fallback)
            labels += _label(f'date +"{_time_format()}"', int(big), pos_y, update=1000)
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

    # --- Floating bottom toolbar group (LockSurface.qml) ---------------------
    # Main toolbar centred (bottom margin 20, height 56); left pill's
    # right edge 10 left of it, right pill 10 right of it.  The
    # password field is the main pill's
    # inset text field (200x40 at padding 8 → centre offset -22, bottom
    # margin 20+8=28); the confirm circle (40) sits at offset +102.
    S = out_scale
    main_y = int(round(20 * S))
    if bar_images.get("mainbar"):
        labels += _image_block(bar_images["mainbar"][0], int(round(56 * S)), 0, main_y,
                               halign="center", valign="bottom")
    field_x = int(round(-22 * S))
    field_y = int(round(28 * S))
    if bar_images.get("confirm"):
        labels += _image_block(bar_images["confirm"][0], int(round(40 * S)),
                               int(round(102 * S)), field_y,
                               halign="center", valign="bottom")
    left = bar_images.get("leftbar")
    if left:
        labels += _image_block(left[0], int(round(56 * S)),
                               int(round(-(130 + 10 + left[1] / 2) * S)), main_y,
                               halign="center", valign="bottom")
    right = bar_images.get("rightbar")
    if right:
        labels += _image_block(right[0], int(round(56 * S)),
                               int(round((130 + 10 + right[1] / 2) * S)), main_y,
                               halign="center", valign="bottom")
    if not bar_images:
        # No cairo available: plain-text fallback at the screen edges.
        session_text = session_label_text()
        if session_text:
            labels += _label(session_text, int(round(15 * S)),
                             int(round(40 * S)), x=int(round(36 * S)),
                             halign="left", valign="bottom")
        labels += _label("☾   ⏻   ↻", int(round(19 * S)),
                         int(round(40 * S)), x=int(round(-36 * S)),
                         halign="right", valign="bottom",
                         family="Noto Sans Symbols 2, DejaVu Sans")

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
        # ToolbarTextField/PasswordChars copied exactly: 200x40 field,
        # radius full, font small=15; chars are 18px shapes in 20px
        # cells (dots_size 18/40=0.45, spacing 2/18=0.11) resting at
        # colOnLayer1 (PasswordChars colour animation ends there).
        # hyprlock has one font_color for shapes + placeholder, so the
        # placeholder ("Enter password", upstream colSubtext) inherits
        # onLayer1 here.
        "input-field {\n"
        "    monitor =\n"
        f"    size = {int(round(200 * S))}, {int(round(40 * S))}\n"
        f"    rounding = {int(round(20 * S))}\n"
        "    outline_thickness = 0\n"
        "    dots_size = 0.45\n"
        "    dots_spacing = 0.11\n"
        "    dots_rounding = -1\n"
        + ("    dots_shape_variation = 1\n" if custom_hyprlock else "")
        + "    dots_center = false\n"
        f"    outer_color = {_rgba_str(pal['layer1'])}\n"
        f"    inner_color = {_rgba_str(pal['layer1'])}\n"
        "    font_color = $text_color\n"
        "    placeholder_text = Enter password\n"
        f"    font_size = {int(round(15 * S))}\n"
        f"    font_family = {settings.font_family or 'Rubik'}\n"
        "    fail_color = $error\n"
        "    fade_on_empty = false\n"
        f"    position = {field_x}, {field_y}\n"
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
    lock_binary = _which(CUSTOM_HYPRLOCK_BIN) or _which("hyprlock")
    if not lock_binary:
        try:
            from .send_notification import send_notification

            send_notification("Lock screen unavailable", "hyprlock is not installed.")
        except Exception:
            pass
        return False
    try:
        args = [lock_binary]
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
    # Theme accent changes also recolour the lock screen (blank lock
    # accent = theme accent; wallpaper/matugen changes regenerate via
    # Wallpaper, this covers direct custom-accent edits).
    theme_group = getattr(getattr(user_settings, "remix", None), "theme", None)
    if theme_group is not None:
        for option in ("custom_accent", "custom_accent_enabled"):
            try:
                theme_group.connect_option(option, lambda *a: generate_hyprlock_config())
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
