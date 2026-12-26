<div align="center">

<img src="branding/starlight-banner.jpeg" alt="Starlight" width="92%">

# ✨ Starlight

**An Expressive Shell for Hyprland**

*An Ignis-powered desktop shell shaped by Material 3 Expressive.*

[![GitHub stars](https://img.shields.io/github/stars/Jackson4Rocks/starlight?style=flat&color=8ceaff)](https://github.com/Jackson4Rocks/starlight/stargazers)
[![Last commit](https://img.shields.io/github/last-commit/Jackson4Rocks/starlight?style=flat&color=8ceaff)](https://github.com/Jackson4Rocks/starlight/commits/main)
[![License](https://img.shields.io/github/license/Jackson4Rocks/starlight?style=flat&color=8ceaff)](LICENSE)

[Website](https://jackson4rocks.github.io/starlight/) · [Installation](#installation) · [Issues](https://github.com/Jackson4Rocks/starlight/issues)

</div>

---

## 🌌 About

Starlight is a modular Linux desktop shell built with **[Ignis](https://github.com/ignis-sh/ignis)** for **Hyprland**. Its visual language takes inspiration from **Material 3 Expressive**: tonal surfaces, expressive shapes, thoughtful spacing, and fluid motion, with dynamic colours generated from your wallpaper.

The project continues the work started by [Exo](https://github.com/debuggyo/Exo), the original Ignis shell by **[debuggyo](https://github.com/debuggyo)**. Starlight is a heavily adapted continuation with its own design direction and features.

Starlight is still a work in progress. Features, defaults, and installation behavior may change.

## ✨ Features

- 🎨 **Material 3 Expressive design** — consistent surfaces, shapes, typography, and motion across the shell.
- 📊 **Desktop bar** — workspace and system widgets in a cohesive shell layout.
- 🎛️ **Quick Center** — convenient access to common system controls.
- 🚀 **Application launcher** — search and launch applications.
- ⚙️ **Settings** — configure the shell and its appearance.
- 🔔 **Notifications and OSD** — integrated notifications and on-screen feedback.
- 🔋 **Power menu and calendar** — quick access to session actions and date information.
- 📋 **Clipboard manager** — browse clipboard history with the configured clipboard backend.
- 🖼️ **Wallpaper picker** — select wallpapers and update the generated colour palette.
- 🪟 **Overview** — a dedicated view for navigating windows and workspaces.
- 🌈 **Dynamic theming** — [Matugen](https://github.com/InioX/matugen) generates a palette from your wallpaper.
- 🐱 **Kitty and Fastfetch configs** — matching terminal appearance and startup information.
- 🎥 **Capture and recording helpers** — screenshot shortcuts and optional screen-recording integration.
- 🐧 **Hyprland configuration** — native Lua configuration for Hyprland 0.55+.

## 📸 Screenshots

<div align="center">
  <img src="starshots/Screenshot%20-%201.png" alt="Starlight screenshot 1" width="32%">
  <img src="starshots/Screenshot%20-%202.png" alt="Starlight screenshot 2" width="32%">
  <img src="starshots/Screenshot%20-%203.png" alt="Starlight screenshot 3" width="32%">
  <img src="starshots/Screenshot%20-%204.png" alt="Starlight screenshot 4" width="32%">
  <img src="starshots/Screenshot%20-%205.png" alt="Starlight screenshot 5" width="32%">
  <img src="starshots/Screenshot%20-%206.png" alt="Starlight screenshot 6" width="32%">
  <img src="starshots/Screenshot%20-%207.png" alt="Starlight screenshot 7" width="32%">
  <img src="starshots/Screenshot%20-%208.png" alt="Starlight screenshot 8" width="32%">
  <img src="starshots/Screenshot%20-%209.png" alt="Starlight screenshot 9" width="32%">
</div>

## 📋 Requirements

- A Linux system running a **Wayland** session.
- **Hyprland 0.55 or newer** for the native Lua configuration.
- A supported distribution/package manager for automatic dependency installation.

**Arch Linux is the recommended environment.** The installer can also handle dependency setup on supported Fedora- and Debian-based systems, but package availability and naming may vary. Some integrations are optional and are only available when their corresponding applications or services are installed.

## 🚀 Installation

Clone the repository and run the installer:

```bash
git clone https://github.com/Jackson4Rocks/starlight.git
cd starlight
./install.sh --compositor hyprland
```

The installer handles dependency setup where supported, copies Starlight's configuration, and prepares the selected compositor configuration. Review its prompts before allowing package or configuration changes.

### ⚙️ Installer options

| Option | Purpose |
| --- | --- |
| `--compositor auto` | Detect the available compositor configuration (default). |
| `--compositor hyprland` | Install the Hyprland configuration. |
| `--skip-deps` | Skip automatic dependency installation. |
| `--no-wallpaper` | Skip copying the default wallpaper and generating colours from it. |
| `--dry-run` | Preview the installer actions without applying them. |
| `--uninstall` | Remove Starlight-managed configuration files. |
| `--uninstall --yes` | Run the uninstall flow without confirmation prompts. |

For example, to preview a Hyprland installation:

```bash
./install.sh --compositor hyprland --dry-run
```

The installer backs up files it replaces. It also preserves user settings and generated colour files when updating an existing installation.

## 🔄 Updating

From your Starlight checkout:

```bash
cd starlight
git pull
./install.sh --compositor hyprland
```

Running the installer again applies the current repository configuration while keeping the supported user settings and creating backups of replaced files.

## 🗑️ Uninstalling

From the repository directory:

```bash
./install.sh --uninstall
```

The uninstaller removes Starlight-managed files. Modified files are left alone; review the installer output before removing any remaining backups or dependencies.

## ⌨️ Default keybindings

The following shortcuts are defined in `stardefaults/hyprland/keybinds.lua`. `Super` is the modifier key configured by the default setup.

| Shortcut | Action |
| --- | --- |
| `Super + D` | Application launcher |
| `Super + I` or `Super + H` | Starlight Settings |
| `Super + A` | Quick Center |
| `Super + Escape` | Power menu |
| `Super + O` | Overview |
| `Super + W` | Wallpaper picker |
| `Super + C` | Clipboard manager |
| `Super + L` | Lock session |
| `Super + T` | Terminal |
| `Super + E` | File manager |
| `Super + F` | Firefox |
| `Super + Shift + F` | Toggle fullscreen |
| `Super + Q` | Close active window |
| `Super + V` | Toggle floating |
| `Super + Tab` | Previous workspace |
| `Print` | Screenshot |
| `Shift + Print` | Region screenshot |
| `Alt + Print` | Active-window screenshot |
| `Super + Shift + Alt + R` | Screen recording |
| `Super + Alt + R` | Window/portal recording |

Volume, microphone, brightness, and media controls are also mapped to their respective multimedia keys. Edit the Lua files in `stardefaults/hyprland/` to customize the Hyprland defaults.

## 🗂️ Repository layout

```text
starlight/
├── ignis/                 # Ignis shell and UI modules
├── matugen/               # Dynamic colour templates and config
├── stardefaults/
│   └── hyprland/           # Hyprland Lua configuration
├── fastfetch/              # Fastfetch configuration and artwork
├── kitty/                  # Kitty terminal configuration
├── wallpapers/             # Included wallpapers
├── starshots/              # Project screenshots
├── install.sh              # Installer and uninstaller
└── docs/                   # Project website
```

## 🛠️ Troubleshooting

**The shell does not start**

- Check that your Hyprland session is running and that the installed Ignis version is available.
- Run `ignis init` from a terminal to see startup errors.
- Check the terminal output and your user journal for missing dependencies or Python errors.

**Dynamic colours do not update**

- Verify that Matugen and a supported wallpaper daemon are installed.
- Check the configuration under `~/.config/matugen/`.
- Try selecting a wallpaper again from Starlight's wallpaper picker.

**A shortcut or integration does not work**

- Confirm that the required application or command is installed.
- Check the corresponding binding in `stardefaults/hyprland/keybinds.lua`.
- For screenshots, make sure `grim`, `slurp`, and `wl-clipboard` are available.

For bugs and feature requests, [open an issue](https://github.com/Jackson4Rocks/starlight/issues).

## 🙏 Credits

- **[debuggyo](https://github.com/debuggyo)** — creator of [Exo](https://github.com/debuggyo/Exo), the original project Starlight is derived from.
- **[Ignis](https://github.com/ignis-sh/ignis)** — the shell framework.
- **[Matugen](https://github.com/InioX/matugen)** — dynamic colour generation.
- **[Material 3](https://m3.material.io/)** — design language inspiration.
- **[Illogical Impulse](https://github.com/end-4/dots-hyprland)** — design inspiration.

**Maintainer:** Leon Sony ([Jackson4Rocks](https://github.com/Jackson4Rocks))

---

<div align="center">

**[Website](https://jackson4rocks.github.io/starlight/)** · **[GitHub](https://github.com/Jackson4Rocks/starlight)** · **[Report an issue](https://github.com/Jackson4Rocks/starlight/issues)**

</div>
