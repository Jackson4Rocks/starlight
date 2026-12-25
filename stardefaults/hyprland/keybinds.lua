-- Keyboard shortcuts for Starlight's Hyprland Lua config.
--
-- PRIORITY 1: Explicitly specified Starlight shortcuts (win over original presets).
-- PRIORITY 2: Original Exo presets for everything else (preserved).
-- No duplicate bindings.
--
-- Hyprland 0.55+ Lua API: all actions use hl.dsp.* dispatchers (or plain lua
-- functions). hl.dispatch() does NOT accept legacy string commands like
-- "workspace 1" in 0.57; it expects a dispatcher or a lua function.

-- Hyprland provides the `hl` API as a global; the require is only a fallback.
local hl = hl or require("hl")

-- Load variables.lua relative to this file (Hyprland's cwd is not reliable).
local function sibling(name)
  local src = debug.getinfo(1, "S").source
  if src:sub(1, 1) == "@" then
    src = src:sub(2)
  end
  return dofile((src:match("(.*/)") or "") .. name)
end

local vars = sibling("variables.lua")

local M = vars.mainMod

local function bind(keys, dispatcher)
  hl.bind(keys, dispatcher)
end

local function exec(cmd)
  return hl.dsp.exec_cmd(cmd)
end

-- ===== Priority 1: Explicit Starlight shortcuts =====
bind(M .. " + D", exec("ignis toggle-window Launcher"))
bind(M .. " + I", exec("ignis toggle-window Settings"))
bind(M .. " + H", exec("ignis toggle-window Settings"))
bind(M .. " + A", exec("ignis toggle-window QuickCenter"))
bind(M .. " + Escape", exec("ignis toggle-window PowerMenu"))
-- Desktop overview: Hyprland core has no overview dispatcher, so this
-- opens Starlight's Overview panel (Super+O).
bind(M .. " + O", exec("ignis toggle-window Overview"))
bind(M .. " + W", exec("ignis toggle-window WallpaperPicker"))
bind(M .. " + C", exec("ignis toggle-window Clipboard"))
bind(M .. " + Shift + S", exec([[
  sh -c 'f=~/Pictures/Screenshots/$(date +%s).png; grim -g "$(slurp)" "$f"; wl-copy < "$f"'
]]))
-- PrintScreen keys: Print = full screen, Shift+Print = region, Alt+Print = active window
hl.bind("Print", exec("ignis run-command screenshot"))
hl.bind("Shift + Print", exec([[sh -c 'f=~/Pictures/Screenshots/$(date +%s).png; grim -g "$(slurp)" "$f"; wl-copy < "$f"']]))
hl.bind("Alt + Print", exec([[sh -c 'f=~/Pictures/Screenshots/$(date +%s).png; g=$(hyprctl activewindow -j | jq -r "\"\(.at[0]),\(.at[1]) \(.size[0])x\(.size[1])\"" 2>/dev/null); case "$g" in *null*) g=$(slurp);; esac; grim -g "$g" "$f"; wl-copy < "$f"']]))
bind(M .. " + Alt + R", exec("ignis run-command recorder-record-portal"))
bind(M .. " + Shift + Alt + R", exec("ignis run-command recorder-record-screen"))
bind(M .. " + L", exec("ignis run-command lock-session"))
bind(M .. " + T", exec(vars.terminal))
bind(M .. " + E", exec(vars.fileManager))
bind(M .. " + Q", hl.dsp.window.close())
bind(M .. " + F", exec("ignis run-command launch-firefox"))
bind(M .. " + Shift + F", hl.dsp.window.fullscreen())
bind(M .. " + V", hl.dsp.window.float({ action = "toggle" }))
bind(M .. " + Tab", hl.dsp.focus({ workspace = "previous" }))

-- ===== Priority 2: Original Exo presets (preserved, no duplicates) =====
bind(M .. " + P", hl.dsp.window.pseudo())
bind(M .. " + J", hl.dsp.layout("togglesplit"))
bind(M .. " + Shift + C", exec("hyprpicker -a"))
bind(M .. " + KP_Delete", exec("prismlauncher"))
-- VS Code moved here (Super+C is now the Clipboard Manager per Starlight spec)
bind(M .. " + Ctrl + C", exec("code"))

-- Move focus with arrows (original)
bind(M .. " + Left", hl.dsp.focus({ direction = "left" }))
bind(M .. " + Right", hl.dsp.focus({ direction = "right" }))
bind(M .. " + Up", hl.dsp.focus({ direction = "up" }))
bind(M .. " + Down", hl.dsp.focus({ direction = "down" }))

-- Workspaces 1-10 (original)
for i = 1, 10 do
  local key = (i == 10) and "0" or tostring(i)
  bind(M .. " + " .. key, hl.dsp.focus({ workspace = i }))
  bind(M .. " + Shift + " .. key, hl.dsp.window.move({ workspace = i }))
end

-- Scroll workspaces (original; mouse_down = next, mouse_up = previous)
bind(M .. " + mouse_down", hl.dsp.focus({ workspace = "e+1" }))
bind(M .. " + mouse_up", hl.dsp.focus({ workspace = "e-1" }))

-- Move/resize with mouse (original)
hl.bind(M .. " + mouse:272", hl.dsp.window.drag(), { mouse = true })
hl.bind(M .. " + mouse:273", hl.dsp.window.resize(), { mouse = true })

-- Multimedia keys (original, preserved)
hl.bind("XF86AudioRaiseVolume", exec("wpctl set-volume -l 1 @DEFAULT_AUDIO_SINK@ 5%+"))
hl.bind("XF86AudioLowerVolume", exec("wpctl set-volume @DEFAULT_AUDIO_SINK@ 5%-"))
hl.bind("XF86AudioMute", exec("wpctl set-mute @DEFAULT_AUDIO_SINK@ toggle"))
hl.bind("XF86AudioMicMute", exec("wpctl set-mute @DEFAULT_AUDIO_SOURCE@ toggle"))
hl.bind("XF86MonBrightnessUp", exec("brightnessctl s 10%+"))
hl.bind("XF86MonBrightnessDown", exec("brightnessctl s 10%-"))
hl.bind("XF86AudioNext", exec("playerctl next"))
hl.bind("XF86AudioPause", exec("playerctl play-pause"))
hl.bind("XF86AudioPlay", exec("playerctl play-pause"))
hl.bind("XF86AudioPrev", exec("playerctl previous"))