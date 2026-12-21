# Starlight Feature Audit

Audit of the Remix / lock screen / desktop widgets / Control Center /
Calendar & Notifications / clipboard / keyboard work. Every control was
traced: purpose → config key → backend → persistence → live effect.
Dead controls were fixed, connected, or removed. Nothing below is a
mockup.

## Fixed (was broken / disconnected)

- **Desktop widgets crashed on add**: windows were created with invalid
  `x=`/`y=` properties. Now positioned with layer-shell margins,
  monitored per-monitor, clamped to the monitor, collision-checked,
  draggable/resizable in edit mode (real `Gtk.GestureDrag`), persisted
  to `~/.config/ignis/widgets/layout.json` (monitor now saved — it was
  dropped on save before).
- **Music widget** polled `playerctl` with blocking subprocesses from
  the UI thread. Now uses the shared Ignis MPRIS service.
- **Visualizer** drew random noise (fake). Now renders the real cava
  spectrum (bars/wave/circular); without cava it says so.
- **System widget** crashed without psutil. Now reads `/proc` + sysfs
  through one shared stats reader.
- **Weather widget** ignored configured locations. Now geocodes via
  Open-Meteo and caches to `~/.cache/starlight/weather.txt` (also used
  by the lock screen).
- **Workspace bar switching on Hyprland 0.57 (Lua config)**: Ignis sends
  legacy `dispatch workspace N`, which the Lua config rejects. The bar,
  wheel scrolling and the overview now use
  `dispatch hl.dsp.focus({ workspace = N })` (verified live: clicking
  workspace 3 switches to it). Sliding active-pill animation existed
  and is kept.
- **Accent switching**: verified rapid successive changes coalesce
  (debounced worker), persist, and keep the shell responsive; fixed
  `cancelPreview()` generating a palette from an empty hex string.
  Matugen output is sass-validated with rollback to the last good
  palette, and the CSS file watcher that double-reloaded is disabled.
- **Wallpaper transitions/slideshow controls were decorative**: now
  wired (`swww --transition-type/-duration`, slideshow timer).
- **Clock-style typography controls (font/size/weight/date/weather/
  battery) were disconnected**: now persisted and applied to both the
  Remix preview and the generated hyprlock config.
- **Lock-screen settings** (dimming, blur, size, offset, element
  toggles) now regenerate `~/.config/hypr/hyprlock.conf` on change.
- **Presets/profiles** changed the colour scheme without regenerating
  the palette; profile application now re-runs Matugen.
- **Notification bell placement**: moved from the system-tray cluster
  into the bar clock/date pill (opens Calendar & Notifications focused
  on notifications, with count badge). Clicking the clock/date opens
  the same panel.
- **Control Center layout**: audio-device rows made the panel wider
  than its viewport, pushing the Wi-Fi/Bluetooth switches off-screen.
  Fixed widths + no horizontal scrolling; switches now visible.
- **Calendar panel** crashed on GTK4 `Gtk.Calendar.get_date()`
  (returns `GLib.DateTime`, not a tuple). Fixed.

## Implemented (was missing)

- **Control Center** (expanded Quick Center, same design language):
  expandable Wi-Fi (scan/connect/disconnect/forget via NetworkManager,
  graphical password prompt) and Bluetooth (scan/pair/connect/
  disconnect/remove via BlueZ/gnome-bluetooth), audio output/input
  selectors + per-app streams (PipeWire/GVC), brightness (existing,
  hidden when unsupported), night light (hyprsunset/wlsunset),
  caffeine (systemd-inhibit), airplane mode (nmcli), Do Not Disturb
  tile, mic mute, power-profile cycler (power-profiles-daemon, hidden
  when unavailable), MPRIS now-playing card (hidden with no player),
  compact system info, quick actions (screenshot/record/color picker/
  lock/clipboard/power menu, shown only when the backend exists).
  Notification history **removed** from the Control Center.
  Customization: per-section visibility + tile column count persist
  and apply on next open.
- **Calendar & Notifications panel**: month calendar with navigation,
  selected-date readout, countdown-widget events for the selected day
  plus upcoming countdowns; notification history with actions,
  dismiss, clear-all, DND toggle and unread count. Mutually exclusive
  with the Control Center and all other major surfaces via
  `modules/shell_manager.py`.
- **Clipboard Manager** (Super+C): cliphist backend, real text/image
  entries with decoded thumbnails, live search over the full history,
  keyboard navigation, copy/delete/pin (pinned texts persist in
  Starlight's own store and survive wipe), clear-all, pause (actually
  stops/starts the `wl-paste --watch` collection processes), history
  limit (cliphist `max_items`), session-only wipe. Collection watchers
  now actually start with the shell (previously nothing ran cliphist).
