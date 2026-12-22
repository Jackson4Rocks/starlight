#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
BUILD_ROOT="$(mktemp -d "${TMPDIR:-/tmp}/starlight-hyprlock-m3.XXXXXX")"
trap 'rm -rf -- "$BUILD_ROOT"' EXIT

LOCAL_BIN="$HOME/.local/bin"
MARKER="$HOME/.local/share/starlight/hyprlock-m3-installed"
HYPRLOCK_VERSION="v0.9.8"
HYPRLOCK_COMMIT="67fcb792c0ba89ded31d3b0685e4a5723cb7046f"
SCANNER_VERSION="v0.4.4"
SCANNER_COMMIT="de913476b59ee88685fdc018e77b8f6637a2ae0b"

if { [ -e "$LOCAL_BIN/starlight-hyprlock" ] || [ -L "$LOCAL_BIN/starlight-hyprlock" ]; } && [ ! -f "$MARKER" ]; then
    echo "Refusing to overwrite an unmanaged $LOCAL_BIN/starlight-hyprlock." >&2
    exit 1
fi

if [ -e "$LOCAL_BIN/hyprlock" ] || [ -L "$LOCAL_BIN/hyprlock" ]; then
    if [ "$(readlink "$LOCAL_BIN/hyprlock" || true)" != "starlight-hyprlock" ]; then
        echo "Refusing to replace an existing $LOCAL_BIN/hyprlock." >&2
        exit 1
    fi
fi

if ! command -v hyprwayland-scanner >/dev/null 2>&1; then
    git clone --depth 1 --branch "$SCANNER_VERSION" \
        https://github.com/hyprwm/hyprwayland-scanner.git "$BUILD_ROOT/scanner"
    if [ "$(git -C "$BUILD_ROOT/scanner" rev-parse HEAD)" != "$SCANNER_COMMIT" ]; then
        echo "Unexpected hyprwayland-scanner source revision." >&2
        exit 1
    fi
    cmake -S "$BUILD_ROOT/scanner" -B "$BUILD_ROOT/scanner-build" -G Ninja \
        -DCMAKE_BUILD_TYPE=Release -DCMAKE_INSTALL_PREFIX="$HOME/.local"
    cmake --build "$BUILD_ROOT/scanner-build" --parallel
    cmake --install "$BUILD_ROOT/scanner-build"
fi

export PATH="$HOME/.local/bin:$PATH"
export CMAKE_PREFIX_PATH="$HOME/.local${CMAKE_PREFIX_PATH:+:$CMAKE_PREFIX_PATH}"

git clone --depth 1 --branch "$HYPRLOCK_VERSION" \
    https://github.com/hyprwm/hyprlock.git "$BUILD_ROOT/hyprlock"
if [ "$(git -C "$BUILD_ROOT/hyprlock" rev-parse HEAD)" != "$HYPRLOCK_COMMIT" ]; then
    echo "Unexpected Hyprlock source revision." >&2
    exit 1
fi
git -C "$BUILD_ROOT/hyprlock" apply "$ROOT_DIR/patches/hyprlock-m3-shapes.patch"

cmake -S "$BUILD_ROOT/hyprlock" -B "$BUILD_ROOT/hyprlock-build" -G Ninja \
    -DCMAKE_BUILD_TYPE=Release -DCMAKE_INSTALL_PREFIX=/usr \
    -DHYPRLOCK_COMMIT=starlight-m3
cmake --build "$BUILD_ROOT/hyprlock-build" --parallel

mkdir -p "$LOCAL_BIN" "$(dirname "$MARKER")"
install -m 755 "$BUILD_ROOT/hyprlock-build/hyprlock" "$LOCAL_BIN/starlight-hyprlock"
ln -sfn starlight-hyprlock "$LOCAL_BIN/hyprlock"
printf '%s\n' "$HYPRLOCK_COMMIT" > "$MARKER"

echo "Installed Starlight Hyprlock at $LOCAL_BIN/starlight-hyprlock"
