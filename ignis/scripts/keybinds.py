"""Keyboard shortcut backend for Starlight Settings > Keyboard & Shortcuts.

This module reads the *actual* compositor configuration that is in use
(Hyprland Lua modules in ~/.config/hypr, or Niri KDL in ~/.config/niri),
parses the existing keybindings, detects conflicts and applies edits
in-place with backup + validation + rollback.  It never executes user
configuration; parsing is purely textual (balanced-paren scanning for
Lua, line scanning for KDL).

Canonical combo format: modifiers in the order Super, Ctrl, Alt, Shift,
joined with "+", followed by the key, e.g. "Super+Shift+S" or a bare
"XF86AudioRaiseVolume".
"""

import glob
import json
import os
import re
import shutil
import subprocess
from datetime import datetime

HYPR_DIR = os.path.expanduser("~/.config/hypr")
NIRI_DIR = os.path.expanduser("~/.config/niri")
NIRI_MAIN = os.path.join(NIRI_DIR, "config.kdl")
NIRI_MANAGED = os.path.join(NIRI_DIR, "starlight-keybinds.kdl")

_MOD_ORDER = ["Super", "Ctrl", "Alt", "Shift"]


def canonical_combo(mods, key) -> str:
    mods = [m for m in _MOD_ORDER if m in mods]
    # preserve any unknown modifiers after the known ones
    return "+".join(mods + [key]) if mods else key


def normalize_combo(raw: str) -> str | None:
    """Normalize a Hyprland/Niri combo string to canonical form."""
    if raw is None:
        return None
    parts = [p.strip() for p in str(raw).split("+") if p.strip() != ""]
    if not parts:
        return None
    mods, key = [], parts[-1]
    for p in parts[:-1]:
        low = p.lower()
        if low in ("m", "super", "mod", "mod4"):
            mods.append("Super")
        elif low in ("ctrl", "control"):
            mods.append("Ctrl")
        elif low in ("alt", "mod1"):
            mods.append("Alt")
        elif low == "shift":
            mods.append("Shift")
        else:
            mods.append(p)
    if len(key) == 1:
        key = key.upper()
    return canonical_combo(mods, key)


def display_combo(combo: str | None, compositor: str | None) -> str:
    if not combo:
        return "—"
    out = combo
    if compositor == "niri":
        out = out.replace("Super", "Mod")
    return " + ".join(out.split("+"))


def hypr_combo_literal(combo: str) -> str:
    """Combo as a Hyprland key string, e.g. SUPER + Shift + S"""
    parts = []
    for p in combo.split("+"):
        parts.append("SUPER" if p == "Super" else p)
    return '"' + " + ".join(parts) + '"'


def niri_combo(combo: str) -> str:
    return combo.replace("Super", "Mod")


# ---------------------------------------------------------------------------
# Known Starlight actions and their defaults
# ---------------------------------------------------------------------------

def _a(name, category, combo, desc, hypr_action, niri_action):
    return {
        "name": name,
        "category": category,
        "default_combo": combo,
        "description": desc,
        "hypr_action": hypr_action,
        "niri_action": niri_action,
    }


