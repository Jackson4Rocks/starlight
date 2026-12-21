-- Hyprland 0.55+ native Lua configuration for Starlight.
-- Based on the original Exo (Resurrected) project.
-- Requires Hyprland >= 0.55 (native Lua config support).
-- Entry point: ~/.config/hypr/hyprland.lua
--
-- Hyprland does NOT necessarily run with the config directory as its working
-- directory (e.g. when launched nested or via start-hyprland), so sibling
-- modules must be loaded relative to this file's own location.

-- Hyprland provides the `hl` API as a global; the require is only a fallback.
local hl = hl or require("hl")

local function script_dir()
  local source = debug.getinfo(1, "S").source
  if source:sub(1, 1) == "@" then
    source = source:sub(2)
  end
  return source:match("(.*/)") or ""
end

local dir = script_dir()
local function load(name)
  return dofile(dir .. name)
end

local settings = load("settings.lua")
local monitors = load("monitors.lua")
local env = load("environment.lua")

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
load("keybinds.lua")
load("animations.lua")
load("windowrules.lua")
load("workspaces.lua")
load("autostart.lua")
load("integrations.lua")