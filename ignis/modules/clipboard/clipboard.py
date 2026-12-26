"""Starlight Clipboard Manager (Super+C).

Backend: cliphist + wl-clipboard. Collection watchers
(`wl-paste --watch cliphist store`) are owned by this module so the
Pause setting actually stops/starts collection. Text entries can be
pinned (persisted by Starlight in ~/.local/share/starlight/) and survive
a history wipe; image entries show real decoded thumbnails.
"""

import asyncio
import hashlib
import json
import os
import re
import shutil
import subprocess
import time

from gi.repository import GLib, Gtk, Gdk, GdkPixbuf, Gio
from ignis import widgets, utils
from ignis.window_manager import WindowManager
from modules.m3components import Button
from user_settings import user_settings

window_manager = WindowManager.get_default()

PINNED_FILE = os.path.expanduser("~/.local/share/starlight/clipboard-pinned.json")
THUMB_DIR = os.path.expanduser("~/.cache/starlight/clipthumbs")

# cliphist previews for binary entries look like
# "[[ binary data 199 KiB png 1780x987 ]]" — the format token has no dot,
# so checking for ".png" etc. missed every real clipboard image.
_IMAGE_MIME = {
    "png": "image/png",
    "jpg": "image/jpeg",
    "jpeg": "image/jpeg",
    "webp": "image/webp",
    "bmp": "image/bmp",
    "gif": "image/gif",
    "tif": "image/tiff",
    "tiff": "image/tiff",
}
_BINARY_IMAGE_RE = re.compile(
    r"\[\[\s*binary data\s+.*?\b(png|jpe?g|webp|bmp|gif|tiff?)\b", re.IGNORECASE)
_DIMENSIONS_RE = re.compile(r"(\d+)\s*x\s*(\d+)")


def _binary_image_mime(preview: str) -> str | None:
    """MIME type if a cliphist preview is a binary image, else None.

    Text entries (including copied file paths ending in .png) are not
    images: they must stay copyable as text.
    """
    match = _BINARY_IMAGE_RE.search(preview or "")
    if not match:
        return None
    return _IMAGE_MIME.get(match.group(1).lower())


def _kids(box):
    """All children of a GtkBox (GTK4 removed get_children())."""
    out = []
    child = box.get_first_child()
    while child is not None:
        out.append(child)
        child = child.get_next_sibling()
    return out


def _settings():
    return user_settings.remix.clipboard