ACTIONS = {
    "wallpaper_picker": {
        "label": "Wallpaper Picker",
        "default_combo": "Super+W",
        "description": "Open the wallpaper picker gallery.",
    },

    "launcher": _a(
        "Application Launcher", "Shell", "Super+D",
        "Toggle the Starlight application launcher",
        'exec("ignis toggle-window Launcher")',
        '{ spawn "ignis" "toggle-window" "Launcher"; }',
    ),
    "settings": _a(
        "Starlight Settings", "Shell", "Super+I",
        "Toggle Starlight Settings",
        'exec("ignis toggle-window Settings")',
        '{ spawn "ignis" "toggle-window" "Settings"; }',
    ),
    "settings_h": _a(
        "Starlight Settings (Super+H)", "Shell", "Super+H",
        "Toggle Starlight Settings",
        'exec("ignis toggle-window Settings")',
        '{ spawn "ignis" "toggle-window" "Settings"; }',
    ),
    "control_center": _a(
        "Control Center", "Shell", "Super+A",
        "Toggle the Control Center",
        'exec("ignis toggle-window QuickCenter")',
        '{ spawn "ignis" "toggle-window" "QuickCenter"; }',
    ),
    "power_menu": _a(
        "Power Menu", "Power", "Super+Escape",
        "Toggle the power menu",
        'exec("ignis toggle-window PowerMenu")',
        '{ spawn "ignis" "toggle-window" "PowerMenu"; }',
    ),
    "overview": _a(
        "Desktop Overview", "Shell", "Super+O",
        "Show the workspace/window overview",
        'exec("ignis toggle-window Overview")',
        "{ toggle-overview; }",
    ),
    "clipboard": _a(
        "Clipboard Manager", "Clipboard", "Super+C",
        "Toggle the Starlight Clipboard Manager",
        'exec("ignis toggle-window Clipboard")',
        '{ spawn "ignis" "toggle-window" "Clipboard"; }',
    ),
    "firefox": _a(
        "Launch Firefox", "Applications", "Super+F",
        "Launch the installed Firefox browser",
        'exec("ignis run-command launch-firefox")',
        '{ spawn "ignis" "run-command" "launch-firefox"; }',
    ),
    "lock": _a(
        "Lock Screen", "Shell", "Super+L",
        "Lock the session with hyprlock",
        'exec("hyprlock")',
        '{ spawn "hyprlock"; }',
    ),
    "terminal": _a(
        "Terminal", "Applications", "Super+T",
        "Launch the configured terminal",
        "exec(vars.terminal)",
        '{ spawn "kitty"; }',
    ),
    "file_manager": _a(
        "File Manager", "Applications", "Super+E",
        "Launch the configured file manager",
        "exec(vars.fileManager)",
        '{ spawn "nautilus"; }',
    ),
    "screenshot_region": _a(
        "Region Screenshot", "Screenshots & Recording", "Super+Shift+S",
        "Screenshot a selected region to clipboard and Pictures",
        "exec([[sh -c 'f=~/Pictures/Screenshots/$(date +%s).png; grim -g \"$(slurp)\" \"$f\"; wl-copy < \"$f\"']])",
        "{ screenshot show-pointer=false; }",
    ),
    "screenshot_full": _a(
        "Screenshot (PrintScreen)", "Screenshots & Recording", "Print",
        "Screenshot the whole screen, copy it to clipboard, and show a notification",
        'exec("ignis run-command screenshot")',
        '{ spawn "ignis" "run-command" "screenshot"; }',
    ),
    "screenshot_window": _a(
        "Screenshot (Window, Alt+PrintScreen)", "Screenshots & Recording", "Alt+Print",
        "Screenshot the active window to clipboard and Pictures",
        'exec([[sh -c \'f=~/Pictures/Screenshots/$(date +%s).png; g=$(hyprctl activewindow -j | jq -r "\\"\\( .at[0] ),\\( .at[1] ) \\(.size[0])x\\(.size[1])\\"" 2>/dev/null); case "$g" in *null*) g=$(slurp);; esac; grim -g "$g" "$f"; wl-copy < "$f"\']])',
        "{ screenshot-window; }",
    ),
    "record_screen": _a(
        "Toggle Screen Recording", "Screenshots & Recording", "Super+Alt+Shift+R",
        "Start or stop recording the screen",
        'exec("ignis run-command recorder-record-screen")',
        '{ spawn "ignis" "run-command" "recorder-record-screen"; }',
    ),
    "record_portal": _a(
        "Toggle Window Recording", "Screenshots & Recording", "Super+Alt+R",
        "Start or stop recording a window/application",
        'exec("ignis run-command recorder-record-portal")',
        '{ spawn "ignis" "run-command" "recorder-record-portal"; }',
    ),
    "close_window": _a(
        "Close Active Window", "Window Management", "Super+Q",
        "Close the focused window",
        "hl.dsp.window.close()",
        "{ close-window; }".replace("close", "close"),
    ),
    "float": _a(
        "Toggle Floating Window", "Window Management", "Super+V",
        "Toggle floating mode for the focused window",
        'hl.dsp.window.float({ action = "toggle" })',
        "{ toggle-window-floating; }",
    ),
    "fullscreen": _a(
        "Toggle Fullscreen", "Window Management", "Super+Shift+F",
        "Toggle fullscreen for the focused window",
        "hl.dsp.window.fullscreen()",
        "{ fullscreen-window; }",
    ),
    "prev_workspace": _a(
        "Previous Workspace", "Workspaces", "Super+Tab",
        "Switch to the previously focused workspace",
        'hl.dsp.focus({ workspace = "previous" })',
        "{ focus-workspace-previous; }",
    ),
}


