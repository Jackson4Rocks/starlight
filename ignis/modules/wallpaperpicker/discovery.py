"""Wallpaper discovery with on-disk thumbnail caching and async generation."""

from __future__ import annotations

import asyncio
import hashlib
import logging
import os
import threading
from gi.repository import GdkPixbuf

from ignis import utils

_LOG = logging.getLogger("wpick")
SUPPORTED = (".png", ".jpg", ".jpeg", ".webp")

_THUMB_CACHE_DIR = os.path.expanduser("~/.cache/starlight-wpick")
_REUSE_LOCK = threading.Lock()


def _candidate_paths(path: str) -> list[str]:
    """Return candidate filesystem locations for a wallpaper path, in priority order."""
    expanded = os.path.expanduser(path)
    candidates = [expanded, path]
    base = getattr(user_settings, "wallpaper_gallery_dir", "")
    if not base:
        base = getattr(user_settings.remix.wallpaper_gallery, "directory", "")
    base = os.path.expanduser(str(base or ""))
    if base and base != os.path.dirname(expanded):
        candidates.insert(0, os.path.join(base, os.path.basename(expanded)))
    return candidates


def _path_valid(path: str) -> bool:
    try:
        return bool(path and os.path.isfile(path) and os.access(path, os.R_OK))
    except Exception:
        return False


def _magic_thumb(path: str, size: int = 320) -> str | None:
    """Render a square thumbnail for *path* into the on-disk thumb cache.

    Cache file is keyed by (path, size) so invalidation only happens when the
    source file changes (checked by mtime/size below)."""
    if not _path_valid(path):
        return None
    try:
        key = hashlib.sha256(f"{path}\0{size}\0".encode()).hexdigest()[:16]
        thumb = os.path.join(_THUMB_CACHE_DIR, f"{key}.png")
    except Exception:
        return None

    try:
        os.makedirs(_THUMB_CACHE_DIR, exist_ok=True)
    except Exception:
        return None

    stale = True
    try:
        if os.path.exists(thumb):
            st_src = os.stat(path)
            st_th = os.stat(thumb)
            if st_src.st_mtime <= st_th.st_mtime and st_src.st_size == st_th.st_size:
                stale = False
    except Exception:
        pass

    if not stale:
        return thumb

    def _render() -> bool:
        try:
            pixbuf = GdkPixbuf.Pixbuf.new_from_file(path)
        except Exception as exc:
            _LOG.debug("thumb render failed for %r: %s", path, exc)
            return False
        try:
            ratio = 320.0 / max(pixbuf.get_width(), pixbuf.get_height())
            scaled = pixbuf.scale_simple(
                int(pixbuf.get_width() * ratio),
                int(pixbuf.get_height() * ratio),
                GdkPixbuf.InterpType.BILINEAR,
            )
            if scaled is not None:
                try:
                    scaled.save_to_png(thumb)
                except Exception:
                    return False
            return True
        except Exception as exc:
            _LOG.debug("thumb save failed for %r: %s", path, exc)
            return False

    ok = utils.run_sync_in_thread(_render)
    return thumb if ok else None


def _load_thumb_gdk(path: str, size: int = 320) -> GdkPixbuf.Pixbuf | None:
    """Return an in-memory scaled Pixbuf for thumbnails, with simple reuse.

    Reads are locked so we don't rebuild the same scaled pixbuf from multiple
    threads while a thumbnail is being generated."""
    key = os.path.abspath(path)
    with _REUSE_LOCK:
        cache: dict = getattr(_load_thumb_gdk, "_cache", {})
        if key in cache:
            bp = cache[key]
            if bp is not None:
                try:
                    if bp.get_width() != size or bp.get_height() != size:
                        bp = bp.copy()
                except Exception:
                    bp = None
                if bp is None:
                    cache.pop(key, None)
                else:
                    return bp
        try:
            pixbuf = GdkPixbuf.Pixbuf.new_from_file(path)
        except Exception:
            return None
        ratio = size / max(pixbuf.get_width(), pixbuf.get_height())
        scaled = pixbuf.scale_simple(
            int(pixbuf.get_width() * ratio),
            int(pixbuf.get_height() * ratio),
            GdkPixbuf.InterpType.BILINEAR,
        )
        if scaled is None:
            return None
        _load_thumb_gdk._cache = cache
        _load_thumb_gdk._cache[key] = scaled
        return scaled


