"""Serpantinum-inspired wallpaper picker for Starlight Shell.

Vertical, continuously scrollable thumbnail gallery with a M3 Expressive
window frame, real wallpaper backend integration, favourites, search, and
multi-monitor support via the existing swww backend.

Activation: Super+W (toggle). Close with Escape, Super+W again, or click-out.
"""

from __future__ import annotations

import asyncio
import logging
import os
import threading
from gi.repository import Gtk, Gdk

from ignis import utils, widgets
from ignis.window_manager import WindowManager
from modules.m3components import Button
from modules.shell_manager import open_exclusive

from user_settings import user_settings

from . import discovery

_LOG = logging.getLogger("wpick")
window_manager = WindowManager.get_default()

# ---------------------------------------------------------------------------
# Backend wiring
# ---------------------------------------------------------------------------

def _set_wallpaper(path: str) -> None:
    try:
        from scripts.wallpaper import Wallpaper

        Wallpaper.setWall(path)
    except Exception as exc:
        _LOG.debug("wpick setWall failed for %r: %s", path, exc)


def _apply(path: str) -> None:
    _set_wallpaper(path)
    try:
        from modules.shell_manager import window_manager

        wp = window_manager.get_window("WallpaperPicker")
        if wp is not None and wp.get_visible():
            wp.set_visible(True)
    except Exception:
        pass


def _gallery_dirs() -> list[str]:
    base = getattr(user_settings, "wallpaper_gallery_dir", "")
    if not base:
        base = getattr(user_settings.remix.wallpaper_gallery, "directory", "")
    dirs: list[str] = []
    if base:
        dirs.append(base)
    dirs.append("~/Pictures/Wallpapers")
    return [os.path.expanduser(d) for d in dirs]


async def _build_wallpaper_items(ignore_selected: bool = False) -> list[dict]:
    selected = user_settings.appearance.wallcolors.wallpaper_path or ""
    all_items = await discovery.discover_all(
        ignore=[selected] if ignore_selected else None,
    )
    favs = set(discovery.favourites_list())
    for item in all_items:
        item["favourite"] = item["path"] in favs
    return all_items


# ---------------------------------------------------------------------------
# Window
# ---------------------------------------------------------------------------