def _match_action(raw: str, combo: str | None = None) -> str | None:
    """Match a raw action expression to a known Starlight action id."""
    s = raw or ""
    if combo is not None:
        norm = combo.replace(" ", "")
        if norm in ("Super+H", "MOD+H", "Mod+H"):
            return "settings_h"
    checks = [
        ("launcher", re.search(r'toggle-window\s+"?Launcher', s) is not None),
        ("settings", re.search(r'toggle-window\s+"?Settings', s) is not None),
        ("control_center", re.search(r'toggle-window\s+"?QuickCenter', s) is not None),
        ("power_menu", re.search(r'toggle-window\s+"?PowerMenu', s) is not None),
        ("clipboard", re.search(r'toggle-window\s+"?Clipboard', s) is not None),
        ("overview", re.search(r'toggle-window\s+"?Overview', s) is not None or "toggle-overview" in s),
        ("record_screen", "recorder-record-screen" in s),
        ("record_portal", "recorder-record-portal" in s),
        ("screenshot_region", ("slurp" in s and "grim" in s) or "screenshot show-pointer" in s),
        (
            "screenshot_full",
            ("run-command" in s and "screenshot" in s)
            or (
                "grim" in s
                and "wl-copy" in s
                and "slurp" not in s
                and "activewindow" not in s
            ),
        ),
        ("screenshot_window", "hyprctl activewindow" in s or "screenshot-window" in s),
        ("lock", re.search(r'\bhyprlock\b', s) is not None
                    or "loginctl lock-session" in s
                    or "lock-session" in s),
        ("firefox", re.search(r'\bfirefox\b', s) is not None or "launch-firefox" in s),
        ("terminal", "vars.terminal" in s or re.search(r'\bspawn\s+"?kitty', s) is not None),
        ("file_manager", "vars.fileManager" in s or re.search(r'\bspawn\s+"?(nautilus|thunar|dolphin|nemo)', s) is not None),
        ("close_window", "window.close" in s or "close-window" in s),
        ("float", "window.float" in s or "toggle-window-floating" in s),
        ("fullscreen", "window.fullscreen" in s or "fullscreen-window" in s),
        ("prev_workspace", '"previous"' in s or "focus-workspace-previous" in s),
    ]
    for action_id, ok in checks:
        if ok:
            return action_id
    return None


def _friendly_name(action_raw: str, action_id: str | None, combo_raw: str = "") -> tuple[str, str]:
    if action_id and action_id in ACTIONS:
        return ACTIONS[action_id]["name"], ACTIONS[action_id]["category"]
    s = (combo_raw + " " + (action_raw or ""))
    low = s.lower()
    if "micmute" in low or "@default_audio_source@" in low:
        return "Microphone mute (media key)", "Media & Audio"
    if "xf86audiomute" in low or "xf86audioraisevolume" in low or "xf86audiolowervolume" in low:
        return "Audio (media key)", "Media & Audio"
    if "brightness" in low:
        return "Brightness (media key)", "Brightness"
    if "playerctl" in low or "audioplay" in low or "audiopause" in low or "audionext" in low or "audioprev" in low:
        return "Media playback (media key)", "Media & Audio"
    if "workspace" in low:
        return "Workspace switch", "Workspaces"
    if "focus" in low and "direction" in low:
        return "Move focus", "Window Management"
    if "hyprpicker" in low:
        return "Color picker", "Utilities"
    if "spawn" in s:
        m = re.search(r'spawn\s+"([^"]+)"', s)
        if m:
            return f"Launch {os.path.basename(m.group(1))}", "Applications"
    if "exec" in s:
        m = re.search(r'exec(?:_cmd)?\(\s*"([^"]+)"', s) or re.search(r"exec\(\s*\[\[(.+?)\]\]", s, re.S)
        if m:
            cmd = m.group(1).strip().splitlines()[0][:60]
            return f"Run: {cmd}", "Custom"
    return "Custom binding", "Custom"


def detect_compositor() -> str | None:
    if os.environ.get("NIRI_SOCKET") or os.environ.get("NIRI_CONFIG"):
        return "niri"
    if os.environ.get("HYPRLAND_INSTANCE_SIGNATURE"):
        return "hyprland"
    # Fall back to what is actually configured on disk.
    if os.path.isfile(os.path.join(HYPR_DIR, "hyprland.lua")):
        return "hyprland"
    if os.path.isfile(NIRI_MAIN):
        return "niri"
    return None


# ---------------------------------------------------------------------------
# Hyprland Lua parsing
# ---------------------------------------------------------------------------

