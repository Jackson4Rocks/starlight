#!/usr/bin/env bash
# Starlight installer.
#
# Copies the Ignis shell config (ignis/ and matugen/) into ~/.config,
# installs the Niri or Hyprland config, the default wallpaper and the
# screenshot helper. Running it again updates an existing install:
# replaced files are backed up next to the originals (*.bak.<timestamp>)
# and user_settings.json / colors.scss are carried over.
#
# Usage:
#   ./install.sh [--compositor auto|niri|hyprland|both] [--skip-deps]
#                [--no-wallpaper] [--dry-run] [--source DIR]
#   ./install.sh --uninstall [--yes]
#
# Run it from a clone of the repo, or download just this file:
#   curl -sSL https://raw.githubusercontent.com/Jackson4Rocks/starlight/main/install.sh -o install.sh
#   chmod +x install.sh && ./install.sh
#
# When there is no local checkout next to this script, the repo is
# cloned into a temporary directory (override with STARLIGHT_REPO_URL
# or --source DIR).
set -uo pipefail

REPO_URL="${STARLIGHT_REPO_URL:-https://github.com/Jackson4Rocks/starlight.git}"
CONFIG_HOME="${STARLIGHT_CONFIG_HOME:-${XDG_CONFIG_HOME:-$HOME/.config}}"
TS="$(date +%Y%m%d-%H%M%S)-$$"

DRY_RUN=0
SKIP_DEPS=0
NO_WALLPAPER=0
ASSUME_YES=0
FORCE_REMOTE=0
ACTION="install"
COMPOSITOR=""
SOURCE_ARG="${STARLIGHT_SOURCE:-}"
SOURCE=""
SCRIPT_DIR="$PWD"
SCRIPT_PATH=""
CLONE_TMP=""
DISTRO="unknown"
AUR_HELPER=""
CHOSEN_COMPOSITOR=""

usage() {
    cat <<'EOF'
Starlight installer

Usage:
  ./install.sh [options]
  ./install.sh --uninstall [--yes]

Options:
  --compositor auto|niri|hyprland|both   Which compositor config to install
                                         (default: auto-detect)
  --skip-deps                            Do not install packages
  --no-wallpaper                         Do not copy the default wallpaper
                                         or generate colours from it
  --dry-run                              Print what would be done, change nothing
  --source DIR                           Use an existing Starlight checkout
  --remote                               Clone the latest release from GitHub
                                         instead of using a local checkout
  --uninstall                            Remove Starlight's config files
                                         (modified files are left alone)
  --yes                                  Answer yes to prompts (uninstall)
  -h, --help                             Show this help

Running the script again updates the install. It backs up any file it
replaces to <file>.bak.<timestamp> and keeps your user_settings.json
and generated colors.scss.
EOF
}

say()  { printf '%s\n' "$*"; }
warn() { printf 'warning: %s\n' "$*" >&2; }
die()  { printf 'error: %s\n' "$*" >&2; exit 1; }

# Run a command, or just print it in dry-run mode.
run() {
    if [ "$DRY_RUN" = 1 ]; then
        printf '  + %s\n' "$*"
        return 0
    fi
    "$@"
}

cleanup() {
    if [ -n "$CLONE_TMP" ] && [ -d "$CLONE_TMP" ]; then
        rm -rf "$CLONE_TMP"
    fi
}
trap cleanup EXIT

# Read a line from the terminal (stdin may be the script itself when
# piped in via curl | bash). Prints $1 as a prompt on the terminal.
# Returns non-zero if there is no terminal.
read_from_tty() {
    REPLY_LINE=""
    { exec 3</dev/tty; } 2>/dev/null || return 1
    [ -n "${1:-}" ] && printf '%s' "$1" >/dev/tty 2>/dev/null || true
    IFS= read -r REPLY_LINE <&3 || REPLY_LINE=""
    exec 3<&-
    return 0
}

tty_available() {
    ( exec 3</dev/tty ) 2>/dev/null
}

