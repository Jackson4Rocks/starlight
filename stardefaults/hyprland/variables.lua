-- Variables for Starlight's Hyprland Lua config.
-- Based on the original Exo (Resurrected) project.
-- Colors are resolved at runtime from the Matugen-generated Hyprland color
-- file when present, otherwise sensible M3E cyan-blue fallbacks are used so the
-- shell never loses its palette.

local variables = {
  mainMod = "SUPER",
  terminal = "kitty",
  fileManager = "nautilus",

  -- M3E cyan-blue tonal fallbacks (overridden by matugen/hyprland colors when available).
  outline = "#6b7c8a",
  outline_variant = "#3a4a58",
  primary = "#00e5ff",
  on_primary = "#001a1f",
  surface = "#0a0f12",
  surface_container = "#10171c",
}

return variables