def _hypr_files() -> list[str]:
    if not os.path.isdir(HYPR_DIR):
        return []
    files = sorted(glob.glob(os.path.join(HYPR_DIR, "*.lua")))
    # keybinds.lua first for display stability
    files.sort(key=lambda p: (os.path.basename(p) != "keybinds.lua", p))
    return files


def _scan_string(text: str, i: int) -> int:
    """Return index just past the string starting at i."""
    if text.startswith("[[", i):
        end = text.find("]]", i + 2)
        return len(text) if end == -1 else end + 2
    quote = text[i]
    j = i + 1
    while j < len(text):
        if text[j] == "\\":
            j += 2
            continue
        if text[j] == quote:
            return j + 1
        j += 1
    return len(text)


def _find_call_end(text: str, open_paren: int) -> int:
    depth = 0
    i = open_paren
    while i < len(text):
        c = text[i]
        if c in "\"'[" and (text.startswith("[[", i) or c in "\"'"):
            i = _scan_string(text, i)
            continue
        if c == "(":
            depth += 1
        elif c == ")":
            depth -= 1
            if depth == 0:
                return i
        i += 1
    return len(text) - 1


def _first_arg_span(text: str, open_paren: int, close_paren: int):
    """Span (start,end) of the first argument inside the call parens."""
    i = open_paren + 1
    start = i
    depth = 0
    while i < close_paren:
        c = text[i]
        if c in "\"'[" and (text.startswith("[[", i) or c in "\"'"):
            i = _scan_string(text, i)
            continue
        if c in "([{":
            depth += 1
        elif c in ")]}":
            depth -= 1
        elif c == "," and depth == 0:
            return start, i
        i += 1
    return start, close_paren


def _keys_expr_to_combo(expr: str) -> tuple[str | None, bool]:
    """Return (canonical combo or None, is_dynamic_or_mouse)."""
    expr = expr.strip()
    if "mouse" in expr:
        return None, True
    if re.search(r"\.\.\s*[A-Za-z_]", expr) and ".. key" in expr.replace(" ", ""):
        return None, True
    if ".." in expr and re.search(r"\.\.\s*(?!\"|')\w", expr):
        return None, True
    # string literal
    m = re.fullmatch(r'"([^"]*)"', expr) or re.fullmatch(r"'([^']*)'", expr)
    if m:
        return normalize_combo(m.group(1)), False
    # M .. " + D" style
    parts = re.findall(r'"([^"]*)"|\b(M|SUPER|Super)\b', expr)
    if parts and ("M" in expr or "SUPER" in expr.upper()):
        joined = ""
        for lit, mod in parts:
            if mod:
                joined += "Super"
            else:
                joined += lit
        return normalize_combo(joined), False
    return None, True


def parse_hyprland() -> list[dict]:
    entries = []
    for path in _hypr_files():
        try:
            with open(path, encoding="utf-8", errors="replace") as f:
                text = f.read()
        except OSError:
            continue
        # skip hyprland.lua entry itself (it loads modules, binds nothing)
        for m in re.finditer(r"(?:hl\.bind|\bbind)\s*\(", text):
            # skip the `local function bind(...)` helper definition itself
            prefix = text[max(0, m.start() - 12):m.start()]
            if prefix.rstrip().endswith("function"):
                continue
            open_paren = text.index("(", m.start())
            close_paren = _find_call_end(text, open_paren)
            arg_start, arg_end = _first_arg_span(text, open_paren, close_paren)
            keys_expr = text[arg_start:arg_end]
            if keys_expr.strip() == "keys":
                continue  # inside the local bind() helper definition
            segment = text[open_paren:close_paren]
            combo, dynamic = _keys_expr_to_combo(keys_expr)
            line_no = text.count("\n", 0, m.start()) + 1
            action_raw = segment.strip()
            action_id = _match_action(action_raw, combo)
            # dynamic workspace loop: synthesize Super+1..0 entries once
            if dynamic and "workspace = i" in segment and "focus" in segment:
                if not any(e.get("_synth_loop") for e in entries):
                    for n in range(1, 11):
                        key = "0" if n == 10 else str(n)
                        entries.append({
                            "action_id": f"workspace_{n}",
                            "name": f"Switch to Workspace {n}",
                            "category": "Workspaces",
                            "combo": f"Super+{key}",
                            "combo_raw": f"Super+{key}",
                            "action_raw": "hl.dsp.focus({ workspace = i }) (loop)",
                            "source_file": path,
                            "line_no": line_no,
                            "compositor": "hyprland",
                            "editable": False,
                            "_synth_loop": True,
                        })
                continue
            if dynamic:
                # mouse binds and other dynamic binds: record for conflict
                # awareness but not editable via recording
                name, cat = _friendly_name(action_raw, action_id)
                entries.append({
                    "action_id": action_id,
                    "name": name,
                    "category": cat,
                    "combo": None,
                    "combo_raw": keys_expr.strip()[:60],
                    "action_raw": action_raw[:200],
                    "source_file": path,
                    "line_no": line_no,
                    "compositor": "hyprland",
                    "editable": False,
                })
                continue
            name, cat = _friendly_name(action_raw, action_id)
            entries.append({
                "action_id": action_id,
                "name": name,
                "category": cat,
                "combo": combo,
                "combo_raw": keys_expr.strip()[:60],
                "action_raw": action_raw[:300],
                "source_file": path,
                "line_no": line_no,
                "compositor": "hyprland",
                "editable": True,
                "_arg_span": (arg_start, arg_end),
                "_call_span": (m.start(), close_paren + 1),
            })
    return entries


