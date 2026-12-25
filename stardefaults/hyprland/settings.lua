-- Shared settings for Starlight's Hyprland Lua config.
-- Based on the original Exo (Resurrected) project.
-- Colors are read from the Matugen-generated Hyprland colors file when
-- available; otherwise sensible M3 tonal fallbacks are used.

-- Load variables.lua relative to this file (Hyprland's cwd is not reliable).
local function sibling(name)
  local src = debug.getinfo(1, "S").source
  if src:sub(1, 1) == "@" then
    src = src:sub(2)
  end
  return dofile((src:match("(.*/)") or "") .. name)
end

local variables = sibling("variables.lua")

local settings = {
  general = {
    gaps_in = 2,
    gaps_out = 5,
    border_size = 1,
    col = {
      active_border = { colors = { variables.outline, variables.outline } },
      inactive_border = { colors = { variables.outline_variant, variables.outline_variant } },
    },
    resize_on_border = false,
    allow_tearing = false,
  },
  decoration = {
    rounding = 20,
    active_opacity = 1.0,
    inactive_opacity = 1.0,
    shadow = {
      enabled = true,
      range = 30,
      render_power = 3,
      color = "rgba(0,0,0,0.27)",
      offset = "0 5",
    },
    -- Compositor blur behind translucent windows/layer surfaces.
    -- Tuned for Starlight's frosted AMOLED surfaces: soft radius,
    -- moderate passes, gentle darkening so text stays legible.
    blur = {
      enabled = true,
      size = 8,
      passes = 3,
      brightness = 0.75,
      vibrancy = 0.4,
      vibrancy_darkness = 0.35,
    },
  },
  dwindle = { preserve_split = true },
  master = { new_status = "master" },
  misc = {
    force_default_wallpaper = -1,
    disable_hyprland_logo = false,
  },
}

return settings