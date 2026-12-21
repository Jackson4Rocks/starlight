-- Hyprland 0.55+ native Lua configuration for Exo (Resurrected).
-- Requires Hyprland >= 0.55 (native Lua config support).
-- Entry point: ~/.config/hypr/hyprland.lua
--
-- Hyprland executes the entry file with the config directory as the working
-- directory, so sibling modules can be loaded with dofile("<name>.lua").

-- Hyprland provides the `hl` API as a global; the require is only a fallback.
local hl = hl or require("hl")

local settings = dofile("settings.lua")
local monitors = dofile("monitors.lua")
local env = dofile("environment.lua")

-- Apply shared settings (general, decoration, dwindle, master, misc).
hl.config(settings)

-- Monitors.
for _, m in ipairs(monitors) do
  hl.monitor(m)
end

-- Environment variables.
for k, v in pairs(env) do
  hl.env(k, tostring(v))
end

-- Keybinds, animations, rules, workspaces, autostart, integrations.
dofile("keybinds.lua")
dofile("animations.lua")
dofile("windowrules.lua")
dofile("workspaces.lua")
dofile("autostart.lua")
dofile("integrations.lua")