class ClipboardBackend:
    def __init__(self):
        self._watchers = []

    @property
    def available(self) -> bool:
        return all(shutil.which(c) for c in ("cliphist", "wl-copy", "wl-paste"))

    # -- history ------------------------------------------------------------
    async def list_entries(self) -> list[dict]:
        if not self.available:
            return []
        proc = await asyncio.create_subprocess_exec(
            "cliphist", "list",
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.DEVNULL,
        )
        try:
            stdout, _ = await asyncio.wait_for(proc.communicate(), timeout=15)
        except asyncio.TimeoutError:
            proc.kill()
            return []
        entries = []
        for line in (stdout or b"").decode("utf-8", errors="replace").splitlines():
            if "\t" not in line:
                continue
            parts = line.split("\t", 1)
            if len(parts) != 2:
                continue
            entry_id, preview = parts
            preview = preview.strip()
            mime = _binary_image_mime(preview)
            entries.append({"id": entry_id.strip(), "preview": preview,
                            "image": mime is not None, "mime": mime})
        return entries

    async def decode_entry(self, entry_id: str) -> bytes | None:
        """Decode a history entry to bytes without a shell (argv only)."""
        proc = await asyncio.create_subprocess_exec(
            "cliphist", "decode",
            stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.DEVNULL,
        )
        try:
            stdout, _ = await asyncio.wait_for(
                proc.communicate(str(entry_id).encode()), timeout=30)
        except asyncio.TimeoutError:
            proc.kill()
            return None
        if proc.returncode != 0 or not stdout:
            return None
        return stdout

    def decode_entry_sync(self, entry_id: str) -> bytes | None:
        try:
            result = subprocess.run(
                ["cliphist", "decode"],
                input=str(entry_id).encode(),
                capture_output=True, timeout=10)
        except (OSError, subprocess.SubprocessError):
            return None
        if result.returncode != 0 or not result.stdout:
            return None
        return result.stdout

    async def copy_entry(self, entry: dict):
        """Write a history entry back to the system clipboard.

        Decoded with a subprocess argv (no shell) and streamed directly into
        `wl-copy`, so the clipboard payload never touches a shell and large
        images are not buffered in Python memory.
        """
        entry_id = str(entry["id"])
        mime = entry.get("mime") or ("image/png" if entry.get("image") else None)

        decode = await asyncio.create_subprocess_exec(
            "cliphist", "decode",
            stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        try:
            stdout, stderr = await asyncio.wait_for(
                decode.communicate(entry_id.encode()), timeout=30)
        except asyncio.TimeoutError:
            decode.kill()
            print("[starlight-clipboard] decode timed out", flush=True)
            return False
        if decode.returncode != 0 or not stdout:
            print(f"[starlight-clipboard] cliphist decode failed: "
                  f"{stderr[:200]!r}", flush=True)
            return False

        # "--type" and the MIME must be separate argv tokens; passing
        # "--type image/png" as one token made wl-copy reject it.
        copy_cmd = ["wl-copy"] + (["--type", mime] if mime else [])
        copy = await asyncio.create_subprocess_exec(
            *copy_cmd,
            stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.DEVNULL,
            stderr=asyncio.subprocess.PIPE,
        )
        try:
            _, cerr = await asyncio.wait_for(copy.communicate(stdout), timeout=30)
        except asyncio.TimeoutError:
            copy.kill()
            print("[starlight-clipboard] wl-copy timed out", flush=True)
            return False
        if copy.returncode != 0:
            print(f"[starlight-clipboard] wl-copy failed: {cerr[:200]!r}", flush=True)
            return False
        return True

    async def copy_text(self, text: str) -> bool:
        proc = await asyncio.create_subprocess_exec(
            "wl-copy", stdin=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE)
        try:
            _, err = await asyncio.wait_for(proc.communicate(text.encode()), timeout=30)
        except asyncio.TimeoutError:
            proc.kill()
            return False
        if proc.returncode != 0:
            print(f"[starlight-clipboard] wl-copy failed: {err[:200]!r}", flush=True)
            return False
        return True

    async def delete_entry(self, entry_id: str):
        proc = await asyncio.create_subprocess_exec(
            "cliphist", "delete", str(entry_id),
            stdout=asyncio.subprocess.DEVNULL,
            stderr=asyncio.subprocess.DEVNULL,
        )
        await proc.communicate()

    async def wipe(self):
        pinned = self.load_pinned()
        proc = await asyncio.create_subprocess_exec(
            "cliphist", "wipe",
            stdout=asyncio.subprocess.DEVNULL,
            stderr=asyncio.subprocess.DEVNULL,
        )
        await proc.communicate()
        # restore pinned text entries (they survive the wipe by design)
        for item in pinned:
            await self._store_text(item["text"])

    async def _store_text(self, text: str):
        try:
            proc = await asyncio.create_subprocess_exec(
                "cliphist", "store", stdin=asyncio.subprocess.PIPE)
            await proc.communicate(text.encode())
        except Exception:
            pass

    def decode_to_file(self, entry_id: str, path: str, max_size: int = 0) -> bool:
        """Decode an entry and write a real PNG thumbnail to `path`.

        Copied-file entries decode to a *path* (text), image entries to
        the original bytes (often BMP, not PNG). Writing either verbatim
        into a .png cache file produced invalid-PNG thumbnails. Resolve
        path entries to the file's bytes, transcode to PNG, and downscale
        to `max_size` px so the cache holds thumbnails, not full-size
        screenshots. Writes nothing (and removes any partial file) on
        failure, so callers can fall back to an icon.
        """
        try:
            os.makedirs(os.path.dirname(path), exist_ok=True)
            # Feed the ID with no trailing newline (cliphist rejects it).
            result = subprocess.run(
                ["cliphist", "decode"], input=str(entry_id).encode(),
                capture_output=True, timeout=10)
            if result.returncode != 0 or not result.stdout:
                return False
            data = result.stdout
            try:
                text = data.decode("utf-8").strip()
            except UnicodeDecodeError:
                text = ""
            if text and "\n" not in text:
                candidate = os.path.expanduser(text)
                if os.path.isfile(candidate):
                    with open(candidate, "rb") as fh:
                        data = fh.read()
            try:
                pixbuf = GdkPixbuf.Pixbuf.new_from_stream(
                    Gio.MemoryInputStream.new_from_bytes(GLib.Bytes.new(data)), None)
            except Exception:
                return False
            if pixbuf is None:
                return False
            if max_size > 0:
                width, height = pixbuf.get_width(), pixbuf.get_height()
                if width > max_size or height > max_size:
                    factor = max_size / max(width, height)
                    pixbuf = pixbuf.scale_simple(
                        max(1, round(width * factor)), max(1, round(height * factor)),
                        GdkPixbuf.InterpType.BILINEAR)
            ok, png = pixbuf.save_to_bufferv("png")
            if not (ok and png):
                return False
            with open(path, "wb") as f:
                f.write(bytes(png))
            return os.path.getsize(path) > 0
        except Exception:
            try:
                if os.path.exists(path):
                    os.remove(path)
            except OSError:
                pass
            return False


    # -- pinned (Starlight-owned, text only) ---------------------------------
    def load_pinned(self) -> list[dict]:
        try:
            with open(PINNED_FILE) as f:
                data = json.load(f)
            return data if isinstance(data, list) else []
        except (OSError, json.JSONDecodeError):
            return []

    def save_pinned(self, items: list[dict]):
        try:
            os.makedirs(os.path.dirname(PINNED_FILE), exist_ok=True)
            with open(PINNED_FILE, "w") as f:
                json.dump(items, f, indent=2)
        except OSError:
            pass

    def toggle_pin(self, text: str) -> bool:
        items = self.load_pinned()
        for i, item in enumerate(items):
            if item.get("text") == text:
                del items[i]
                self.save_pinned(items)
                return False
        items.insert(0, {"text": text, "time": time.time()})
        self.save_pinned(items)
        return True

    def is_pinned(self, text: str) -> bool:
        return any(i.get("text") == text for i in self.load_pinned())

    # -- collection watchers --------------------------------------------------
    def start_watchers(self):
        if not self.available or self._watchers:
            return
        for wl_type in ("text", "image"):
            try:
                proc = subprocess.Popen(
                    ["wl-paste", "--type", wl_type, "--watch", "cliphist", "store"],
                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                self._watchers.append(proc)
            except OSError:
                pass

    def stop_watchers(self):
        for proc in self._watchers:
            try:
                proc.terminate()
            except Exception:
                pass
        self._watchers = []

    def apply_paused_setting(self):
        if _settings().paused:
            self.stop_watchers()
        else:
            self.start_watchers()

    def apply_history_limit(self):
        config_path = os.path.expanduser("~/.config/cliphist/config")
        try:
            os.makedirs(os.path.dirname(config_path), exist_ok=True)
            lines = []
            if os.path.exists(config_path):
                with open(config_path) as f:
                    lines = f.read().splitlines()
            new_lines, found = [], False
            for line in lines:
                if line.strip().startswith("max_items"):
                    new_lines.append(f"max_items = {int(_settings().max_history or 750)}")
                    found = True
                else:
                    new_lines.append(line)
            if not found:
                new_lines.append(f"max_items = {int(_settings().max_history or 750)}")
            with open(config_path, "w") as f:
                f.write("\n".join(new_lines) + "\n")
        except OSError:
            pass


backend = ClipboardBackend()


class ClipboardRow(widgets.Box):
    def __init__(self, manager: "ClipboardManager", entry: dict, pinned_text: str | None = None):
        self.manager = manager
        self.entry = entry
        self.pinned_text = pinned_text
        self.is_pinned_entry = pinned_text is not None
        css = ["clipboard-row"] + (["compact"] if _settings().density == "compact" else [])
        super().__init__(vertical=False, spacing=10, css_classes=css, hexpand=True, halign="fill")

        if self.is_pinned_entry:
            self.preview_text = pinned_text
            icon_name = "push_pin"
        elif entry.get("image"):
            dims = _DIMENSIONS_RE.search(entry.get("preview", ""))
            self.preview_text = f"Image · {dims.group(1)}×{dims.group(2)}" if dims else "Image"
            icon_name = "image"
        else:
            self.preview_text = entry.get("preview", "")
            icon_name = "content_copy"

        self._thumb = None
        if not self.is_pinned_entry and entry.get("image"):
            size = int(_settings().thumbnail_size or 48)
            self._thumb = widgets.Picture(width_request=size, height_request=size, content_fit="contain")
            # Icon underneath: shown until (or unless) the thumbnail
            # decodes, instead of a blank hole in the row.
            fallback = widgets.Label(label="image", css_classes=["m3-icon", "clipboard-row-icon"],
                                     halign="center", valign="center")
            overlay = widgets.Overlay(
                child=fallback, overlays=[self._thumb],
                width_request=size, height_request=size, valign="center")
            self.append(overlay)
            self._load_thumb(size)
        else:
            self.append(widgets.Label(label=icon_name, css_classes=["m3-icon", "clipboard-row-icon"], halign="start", valign="center"))

        text_box = widgets.Box(vertical=True, spacing=2, hexpand=True, halign="fill", child=[
            widgets.Label(label=self.preview_text[:120], css_classes=["clipboard-preview"],
                          halign="start", ellipsize="end", hexpand=True),
            widgets.Label(
                label=("Pinned" if self.is_pinned_entry else ("Image" if entry.get("image") else "Text")),
                css_classes=["clipboard-meta"], halign="start"),
        ])
        self.append(text_box)

        self.append(Button.button(
            icon="content_copy", size="xs", type="text", tooltip_text="Copy",
            on_click=lambda *_: manager.copy_row(self)))
        if not entry.get("image"):
            pinned = self.is_pinned_entry or backend.is_pinned(self.preview_text)
            self.append(Button.button(
                icon="push_pin" if pinned else "bookmark_add", size="xs", type="text",
                tooltip_text="Pin/unpin",
                on_click=lambda *_: manager.pin_row(self)))
        self.append(Button.button(
            icon="delete", size="xs", type="text", tooltip_text="Delete",
            on_click=lambda *_: manager.delete_row(self)))

        # whole-row click copies
        button = widgets.Button(child=self, css_classes=["clipboard-row-button", "unset"],
                                hexpand=True, halign="fill",
                                on_click=lambda *_: manager.copy_row(self))
        self._button = button

    def widget(self):
        return self._button

    def _load_thumb(self, size: int = 48):
        entry_id = self.entry["id"]
        # Stable across processes (unlike hash(), which is randomized
        # per process for strings and made the cache miss — and pile
        # up duplicates — on every restart). Preview is included so
        # a reused cliphist id after a wipe can't show a stale image.
        key = hashlib.sha1(
            f"{entry_id}|{self.entry.get('preview', '')}".encode()).hexdigest()[:20]
        cache_path = os.path.join(THUMB_DIR, f"{key}.png")
        thumb = self._thumb

        def work():
            cached = os.path.exists(cache_path) and os.path.getsize(cache_path) > 0
            if not cached:
                # Cache at 2x the widget size for scaled displays.
                if not backend.decode_to_file(entry_id, cache_path, max_size=size * 2):
                    return None
            return cache_path

        def done(path):
            if path:
                try:
                    thumb.image = path
                except Exception:
                    pass
            # On failure the fallback icon under the picture stays visible.

        utils.ThreadTask(work, done).run()

    def matches(self, query: str) -> bool:
        return query.lower() in self.preview_text.lower()


class ClipboardManager(widgets.RevealerWindow):
    def __init__(self):
        self._rows: list[ClipboardRow] = []
        self._selected = 0
        self._refreshing = False

        self.search_entry = widgets.Entry(
            placeholder_text="Search clipboard history…", hexpand=True,
            css_classes=["clipboard-search"])
        self.search_entry.connect("changed", lambda *_: self._apply_filter())
        self.search_entry.connect("activate", lambda *_: self._copy_selected())

        self.pause_button = Button.button(
            icon="pause_circle", label="Pause", size="xs", type="tonal",
            on_click=lambda *_: self._toggle_pause())
        self.clear_button = Button.button(
            icon="delete_sweep", label="Clear all", size="xs", type="text",
            on_click=lambda *_: self._clear_all())

        self.list_box = widgets.Box(vertical=True, spacing=4, css_classes=["clipboard-list"])
        self.empty_label = widgets.Label(
            label="Clipboard history is empty. Copy something and it will appear here.",
            css_classes=["clipboard-empty"], halign="center", visible=False)

        header = widgets.Box(vertical=False, spacing=8, child=[
            widgets.Label(label="content_paste", css_classes=["m3-icon", "clipboard-title-icon"]),
            widgets.Label(label="Clipboard", css_classes=["clipboard-title"]),
            self.pause_button,
            widgets.Box(hexpand=True),
            self.clear_button,
        ])

        scroll = widgets.Scroll(child=widgets.Box(vertical=True, spacing=4, child=[
            self.list_box, self.empty_label]), vexpand=True, height_request=420)

        self.content_box = widgets.Box(
            vertical=True, spacing=10, css_classes=["clipboard-panel"],
            child=[header, self.search_entry, scroll,
                   widgets.Label(label="↑↓ navigate · Enter copy · Del delete · Esc close",
                                 css_classes=["clipboard-hint"], halign="center")])
        self.content_box.width_request = int(_settings().panel_width or 560)

        revealer = widgets.Revealer(child=self.content_box, transition_duration=250,
                                    transition_type="crossfade", halign="center", valign="center")
        close_button = widgets.Button(
            vexpand=True, hexpand=True, can_focus=False,
            on_click=lambda x: window_manager.close_window("Clipboard"))
        main_overlay = widgets.Overlay(
            css_classes=["popup-close"], child=close_button, overlays=[revealer])

        super().__init__(
            revealer=revealer, child=main_overlay, css_classes=["popup-close"],
            hide_on_close=True, visible=False, namespace="Clipboard",
            popup=True, layer="overlay", kb_mode="exclusive",
            anchor=["left", "right", "top", "bottom"])

        self.revealer = revealer
        self.connect("notify::visible", self._on_visible)

        key_controller = Gtk.EventControllerKey()
        key_controller.set_propagation_phase(Gtk.PropagationPhase.BUBBLE)
        key_controller.connect("key-pressed", self._on_key_pressed)
        self.add_controller(key_controller)

        self._sync_pause_button()

    # -- lifecycle ------------------------------------------------------------
    def _on_visible(self, *_):
        self.revealer.reveal_child = self.visible
        if self.visible:
            self.content_box.width_request = int(_settings().panel_width or 560)
            self.search_entry.set_text("")
            self._sync_pause_button()
            asyncio.create_task(self.refresh())
            GLib.timeout_add(60, lambda: (self.search_entry.grab_focus(), False)[1])

    def _sync_pause_button(self):
        paused = _settings().paused
        try:
            self.pause_button.set_icon("play_circle" if paused else "pause_circle")
            # label child is the second child of the M3 button box
            for child in self.pause_button.get_child():
                if isinstance(child, widgets.Label):
                    child.set_label("Resume" if paused else "Pause")
        except Exception:
            pass

    def _toggle_pause(self, *_):
        _settings().paused = not _settings().paused
        backend.apply_paused_setting()
        self._sync_pause_button()

    async def refresh(self):
        if self._refreshing:
            return
        self._refreshing = True
        try:
            entries = await backend.list_entries()
            for child in _kids(self.list_box):
                self.list_box.remove(child)
            self._rows = []

            def add_row(row: ClipboardRow):
                self._rows.append(row)
                self.list_box.append(row.widget())

            for text in backend.load_pinned():
                add_row(ClipboardRow(self, {}, pinned_text=text["text"]))
            # Show the most recent entries; building hundreds of rows (and
            # decoding every image thumbnail) would stall the panel.
            for entry in entries[:150]:
                add_row(ClipboardRow(self, entry))
            if len(entries) > 150:
                self.list_box.append(widgets.Label(
                    label=f"Showing latest 150 of {len(entries)} entries — search searches the full history.",
                    css_classes=["clipboard-meta"], halign="center"))

            self.empty_label.set_visible(len(self._rows) == 0 and backend.available)
            if not backend.available:
                self.empty_label.set_label("cliphist / wl-clipboard is not installed.")
                self.empty_label.set_visible(True)
            self._selected = 0
            self._update_selection()
            self._apply_filter()
        finally:
            self._refreshing = False

    _filter_token = 0

    def _apply_filter(self):
        query = self.search_entry.get_text().strip().lower()
        self._filter_token += 1
        if not query:
            for row in self._rows:
                row.widget().set_visible(True)
            return
        token = self._filter_token
        asyncio.create_task(self._search(query, token))

    async def _search(self, query: str, token: int):
        entries = await backend.list_entries()
        if token != self._filter_token:
            return
        matches = [e for e in entries if query in e["preview"].lower()][:150]
        for child in _kids(self.list_box):
            self.list_box.remove(child)
        self._rows = []

        def add_row(row):
            self._rows.append(row)
            self.list_box.append(row.widget())

        for text in backend.load_pinned():
            if query in text["text"].lower():
                add_row(ClipboardRow(self, {}, pinned_text=text["text"]))
        for entry in matches:
            add_row(ClipboardRow(self, entry))
        self._selected = 0
        self._update_selection()

    def _visible_rows(self):
        return [r for r in self._rows if r.widget().get_visible()]

    def _update_selection(self):
        for i, row in enumerate(self._rows):
            if i == self._selected:
                row.widget().add_css_class("selected")
            else:
                row.widget().remove_css_class("selected")

    def _move_selection(self, delta: int):
        visible = self._visible_rows()
        if not visible:
            return
        current = None
        for r in visible:
            if r.widget().has_css_class("selected"):
                current = r
                break
        idx = visible.index(current) if current in visible else 0
        idx = max(0, min(len(visible) - 1, idx + delta))
        self._selected = self._rows.index(visible[idx])
        self._update_selection()
        visible[idx].widget().grab_focus()

    # -- actions ---------------------------------------------------------------
    async def _copy_entry_async(self, entry):
        return await backend.copy_entry(entry)

    def copy_row(self, row: ClipboardRow):
        if row.is_pinned_entry:
            task = asyncio.create_task(backend.copy_text(row.pinned_text))
        else:
            task = asyncio.create_task(backend.copy_entry(row.entry))
        task.add_done_callback(lambda t: self._on_copy_finished(t, row))
        try:
            window_manager.close_window("Clipboard")
        except Exception:
            pass

    def _on_copy_finished(self, task, row):
        if task.cancelled():
            return
        ok = task.exception() is None and task.result() is not False
        if not ok:
            print(f"[starlight-clipboard] failed to copy entry {row.entry.get('id')}",
                  flush=True)

    def _copy_selected(self):
        visible = self._visible_rows()
        selected = next((r for r in visible if r.widget().has_css_class("selected")), None)
        if selected is not None:
            self.copy_row(selected)

    def pin_row(self, row: ClipboardRow):
        if row.is_pinned_entry:
            backend.toggle_pin(row.pinned_text)
        else:
            # decode the real text (preview may be truncated)
            def work():
                data = backend.decode_entry_sync(row.entry["id"])
                return data.decode("utf-8", errors="replace") if data else ""

            def done(text):
                if text:
                    backend.toggle_pin(text)
                asyncio.create_task(self.refresh())

            utils.ThreadTask(work, done).run()
            return
        asyncio.create_task(self.refresh())

    def delete_row(self, row: ClipboardRow):
        if row.is_pinned_entry:
            backend.toggle_pin(row.pinned_text)
            asyncio.create_task(self.refresh())
            return

        async def _del():
            await backend.delete_entry(row.entry["id"])
            await self.refresh()

        asyncio.create_task(_del())

    def _clear_all(self):
        async def _wipe():
            await backend.wipe()
            await self.refresh()

        asyncio.create_task(_wipe())

    # -- keys ------------------------------------------------------------------
    def _on_key_pressed(self, controller, keyval, keycode, state):
        if not self.visible:
            return False
        name = Gdk.keyval_name(keyval) or ""
        if name == "Escape":
            window_manager.close_window("Clipboard")
            return True
        if name == "Down":
            self._move_selection(1)
            return True
        if name == "Up":
            self._move_selection(-1)
            return True
        if name == "Return" or name == "KP_Enter":
            # let the search entry's activate signal handle Enter when typing
            if not self.search_entry.has_focus:
                self._copy_selected()
                return True
            return False
        if name == "Delete":
            selected = next((r for r in self._visible_rows() if r.widget().has_css_class("selected")), None)
            if selected is not None and not self.search_entry.has_focus:
                self.delete_row(selected)
                return True
        return False


def start_clipboard():
    """Start collection watchers honoring settings (called at startup)."""
    backend.apply_history_limit()
    if _settings().session_only:
        # start from a clean slate, watchers start empty
        async def _wipe():
            if backend.available:
                proc = await asyncio.create_subprocess_exec(
                    "cliphist", "wipe",
                    stdout=asyncio.subprocess.DEVNULL,
                    stderr=asyncio.subprocess.DEVNULL,
                )
                await proc.communicate()
        asyncio.create_task(_wipe())
    backend.apply_paused_setting()