# ask_yn "question" [y|n default] -> 0 for yes, 1 for no
ask_yn() {
    local prompt="$1" default="${2:-y}" reply=""
    case "$default" in
        y) prompt="$prompt [Y/n] " ;;
        n) prompt="$prompt [y/N] " ;;
    esac
    # No terminal: take the safe answer (no). --yes bypasses prompts
    # entirely where that is appropriate.
    if ! read_from_tty "$prompt"; then
        return 1
    fi
    reply="$(printf '%s' "$REPLY_LINE" | tr '[:upper:]' '[:lower:]')"
    case "$reply" in
        y|yes) return 0 ;;
        n|no)  return 1 ;;
        *)     [ "$default" = y ] ;;
    esac
}

is_checkout() {
    [ -n "$1" ] && [ -d "$1/ignis" ] && [ -d "$1/matugen" ] && [ -d "$1/stardefaults" ]
}

resolve_source() {
    # $1 = "fatal" (normal install) or "best" (uninstall: keep going)
    local mode="${1:-fatal}"

    if [ -n "$SOURCE_ARG" ]; then
        if is_checkout "$SOURCE_ARG"; then
            SOURCE="$(cd "$SOURCE_ARG" && pwd)"
            return 0
        fi
        warn "'$SOURCE_ARG' does not look like a Starlight checkout (need ignis/, matugen/, stardefaults/)"
        [ "$mode" = best ] && return 1
        die "fix --source / STARLIGHT_SOURCE and try again"
    fi

    local candidate=""
    if [ "$FORCE_REMOTE" = 0 ]; then
        for candidate in "$SCRIPT_DIR" "$PWD"; do
            if is_checkout "$candidate"; then
                SOURCE="$candidate"
                return 0
            fi
        done
    fi

    # No checkout around: clone into a temp dir.
    if ! command -v git >/dev/null 2>&1; then
        warn "no local checkout found and git is not installed"
        [ "$mode" = best ] && return 1
        die "install git, or run this from a Starlight clone"
    fi
    CLONE_TMP="$(mktemp -d)"
    say "No Starlight checkout found, cloning $REPO_URL ..."
    if ! git clone --depth 1 "$REPO_URL" "$CLONE_TMP/starlight" >/dev/null 2>&1; then
        warn "could not clone $REPO_URL"
        [ "$mode" = best ] && return 1
        die "clone the repo yourself and run ./install.sh from inside it"
    fi
    SOURCE="$CLONE_TMP/starlight"
}

detect_distro() {
    local id="" like=""
    if [ -r /etc/os-release ]; then
        id="$(grep -E '^ID=' /etc/os-release | cut -d= -f2- | tr -d '"')"
        like="$(grep -E '^ID_LIKE=' /etc/os-release | cut -d= -f2- | tr -d '"')"
    fi
    case " $id $like " in
        *arch*)    DISTRO="arch" ;;
        *fedora*)  DISTRO="fedora" ;;
        *debian*)  DISTRO="debian" ;;
        *)         DISTRO="unknown" ;;
    esac
}

# --- dependencies -------------------------------------------------------

ensure_aur_helper() {
    if command -v yay >/dev/null 2>&1; then AUR_HELPER="yay"; return 0; fi
    if command -v paru >/dev/null 2>&1; then AUR_HELPER="paru"; return 0; fi
    warn "no AUR helper (yay/paru) found"
    if ask_yn "Bootstrap yay from the AUR (needs base-devel and git)?" y; then
        local tmp
        tmp="$(mktemp -d)"
        if git clone -q https://aur.archlinux.org/yay-bin.git "$tmp/yay-bin" \
            && (cd "$tmp/yay-bin" && run makepkg -si --noconfirm); then
            hash -r 2>/dev/null || true
            if command -v yay >/dev/null 2>&1; then AUR_HELPER="yay"; fi
        fi
        rm -rf "$tmp"
    fi
    [ -n "$AUR_HELPER" ]
}