# ---------------------------------------------------------------------------
# Niri KDL parsing
# ---------------------------------------------------------------------------

def _niri_files() -> list[str]:
    files = []
    if os.path.isfile(NIRI_MAIN):
        files.append(NIRI_MAIN)
        try:
            with open(NIRI_MAIN, encoding="utf-8", errors="replace") as f:
                main_text = f.read()
        except OSError:
            main_text = ""
        for inc in re.findall(r'include\s+"([^"]+)"', main_text):
            pattern = inc if os.path.isabs(inc) else os.path.join(NIRI_DIR, inc)
            for p in sorted(glob.glob(pattern)):
                if p not in files:
                    files.append(p)
    if os.path.isfile(NIRI_MANAGED) and NIRI_MANAGED not in files:
        files.append(NIRI_MANAGED)
    return files


_NIRI_BIND_RE = re.compile(
    r"^(\s*)([A-Za-z0-9_:\+\-]+)((?:\s+(?:repeat=false|allow-when-locked=true|cooldown-ms=\d+))*)\s*\{(.*)$"
)


def parse_niri() -> list[dict]:
    entries = []
    for path in _niri_files():
        try:
            with open(path, encoding="utf-8", errors="replace") as f:
                lines = f.readlines()
        except OSError:
            continue
        in_binds = False
        depth = 0
        for idx, line in enumerate(lines):
            stripped = line.strip()
            if not in_binds:
                if re.match(r"binds\s*\{", stripped):
                    in_binds = True
                    depth = 1
                continue
            # track brace depth crudely for binds block end
            depth += line.count("{") - line.count("}")
            if depth <= 0 and stripped.startswith("}"):
                in_binds = False
                continue
            m = _NIRI_BIND_RE.match(line.rstrip("\n"))
            if not m:
                continue
            indent, combo_token, flags, rest = m.groups()
            if combo_token in ("binds",):
                continue
            combo = normalize_combo(combo_token)
            action_raw = (rest or "").strip()
            # action may continue on following lines until closing brace
            action_id = _match_action(combo_token + " " + action_raw, combo)
            name, cat = _friendly_name(action_raw, action_id, combo_token)
            entries.append({
                "action_id": action_id,
                "name": name,
                "category": cat,
                "combo": combo,
                "combo_raw": combo_token,
                "action_raw": action_raw[:300],
                "source_file": path,
                "line_no": idx + 1,
                "compositor": "niri",
                "editable": True,
                "_flags": flags or "",
            })
    return entries


def parse_bindings(compositor: str | None = None) -> list[dict]:
    comp = compositor or detect_compositor()
    if comp == "niri":
        return parse_niri()
    if comp == "hyprland":
        return parse_hyprland()
    return []


def find_conflicts(entries: list[dict], combo: str, exclude: dict | None = None) -> list[dict]:
    out = []
    for e in entries:
        if exclude is not None and e is exclude:
            continue
        if e.get("combo") and e["combo"] == combo:
            # same underlying entry (same file+line) is not a conflict
            if exclude is not None and e.get("source_file") == exclude.get("source_file") \
                    and e.get("line_no") == exclude.get("line_no"):
                continue
            out.append(e)
    return out


# ---------------------------------------------------------------------------
# Writing (with backup / validation / rollback)
# ---------------------------------------------------------------------------

def _backup(path: str) -> str:
    ts = datetime.now().strftime("%Y%m%d%H%M%S") + f"{datetime.now().microsecond // 1000:03d}"
    bak = f"{path}.bak-starlight-{ts}"
    shutil.copy2(path, bak)
    return bak


