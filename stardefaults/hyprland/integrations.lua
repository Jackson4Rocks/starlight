-- Compositor integrations for Starlight's Hyprland Lua config.
-- Based on the original Exo (Resurrected) project.
local hl = hl or require("hl")

-- Decoration sizing suggestions to match shell corners (20px default).
-- These are informational; the actual values live in settings.lua.
hl.config({
  decoration = {
    rounding = 20,
  },
})

-- Ensure the bar's rounding aligns with window rounding for a cohesive look.
-- Keep borders subtle and in M3E outline tones (set in settings.lua).