deps_arch() {
    local official=(git base-devel dart-sass matugen adw-gtk-theme
                    gnome-bluetooth-3.0 wl-clipboard grim slurp)
    say "Installing Arch packages: ${official[*]}"
    run sudo pacman -S --needed --noconfirm "${official[@]}" \
        || warn "pacman failed for some packages; continuing"

    # swww was renamed to awww upstream; awww provides swww.
    if ! command -v swww >/dev/null 2>&1 && ! command -v awww >/dev/null 2>&1; then
        run sudo pacman -S --needed --noconfirm swww \
            || run sudo pacman -S --needed --noconfirm awww \
            || warn "could not install a wallpaper daemon (swww/awww)"
    fi

    local aur=(python-ignis-git ignis-gvc ttf-material-symbols-variable-git)
    if ensure_aur_helper; then
        say "Installing AUR packages with $AUR_HELPER: ${aur[*]}"
        # --overwrite works around files left behind by old source builds of ignis-gvc.
        run "$AUR_HELPER" -S --needed --noconfirm \
            --overwrite '/usr/lib/ignis-gvc/*' --overwrite '/usr/share/ignis-gvc/*' "${aur[@]}" \
            || warn "AUR install failed for some packages; continuing"
    else
        warn "skipping AUR packages. Install them manually, e.g.:"
        warn "  yay -S ${aur[*]}"
    fi
}

install_material_font() {
    if command -v fc-list >/dev/null 2>&1 && fc-list 2>/dev/null | grep -qi 'material symbols'; then
        return 0
    fi
    local url='https://github.com/google/material-design-icons/raw/refs/heads/master/variablefont/MaterialSymbolsOutlined%5BFILL,GRAD,opsz,wght%5D.ttf'
    local dest="$HOME/.local/share/fonts/MaterialSymbolsOutlined.ttf"
    run mkdir -p "$HOME/.local/share/fonts" || return 0
    if command -v curl >/dev/null 2>&1; then
        run curl -fsSL -o "$dest" "$url" || warn "font download failed"
    elif command -v wget >/dev/null 2>&1; then
        run wget -q -O "$dest" "$url" || warn "font download failed"
    else
        warn "install curl or wget to fetch the Material Symbols font"
        return 0
    fi
    run fc-cache -f >/dev/null 2>&1 || true
}

# Fedora/Debian: Ignis and Matugen are not in the repos, so build them
# the simple way (pip / cargo) on a best-effort basis.
deps_from_source() {
    if command -v python3 >/dev/null 2>&1; then
        say "Installing Ignis with pip ..."
        run python3 -m pip install --user "git+https://github.com/ignis-sh/ignis.git" \
            || warn "pip install of Ignis failed; see https://github.com/ignis-sh/ignis"
    fi
    if command -v cargo >/dev/null 2>&1; then
        say "Installing Matugen with cargo ..."
        run cargo install matugen || warn "cargo install of Matugen failed"
    else
        warn "cargo not found; install Matugen manually: https://github.com/InioX/matugen"
    fi
    install_material_font
    if ! command -v sass >/dev/null 2>&1; then
        if command -v npm >/dev/null 2>&1; then
            say "Installing dart-sass with npm ..."
            if run npm install --prefix "$HOME/.local" sass; then
                export PATH="$HOME/.local/bin:$PATH"
                say "  sass installed to ~/.local/bin"
            else
                warn "npm install of sass failed"
            fi
        else
            warn "sass not found and npm is not installed"
        fi
    fi
}

deps_fedora() {
    local pkgs=(git cargo python3 python3-pip python3-devel meson ninja-build
                pkg-config scdoc gcc make gnome-bluetooth-libs adw-gtk3-theme
                wl-clipboard grim slurp python3-cairo-devel
                gobject-introspection-devel glib2-devel libxkbcommon-devel
                wayland-devel wayland-protocols-devel vala libgee-devel
                pulseaudio-libs-devel lz4-devel libdisplay-info-devel
                libliftoff-devel nodejs npm)
    say "Installing Fedora packages ..."
    run sudo dnf install -y "${pkgs[@]}" || warn "dnf failed for some packages; continuing"
    deps_from_source
}

