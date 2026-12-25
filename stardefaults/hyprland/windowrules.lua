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

-- Starlight shell surfaces: compositor-backed blur.
--
-- Ignis windows are layer-shell surfaces (see namespace= in
-- ignis/modules/). Hyprland's global decoration.blur only covers toplevel
-- windows; layer surfaces need an explicit blur effect. The blur respects
-- each surface's alpha channel by default (ignore_alpha stays false), so
-- only the painted, translucent panel area is blurred -- the transparent
-- margins around floating panels stay clear and there is no rectangular
-- halo. Surfaces keep their rounded corners and borders from SCSS.
--
-- Deliberately excluded: screen corners (screen_corner_*), desktop widgets
-- (desktop-widget-*), the wallpaper daemon (awww-daemon) and hyprpicker --
-- blurring those would halo or waste GPU. Kitty (a toplevel window) is
-- covered by decoration.blur plus its own background_opacity/background_blur.
local shell_blur_namespaces = {
  "^Bar[0-9]+$",
  "QuickCenter",
  "Launcher",
  "PowerMenu",
  "notification",
  "OSD",
  "Overview",
  "Clipboard",
  "CalendarPanel",
  "WallpaperPicker",
}

for i, ns in ipairs(shell_blur_namespaces) do
  hl.layer_rule({
    name = "starlight-blur-" .. i,
    match = { namespace = ns },
    blur = true,
  })
end