def _validate_hyprland(path: str) -> tuple[bool, str]:
    luac = shutil.which("luac")
    if luac:
        r = subprocess.run([luac, "-p", path], capture_output=True, text=True, timeout=20)
        if r.returncode != 0:
            return False, (r.stderr or "luac validation failed")[:500]
    return True, ""


def _validate_niri() -> tuple[bool, str]:
    niri = shutil.which("niri")
    if not niri:
        return True, ""
    r = subprocess.run([niri, "validate", "-c", NIRI_MAIN], capture_output=True, text=True, timeout=30)
    if r.returncode != 0:
        return False, ((r.stderr or "") + (r.stdout or ""))[:500]
    return True, ""


def _reload(compositor: str):
    try:
        if compositor == "hyprland":
            subprocess.run(["hyprctl", "reload"], capture_output=True, timeout=20)
        # Niri watches its config and reloads automatically.
    except Exception:
        pass


def _atomic_write(path: str, text: str):
    tmp = path + ".tmp-starlight"
    with open(tmp, "w", encoding="utf-8") as f:
        f.write(text)
    os.replace(tmp, path)


def _delete_hypr_entry(entry: dict, text: str) -> str:
    start, end = entry["_call_span"]
    # extend to trailing newline
    if end < len(text) and text[end] == "\n":
        end += 1
    return text[:start] + text[end:]


def apply_hyprland_change(entry: dict, new_combo: str, replace_entry: dict | None = None) -> tuple[bool, str]:
    path = entry["source_file"]
    bak = _backup(path)
    try:
        with open(path, encoding="utf-8") as f:
            text = f.read()
        # re-locate spans against current text (entry offsets from parse)
        if replace_entry is not None and replace_entry.get("source_file") == path \
                and replace_entry.get("_call_span"):
            text = _delete_hypr_entry(replace_entry, text)
            # offsets shifted; re-parse to find target entry again
            fresh = [e for e in parse_hyprland()
                     if e.get("action_id") == entry.get("action_id")
                     and e.get("editable") and e["source_file"] == path]
            if not fresh:
                shutil.copy2(bak, path)
                return False, "Could not re-locate the binding after removing the conflict."
            entry = fresh[0]
        elif replace_entry is not None and replace_entry.get("source_file") != path \
                and replace_entry.get("_call_span"):
            rpath = replace_entry["source_file"]
            rbak = _backup(rpath)
            with open(rpath, encoding="utf-8") as f:
                rtext = f.read()
            _atomic_write(rpath, _delete_hypr_entry(replace_entry, rtext))
            ok, msg = _validate_hyprland(rpath)
            if not ok:
                shutil.copy2(rbak, rpath)
                shutil.copy2(bak, path)
                return False, f"Validation failed removing conflict: {msg}"
        arg_start, arg_end = entry["_arg_span"]
        new_text = text[:arg_start] + " " + hypr_combo_literal(new_combo) + text[arg_end:]
        _atomic_write(path, new_text)
        ok, msg = _validate_hyprland(path)
        if not ok:
            shutil.copy2(bak, path)
            return False, f"Validation failed, previous config restored: {msg}"
        _reload("hyprland")
        return True, "Shortcut updated and Hyprland reloaded."
    except Exception as e:
        try:
            shutil.copy2(bak, path)
        except Exception:
            pass
        return False, f"Failed to update shortcut: {e}"


def apply_niri_change(entry: dict, new_combo: str, replace_entry: dict | None = None) -> tuple[bool, str]:
    path = entry["source_file"]
    bak = _backup(path)
    try:
        def edit_file(p, target_line_no, token=None, delete=False):
            with open(p, encoding="utf-8") as f:
                lines = f.readlines()
            if delete:
                if 1 <= target_line_no <= len(lines):
                    del lines[target_line_no - 1]
            else:
                idx = target_line_no - 1
                new_line, n = re.subn(
                    r"^(\s*)[A-Za-z0-9_:\+\-]+",
                    lambda m: m.group(1) + niri_combo(token),
                    lines[idx], count=1,
                )
                if n == 0:
                    raise ValueError("Could not rewrite bind line")
                lines[idx] = new_line
            _atomic_write(p, "".join(lines))

        if replace_entry is not None:
            rpath = replace_entry["source_file"]
            rbak = _backup(rpath)
            edit_file(rpath, replace_entry["line_no"], delete=True)
            ok, msg = _validate_niri()
            if not ok:
                shutil.copy2(rbak, rpath)
                shutil.copy2(bak, path)
                return False, f"Validation failed removing conflict: {msg}"
            # line numbers below the deletion in the same file shifted;
            # re-parse to find the target again
            if rpath == path:
                fresh = [e for e in parse_niri()
                         if e.get("action_id") == entry.get("action_id") and e.get("editable")]
                if not fresh:
                    shutil.copy2(bak, path)
                    return False, "Could not re-locate binding after conflict removal."
                entry = fresh[0]
        edit_file(path, entry["line_no"], token=new_combo)
        ok, msg = _validate_niri()
        if not ok:
            shutil.copy2(bak, path)
            return False, f"Validation failed, previous config restored: {msg}"
        _reload("niri")
        return True, "Shortcut updated. Niri reloads its config automatically."
    except Exception as e:
        try:
            shutil.copy2(bak, path)
        except Exception:
            pass
        return False, f"Failed to update shortcut: {e}"


