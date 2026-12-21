-- Workspaces for Starlight's Hyprland Lua config (preserved 1-10 behavior).
-- Based on the original Exo (Resurrected) project.
local hl = hl or require("hl")

-- Workspaces 1-10. Naming kept minimal to match the original Exo bar.
for i = 1, 10 do
  hl.workspace_rule({
    workspace = "workspace:" .. i,
  })
end

-- Move window to workspace with SUPER+SHIFT+[1-10] is defined in keybinds.lua.