-- Variables for Exo's Hyprland Lua config.
-- Colors are resolved at runtime from the Matugen-generated Hyprland color
-- file when present, otherwise sensible M3 tonal fallbacks are used so the
-- shell never loses its palette.

local variables = {
  mainMod = "SUPER",
  terminal = "kitty",
  fileManager = "nautilus",

  -- M3E tonal fallbacks (overridden by matugen/hyprland colors when available).
  outline = "#7d7b84",
  outline_variant = "#49454f",
  primary = "#d0bcff",
  on_primary = "#381e72",
  surface = "#1d1b20",
  surface_container = "#211f26",
}

return variables