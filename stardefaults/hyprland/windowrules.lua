-- Window rules for Starlight's Hyprland Lua config (preserved original rules).
-- Based on the original Exo (Resurrected) project.
local hl = hl or require("hl")

-- Ignore maximize requests from all apps.
hl.window_rule({
  name = "suppress-maximize-events",
  match = { class = ".*" },
  suppress_event = "maximize",
})

-- Fix dragging issues with XWayland.
hl.window_rule({
  name = "fix-xwayland-drags",
  match = {
    class = "^$",
    title = "^$",
    xwayland = true,
    float = true,
    fullscreen = false,
    pin = false,
  },
  no_focus = true,
})

-- Hyprpicker / selection layers should not animate.
hl.layer_rule({
  name = "hyprpicker-no-anim",
  match = { namespace = "hyprpicker" },
  no_anim = true,
})
hl.layer_rule({
  name = "selection-no-anim",
  match = { namespace = "selection" },
  no_anim = true,
})