def apply_change(entry: dict, new_combo: str, replace_entry: dict | None = None) -> tuple[bool, str]:
    if entry.get("compositor") == "niri":
        return apply_niri_change(entry, new_combo, replace_entry)
    return apply_hyprland_change(entry, new_combo, replace_entry)


def add_action_binding(action_id: str, combo: str, compositor: str) -> tuple[bool, str]:
    """Append a Starlight-owned binding for an action that has none."""
    info = ACTIONS.get(action_id)
    if not info:
        return False, "Unknown action."
    if compositor == "niri":
        bak = _backup(NIRI_MANAGED) if os.path.exists(NIRI_MANAGED) else None
        try:
            existing = ""
            if os.path.exists(NIRI_MANAGED):
                with open(NIRI_MANAGED, encoding="utf-8") as f:
                    existing = f.read()
            block = existing
            if "binds {" not in block:
                block += '\nbinds {\n    // Starlight managed bindings\n}\n'
            # insert before the last closing brace of the binds block
            idx = block.rfind("}")
            line = f"    {niri_combo(combo)} {info['niri_action']}\n"
            block = block[:idx] + line + block[idx:]
            _atomic_write(NIRI_MANAGED, block)
            # ensure main config includes it
            with open(NIRI_MAIN, encoding="utf-8") as f:
                main = f.read()
            if "starlight-keybinds.kdl" not in main:
                _backup(NIRI_MAIN)
                _atomic_write(NIRI_MAIN, main.rstrip() + '\ninclude "starlight-keybinds.kdl"\n')
            ok, msg = _validate_niri()
            if not ok:
                if bak:
                    shutil.copy2(bak, NIRI_MANAGED)
                return False, f"Validation failed: {msg}"
            return True, "Shortcut added."
        except Exception as e:
            return False, f"Failed to add shortcut: {e}"
    else:
        path = os.path.join(HYPR_DIR, "keybinds.lua")
        if not os.path.isfile(path):
            return False, "keybinds.lua not found."
        bak = _backup(path)
        try:
            with open(path, encoding="utf-8") as f:
                text = f.read()
            marker = "-- >>> Starlight managed bindings (added by Starlight Settings)"
            if marker not in text:
                text = text.rstrip() + f"\n\n{marker}\n"
            line = f'bind({hypr_combo_literal(combo)}, {info["hypr_action"]})\n'
            text = text + line
            _atomic_write(path, text)
            ok, msg = _validate_hyprland(path)
            if not ok:
                shutil.copy2(bak, path)
                return False, f"Validation failed, restored: {msg}"
            _reload("hyprland")
            return True, "Shortcut added and Hyprland reloaded."
        except Exception as e:
            return False, f"Failed to add shortcut: {e}"


