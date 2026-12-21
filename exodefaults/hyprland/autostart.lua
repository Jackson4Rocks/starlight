-- Autostart for Exo's Hyprland Lua config.
--
-- Hyprland's Lua API exposes `hl.exec_once` on versions that support it. This
-- build only exposes `hl.exec_cmd` (a keybind dispatcher), so autostart here
-- is applied defensively and the canonical `exec-once` lines are also provided
-- in hyprland.conf by the installer to guarantee the shell starts.
local hl = hl or require("hl")

local function exec_once(cmd, comment)
  if type(hl.exec_once) == "function" then
    hl.exec_once(cmd, comment)
  elseif type(hl.exec) == "function" then
    hl.exec(cmd, comment)
  else
    -- No startup exec API exposed by this Hyprland build; the installer
    -- writes equivalent `exec-once` lines into hyprland.conf instead.
    io.stderr:write("Exo: hl.exec_once/hl.exec not available; add exec-once manually: " .. cmd .. "\n")
  end
end

-- Start the Exo shell (Ignis) and the wallpaper daemon.
exec_once("ignis init", "Exo shell")
exec_once("swww-daemon", "Wallpaper daemon")