- **Keyboard & Shortcuts editor** (Settings › Keyboard): parses the
  *active* Hyprland Lua and Niri KDL configuration (actual files in
  use, including `include`d Niri files), lists every binding with its
  source file/line, records new combinations from the keyboard,
  detects conflicts against the real config and shows the conflicting
  action before offering Replace/Cancel. Writes are in-place,
  backed up, validated (`luac -p` / `niri validate`), reloaded, and
  rolled back on failure. Missing Starlight actions can be (re)bound;
  per-action and full resets use two-click confirmation.
- **Lock screen**: Pixel Double default (two-line HH/MM in hyprlock),
  all nine clock styles in the Remix gallery with real previews;
  `scripts/lockscreen.py` generates the hyprlock config (wallpaper,
  dimming/blur, pill input field, optional date/weather/battery/
  notification labels) from the persisted settings.
- **Overview** (Hyprland Super+O): real workspace/window list from
  compositor IPC; clicking switches workspace and focuses the window
  (Lua dispatcher form). Niri keeps its native overview.
- **Default keybinds** updated on both compositors + `stardefaults`:
  Super+D/I/A/Escape/O/C/L/T/E as specified, Super+F launches Firefox
  (with a notification when unavailable), Super+Shift+F fullscreen,
  Super+V float, Super+Tab previous workspace, Super+Shift+S region
  screenshot, Super+Shift+Alt+R / Super+Alt+R recording (existing
  recorder). Old Super+C (VS Code) moved to Super+Ctrl+C; old Super+F
  fullscreen moved to Super+Shift+F. PrintScreen: region,
  Shift+Print full screen, Alt+Print active window (Hyprland);
  Print/Shift+Print/Ctrl+Print/Alt+Print on Niri.
- **Desktop widget catalogue**: clock (digital/seconds/analog/world),
  countdown (title/date/yearly recurrence, editable in Remix),
  calendar, notes, timer, music, visualizer, weather (location
  editable), system monitor. Add creates a real bottom-layer desktop
  window below app windows; positions/sizes/monitors/options persist.

## Removed (dead or duplicate)

- Duplicate Remix "Clock Styles" category (merged into
  "Lock Screen & Clocks" to avoid two galleries/previews).
- Fake preview boxes (gradient placeholders) in the clock gallery —
  replaced with real mini previews of the actual clock widgets.
- Random-data visualizer animation, blocking `playerctl` polls,
  psutil-dependent system widget.
- Notification list from the Control Center (single history surface:
  the Calendar & Notifications panel).
- User-avatar lock-screen option: hyprlock has no avatar support, so
  the control was not shipped rather than faked.

## Known limitations (documented, not hidden)

- **Password shape indicators**: hyprlock (the secure PAM +
  ext-session-lock backend used on both Hyprland and Niri) renders
  uniform dots per character; varied per-character shapes are not
  supported by hyprlock/swaylock and cannot be done with an insecure
  GTK overlay. The pill field is implemented in hyprlock; failed auth
  leaves the session locked (hyprlock behaviour).
- **Analog/Lumen lock clocks**: hyprlock has no analog face; those
  styles fall back to large digital time in the real lock screen
  (animated previews in Remix are real). All other styles map
  directly (Pixel Double = two stacked HH/MM labels).
- **Control Center drag-to-reorder**: not implemented; visibility and
  column count are configurable instead (no fake edit mode shipped).
- **Calendar events**: sourced from Countdown-to-Day desktop widgets
  (no external calendar backend is configured on this system).
- **Overview thumbnails**: lists real windows with click-to-focus;
  no live window thumbnails (would need screencopy plumbing).
- **Niri lock**: hyprlock via ext-session-lock (works on Niri); the
  generated config is compositor-independent.

## Verified live on this machine

Profile: Hyprland 0.57 (Lua config), Ignis running from
`~/.config/ignis`, display scaling 1.5.

- Shell starts clean; all windows register (Bar, Settings, Launcher,
  PowerMenu, QuickCenter, CalendarPanel, Clipboard, Overview, OSD).
- Control Center: Wi-Fi shows connected SSID, Bluetooth/audio devices
  real, media card hides with no player, tiles toggle real backends.
- Calendar panel opens from the bar clock; exclusive-open closes the
  Control Center (no overlap either way).
- Clipboard: 750-entry cliphist history loads, search filters the full
  history, copy round-trip verified with `wl-paste`.
- Desktop widgets: add → real desktop windows at persisted,
  non-overlapping positions; removal persists.
- Workspace bar: clicking workspace 3 switches to it (verified via
  `hyprctl activeworkspace`); accent rapid-switch ×6 persists the last
  colour with the shell responsive throughout.
- Keyboard editor lists 54 parsed bindings from the live
  `keybinds.lua` with correct Super+C (Clipboard) / Super+F (Firefox)
  assignments; write path tested on a copy (conflict replace +
  `luac` validation + backup).
- PrintScreen binds verified via `hyprctl binds`; Niri config
  validated with `niri validate`.
- Actual lock/unlock was **not** automated (would lock the session);
  the generated hyprlock config was inspected instead.
