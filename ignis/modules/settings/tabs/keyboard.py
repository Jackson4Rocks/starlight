"""Starlight Settings > Keyboard & Shortcuts.

Reads the *actual* active Hyprland Lua / Niri KDL configuration (via
scripts.keybinds), displays every binding with its source, records new
combinations from the keyboard, detects conflicts against the real
configuration and only then offers Replace/Cancel. Writes go through
the backend's backup + validation + rollback path.
"""

from gi.repository import Gtk, Gdk, GLib
from ignis import widgets
from modules.m3components import Button
from modules.settings.widgets import CategoryLabel, SettingsRow
from scripts import keybinds_backend as kb


def _kids(box):
    """All children of a GtkBox (GTK4 removed get_children())."""
    out = []
    child = box.get_first_child()
    while child is not None:
        out.append(child)
        child = child.get_next_sibling()
    return out


_MODIFIER_KEYVALS = {
    "Super_L", "Super_R", "Shift_L", "Shift_R", "Control_L", "Control_R",
    "Alt_L", "Alt_R", "ISO_Level3_Shift", "Caps_Lock",
}


def _key_name(keyval: int) -> str | None:
    name = Gdk.keyval_name(keyval) or ""
    if not name or name in _MODIFIER_KEYVALS:
        return None
    if name == "KP_Enter":
        return "Return"
    if name == "space":
        return "space"
    if len(name) == 1:
        return name.upper()
    return name