deps_debian() {
    local pkgs=(git curl python3 python3-pip cargo meson ninja-build pkg-config
                scdoc gcc make libgnome-bluetooth-3.0-13 adw-gtk-theme dart-sass
                wl-clipboard grim slurp libxkbcommon-dev wayland-dev
                libdisplay-info-dev libliftoff-dev python3-cairo-dev
                libgirepository1.0-dev libglib2.0-dev libgee-0.8-dev vala
                libpulse-dev liblz4-dev fonts-material-design-icons-iconfont)
    say "Updating apt and installing packages ..."
    run sudo apt-get update || warn "apt-get update failed; continuing"
    run sudo apt-get install -y "${pkgs[@]}" || warn "apt failed for some packages; continuing"
    deps_from_source
}

install_deps() {
    case "$DISTRO" in
        arch)   deps_arch ;;
        fedora) deps_fedora ;;
        debian) deps_debian ;;
        *)
            warn "unknown distribution: automatic dependency installation is not supported"
            warn "install these yourself, then re-run with --skip-deps:"
            warn "  a compositor (niri or hyprland), Ignis + Ignis GVC, Matugen,"
            warn "  swww, gnome-bluetooth, adw-gtk3, dart-sass,"
            warn "  the Material Symbols font, wl-clipboard, grim, slurp"
            ;;
    esac
}

install_compositor_pkg() {
    # Best effort: only used when you asked for a compositor that is not installed.
    case "$DISTRO" in
        arch)   run sudo pacman -S --needed --noconfirm "$1" ;;
        fedora) run sudo dnf install -y "$1" ;;
        debian) run sudo apt-get install -y "$1" ;;
        *)      return 1 ;;
    esac
}

# --- choosing a compositor ----------------------------------------------

choose_compositor() {
    CHOSEN_COMPOSITOR=""
    local want="$COMPOSITOR"
    if [ -z "$want" ] || [ "$want" = auto ]; then
        local have_niri="" have_hypr=""
        command -v niri >/dev/null 2>&1 && have_niri=1
        command -v hyprland >/dev/null 2>&1 && have_hypr=1
        if [ -n "$have_niri" ] && [ -n "$have_hypr" ]; then want="both"
        elif [ -n "$have_niri" ]; then want="niri"
        elif [ -n "$have_hypr" ]; then want="hyprland"
        else want=""; fi
    fi

    if [ -z "$want" ]; then
        if tty_available; then
            say "Neither Niri nor Hyprland was found."
            say "  1) niri   2) hyprland   3) both   4) skip compositor config"
            read_from_tty "Choose [1]: "
            case "$REPLY_LINE" in
                2) want="hyprland" ;;
                3) want="both" ;;
                4) want="none" ;;
                *) want="niri" ;;
            esac
        else
            warn "no compositor found and no terminal to ask on; skipping compositor config"
            warn "re-run with --compositor niri or --compositor hyprland"
            want="none"
        fi
    fi

    case "$want" in
        niri|hyprland|both|none) ;;
        *) die "unknown --compositor value '$want' (use auto, niri, hyprland or both)" ;;
    esac
    CHOSEN_COMPOSITOR="$want"

    if [ "$want" != none ] && [ "$SKIP_DEPS" = 0 ]; then
        local c
        for c in niri hyprland; do
            if { [ "$want" = "$c" ] || [ "$want" = both ]; } \
                && ! command -v "$c" >/dev/null 2>&1; then
                say "$c not found, trying to install it ..."
                install_compositor_pkg "$c" || warn "could not install $c; continuing"
            fi
        done
    fi
}

# --- copying files -------------------------------------------------------

copy_file_with_backup() {
    # copy_file_with_backup SRC DST
    local src="$1" dst="$2"
    [ -f "$src" ] || { warn "missing source file: $src"; return 0; }
    if [ "$DRY_RUN" = 1 ]; then
        printf '  + copy %s -> %s\n' "$src" "$dst"
        return 0
    fi
    if [ -f "$dst" ] && cmp -s "$src" "$dst"; then
        return 0
    fi
    mkdir -p "$(dirname "$dst")"
    if [ -f "$dst" ]; then
        cp -a "$dst" "$dst.bak.$TS"
        say "  backed up $dst -> $dst.bak.$TS"
    fi
    cp -a "$src" "$dst"
}

