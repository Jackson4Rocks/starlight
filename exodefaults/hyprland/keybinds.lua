-- Keyboard shortcuts for Exo's Hyprland Lua config.
--
-- PRIORITY 1: Explicitly specified Exo shortcuts (win over original presets).
-- PRIORITY 2: Original Exo presets for everything else (preserved).
-- No duplicate bindings.
--
-- Hyprland 0.55+ Lua API: window actions use hl.dsp.window.* functions,
-- while workspace/overview/focus navigation use hl.dispatch("<cmd>") which is
-- stable across 0.5x releases.

-- Hyprland provides the `hl` API as a global; the require is only a fallback.
local hl = hl or require("hl")
local vars = dofile("variables.lua")

local M = vars.mainMod

local function bind(keys, dispatcher)
  hl.bind(keys, dispatcher)
end

local function exec(cmd)
  return hl.dsp.exec_cmd(cmd)
end

-- ===== Priority 1: Explicit Exo shortcuts =====
bind(M .. " + D", exec("ignis toggle-window Launcher"))
bind(M .. " + I", exec("ignis toggle-window Settings"))
bind(M .. " + A", exec("ignis toggle-window QuickCenter"))
bind(M .. " + Escape", exec("ignis toggle-window PowerMenu"))
bind(M .. " + O", function() hl.dispatch("toggleoverview") end)
bind(M .. " + Shift + S", exec([[
  sh -c 'f=~/Pictures/Screenshots/$(date +%s).png; grim -g "$(slurp)" "$f"; wl-copy < "$f"'
]]))
bind(M .. " + Alt + R", exec("ignis run-command recorder-record-portal"))
bind(M .. " + Shift + Alt + R", exec("ignis run-command recorder-record-screen"))
bind(M .. " + L", exec("hyprlock"))
bind(M .. " + T", exec(vars.terminal))
bind(M .. " + E", exec(vars.fileManager))
bind(M .. " + Q", hl.dsp.window.close())
bind(M .. " + F", hl.dsp.window.fullscreen())
bind(M .. " + V", hl.dsp.window.float())
bind(M .. " + Tab", function() hl.dispatch("workspace prev") end)

-- ===== Priority 2: Original Exo presets (preserved, no duplicates) =====
bind(M .. " + P", hl.dsp.window.pseudo())
bind(M .. " + J", function() hl.dispatch("togglesplit") end)
bind(M .. " + Shift + C", exec("hyprpicker -a"))
bind(M .. " + KP_Delete", exec("prismlauncher"))
bind(M .. " + C", exec("code"))

-- Move focus with arrows (original)
bind(M .. " + Left", function() hl.dispatch("movefocus l") end)
bind(M .. " + Right", function() hl.dispatch("movefocus r") end)
bind(M .. " + Up", function() hl.dispatch("movefocus u") end)
bind(M .. " + Down", function() hl.dispatch("movefocus d") end)

-- Workspaces 1-10 (original)
for i = 1, 10 do
  local key = (i == 10) and "0" or tostring(i)
  bind(M .. " + " .. key, function() hl.dispatch("workspace " .. i) end)
  bind(M .. " + Shift + " .. key, function() hl.dispatch("movetoworkspace " .. i) end)
end

-- Scroll workspaces (original)
bind(M .. " + mouse_down", function() hl.dispatch("workspace e-1") end)
bind(M .. " + mouse_up", function() hl.dispatch("workspace e+1") end)

-- Move/resize with mouse (original)
hl.bind(M .. " + mouse:272", function() hl.dispatch("movewindow") end)
hl.bind(M .. " + mouse:273", function() hl.dispatch("resizewindow") end)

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