class ThumbCache:
    """Async per-path thumbnail cache backed by on-disk PNGs."""

    def __init__(self) -> None:
        self._cache: dict[str, str | None] = {}
        self._pending: dict[str, asyncio.Task[str | None]] = {}
        self._sem = asyncio.Semaphore(4)

    async def get(self, path: str, size: int = 320) -> str | None:
        path = os.path.abspath(path)
        if path in self._cache:
            return self._cache[path]
        if path in self._pending:
            return await self._pending[path]

        async def _render() -> str | None:
            async with self._sem:
                return await asyncio.to_thread(_magic_thumb, path, size)

        task = asyncio.create_task(_render())
        self._pending[path] = task
        try:
            thumb = await task
            self._cache[path] = thumb
            return thumb
        finally:
            self._pending.pop(path, None)

    def invalidate(self, path: str) -> None:
        self._cache.pop(os.path.abspath(path), None)


def _discover_dir(path: str) -> list[str]:
    try:
        base = os.path.expanduser(path or "~/Pictures/Wallpapers")
        if not os.path.isdir(base):
            return []
        out: list[str] = []
        with os.scandir(base) as it:
            for entry in it:
                if entry.is_file() and entry.name.lower().endswith(SUPPORTED):
                    out.append(entry.path)
        out.sort(key=lambda p: os.path.basename(p).lower())
        return out
    except Exception as exc:
        _LOG.debug("wallpaper scan failed for %r: %s", path, exc)
        return []


def _scan_dirs(dirs: list[str]) -> list[str]:
    seen: dict[str, str] = {}
    for d in dirs:
        for p in _discover_dir(d):
            key = os.path.abspath(p)
            seen.setdefault(key, p)
    return [seen[k] for k in sorted(seen)]


def _file_size_human(path: str) -> str:
    try:
        s = os.path.getsize(path)
    except Exception:
        return "—"
    for unit, limit in [("B", 1), ("KB", 1024), ("MB", 1048576), ("GB", 1073741824)]:
        if s < limit * 1024:
            return f"{s / limit:.1f} {unit}"
    return f"{s / 1073741824:.2f} GB"


async def discover_all(ignore: list[str] | None = None) -> list[dict]:
    """Return the full wallpaper list as dicts with path/info, depending on the
    configured gallery directory and the fallback Pictures/Wallpapers."""
    ignore = set(ignore or [])
    dirs: list[str] = []
    base = getattr(user_settings, "wallpaper_gallery_dir", "")
    if not base:
        base = getattr(user_settings.remix.wallpaper_gallery, "directory", "")
    if base:
        dirs.append(base)
    dirs.append("~/Pictures/Wallpapers")
    paths = _scan_dirs(dirs)
    out: list[dict] = []
    for p in paths:
        if p in ignore:
            continue
        out.append(
            {
                "path": p,
                "name": os.path.basename(p),
                "directory": os.path.dirname(p),
                "size": _file_size_human(p),
            }
        )
    return out


def favourites_list() -> list[str]:
    try:
        raw = getattr(user_settings.remix.wallpaper_gallery, "favourites", [])
    except Exception:
        raw = []
    if not isinstance(raw, list):
        return [str(x) for x in raw if str(x).strip()]
    return [str(x) for x in raw if str(x).strip()]


def set_favourites_list(items: list[str]) -> None:
    try:
        user_settings.remix.wallpaper_gallery.favourites = [
            str(x) for x in items if str(x).strip()
        ]
    except Exception:
        pass