# Replace ~/.config/<name> with the checkout's copy, keeping the
# generated/user files that should survive an update.
replace_config_tree() {
    # replace_config_tree NAME   (ignis | matugen)
    local name="$1" src="$SOURCE/$1" dst="$CONFIG_HOME/$1"
    [ -d "$src" ] || die "source folder not found: $src"

    if [ "$DRY_RUN" = 1 ]; then
        printf '  + replace %s with %s (old copy backed up to %s.bak.%s, user_settings.json/colors.scss kept)\n' \
            "$dst" "$src" "$dst" "$TS"
        return 0
    fi

    local keep=""
    keep="$(mktemp -d)"
    local f
    for f in user_settings.json colors.scss; do
        [ -f "$dst/$f" ] && cp -a "$dst/$f" "$keep/$f"
    done

    if [ -e "$dst" ]; then
        mv "$dst" "$dst.bak.$TS"
        say "  backed up $dst -> $dst.bak.$TS"
    fi
    mkdir -p "$dst"
    cp -a "$src/." "$dst/" || die "failed to copy $src to $dst"

    for f in user_settings.json colors.scss; do
        [ -f "$keep/$f" ] && cp -a "$keep/$f" "$dst/$f"
    done
    rm -rf "$keep"

    find "$dst" -name '__pycache__' -type d -prune -exec rm -rf {} + 2>/dev/null || true
    find "$dst" -name '*.pyc' -delete 2>/dev/null || true
    say "  installed $dst"
}