def add_custom_binding(name: str, command: str, combo: str, compositor: str) -> tuple[bool, str]:
    """Append a user-defined command binding to the Starlight managed
    section, with the same backup + validation + rollback as the
    Starlight action bindings. The one-line name comment above the bind
    keeps the managed section readable in the config file."""
    name = re.sub(r"\s+", " ", (name or "")).strip()[:60]
    command = (command or "").strip()
    if not name:
        return False, "Give the shortcut a name first."
    if not command:
        return False, "Enter a command to run when the shortcut is pressed."
    combo = normalize_combo(combo) if combo else None
    if not combo:
        return False, "Choose a shortcut combination first."
    quoted = json.dumps(command, ensure_ascii=False)

    if compositor == "niri":
        bak = _backup(NIRI_MANAGED) if os.path.exists(NIRI_MANAGED) else None
        try:
            existing = ""
            if os.path.exists(NIRI_MANAGED):
                with open(NIRI_MANAGED, encoding="utf-8") as f:
                    existing = f.read()
            block = existing
            if "binds {" not in block:
                block += '\nbinds {\n    // Starlight managed bindings\n}\n'
            idx = block.rfind("}")
            lines = (f"    // Starlight shortcut: {name}\n"
                     f'    {niri_combo(combo)} {{ spawn "sh" "-c" {quoted}; }}\n')
            block = block[:idx] + lines + block[idx:]
            _atomic_write(NIRI_MANAGED, block)
            with open(NIRI_MAIN, encoding="utf-8") as f:
                main = f.read()
            if "starlight-keybinds.kdl" not in main:
                _backup(NIRI_MAIN)
                _atomic_write(NIRI_MAIN, main.rstrip() + '\ninclude "starlight-keybinds.kdl"\n')
            ok, msg = _validate_niri()
            if not ok:
                if bak:
                    shutil.copy2(bak, NIRI_MANAGED)
                return False, f"Validation failed: {msg}"
            _reload("niri")
            return True, f"Shortcut “{name}” added ({display_combo(combo, compositor)})."
        except Exception as e:
            return False, f"Failed to add shortcut: {e}"

    path = os.path.join(HYPR_DIR, "keybinds.lua")
    if not os.path.isfile(path):
        return False, "keybinds.lua not found."
    bak = _backup(path)
    try:
        with open(path, encoding="utf-8") as f:
            text = f.read()
        marker = "-- >>> Starlight managed bindings (added by Starlight Settings)"
        if marker not in text:
            text = text.rstrip() + f"\n\n{marker}\n"
        short_name = name.replace("\n", " ")
        text += (f"-- Starlight shortcut: {short_name}\n"
                 f"bind({hypr_combo_literal(combo)}, exec({quoted}))\n")
        _atomic_write(path, text)
        ok, msg = _validate_hyprland(path)
        if not ok:
            shutil.copy2(bak, path)
            return False, f"Validation failed, restored: {msg}"
        _reload("hyprland")
        return True, f"Shortcut “{name}” added ({display_combo(combo, compositor)}) and Hyprland reloaded."
    except Exception as e:
        return False, f"Failed to add shortcut: {e}"


def delete_binding(entry: dict) -> tuple[bool, str]:
    """Remove one parsed binding (used when replacing on a missing action)."""
    path = entry["source_file"]
    bak = _backup(path)
    try:
        with open(path, encoding="utf-8") as f:
            text = f.read()
        if entry.get("compositor") == "niri":
            lines = text.splitlines(keepends=True)
            idx = entry["line_no"] - 1
            if not (0 <= idx < len(lines)):
                return False, "Binding line not found."
            del lines[idx]
            _atomic_write(path, "".join(lines))
            ok, msg = _validate_niri()
        else:
            if not entry.get("_call_span"):
                return False, "Binding is not editable."
            _atomic_write(path, _delete_hypr_entry(entry, text))
            ok, msg = _validate_hyprland(path)
        if not ok:
            shutil.copy2(bak, path)
            return False, f"Validation failed, previous config restored: {msg}"
        _reload(entry.get("compositor", "hyprland"))
        return True, "Existing binding removed."
    except Exception as e:
        try:
            shutil.copy2(bak, path)
        except Exception:
            pass
        return False, f"Failed to remove binding: {e}"


def reset_action(action_id: str, compositor: str) -> tuple[bool, str]:
    info = ACTIONS.get(action_id)
    if not info:
        return False, "Unknown action."
    entries = parse_bindings(compositor)
    for e in entries:
        if e.get("action_id") == action_id and e.get("editable"):
            if e.get("combo") == info["default_combo"]:
                return True, "Already at the default shortcut."
            conflicts = find_conflicts(entries, info["default_combo"], exclude=e)
            if conflicts:
                return False, (
                    f"Default shortcut {display_combo(info['default_combo'], compositor)} "
                    f"conflicts with '{conflicts[0]['name']}'. Resolve that conflict first."
                )
            return apply_change(e, info["default_combo"])
    return add_action_binding(action_id, info["default_combo"], compositor)


def reset_all_starlight(compositor: str) -> tuple[bool, str]:
    msgs = []
    for action_id in ACTIONS:
        ok, msg = reset_action(action_id, compositor)
        msgs.append(f"{ACTIONS[action_id]['name']}: {'ok' if ok else msg}")
    return True, "\n".join(msgs)