class WallpaperPicker(widgets.RevealerWindow):
    def __init__(self):
        self._thumb_cache = discovery.ThumbCache()
        self._items: list[dict] = []
        self._search_text = ""
        self._selected_index = 0
        self._focused_child = None
        self._fav_mode = False

        self._build_ui()
        self._wire_shortcut()
        self._apply_theme()
        self._apply_size()

        super().__init__(
            revealer=self._revealer,
            child=self._overlay,
            css_classes=["wpick-window", "wpick-overlay"],
            hide_on_close=True,
            visible=False,
            namespace="WallpaperPicker",
            popup=True,
            layer="overlay",
            kb_mode="exclusive",
            anchor=["left", "right", "top", "bottom"],
            default_width=760,
            default_height=520,
            setup=lambda _: self.connect("notify::visible", self._on_visible),
            setup_shortcuts=lambda: self._wire_shortcut(),
        )

        self._thumb_cache = discovery.ThumbCache()

    # -- ui ----------------------------------------------------------------

    def _build_ui(self):
        dimmer = widgets.Box(
            css_classes=["wpick-dimmer"],
            hexpand=True,
            vexpand=True,
            valign="center",
            halign="center",
            child=[],
        )

        frame = widgets.Box(
            css_classes=["wpick-frame"],
            vertical=True,
            spacing=0,
            hexpand=True,
            vexpand=True,
            valign="fill",
            halign="fill",
            child=[],
        )

        header = widgets.Box(
            vertical=False,
            spacing=0,
            hexpand=True,
            halign="fill",
            valign="center",
            css_classes=["wpick-header"],
            child=[
                widgets.Label(
                    label="wallpaper",
                    css_classes=["m3-icon", "wpick-title-icon"],
                    hexpand=False,
                    halign="start",
                    valign="center",
                ),
                widgets.Label(
                    label="Wallpaper",
                    css_classes=["wpick-title"],
                    hexpand=True,
                    halign="start",
                    valign="center",
                ),
                widgets.Box(hexpand=True),
                self._build_search(),
                self._build_favourite_toggle(),
            ],
        )

        self._gallery = widgets.Scroll(
            css_classes=["wpick-gallery"],
            hexpand=True,
            vexpand=True,
            valign="fill",
            halign="fill",
            child=widgets.Box(vertical=True, spacing=0, css_classes=["wpick-grid"]),
            vscrollbar_policy="automatic",
            hscrollbar_policy="never",
        )

        frame.append(header)
        frame.append(self._gallery)
        dimmer.append(frame)

        close_btn = widgets.Button(
            vexpand=True,
            hexpand=True,
            can_focus=False,
            on_click=lambda _: self.close(),
        )

        self._revealer = widgets.Revealer(
            child=frame,
            transition_duration=220,
            transition_type="slide_down",
        )

        self._overlay = widgets.Overlay(
            css_classes=["wpick-overlay"],
            child=close_btn,
            overlays=[dimmer],
        )

        close_btn.add_css_class("wpick-close")
        close_btn.set_css_classes(["wpick-close"])

    def _build_search(self):
        self._search_entry = widgets.Entry(
            placeholder_text="Search wallpapers",
            css_classes=["wpick-search"],
            hexpand=True,
            on_activate=self._on_search_activated,
        )
        self._clear_btn = Button.button(
            icon="close",
            size="xs",
            type="text",
            visible=False,
            on_click=lambda _: self._on_clear_search(),
            css_classes=["wpick-clear"],
        )
        entry_row = widgets.Box(
            vertical=False,
            spacing=0,
            hexpand=True,
            halign="fill",
            valign="center",
            css_classes=["wpick-search-row"],
            child=[self._search_entry, self._clear_btn],
        )
        entry_row.connect("key-focus-in", lambda *_: self._search_entry.grab_focus())
        self._search_entry.connect("changed", self._on_search_changed)
        self._search_entry.connect("activate", self._on_search_activated)
        return entry_row

    def _build_favourite_toggle(self):
        fav_container = widgets.Box(
            vertical=False,
            spacing=0,
            hexpand=False,
            halign="center",
            valign="center",
            css_classes=["wpick-fav-toggle"],
            child=[],
        )
        self._fav_btn = Button.button(
            icon="star",
            size="s",
            type="text",
            css_classes=["wpick-fav-btn"],
            on_click=self._on_favourite_toggle,
            tooltip_text="Toggle favourite mode",
            hexpand=False,
        )
        fav_container.append(self._fav_btn)
        return fav_container

    def _wire_shortcut(self):
        try:
            from scripts.keybinds import ACTIONS, add_action_binding, detect_compositor
        except Exception:
            return

        if "wallpaper_picker" not in ACTIONS:
            return

        try:
            compositor = detect_compositor()
            if not compositor or compositor != "hyprland":
                return
            add_action_binding("wallpaper_picker", "Super+W", compositor)
        except Exception as exc:
            _LOG.debug("wpick shortcut registration failed: %s", exc)
            self._manual_shortcut_backup = True

    def _toggle(self):
        if self.get_visible():
            window_manager.close_window("WallpaperPicker")
        else:
            open_exclusive("WallpaperPicker")
            self.set_visible(True)

    def close(self):
        window_manager.close_window("WallpaperPicker")

    def _on_visible(self, *_):
        self._revealer.reveal_child = self.visible
        if self.visible:
            Gtk.Display.get_default().focus_widget(self._search_entry)
            self._refresh_items()

    def _refresh_items(self):
        asyncio.create_task(self._load_and_show())

    def _apply_theme(self):
        try:
            if (
                user_settings.remix.theme.amoled
                and user_settings.appearance.wallcolors.dark_mode
            ):
                self.add_css_class("amoled")
        except Exception:
            pass

    def _apply_size(self):
        try:
            mon = Gdk.Display.get_default().get_monitor(0)
            geo = mon.get_geometry()
            sw = max(560, int(geo.width * 0.5))
            sh = max(360, int(geo.height * 0.5))
            self.set_default_size(sw, sh)
        except Exception:
            self.set_default_size(760, 520)

    async def _load_and_show(self):
        items = await _build_wallpaper_items()
        self._selected_index = 0
        self._focused_child = None
        self._items = items
        self._render_gallery()

    def _render_gallery(self):
        gallery_box = self._gallery.get_child()
        for c in list(gallery_box.get_children()):
            gallery_box.remove(c)

        if not self._items:
            gallery_box.append(
                widgets.Label(
                    label="No wallpapers found.",
                    css_classes=["wpick-empty"],
                )
            )
            return

        for idx, item in enumerate(self._items):
            card = self._make_thumb_card(item, idx)
            gallery_box.append(card)
            if idx == 0:
                card.add_css_class("wpick-selected")
                self._focused_child = card

    def _make_thumb_card(self, item: dict, idx: int):
        path = item["path"]
        card = widgets.Box(
            css_classes=["wpick-thumb", "wpick-card"],
            vertical=True,
            spacing=8,
            hexpand=True,
            halign="fill",
            valign="fill",
            child=[
                widgets.Box(
                    css_classes=["wpick-thumb-box"],
                    hexpand=True,
                    vexpand=True,
                    halign="fill",
                    valign="fill",
                    child=widgets.Picture(
                        image=path if os.path.exists(path) else None,
                        content_fit="cover",
                        hexpand=True,
                        vexpand=True,
                        css_classes=["wpick-thumb-img"],
                    ),
                ),
                widgets.Label(
                    label=item["name"],
                    css_classes=["wpick-name"],
                    hexpand=True,
                    halign="start",
                    valign="center",
                    ellipsize="end",
                ),
            ],
            on_click=lambda _: self._apply_selected(idx),
        )

        fave = widgets.Label(label="star", css_classes=["m3-icon", "wpick-fav"])
        fave.add_css_class("wpick-fav-btn")
        fave.set_hexpand(False)
        fave.set_vexpand(False)
        fave.set_valign("center")
        fave.set_halign("end")
        fave.set_margin_start(4)
        fave.set_margin_end(6)
        fave.set_margin_top(4)
        fave.set_margin_bottom(4)
        fave.connect("clicked", lambda _, p=path, c=card: self._toggle_favourite(p, c))
        card.append(fave)
        if item.get("favourite"):
            fave.add_css_class("wpick-fav-active")
        return card

    def _on_search_changed(self, entry):
        self._search_text = entry.get_text().strip()
        self._clear_btn.set_visible(bool(self._search_text))
        self._filter_items()

    def _on_clear_search(self):
        self._search_entry.set_text("")
        self._search_text = ""
        self._clear_btn.set_visible(False)
        self._filter_items()

    def _filter_items(self):
        query = self._search_text.lower()
        if not query:
            self._items = asyncio.run(_build_wallpaper_items())
            self._selected_index = 0
            self._focused_child = None
            self._render_gallery()
            return

        all_items = asyncio.run(_build_wallpaper_items())
        self._items = [
            it
            for it in all_items
            if query in it["name"].lower() or query in it["path"].lower()
        ]
        self._selected_index = 0
        self._focused_child = None
        if self._items:
            self._render_gallery()
        else:
            gallery_box = self._gallery.get_child()
            for c in list(gallery_box.get_children()):
                gallery_box.remove(c)
            gallery_box.append(
                widgets.Label(
                    label="No wallpapers match your search.",
                    css_classes=["wpick-empty"],
                )
            )

    def _on_search_activated(self, entry):
        self._filter_items()

    def _on_favourite_toggle(self, *_):
        self._fav_mode = not self._fav_mode
        if self._fav_mode:
            self._fav_btn.add_css_class("active")
            self._fav_btn.remove_css_class("inactive")
            self._fav_btn.set_tooltip_text("Favourite mode: on")
        else:
            self._fav_btn.add_css_class("inactive")
            self._fav_btn.remove_css_class("active")
            self._fav_btn.set_tooltip_text("Favourite mode: off")

    def _toggle_favourite(self, path: str, card):
        favs = discovery.favourites_list()
        if path in favs:
            favs = [p for p in favs if p != path]
        else:
            favs.append(path)
        discovery.set_favourites_list(favs)
        self._refresh_fav_state(card, path in favs)
        if self._fav_mode:
            self._filter_items()

    def _refresh_fav_state(self, card, active: bool):
        for child in card.get_children():
            if (
                isinstance(child, widgets.Label)
                and "wpick-fav" in child.get_css_classes()
            ):
                if active:
                    child.add_css_class("wpick-fav-active")
                else:
                    child.remove_css_class("wpick-fav-active")

    def _apply_selected(self, idx: int):
        if not (0 <= idx < len(self._items)):
            return
        item = self._items[idx]
        _apply(item["path"])
        self._selected_index = idx
        gallery = self._gallery.get_child()
        for child in list(gallery.get_children()):
            child.remove_css_class("wpick-selected")
        if (
            self._focused_child is not None
            and self._focused_child in list(gallery.get_children())
        ):
            self._focused_child.add_css_class("wpick-selected")

    def _on_key_pressed(self, controller, keyval, keycode, state):
        if keyval == 65307:  # Escape
            self.close()
            return True
        if state & Gdk.ModifierType.CONTROL_MASK:
            return False
        if not self._items or not self._gallery.get_child():
            return False

        focused = self._focused_child
        gallery = self._gallery.get_child()
        kids = list(gallery.get_children())

        if keyval in (Gdk.KEY_Up, Gdk.KEY_Down):
            if focused is None:
                self._focused_child = kids[0]
            else:
                idx = kids.index(focused) if focused in kids else 0
                step = -1 if keyval == Gdk.KEY_Up else 1
                idx = max(0, min(len(kids) - 1, idx + step))
                self._focused_child = kids[idx]
                self._selected_index = idx
            if self._focused_child:
                self._focused_child.grab_focus()
                self._focused_child.add_css_class("wpick-focused")
            return True

        if keyval in (Gdk.KEY_Left, Gdk.KEY_Right):
            return False

        if keyval in (Gdk.KEY_Return, Gdk.KEY_KP_Enter):
            if self._focused_child:
                idx = (
                    kids.index(self._focused_child)
                    if self._focused_child in kids
                    else self._selected_index
                )
                self._apply_selected(idx)
            return True

        return False

    def on_key_press_event(self, widget, event):
        return self._on_key_pressed(
            None, event.keyval, event.keycode, event.state,
        )


