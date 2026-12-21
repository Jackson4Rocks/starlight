-- Autostart for Starlight's Hyprland Lua config.
-- Based on the original Exo (Resurrected) project.
--
-- Hyprland 0.57's Lua API has no hl.exec_once; the supported pattern (see
-- Hyprland's shipped default config) is subscribing to "hyprland.start" and
-- calling hl.exec_cmd there. This runs once at startup, not on reloads.

local hl = hl or require("hl")

hl.on("hyprland.start", function()
  -- Start the Starlight shell (Ignis) and the wallpaper daemon.
  hl.exec_cmd("ignis init")
  hl.exec_cmd("swww-daemon")
end)