install_compositor_configs() {
    case "$CHOSEN_COMPOSITOR" in
        niri|both)
            say "Installing Niri config ..."
            local niri_src="$SOURCE/stardefaults/config.kdl"
            [ -f "$SOURCE/stardefaults/niri/config.kdl" ] && niri_src="$SOURCE/stardefaults/niri/config.kdl"
            copy_file_with_backup "$niri_src" "$CONFIG_HOME/niri/config.kdl"
            ;;
    esac
    case "$CHOSEN_COMPOSITOR" in
        hyprland|both)
            say "Installing Hyprland config ..."
            local f
            for f in "$SOURCE/stardefaults/hyprland"/*.lua; do
                [ -e "$f" ] || continue
                copy_file_with_backup "$f" "$CONFIG_HOME/hypr/$(basename "$f")"
            done
            if [ -f "$CONFIG_HOME/hypr/hyprland.conf" ]; then
                warn "$CONFIG_HOME/hypr/hyprland.conf left in place."
                warn "Hyprland 0.55+ loads hyprland.lua; move the .conf aside if the Lua config is ignored."
            fi
            ;;
    esac
}

final_setup() {
    local ignis_dir="$CONFIG_HOME/ignis"

    # Settings/branding assets the About tab looks for.
    local asset
    for asset in starlight-background.png starlight-icon.jpeg; do
        [ -f "$SOURCE/branding/$asset" ] && \
            copy_file_with_backup "$SOURCE/branding/$asset" "$ignis_dir/assets/$asset"
    done

    # A stub preview-colors.scss (no palette variables) stops the shell
    # from compiling its styles; replace it with the shipped default.
    if [ "$DRY_RUN" = 1 ]; then
        printf '  + ensure %s/styles/preview-colors.scss has palette variables\n' "$ignis_dir"
    elif ! grep -q '\$palette-content-primary' "$ignis_dir/styles/preview-colors.scss" 2>/dev/null; then
        mkdir -p "$ignis_dir/styles"
        cp -a "$SOURCE/stardefaults/preview-colors.scss" "$ignis_dir/styles/preview-colors.scss"
        say "  installed default preview-colors.scss"
    fi

    if [ "$DRY_RUN" = 1 ]; then
        printf '  + ensure %s/user_settings.json exists\n' "$ignis_dir"
    elif [ ! -f "$ignis_dir/user_settings.json" ]; then
        mkdir -p "$ignis_dir"
        printf '{}\n' > "$ignis_dir/user_settings.json"
        say "  created $ignis_dir/user_settings.json"
    fi

    # Default wallpaper + first colour scheme.
    local wp_src="$SOURCE/stardefaults/default_wallpaper.png"
    local wp_dst="$HOME/Pictures/Wallpapers/default.png"
    if [ "$NO_WALLPAPER" = 1 ]; then
        say "Skipping wallpaper (--no-wallpaper)"
    elif [ ! -f "$wp_src" ]; then
        warn "no default wallpaper in this checkout ($wp_src)"
    else
        if [ "$DRY_RUN" = 1 ]; then
            printf '  + copy %s -> %s (if missing), then run matugen on it\n' "$wp_src" "$wp_dst"
        else
            if [ ! -f "$wp_dst" ]; then
                mkdir -p "$(dirname "$wp_dst")"
                cp -a "$wp_src" "$wp_dst"
                say "  installed default wallpaper to $wp_dst"
            fi
            if command -v matugen >/dev/null 2>&1; then
                say "Generating initial colours with Matugen ..."
                run matugen image -m dark --prefer=darkness "$wp_dst" \
                    || warn "matugen failed (the wallpaper daemon may not be running); set a wallpaper in Starlight later"
            else
                warn "matugen not found; colours will be generated when you set a wallpaper"
            fi
        fi
    fi

    if [ -n "${WAYLAND_DISPLAY:-}" ] && command -v gsettings >/dev/null 2>&1; then
        run gsettings set org.gnome.desktop.interface gtk-theme "adw-gtk3" >/dev/null 2>&1 || true
    fi

    # Screenshot helper used by the PrintScreen keybind.
    local helper_src="$SOURCE/stardefaults/starlight-screenshot"
    if [ -f "$helper_src" ]; then
        run mkdir -p "$HOME/.local/bin"
        run install -m 0755 "$helper_src" "$HOME/.local/bin/starlight-screenshot" \
            || warn "could not install starlight-screenshot"
    fi

    # `starlight-update`: this script, copied so re-running it fetches
    # the latest version and reinstalls.
    local update_src=""
    if [ -f "$SOURCE/install.sh" ]; then update_src="$SOURCE/install.sh"
    elif [ -n "$SCRIPT_PATH" ] && [ -f "$SCRIPT_PATH" ]; then update_src="$SCRIPT_PATH"; fi
    if [ -n "$update_src" ]; then
        run mkdir -p "$HOME/.local/bin"
        if [ "$DRY_RUN" = 0 ] && [ "$update_src" -ef "$HOME/.local/bin/starlight-update" ] 2>/dev/null; then
            : # already the installed copy
        else
            run install -m 0755 "$update_src" "$HOME/.local/bin/starlight-update" \
                || warn "could not install starlight-update"
        fi
    fi
    if [ -e /usr/local/bin/starlight-update ]; then
        warn "/usr/local/bin/starlight-update (from the old Python installer) may shadow ~/.local/bin/starlight-update"
    fi
}

restart_ignis_if_running() {
    # When updating an existing install, restart a running shell so
    # the new config takes effect now instead of at next login.
    # Best effort only: the compositor config (exec-once /
    # spawn-at-startup "ignis init") starts it on login regardless.
    # The [i] in the pattern keeps pgrep/pkill from matching wrappers
    # whose command line merely mentions this script's launch text.
    [ -n "${WAYLAND_DISPLAY:-}" ] || return 0
    pgrep -f '[i]gnis(-real)? init' >/dev/null 2>&1 || return 0

    local launcher=""
    if command -v ignis >/dev/null 2>&1; then launcher="ignis"
    elif command -v ignis-real >/dev/null 2>&1; then launcher="ignis-real"
    else return 0; fi

    say "Restarting the running Starlight shell ..."
    pkill -f '[i]gnis(-real)? init' >/dev/null 2>&1 || true
    local i
    for i in $(seq 1 10); do
        pgrep -f '[i]gnis(-real)? init' >/dev/null 2>&1 || break
        sleep 0.5
    done
    if command -v setsid >/dev/null 2>&1; then
        setsid nohup "$launcher" init >/dev/null 2>&1 </dev/null &
    else
        nohup "$launcher" init >/dev/null 2>&1 </dev/null &
    fi
    disown 2>/dev/null || true
}

check_commands() {
    say "Checking for required commands ..."
    local missing=0 c
    for c in ignis matugen sass; do
        if command -v "$c" >/dev/null 2>&1; then
            say "  ok: $c"
        else
            warn "  missing: $c"
            missing=1
        fi
    done
    if command -v swww >/dev/null 2>&1 || command -v awww >/dev/null 2>&1; then
        say "  ok: swww/awww"
    else
        warn "  missing: swww (or awww)"
        missing=1
    fi
    if [ "$missing" = 1 ]; then
        warn "some commands are missing; Starlight will not fully work until they are installed"
    fi
}

# --- uninstall -----------------------------------------------------------

uninstall() {
    resolve_source best || true
    [ -n "$SOURCE" ] && say "Using source for comparison: $SOURCE"

    local -a remove_list=()
    local -a remove_sudo=()

    if [ -n "$SOURCE" ]; then
        # Only remove files that are identical to the shipped ones
        # (plus the generated/user files the installer owns), so
        # anything you edited or added yourself stays put.
        local tree rel src dst base
        for tree in ignis matugen; do
            [ -d "$SOURCE/$tree" ] || continue
            while IFS= read -r rel; do
                src="$SOURCE/$tree/$rel"
                dst="$CONFIG_HOME/$tree/$rel"
                base="$(basename "$rel")"
                [ -f "$dst" ] || continue
                case "$base" in
                    user_settings.json|colors.scss|preview-colors.scss)
                        remove_list+=("$dst") ;;
                    *)
                        cmp -s "$src" "$dst" && remove_list+=("$dst") ;;
                esac
            done < <(cd "$SOURCE/$tree" && find . -type f ! -name '*.pyc' | sed 's|^\./||')
        done
        local lua
        for lua in "$SOURCE/stardefaults/hyprland"/*.lua; do
            [ -e "$lua" ] || continue
            dst="$CONFIG_HOME/hypr/$(basename "$lua")"
            [ -f "$dst" ] && cmp -s "$lua" "$dst" && remove_list+=("$dst")
        done
        dst="$CONFIG_HOME/niri/config.kdl"
        local niri_src="$SOURCE/stardefaults/config.kdl"
        [ -f "$dst" ] && cmp -s "$niri_src" "$dst" && remove_list+=("$dst")
    else
        warn "no source checkout available to compare against;"
        warn "the whole ~/.config/ignis and ~/.config/matugen directories will be listed"
        [ -e "$CONFIG_HOME/ignis" ] && remove_list+=("$CONFIG_HOME/ignis")
        [ -e "$CONFIG_HOME/matugen" ] && remove_list+=("$CONFIG_HOME/matugen")
        local m
        for m in hyprland.lua animations.lua autostart.lua environment.lua \
                 integrations.lua keybinds.lua monitors.lua settings.lua \
                 variables.lua windowrules.lua workspaces.lua; do
            [ -e "$CONFIG_HOME/hypr/$m" ] && remove_list+=("$CONFIG_HOME/hypr/$m")
        done
        [ -e "$CONFIG_HOME/niri/config.kdl" ] && remove_list+=("$CONFIG_HOME/niri/config.kdl")
    fi

    [ -e "$HOME/.local/bin/starlight-screenshot" ] && remove_list+=("$HOME/.local/bin/starlight-screenshot")
    [ -e "$HOME/.local/bin/starlight-update" ] && remove_list+=("$HOME/.local/bin/starlight-update")
    # Leftover from the old Python installer.
    [ -e /usr/local/bin/starlight-update ] && remove_sudo+=("/usr/local/bin/starlight-update")

    if [ "${#remove_list[@]}" = 0 ] && [ "${#remove_sudo[@]}" = 0 ]; then
        say "Nothing to remove: no Starlight files found."
        return 0
    fi

    say "These Starlight files will be removed:"
    local p
    if [ "${#remove_list[@]}" -gt 0 ]; then
        for p in "${remove_list[@]}"; do say "  $p"; done
    fi
    if [ "${#remove_sudo[@]}" -gt 0 ]; then
        for p in "${remove_sudo[@]}"; do say "  $p (sudo)"; done
    fi
    say "Modified files, files you added, *.bak backups and packages are not touched."

    if [ "$DRY_RUN" = 1 ]; then
        say "(dry run: nothing removed)"
        return 0
    fi
    if [ "$ASSUME_YES" = 0 ]; then
        if ! ask_yn "Remove these files?" n; then
            say "Uninstall cancelled."
            return 0
        fi
    fi

    for p in "${remove_list[@]}"; do
        rm -rf "$p" && say "  removed $p" || warn "could not remove $p"
    done
    for p in "${remove_sudo[@]}"; do
        run sudo rm "$p" && say "  removed $p" || warn "could not remove $p (try: sudo rm $p)"
    done

    local d
    for d in "$CONFIG_HOME/ignis" "$CONFIG_HOME/matugen"; do
        [ -d "$d" ] && find "$d" -type d -empty -delete 2>/dev/null || true
    done

    local wp="$HOME/Pictures/Wallpapers/default.png"
    if [ -f "$wp" ] && [ "$ASSUME_YES" = 0 ] && ask_yn "Also remove the default wallpaper at $wp?" n; then
        rm -f "$wp" && say "  removed $wp"
    fi

    say "Uninstall complete. Dependencies were left installed."
}

# --- main ----------------------------------------------------------------

parse_args() {
    while [ $# -gt 0 ]; do
        case "$1" in
            -h|--help) usage; exit 0 ;;
            --uninstall) ACTION="uninstall" ;;
            --yes) ASSUME_YES=1 ;;
            --dry-run) DRY_RUN=1 ;;
            --skip-deps) SKIP_DEPS=1 ;;
            --no-wallpaper) NO_WALLPAPER=1 ;;
            --compositor)
                [ $# -ge 2 ] || die "--compositor needs a value (auto, niri, hyprland, both)"
                COMPOSITOR="$2"; shift ;;
            --compositor=*) COMPOSITOR="${1#--compositor=}" ;;
            --source)
                [ $# -ge 2 ] || die "--source needs a directory"
                SOURCE_ARG="$2"; shift ;;
            --source=*) SOURCE_ARG="${1#--source=}" ;;
            --remote) SOURCE_ARG=""; FORCE_REMOTE=1 ;;   # ignore a checkout, clone fresh
            *) die "unknown option: $1 (try --help)" ;;
        esac
        shift
    done
}

main() {
    # Where does this script live? (empty when piped in)
    local self="${BASH_SOURCE[0]:-}"
    if [ -n "$self" ] && [ "$self" != bash ] && [ "$self" != "-bash" ] && [ -f "$self" ]; then
        SCRIPT_PATH="$(cd "$(dirname "$self")" && pwd)/$(basename "$self")"
        SCRIPT_DIR="$(dirname "$SCRIPT_PATH")"
    fi

    parse_args "$@"

    if [ "$(id -u)" = 0 ]; then
        die "do not run this as root; it installs into your home directory"
    fi

    detect_distro

    if [ "$ACTION" = uninstall ]; then
        uninstall
        return 0
    fi

    resolve_source fatal
    say "Starlight installer"
    say "  source:     $SOURCE"
    say "  config dir: $CONFIG_HOME"
    say "  distro:     $DISTRO"

    if [ "$SKIP_DEPS" = 0 ]; then
        install_deps
    else
        say "Skipping dependency installation (--skip-deps)"
    fi

    choose_compositor
    case "$CHOSEN_COMPOSITOR" in
        niri|hyprland|both) say "Compositor config: $CHOSEN_COMPOSITOR" ;;
        *) say "Compositor config: none" ;;
    esac

    say "Copying shell config ..."
    replace_config_tree ignis
    replace_config_tree matugen

    if [ "$CHOSEN_COMPOSITOR" != none ]; then
        install_compositor_configs
    fi

    final_setup

    if [ "$DRY_RUN" = 1 ]; then
        say "Dry run complete; nothing was changed."
        return 0
    fi

    check_commands
    restart_ignis_if_running

    say ""
    say "Done. If a shell was already running it has been restarted above;"
    say "otherwise launch Starlight with:  ignis init   (your session starts it on login)"
    say "Update later with:  starlight-update   (or re-run ./install.sh)"
    say "Uninstall with:     ./install.sh --uninstall"
}

main "$@"