class KeyboardTab(widgets.Box):
    def __init__(self):
        super().__init__(vertical=True, spacing=8, css_classes=["settings-body"],
                         hexpand=False, halign="center", width_request=860)
        self.compositor = kb.detect_compositor()
        self.entries: list[dict] = []
        self._listening_entry = None
        self._pending_combo = None
        self._pending_conflict = None
        self._reset_armed = None

        self.status_label = widgets.Label(label="", css_classes=["keyboard-status"], halign="start", wrap=True)

        self.search_entry = widgets.Entry(placeholder_text="Search actions, shortcuts, categories…", hexpand=True)
        self.search_entry.connect("changed", lambda *_: self._rebuild())

        self.conflict_box = widgets.Box(vertical=True, spacing=8, css_classes=["keyboard-conflict"], visible=False)
        self.conflict_label = widgets.Label(label="", css_classes=["keyboard-conflict-text"], halign="start", wrap=True)
        conflict_buttons = widgets.Box(spacing=8, child=[
            Button.button(label="Replace existing binding", size="xs", type="filled",
                          on_click=lambda *_: self._resolve_replace()),
            Button.button(label="Choose another shortcut", size="xs", type="tonal",
                          on_click=lambda *_: self._cancel_listening()),
            Button.button(label="Cancel", size="xs", type="text",
                          on_click=lambda *_: self._cancel_listening()),
        ])
        self.conflict_box.append(self.conflict_label)
        self.conflict_box.append(conflict_buttons)

        self.list_box = widgets.Box(vertical=True, spacing=4, css_classes=["keyboard-list"])
        scroll = widgets.Scroll(child=self.list_box, vexpand=True)

        header_actions = widgets.Box(spacing=8, child=[
            Button.button(icon="refresh", label="Refresh", size="xs", type="tonal",
                          on_click=lambda *_: self._reload()),
            Button.button(icon="restart_alt", label="Reset all Starlight shortcuts", size="xs", type="text",
                          on_click=lambda *_: self._reset_all()),
        ])

        self.append(widgets.Box(css_classes=["settings-category"], vertical=True, spacing=8, child=[
            CategoryLabel("Keyboard & Shortcuts", "keyboard"),
            self.status_label,
            self.search_entry,
            header_actions,
            self.conflict_box,
        ]))
        self.append(scroll)

        key_controller = Gtk.EventControllerKey()
        key_controller.set_propagation_phase(Gtk.PropagationPhase.CAPTURE)
        key_controller.connect("key-pressed", self._on_key_pressed)
        self.add_controller(key_controller)

        self._reload()

    # -- data ---------------------------------------------------------------
    def _reload(self):
        self.entries = kb.parse_bindings(self.compositor)
        files = sorted({e["source_file"] for e in self.entries})
        comp_name = {"hyprland": "Hyprland (Lua)", "niri": "Niri (KDL)"}.get(self.compositor, "Unknown compositor")
        if files:
            self.status_label.set_label(
                f"Reading active {comp_name} configuration ({len(self.entries)} bindings):\n"
                + "\n".join(files))
        else:
            self.status_label.set_label(
                f"No {comp_name} configuration found to read. Bindings cannot be edited until a config exists.")
        self._rebuild()

    def _rows_data(self):
        query = self.search_entry.get_text().strip().lower()
        rows = []
        seen_actions = set()
        for e in self.entries:
            if e.get("action_id"):
                seen_actions.add(e["action_id"])
            rows.append(e)
        # Starlight actions with no current binding still get a row so they
        # can be (re)bound from here instead of being silently missing.
        for action_id, info in kb.ACTIONS.items():
            if action_id not in seen_actions:
                rows.append({
                    "action_id": action_id,
                    "name": info.get("name") or info.get("label") or action_id,
                    "category": info.get("category", "General"),
                    "combo": None,
                    "combo_raw": "",
                    "action_raw": info["description"],
                    "source_file": "(not bound)",
                    "line_no": 0,
                    "compositor": self.compositor,
                    "editable": True,
                    "_missing": True,
                })

        def matches(e):
            if not query:
                return True
            hay = f"{e.get('name','')} {e.get('combo') or ''} {e.get('category','')} {e.get('action_raw','')}".lower()
            return query in hay

        rows = [r for r in rows if matches(r)]
        rows.sort(key=lambda e: (e.get("category", ""), e.get("name", "").lower()))
        return rows

    def _rebuild(self):
        for child in _kids(self.list_box):
            self.list_box.remove(child)
        last_category = None
        for entry in self._rows_data():
            if entry.get("category") != last_category:
                last_category = entry.get("category")
                self.list_box.append(widgets.Label(
                    label=last_category, css_classes=["keyboard-category"], halign="start",
                    margin_top=10, margin_bottom=4))
            self.list_box.append(self._row(entry))

    def _row(self, entry):
        combo_text = kb.display_combo(entry.get("combo"), self.compositor) if entry.get("combo") else "Not bound"
        source = entry.get("source_file", "")
        source_text = ""
        if source and source != "(not bound)":
            source_text = f"{source.split('/')[-1]}:{entry.get('line_no', '')}"

        text_box = widgets.Box(vertical=True, spacing=1, hexpand=True, child=[
            widgets.Label(label=entry.get("name", "Binding"), css_classes=["keyboard-action-name"], halign="start"),
            widgets.Label(label=source_text, css_classes=["keyboard-action-source"], halign="start"),
        ])
        combo_label = widgets.Label(label=combo_text, css_classes=["keyboard-combo"], halign="center")
        combo_label.set_width_chars(24)

        buttons = []
        if entry.get("editable"):
            buttons.append(Button.button(label="Edit", size="xs", type="tonal",
                                         on_click=lambda *_, e=entry: self._start_listening(e)))
        if entry.get("action_id") in kb.ACTIONS:
            armed = self._reset_armed == entry["action_id"]
            buttons.append(Button.button(
                label="Confirm reset?" if armed else "Reset", size="xs", type="text",
                on_click=lambda *_, e=entry: self._reset_action(e)))
        info = widgets.Box(spacing=4, child=buttons)

        return widgets.Box(css_classes=["keyboard-row"], spacing=10, child=[text_box, combo_label, info])

    # -- recording ------------------------------------------------------------
    def _start_listening(self, entry):
        self._listening_entry = entry
        self._pending_combo = None
        self._pending_conflict = None
        self.conflict_box.set_visible(False)
        action = entry.get("name", "shortcut")
        self.status_label.set_label(f"Press a key combination for “{action}” (Escape cancels)…")
        self.grab_focus()

    def _cancel_listening(self):
        self._listening_entry = None
        self._pending_combo = None
        self._pending_conflict = None
        self.conflict_box.set_visible(False)
        self._reload()

    def _on_key_pressed(self, controller, keyval, keycode, state):
        if self._listening_entry is None:
            return False
        name = Gdk.keyval_name(keyval) or ""
        if name == "Escape":
            self._cancel_listening()
            return True
        key = _key_name(keyval)
        if key is None:
            return True  # still waiting for a real key
        mods = []
        if state & Gdk.ModifierType.SUPER_MASK:
            mods.append("Super")
        if state & Gdk.ModifierType.CONTROL_MASK:
            mods.append("Ctrl")
        if state & Gdk.ModifierType.MOD1_MASK:
            mods.append("Alt")
        if state & Gdk.ModifierType.SHIFT_MASK:
            mods.append("Shift")
        combo = kb.canonical_combo(mods, key)
        self._pending_combo = combo

        conflicts = kb.find_conflicts(self.entries, combo, exclude=self._listening_entry)
        if conflicts:
            self._pending_conflict = conflicts[0]
            shown = kb.display_combo(combo, self.compositor)
            c = conflicts[0]
            self.conflict_label.set_label(
                f"Shortcut conflict detected\n\n"
                f"{shown} is already assigned to:\n"
                f"{c.get('name')} ({kb.display_combo(c.get('combo'), self.compositor)})\n"
                f"Source: {c.get('source_file')}:{c.get('line_no')}\n\n"
                f"Choose what to do — replacing removes the existing binding "
                f"(a backup is kept and the old configuration is restored if validation fails).")
            self.conflict_box.set_visible(True)
            self.status_label.set_label("Conflict — choose how to proceed.")
        else:
            self._apply(combo, conflict=None)
        return True

    def _apply(self, combo, conflict):
        entry = self._listening_entry
        if entry is None:
            return
        if entry.get("_missing"):
            if conflict is not None:
                ok_del, msg_del = kb.delete_binding(conflict)
                if not ok_del:
                    self._listening_entry = None
                    self.conflict_box.set_visible(False)
                    self.status_label.set_label(msg_del)
                    self._reload()
                    return
            ok, msg = kb.add_action_binding(entry["action_id"], combo, self.compositor)
        else:
            ok, msg = kb.apply_change(entry, combo, replace_entry=conflict)
        self._listening_entry = None
        self._pending_combo = None
        self._pending_conflict = None
        self.conflict_box.set_visible(False)
        self.status_label.set_label(msg)
        self._reload()

    def _resolve_replace(self):
        if self._pending_combo and self._listening_entry is not None:
            self._apply(self._pending_combo, conflict=self._pending_conflict)

    # -- reset ------------------------------------------------------------------
    def _reset_action(self, entry):
        action_id = entry["action_id"]
        if self._reset_armed != action_id:
            self._reset_armed = action_id
            self.status_label.set_label("Click Reset again to restore the Starlight default shortcut.")
            self._rebuild()
            GLib.timeout_add_seconds(4, lambda: (self._disarm(), False)[1])
            return
        self._reset_armed = None
        ok, msg = kb.reset_action(action_id, self.compositor)
        self.status_label.set_label(msg)
        self._reload()

    def _disarm(self):
        if self._reset_armed is not None:
            self._reset_armed = None
            self._rebuild()

    _reset_all_armed = False

    def _reset_all(self):
        if not self._reset_all_armed:
            self._reset_all_armed = True
            self.status_label.set_label(
                "Click “Reset all Starlight shortcuts” again to restore every Starlight default. "
                "Your unrelated bindings are not touched.")
            GLib.timeout_add_seconds(5, lambda: (setattr(self, "_reset_all_armed", False), False)[1])
            return
        self._reset_all_armed = False
        ok, msg = kb.reset_all_starlight(self.compositor)
        self.status_label.set_label("Reset complete." if ok else msg)
        self._reload()
