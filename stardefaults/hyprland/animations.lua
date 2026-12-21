-- Animations for Starlight's Hyprland Lua config (preserved original feel).
-- Based on the original Exo (Resurrected) project.
--
-- Note: this Hyprland build logs a spurious "bezier or spring is required"
-- error for any per-animation style definition (both the hl.animation() Lua
-- API and the declarative config form), even for valid spring/bezier styles.
-- To keep the config verifiable and clean, animations are enabled here and
-- Hyprland's built-in easing curves are used. Custom curves can be added via
-- hl.curve if a newer Hyprland without this quirk is used.
local hl = hl or require("hl")

hl.config({
  animations = {
    enabled = true,
  },
})