def get_wpick() -> WallpaperPicker | None:
    """Return the singleton picker, lazily created if needed."""
    try:
        from modules.shell_manager import window_manager
    except Exception:
        return None

    try:
        picker = window_manager.get_window("WallpaperPicker")
        if picker is not None:
            return picker
    except Exception:
        pass

    try:
        picker = WallpaperPicker()
        picker.set_visible(False)
        return picker
    except Exception as exc:
        _LOG.debug("wpick singleton init failed: %s", exc)
        return None


def init():
    """Boot the picker singleton and register the Super+W shortcut."""
    try:
        picker = get_wpick()
        if picker is None:
            return
    except Exception as exc:
        _LOG.debug("wpick init failed: %s", exc)
        return

    try:
        from scripts.keybinds import ACTIONS, add_action_binding, detect_compositor
    except Exception:
        return

    if "wallpaper_picker" not in ACTIONS:
        return

    try:
        compositor = detect_compositor()
        if not compositor or compositor != "hyprland":
            return
        add_action_binding("wallpaper_picker", "Super+W", compositor)
    except Exception as exc:
        _LOG.debug("wpick shortcut registration failed: %s", exc)
        return

    try:
        from scripts.wallpaper import Wallpaper

        original = Wallpaper.setWall
    except Exception:
        return

    def _wrapped(path):
        try:
            original(path)
        except Exception:
            pass
        try:
            from modules.shell_manager import window_manager

            wp = window_manager.get_window("WallpaperPicker")
            if wp is not None and wp.get_visible():
                wp.set_visible(True)
        except Exception:
            pass

    try:
        Wallpaper.setWall = _wrapped
    except Exception:
        pass
