<!-- Starlight README -->
<div align="center">

<img src="branding/starlight-banner.jpeg" alt="Starlight" width="100%">

# Starlight

### An Expressive Shell for Hyprland

A custom Linux desktop shell built with **Ignis**, shaped by **Material 3 Expressive**.

[![Stars](https://img.shields.io/github/stars/Jackson4Rocks/starlight?style=flat-square)](https://github.com/Jackson4Rocks/starlight/stargazers)
[![Last Commit](https://img.shields.io/github/last-commit/Jackson4Rocks/starlight?style=flat-square)](https://github.com/Jackson4Rocks/starlight/commits/main)
[![License](https://img.shields.io/github/license/Jackson4Rocks/starlight?style=flat-square)](LICENSE)

</div>

---

## About

**Starlight** is an expressive desktop shell for Linux, designed around the **Hyprland** Wayland compositor. It is built on [Ignis](https://github.com/ignis-sh/ignis), a Python and GTK-based shell framework, with a custom interface inspired by **Material 3 Expressive (M3E)**.

Starlight continues the work and ideas of [Exo](https://github.com/debuggyo/Exo), evolving that foundation into its own shell with a distinct visual identity, expanded customization, and a focus on a cohesive desktop experience.

Starlight is a shell, not a Linux distribution or a window manager. It runs inside an existing Hyprland session.

## Screenshots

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

[Watch the Starlight preview](docs/assets/preview.mp4)

## Features

- **Material 3 Expressive interface** — expressive shapes, rounded surfaces, motion, tonal color, and a consistent visual language across the shell.
- **Customizable bar** — single or dual bars, placement and layout options, and configurable module visibility and positioning.
- **Quick Center** — quick settings for network, Bluetooth, audio, media, calendar, timers, notifications, system information, and other actions.
- **Dynamic theming** — generate wallpaper-based palettes with [Matugen](https://github.com/InioX/matugen), with dark mode, automatic dark mode, custom accents, and an AMOLED option.
- **Remix settings** — customize shell appearance, animations, wallpaper behavior, desktop widgets, clipboard behavior, Control Center tiles, and lock-screen presentation.
- **Wallpaper experience** — wallpaper gallery, favourites, transitions, optional slideshow, and automatic color updates.
- **Lock-screen integration** — generate and update [Hyprlock](https://github.com/hyprwm/hyprlock) settings from Starlight's lock-screen options.
- **Clipboard manager** — searchable clipboard history with thumbnail support and configurable history behavior.
- **Desktop utilities** — workspace overview, notifications, OSD, calendar, desktop widgets, screen corners, and a power menu.
- **Screenshots and recording** — screenshot actions and screen/window recording integrations when the relevant tools are installed.
- **Kitty + Fastfetch integration** — Starlight-provided configuration and branding for the terminal experience.

## How it is built

| Component | Implementation |
| --- | --- |
| Shell framework | [Ignis](https://github.com/ignis-sh/ignis) |
| Main shell code | Python |
| Styling | SCSS, compiled with Dart Sass |
| Dynamic colors | [Matugen](https://github.com/InioX/matugen) |
| Compositor configuration | Hyprland native Lua configuration |
| Terminal setup | Kitty + Fastfetch |

The Hyprland configuration uses the native Lua configuration API. **Hyprland 0.55 or newer** is required for the shipped Lua configuration.

## Installation

> Run the installer as your regular user. Do **not** run it as root. It may use `sudo` when installing system packages.

### 1. Clone Starlight

```bash
git clone https://github.com/Jackson4Rocks/starlight.git
cd starlight
```

### 2. Run the installer

```bash
./install.sh --compositor hyprland
```

The installer sets up Starlight's Ignis and Matugen configuration, the Hyprland Lua configuration, terminal/Fastfetch files, and the default wallpaper. It also attempts to install dependencies on supported distributions.

The installer includes best-effort package setup for **Arch Linux, Fedora, and Debian-based distributions**. Package availability and package names can vary. On other distributions, install the dependencies yourself and use `--skip-deps`.

### Installer options

| Command | Purpose |
| --- | --- |
| `./install.sh --compositor hyprland` | Install the Hyprland configuration |
| `./install.sh --dry-run --compositor hyprland` | Preview the install without changing files |
| `./install.sh --skip-deps --compositor hyprland` | Skip package installation |
| `./install.sh --no-wallpaper --compositor hyprland` | Do not copy the default wallpaper or generate colors from it |
| `./install.sh --uninstall` | Remove Starlight-owned configuration files |
| `./install.sh --uninstall --yes` | Confirm uninstall prompts automatically |

Running the installer again updates an existing setup. Files that need replacing are backed up alongside the originals with a timestamped `.bak.*` suffix. Your existing Starlight settings and generated color files are carried over during an update.

## Requirements

The installer can set up many of the dependencies below. Install any missing packages manually when using an unsupported distribution or `--skip-deps`.

**Core requirements**

- Linux running a Wayland session with **Hyprland 0.55+**
- [Ignis](https://github.com/ignis-sh/ignis) and [Ignis GVC](https://github.com/ignis-sh/ignis-gvc)
- [Matugen](https://github.com/InioX/matugen)
- Dart Sass (the `sass` command)
- [swww](https://github.com/LGFae/swww) or a compatible `awww` wallpaper daemon
- `wl-clipboard` and `cliphist` for clipboard integration
- Kitty and Fastfetch
- Material Symbols font and the GTK theme dependencies used by Ignis

**Used by specific features**

- `grim` and `slurp` — screenshot and region-selection actions
- [Hyprlock](https://github.com/hyprwm/hyprlock) — lock-screen integration
- `gpu-screen-recorder` — screen recording
- `playerctl` — media key support
- `brightnessctl` and `wpctl` — brightness and audio controls
- `hyprpicker` — color picker shortcut

Some integrations are optional; the related features will be unavailable until their dependencies are installed.

## Keybindings

The shipped Hyprland configuration uses **Super** as its main modifier.

| Shortcut | Action |
| --- | --- |
| `Super + D` | Application launcher |
| `Super + H` or `Super + I` | Starlight settings |
| `Super + A` | Quick Center |
| `Super + Escape` | Power menu |
| `Super + O` | Overview |
| `Super + W` | Wallpaper picker |
| `Super + C` | Clipboard manager |
| `Super + L` | Lock session |
| `Super + T` | Terminal |
| `Super + E` | File manager |
| `Super + F` | Launch Firefox |
| `Super + Shift + F` | Toggle fullscreen |
| `Super + Q` | Close active window |
| `Super + V` | Toggle floating |
| `Super + Tab` | Previous workspace |
| `Super + Shift + S` | Select a region, save screenshot, and copy it |
| `Super + Shift + Alt + R` | Start/stop screen recording |
| `Super + Alt + R` | Start/stop window or portal recording |

The Print Screen keys are also configured: `Print` captures the screen, `Shift + Print` selects a region, and `Alt + Print` captures the active window.

Additional Hyprland navigation, workspace, media, audio, and brightness shortcuts are defined in `stardefaults/hyprland/keybinds.lua`.

## Updating and uninstalling

**Update:** from the Starlight checkout, run:

```bash
./install.sh --compositor hyprland
```

The installer also sets up a `starlight-update` command where applicable.

**Uninstall:**

```bash
./install.sh --uninstall
```

The uninstaller lists the files it plans to remove. Review that list before confirming: it leaves files detected as modified alone, but removes Starlight-managed settings and generated color files. Installed packages and timestamped backup files are not removed automatically.

## Configuration and project layout

Starlight's main configuration is installed under `~/.config/ignis`. The installer also handles the related Matugen, Hyprland, Kitty, and Fastfetch configuration files.

Useful directories in this repository:

| Path | Contents |
| --- | --- |
| `ignis/` | Shell implementation, modules, services, and styles |
| `stardefaults/hyprland/` | Default Hyprland Lua configuration |
| `matugen/` | Matugen configuration and templates |
| `kitty/` | Kitty configuration and Starlight Fastfetch logo |
| `fastfetch/` | Fastfetch configuration and ASCII logo |
| `starshots/` | Project screenshots |
| `install.sh` | Starlight installer |

## Troubleshooting

**Starlight does not start**

- Check that Hyprland is running and that Ignis is installed: `ignis --version`.
- Run `ignis init` from a terminal to inspect startup errors.
- Confirm that the core commands are available: `matugen`, `sass`, `cliphist`, `wl-copy`, `kitty`, and `fastfetch`.
- Check that either `swww` or `awww` is installed and running.

**Wallpaper colors do not update**

- Check `matugen --version` and verify that the wallpaper daemon is running.
- Try applying a wallpaper from Starlight's wallpaper interface and inspect terminal output for Matugen errors.

**Clipboard history is empty**

- Make sure `cliphist` and `wl-clipboard` are installed.
- Check that the clipboard service is running in the active Wayland session.

**Screenshots or recording do not work**

- Install the dependencies for the relevant action, such as `grim`, `slurp`, or `gpu-screen-recorder`.
- Check that the tools are available in your session's `PATH`.

For bugs, include your distribution, Hyprland version, Ignis version, and relevant terminal output when [opening an issue](https://github.com/Jackson4Rocks/starlight/issues).

## Credits

- **[Ignis](https://github.com/ignis-sh/ignis)** — the shell framework Starlight is built on.
- **[Exo](https://github.com/debuggyo/Exo)** — the original project and foundation Starlight continues.
- **[Hyprland](https://github.com/hyprwm/Hyprland)** — the Wayland compositor Starlight currently targets.
- **[Matugen](https://github.com/InioX/matugen)** — dynamic wallpaper-based color generation.
- **[Material 3](https://m3.material.io/)** — design inspiration and principles.
- **[Illogical Impulse](https://github.com/end-4/dots-hyprland)** — design inspiration.

### Maintainers

- **Leon Sony ([Jackson4Rocks](https://github.com/Jackson4Rocks))** — Project Maintainer
- **[debuggyo](https://github.com/debuggyo)** — Original creator of Exo; special thanks for the foundation Starlight builds upon.

---

<div align="center">

**[Star Starlight](https://github.com/Jackson4Rocks/starlight) · [Report an Issue](https://github.com/Jackson4Rocks/starlight/issues)**

</div>
