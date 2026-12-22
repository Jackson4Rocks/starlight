<div align="center">

![Starlight](branding/starlight-banner.jpeg)

**An Expressive Shell for Hyprland**

*Built with Ignis for the modern Wayland experience*

![Stars](https://img.shields.io/github/stars/Jackson4Rocks/starlight)
![Last Commit](https://img.shields.io/github/last-commit/Jackson4Rocks/starlight)


</div>

---

## ✨ Overview

**Starlight** is a sleek, modern desktop shell that brings **Material 3 Expressive (M3E)** design to your Wayland compositor. Designed specifically for Niri and Hyprland, Starlight provides a beautiful and functional interface built on the original Python-based **Ignis** framework (Ignis + Ignis GVC). This project is a heavily modified derivative of the original Exo Ignis implementation — it does **not** use AGS, Astal, Gnim, or GTK4.  **ITS STILL A WORK IN PROGRESS AND WILL BE UPDATED IN THE MEANTIME. WHEN IT IS FINISHED, A PROPER INSTALL COMMAND WITH THE PROPER INSTALLER WILL BE ADDED**

### Key Features

- 🎨 **Material 3 Expressive** - Expressive typography, tonal surfaces, elevation, and consistent design tokens across Bar, Launcher, Settings, Quick Center, Notifications, OSD, and Power Menu
- 🌊 **Wayland Native** - Built for the future of Linux desktop environments
- ⚙️ **Highly Customizable** - Dual bar layouts, per-monitor bars, moveable/toggleable modules, vertical/floating layouts
- 🎨 **Dynamic Theming** - Automatic Material You color generation with Matugen
- 🔒 **Lock Screen Theming** - Automatically themes Hyprlock (if installed)
- 📦 **Modular Design** - Enable or disable components as needed
- 🎥 **Screen Recording** - Full-screen, region, and portal/window recording with indicator and notifications
- 📋 **Clipboard & Media** - MPRIS media controls and clipboard integration
- 🪟 **Overview** - Functional workspace/window overview on both Niri and Hyprland
- 🧩 **Native Compositor Configs** - Niri in KDL; Hyprland in native Lua (0.55+)
- 📊 **System Monitor** - Live CPU, RAM, GPU, and Disk resource cards in Settings → About → System tab (reads `/proc`, `/sys`, `nvidia-smi`; no `psutil`, no fake readings)
- 🙏 **Credits Section** - Contributor rows with profile pictures and GitHub profile links in Settings → About

---

## 📸 Screenshots

![Starlight screenshot 1](./Screengrabs/Screenshot%202026-12-21%2023-32-04.png)
![Starlight screenshot 2](./Screengrabs/Screenshot%202026-12-21%2023-32-14.png)
![Starlight screenshot 3](./Screengrabs/Screenshot%202026-12-21%2023-33-17.png)
![Starlight screenshot 4](./Screengrabs/Screenshot%202026-12-21%2023-38-12.png)
![Starlight screenshot 5](./Screengrabs/Screenshot%202026-12-21%2023-38-19.png)

### Preview Recording

<video src="https://raw.githubusercontent.com/Jackson4Rocks/starlight/main/Screengrabs/preview.mp4" controls width="100%" preload="metadata"></video>

[▶ Watch or download the Starlight preview](./Screengrabs/preview.mp4)

## 📋 Dependencies

### Essential

- **Compositor**: [Niri](https://github.com/YaLTeR/niri) or [Hyprland](https://github.com/hyprwm/Hyprland)
- **Shell Framework**: [Ignis](https://github.com/ignis-sh/ignis) (git/dev version)
- **GVC**: [Ignis GVC](https://github.com/ignis-sh/ignis-gvc)
- **Color Generation**: [Matugen](https://github.com/InioX/matugen)
- **Wallpaper**: [swww](https://github.com/LGFae/swww)
- **Icons**: Material Symbols Font
- **Bluetooth**: `gnome-bluetooth`
- **GTK Theme**: `adw-gtk3`
- **Sass Compiler**: `dart-sass`

### Optional

- **Lock Screen**: [Hyprlock](https://github.com/hyprwm/hyprlock) - Automatically themed by Starlight
- **Expressive password shapes**: optional per-user Hyprlock build via `./build-hyprlock-m3.sh` (PAM and ext-session-lock retained)
- **Screen Recording**: `gpu-screen-recorder`
- **Region Selection**: `slurp` (for region recording)
- **GPU Monitoring**: `nvidia-smi` (for live GPU stats in System Monitor)

### Dependency Notes

- **Arch-based:** Most dependencies are available in the AUR. Use your preferred AUR helper (e.g., `yay -S <package_name>`). Ignis is available as `python-ignis-git`.
- **Fedora-based:** Use `dnf install <package_name>`. Some packages may have different names (e.g., `gnome-bluetooth-libs` instead of `gnome-bluetooth`).
- **Ubuntu-based:** Use `apt install <package_name>`. Some packages may have different names (e.g., `libgnome-bluetooth-3.0-13` instead of `gnome-bluetooth`).

Stock Hyprlock draws identical password dots. Run `./build-hyprlock-m3.sh`
from this repository to install Starlight's pinned, per-user Hyprlock build,
which keeps authentication in Hyprlock and varies the indicator shapes.

---

## 🚀 Installation

### Automatic Installation (Recommended)

The installer script automatically handles cloning, dependency installation, and configuration for Arch-based, Fedora-based, and Ubuntu-based distributions.

Starlight works best on **Arch** and many dependencies are known to have troubles installing on other distros, use at your own risk.

```bash
# Install prerequisites
sudo apt install curl git python3  # For Debian/Ubuntu
sudo dnf install curl git python3  # For Fedora
sudo pacman -S curl git python3    # For Arch

# Download and run installer
curl -sSL https://raw.githubusercontent.com/Jackson4Rocks/starlight/main/starlightinstall.py -o starlightinstall.py && python3 starlightinstall.py
```

The installer provides a menu with:
1. Fresh installation
2. Update
3. Repair (restore missing Starlight-owned files/configs)
4. Dry run (preview all changes)
5. Uninstall
6. Quit

It will:
- Install all required dependencies for your distribution (pacman/dnf/apt, with AUR helper only for AUR packages and never as root)
- Clone Starlight and set up configuration files
- Configure Matugen templates
- Set up GTK theme
- Install the **Niri** (`config.kdl`) or **Hyprland** (native Lua `hyprland.lua` + modules) configuration
- Back up existing configs before modifying them and preserve user preferences

---

## 🔄 Updating and Uninstalling

### Updating

Run the installer script again to update Starlight:

```bash
# If installed as system command
starlight-update

# Otherwise
python3 starlightinstall.py
```

### Uninstalling

Select "Uninstall Starlight" (option 5) from the script's main menu. The uninstaller will:
- Remove Starlight-owned files from `~/.config/ignis` and `~/.config/matugen` (user-added files are preserved)
- Remove the Hyprland Lua entry/modules and Niri config copied by the installer
- Remove the `starlight-update` command from `/usr/local/bin/`
- Ask before removing the default wallpaper from `~/Pictures/Wallpapers`

The installer also provides **Repair** (option 3) to restore missing Starlight-owned files, and **Dry Run** (option 4) to preview changes.

**Note:** The uninstaller will NOT remove installed dependencies or `.bak` backup files.

---

## 🔧 Manual Installation

If the automatic installer doesn't support your distribution, you can install manually.

### 1. Install Dependencies

Install all dependencies listed above using your distribution's package manager.

### 2. Clone and Copy Configuration

```bash
# Create ignis config directory if needed
mkdir -p ~/.config/ignis

# Clone repository
git clone https://github.com/Jackson4Rocks/starlight.git
cd starlight

# Copy configuration files
cp -r ignis ~/.config/
cp -r matugen ~/.config/
touch ~/.config/ignis/user_settings.json
```

### 3. Configure Matugen

Create the templates directory:
```bash
mkdir -p ~/.config/matugen/templates/
```

Create `~/.config/matugen/templates/colors.scss` with:
```scss
<* for name, value in colors *>
    ${{name}}: {{value.default.hex}};
<* endfor *>
```

Create or edit `~/.config/matugen/config.toml` and add:
```toml
[config.wallpaper]
command = "swww"
arguments = ["img", "--transition-type", "simple"]
set = true

[templates.ignis]
input_path = './templates/colors.scss'
output_path = '~/.config/ignis/colors.scss'
```

Optional: Install additional [Matugen Themes](https://github.com/InioX/matugen-themes/tree/main?tab=readme-ov-file#gtk)

### 4. Set GTK Theme

```bash
gsettings set org.gnome.desktop.interface gtk-theme "adw-gtk3"
```

### 5. Set Initial Wallpaper

```bash
matugen image /path/to/your/wallpaper
```

### 6. Configure Compositor Autostart

**For Niri** (`~/.config/niri/config.kdl`):
```kdl
spawn-at-startup "ignis" "init"
spawn-at-startup "swww-daemon"
```

**For Hyprland** (`~/.config/hypr/`): Starlight uses a native Lua configuration. Install the `stardefaults/hyprland/` directory (with `hyprland.lua` as the entry) to `~/.config/hypr/`. Hyprland 0.55+ loads `hyprland.lua` automatically. The equivalent autostart entries are:
```conf
exec-once = ignis init
exec-once = swww-daemon
```
These are included in `autostart.lua` (or the legacy `exec-once` lines when using the HCL fallback).

---

## ⌨️ Keybindings

Starlight defines its shortcuts in the compositor configuration (`stardefaults/niri/config.kdl` and `stardefaults/hyprland/`). The priority-1 shortcuts are:

| Shortcut | Action |
|----------|--------|
| Super + D | Application launcher |
| Super + I | Starlight Settings |
| Super + A | Quick Center |
| Super + Escape | Power menu |
| Super + O | Desktop overview |
| Super + Shift + S | Region screenshot (Niri screenshot picker / grim+slurp on Hyprland) |
| Super + Shift + Alt + R | Start/stop screen recording |
| Super + Alt + R | Window/portal recording where supported |
| Super + L | Lock screen |
| Super + T | Terminal |
| Super + E | File manager |
| Super + Q | Close active window |
| Super + F | Fullscreen |
| Super + V | Toggle floating |
| Super + Tab | Previous workspace |

All other original Exo preset bindings (workspace navigation, window movement/focus, monitor navigation, media keys, brightness keys) are preserved in both compositor configs. Conflicts resolve in favor of the shortcuts above.

### Commands

| Function | Command |
|----------|---------|
| Toggle App Launcher | `ignis toggle-window Launcher` |
| Toggle Settings Window | `ignis toggle-window Settings` |
| Toggle Power Menu | `ignis toggle-window PowerMenu` |
| Toggle Quick Center | `ignis toggle-window QuickCenter` |
| Record the screen | `ignis run-command recorder-record-screen` |
| Record a window/portal | `ignis run-command recorder-record-portal` |
| Set wallpaper | `ignis run-command set-wallpaper /path/to/image` |

### Example Niri Keybindings (priority-1 subset)

```kdl
binds {
    Mod+D { spawn "ignis" "toggle-window" "Launcher"; }
    Mod+I { spawn "ignis" "toggle-window" "Settings"; }
    Mod+A { spawn "ignis" "toggle-window" "QuickCenter"; }
    Mod+Escape { spawn "ignis" "toggle-window" "PowerMenu"; }
    Mod+O repeat=false { toggle-overview; }
    Mod+Shift+S { screenshot show-pointer=false; }
    Mod+Shift+Alt+R { spawn "ignis" "run-command" "recorder-record-screen"; }
    Mod+Alt+R { spawn "ignis" "run-command" "recorder-record-portal"; }
    Mod+L { spawn "hyprlock"; }
    Mod+T { spawn "kitty"; }
    Mod+E { spawn "nautilus"; }
    Mod+Q repeat=false { close-window; }
    Mod+F { fullscreen-window; }
    Mod+V { toggle-window-floating; }
    Mod+Tab { focus-workspace-previous; }
}
```

### Example Hyprland Keybindings (priority-1 subset)

Lua keybinds live in `stardefaults/hyprland/keybinds.lua`. Equivalent commands:
```lua
-- SUPER+D / I / A / Escape / O / L / T / E / Q / F / V / Tab are bound in keybinds.lua
hl.bind("SUPER + D", hl.dsp.exec_cmd("ignis toggle-window Launcher"))
hl.bind("SUPER + I", hl.dsp.exec_cmd("ignis toggle-window Settings"))
hl.bind("SUPER + A", hl.dsp.exec_cmd("ignis toggle-window QuickCenter"))
hl.bind("SUPER + Escape", hl.dsp.exec_cmd("ignis toggle-window PowerMenu"))
hl.bind("SUPER + O", function() hl.dispatch("toggleoverview") end)
hl.bind("SUPER + Shift + Alt + R", hl.dsp.exec_cmd("ignis run-command recorder-record-screen"))
hl.bind("SUPER + Alt + R", hl.dsp.exec_cmd("ignis run-command recorder-record-portal"))
hl.bind("SUPER + L", hl.dsp.exec_cmd("hyprlock"))
hl.bind("SUPER + Q", hl.dsp.window.close())
hl.bind("SUPER + F", hl.dsp.window.fullscreen())
hl.bind("SUPER + V", hl.dsp.window.float())
hl.bind("SUPER + Tab", function() hl.dispatch("workspace prev") end)
```

> Note: On Hyprland, region screenshot uses `grim` + `slurp` (see `keybinds.lua`); Niri uses its built-in screenshot picker.

---

## ⚙️ Configuration

### Settings Window

Starlight is configured entirely through its built-in **Settings Window**. All customization options are available through this graphical interface - there are no manual configuration files to edit.

Access the settings window using your configured keybinding or through the system menu.

### Available Customization Options

#### Layout & Modules
- **Dual Bar Layout**: Choose between single or dual bar configurations
- **Module Positioning**: Modules can be repositioned on the bar
- **Toggleable Modules**: Enable or disable individual bar components

#### Appearance
- **Theme Mode**: Switch between light and dark themes
- **Color Schemes**: Choose from Material You color schemes
- **Wallpaper Selection**: Set wallpaper with automatic color generation
- **Font Settings**: Customize font family and sizes

#### System
- **Network**: WiFi and network configuration
- **Bluetooth**: Bluetooth device management
- **Audio**: Audio device selection and volume controls
- **Display**: Brightness settings and display configuration

#### System Monitor (About tab)
- **Live Resource Cards**: Real-time CPU, RAM, GPU, and Disk usage with progress bars
- **CPU**: Usage percent + model name (reads `/proc/stat` and `/proc/cpuinfo`)
- **RAM**: Usage percent + used/total GiB (reads `/proc/meminfo`)
- **GPU**: Usage percent + model + VRAM used/total (reads `nvidia-smi` or `/sys/class/drm`)
- **Disk**: Usage percent + used/total GiB (reads `shutil.disk_usage`)
- **Update Interval**: Cards refresh every 2 seconds on the GTK main loop (non-blocking)

#### Credits (About tab)
- **Contributor Rows**: Project Maintainer and Special Thanks with profile pictures
- **GitHub Buttons**: Open contributor GitHub profiles directly from the settings window

### Automatic Theming

When you change your wallpaper through the settings window, Starlight automatically:
- Generates a Material You color scheme using Matugen
- Updates the shell theme to match your wallpaper
- Updates GTK applications with the new theme
- **Automatically themes Hyprlock** (if installed) - no configuration needed!

The theming is seamless and requires no manual intervention.

---

## 🎨 Recommended Compositor Settings

For optimal visual consistency, configure your compositor with these settings:

| Option | Value |
|--------|-------|
| Outer Margin | 5 |
| Border Radius | 20 |

This ensures window corners match the screen/bar corners. These can be adjusted to your preference - the radius typically looks best when set to `25 - Margin`.

**Note:** If you don't use bar or screen corners, these values can be customized freely. Future updates will make this automatic through the settings window.

---

## 🐛 Troubleshooting

### Common Issues

**Starlight doesn't start / Black screen:**
- Ensure Ignis (git/dev version) is properly installed: `ignis --version`
- Check that your compositor is running
- Verify all essential dependencies are installed
- Try running `ignis init` manually from terminal to see error messages

**Dynamic theming not working:**
- Check that Matugen is installed and configured: `matugen --version`
- Verify Matugen templates are correctly set up in `~/.config/matugen/`
- Try setting a wallpaper through the settings window
- Check terminal output for Matugen errors

**Screen recording not working:**
- Ensure `gpu-screen-recorder` is installed
- For region recording, ensure `slurp` is installed
- Check permissions for screen capture
- For Niri portal recording, ensure `xdg-desktop-portal-gnome` or another portal is running

**GTK apps not themed:**
- Verify `adw-gtk3` theme is installed
- Check GTK theme setting: `gsettings get org.gnome.desktop.interface gtk-theme`
- Set theme if needed: `gsettings set org.gnome.desktop.interface gtk-theme "adw-gtk3"`
- Add `@import 'colors.css'` to the top of `~/.config/gtk-3.0/gtk.css` and `~/.config/gtk-4.0/gtk.css`

**System Monitor cards show "Unavailable":**
- CPU/RAM/Disk: Ensure `/proc/stat`, `/proc/meminfo`, and `/` are readable (standard on Linux)
- GPU: Install `nvidia-smi` for NVIDIA cards, or ensure `/sys/class/drm/card*/device/gpu_busy_percent` exists for integrated GPUs
- Cards auto-update every 2 seconds; values appear shortly after opening the About tab

### Getting Help

- 📝 Check the [Starlight Issues](https://github.com/Jackson4Rocks/starlight/issues) page for known problems
- 🐛 Report bugs with detailed logs and system information

---

## 🙏 Credits

- [Ignis](https://github.com/ignis-sh/ignis) - The powerful framework that makes Starlight possible
- Original [Exo](https://github.com/debuggyo/Exo) project - The foundation this build is derived from
- [linkfrg's dotfiles](https://github.com/linkfrg/dotfiles) - Inspiration and guidance
- [Material 3 Guidelines](https://m3.material.io/) - Design principles and specifications
- [Illogical Impulse](https://github.com/end-4/dots-hyprland) - Design inspiration
- [Niri](https://github.com/YaLTeR/niri) - Beautiful scrollable tiling compositor
- [Hyprland](https://github.com/hyprwm/Hyprland) - Dynamic tiling compositor

### Starlight Contributors

- **Leon Sony (Jackson4Rocks)** - Project Maintainer
- **[debuggyo](https://github.com/debuggyo)** - Original creator of Exo; special thanks for the foundation Starlight builds upon

## 🌱 Continuing the Legacy

Starlight is an independent derivative of **[Exo](https://github.com/debuggyo/Exo)**, the original shell project created by **[debuggyo](https://github.com/debuggyo)**. Exo is the foundation from which Starlight grew, and its ideas, implementation, and the work put into it deserve to be recognised.

This project is intended to carry that work forward with gratitude: to keep building on the foundation, evolve the experience in Starlight's own direction, and preserve the spirit of the original project rather than erase where it came from. The original creator remains an important part of this story. Starlight exists because of the groundwork laid by Exo and the effort of the person who created it, and that legacy will continue to be acknowledged as the project moves ahead.

---

---

<div align="center">

**[⭐ Star Starlight](https://github.com/Jackson4Rocks/starlight)** • **[🐛 Report Issues](https://github.com/Jackson4Rocks/starlight/issues)**

</div>
