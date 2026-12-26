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
        self._listen_mode = None  # None | "edit" | "add"
        self._pending_combo = None
        self._pending_conflict = None
        self._reset_armed = None
        self._add_open = False
        self._add_combo = None
        self._add_conflict = None
        self._setting_manual = False

        self.status_label = widgets.Label(label="", css_classes=["keyboard-status"], halign="start", wrap=True)

        self.search_entry = widgets.Entry(
            placeholder_text="Search actions, shortcuts, categories…", hexpand=True,
            css_classes=["keyboard-search"])
        self.search_entry.connect("changed", lambda *_: self._rebuild())

        self.conflict_box = widgets.Box(vertical=True, spacing=8, css_classes=["keyboard-conflict"], visible=False)
        self.conflict_label = widgets.Label(label="", css_classes=["keyboard-conflict-text"], halign="start", wrap=True)
        conflict_buttons = widgets.Box(spacing=8, child=[
            Button.button(label="Replace existing binding", size="xs", type="filled",
                          on_click=lambda *_: self._resolve_replace()),
            Button.button(label="Press a different shortcut", size="xs", type="tonal",
                          on_click=lambda *_: self._retry_listening()),
            Button.button(label="Cancel", size="xs", type="text",
                          on_click=lambda *_: self._cancel_listening()),
        ])
        self.conflict_box.append(self.conflict_label)
        self.conflict_box.append(conflict_buttons)

        self._build_add_panel()

        self.list_box = widgets.Box(vertical=True, spacing=4, css_classes=["keyboard-list"])
        scroll = widgets.Scroll(child=self.list_box, vexpand=True)

        header_actions = widgets.Box(spacing=8, child=[
            Button.button(icon="add", label="Add shortcut", size="xs", type="filled",
                          on_click=lambda *_: self._toggle_add_panel()),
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
            self.add_panel,
            self.conflict_box,
        ]))
        self.append(scroll)

        key_controller = Gtk.EventControllerKey()
        key_controller.set_propagation_phase(Gtk.PropagationPhase.CAPTURE)
        key_controller.connect("key-pressed", self._on_key_pressed)
        self.add_controller(key_controller)

        self._reload()

    # -- add-shortcut panel ---------------------------------------------------
    def _build_add_panel(self):
        self.add_name_entry = widgets.Entry(
            placeholder_text="Name — e.g. Open terminal", hexpand=True,
            css_classes=["keyboard-entry"])
        self.add_cmd_entry = widgets.Entry(
            placeholder_text="Command to run — e.g. kitty, firefox, hyprpicker -a", hexpand=True,
            css_classes=["keyboard-entry"])
        for entry in (self.add_name_entry, self.add_cmd_entry):
            entry.connect("changed", lambda *_: self._update_add_panel())

        self.add_combo_label = widgets.Label(
            label="No shortcut chosen yet", css_classes=["keyboard-combo", "keyboard-combo-unbound"],
            halign="center")
        self.add_manual_entry = widgets.Entry(
            placeholder_text="…or type one, e.g. Super+Shift+S", hexpand=True,
            css_classes=["keyboard-entry"])
        self.add_manual_entry.connect("changed", lambda *_: self._on_add_manual_changed())
        self.add_press_btn = Button.button(
            icon="keyboard", label="Press keys", size="xs", type="tonal",
            tooltip_text="Click, then press the shortcut combination",
            on_click=lambda btn=None: self._start_add_listening(btn))
        combo_row = widgets.Box(spacing=8, child=[
            self.add_press_btn, self.add_combo_label, self.add_manual_entry])

        self.add_warning_label = widgets.Label(
            label="", css_classes=["keyboard-add-warning"], halign="start", wrap=True, visible=False)
        self.add_submit_btn = Button.button(
            label="Add shortcut", size="xs", type="filled", sensitive=False,
            on_click=lambda *_: self._submit_add())
        buttons = widgets.Box(spacing=8, child=[
            self.add_submit_btn,
            Button.button(label="Cancel", size="xs", type="text",
                          on_click=lambda *_: self._close_add_panel(clear=True)),
        ])

        self.add_panel = widgets.Box(
            vertical=True, spacing=10, css_classes=["keyboard-add-panel"], visible=False, child=[
                widgets.Label(label="Add a new shortcut", css_classes=["keyboard-add-title"], halign="start"),
                self.add_name_entry,
                self.add_cmd_entry,
                widgets.Label(
                    label="Runs the command when the shortcut is pressed. Any shell command works.",
                    css_classes=["keyboard-add-hint"], halign="start", wrap=True),
                combo_row,
                self.add_warning_label,
                buttons,
            ])

    def _toggle_add_panel(self):
        if self._add_open:
            self._close_add_panel(clear=False)
        else:
            self._add_open = True
            self.add_panel.set_visible(True)
            self._update_add_panel()
            self.add_name_entry.grab_focus()

    def _close_add_panel(self, clear: bool = False):
        self._add_open = False
        self.add_panel.set_visible(False)
        if self._listen_mode == "add":
            self._stop_add_listening()
        if clear:
            self._add_combo = None
            self._add_conflict = None
            self.add_name_entry.set_text("")
            self._setting_manual = True
            self.add_manual_entry.set_text("")
            self._setting_manual = False
            self.add_cmd_entry.set_text("")
            self._update_add_panel()

    @staticmethod
    def _set_button_label(button, text):
        for child in _kids(button.get_child()):
            if "m3-button-label" in child.get_css_classes():
                child.set_label(text)
                return

    def _stop_add_listening(self):
        if self._listen_mode == "add":
            self._listen_mode = None
        self._set_button_label(self.add_press_btn, "Press keys")

    def _start_add_listening(self, btn=None):
        # Entering add-capture cancels any row edit in progress.
        self._listening_entry = None
        self.conflict_box.set_visible(False)
        self._listen_mode = "add"
        self._set_button_label(self.add_press_btn, "Press keys… (Esc cancels)")
        self.status_label.set_label("Press the shortcut combination for the new binding (Escape cancels)…")
        self._rebuild()
        target = btn if btn is not None else self.add_press_btn
        try:
            target.grab_focus()
        except Exception:
            pass

    def _valid_manual_combo(self, text: str) -> str | None:
        parts = [p.strip() for p in (text or "").split("+") if p.strip()]
        if not parts:
            return None
        if parts[-1].lower() in ("super", "ctrl", "control", "alt", "shift", "mod", "mod1", "mod4"):
            return None
        return kb.normalize_combo(text)

    def _on_add_manual_changed(self):
        if self._setting_manual:
            return
        text = self.add_manual_entry.get_text()
        self._add_combo = self._valid_manual_combo(text) if text.strip() else None
        self._refresh_add_conflict()

    def _set_add_combo(self, combo: str):
        self._add_combo = combo
        self._setting_manual = True
        self.add_manual_entry.set_text(combo)
        self._setting_manual = False
        self._refresh_add_conflict()

    def _refresh_add_conflict(self):
        combo = self._add_combo
        conflicts = kb.find_conflicts(self.entries, combo) if combo else []
        self._add_conflict = conflicts[0] if conflicts else None
        self._update_add_panel()

    def _update_add_panel(self):
        combo = self._add_combo
        name = self.add_name_entry.get_text().strip()
        command = self.add_cmd_entry.get_text().strip()
        conflict = self._add_conflict

        if combo:
            self.add_combo_label.set_label(kb.display_combo(combo, self.compositor))
            self.add_combo_label.remove_css_class("keyboard-combo-unbound")
        else:
            self.add_combo_label.set_label("No shortcut chosen yet")
            self.add_combo_label.add_css_class("keyboard-combo-unbound")

        if conflict is not None and combo:
            shown = kb.display_combo(combo, self.compositor)
            source = f"{conflict.get('source_file', '').split('/')[-1]}:{conflict.get('line_no', '')}"
            if conflict.get("editable"):
                self.add_warning_label.set_label(
                    f"⚠ {shown} is already used by “{conflict.get('name')}” ({source}). "
                    f"Adding will replace that binding — a backup is kept and the old "
                    f"config is restored if validation fails.")
                self._set_button_label(self.add_submit_btn, f"Replace “{conflict.get('name')}” and add")
                self.add_submit_btn.set_sensitive(bool(name and command))
            else:
                self.add_warning_label.set_label(
                    f"⚠ {shown} is already used by “{conflict.get('name')}” ({source}) and "
                    f"can't be replaced automatically (it comes from a workspace loop or "
                    f"mouse bind). Choose a different shortcut.")
                self._set_button_label(self.add_submit_btn, "Add shortcut")
                self.add_submit_btn.set_sensitive(False)
            self.add_warning_label.set_visible(True)
        else:
            self.add_warning_label.set_visible(False)
            self._set_button_label(self.add_submit_btn, "Add shortcut")
            self.add_submit_btn.set_sensitive(bool(name and command and combo))

    def _submit_add(self):
        name = self.add_name_entry.get_text().strip()
        command = self.add_cmd_entry.get_text().strip()
        combo = self._add_combo
        if not name:
            self.status_label.set_label("Give the new shortcut a name first.")
            self.add_name_entry.grab_focus()
            return
        if not command:
            self.status_label.set_label("Enter a command for the new shortcut first.")
            self.add_cmd_entry.grab_focus()
            return
        if not combo:
            self.status_label.set_label("Choose a shortcut combination first (press keys or type one).")
            return
        conflicts = kb.find_conflicts(self.entries, combo)
        if conflicts:
            conflict = conflicts[0]
            if not conflict.get("editable"):
                self._refresh_add_conflict()
                self.status_label.set_label(
                    f"“{kb.display_combo(combo, self.compositor)}” is already used by "
                    f"“{conflict.get('name')}” and can't be replaced automatically.")
                return
            ok_del, msg_del = kb.delete_binding(conflict)
            if not ok_del:
                self.status_label.set_label(msg_del)
                self._reload()
                return
        ok, msg = kb.add_custom_binding(name, command, combo, self.compositor)
        if ok:
            self._close_add_panel(clear=True)
        self._reload()
        # After reload: _reload() rewrites the status line with the
        # binding count, which would hide the result message.
        self.status_label.set_label(msg)

    # -- data ---------------------------------------------------------------
    def _reload(self):
        self.entries = kb.parse_bindings(self.compositor)
        files = sorted({e["source_file"].split("/")[-1] for e in self.entries})
        comp_name = {"hyprland": "Hyprland (Lua)", "niri": "Niri (KDL)"}.get(self.compositor, "Unknown compositor")
        if files:
            self.status_label.set_label(
                f"{len(self.entries)} bindings from your active {comp_name} config "
                f"({', '.join(files)}). Click Edit on any row, or “Add shortcut” "
                f"to create a new one.")
        else:
            self.status_label.set_label(
                f"No {comp_name} configuration found to read. Bindings cannot be edited until a config exists.")
        if self._add_combo:
            self._refresh_add_conflict()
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

    def _is_listening(self, entry) -> bool:
        listening = self._listening_entry
        if self._listen_mode != "edit" or listening is None:
            return False
        return (entry.get("action_id") == listening.get("action_id")
                and entry.get("source_file") == listening.get("source_file")
                and entry.get("line_no") == listening.get("line_no"))

    def _rebuild(self):
        for child in _kids(self.list_box):
            self.list_box.remove(child)
        rows = self._rows_data()
        if not rows:
            self.list_box.append(widgets.Label(
                label="No shortcuts match your search.", css_classes=["keyboard-empty"], halign="center"))
            return
        last_category = None
        for entry in rows:
            if entry.get("category") != last_category:
                last_category = entry.get("category")
                self.list_box.append(widgets.Label(
                    label=last_category, css_classes=["keyboard-category"], halign="start",
                    margin_top=10, margin_bottom=4))
            self.list_box.append(self._row(entry))

    def _row(self, entry):
        listening = self._is_listening(entry)
        if listening:
            combo_text = "Press keys…"
        else:
            combo_text = kb.display_combo(entry.get("combo"), self.compositor) if entry.get("combo") else "Not bound"
        source = entry.get("source_file", "")
        source_text = ""
        if source and source != "(not bound)":
            source_text = f"{source.split('/')[-1]}:{entry.get('line_no', '')}"

        text_box = widgets.Box(vertical=True, spacing=1, hexpand=True, child=[
            widgets.Label(label=entry.get("name", "Binding"), css_classes=["keyboard-action-name"], halign="start"),
            widgets.Label(label=source_text, css_classes=["keyboard-action-source"], halign="start"),
        ])
        combo_classes = ["keyboard-combo"]
        if listening:
            combo_classes.append("keyboard-combo-listening")
        elif not entry.get("combo"):
            combo_classes.append("keyboard-combo-unbound")
        combo_label = widgets.Label(label=combo_text, css_classes=combo_classes, halign="center")

        buttons = []
        if entry.get("editable"):
            edit_btn = Button.button(
                label="Listening…" if listening else "Edit", size="xs", type="tonal", sensitive=not listening,
                on_click=lambda btn=None, e=entry: self._start_listening(e, btn))
            if listening:
                self._listening_button = edit_btn
            buttons.append(edit_btn)
        if entry.get("action_id") in kb.ACTIONS:
            armed = self._reset_armed == entry["action_id"]
            buttons.append(Button.button(
                label="Confirm reset?" if armed else "Reset", size="xs", type="text",
                on_click=lambda *_, e=entry: self._reset_action(e)))
        info = widgets.Box(spacing=4, child=buttons)

        row_classes = ["keyboard-row"] + (["keyboard-row-listening"] if listening else [])
        return widgets.Box(css_classes=row_classes, spacing=10, child=[text_box, combo_label, info])

    # -- recording ------------------------------------------------------------
    def _start_listening(self, entry, btn=None):
        if self._listen_mode == "add":
            self._stop_add_listening()
        self._listen_mode = "edit"
        self._listening_entry = entry
        self._pending_combo = None
        self._pending_conflict = None
        self.conflict_box.set_visible(False)
        action = entry.get("name", "shortcut")
        self.status_label.set_label(f"Press a key combination for “{action}” (Escape cancels)…")
        self._rebuild()
        # The rebuild recreated the row, so focus the new Listening
        # button (the clicked one was destroyed with the old row).
        target = getattr(self, "_listening_button", None) or btn or self
        try:
            target.grab_focus()
        except Exception:
            pass

    def _retry_listening(self):
        entry = self._listening_entry
        if entry is not None:
            self._start_listening(entry)

    def _cancel_listening(self):
        self._listening_entry = None
        self._listen_mode = None
        self._pending_combo = None
        self._pending_conflict = None
        self.conflict_box.set_visible(False)
        self._reload()

    def _combo_from_event(self, keyval, state) -> str | None:
        key = _key_name(keyval)
        if key is None:
            return None
        mods = []
        if state & Gdk.ModifierType.SUPER_MASK:
            mods.append("Super")
        if state & Gdk.ModifierType.CONTROL_MASK:
            mods.append("Ctrl")
        if state & Gdk.ModifierType.MOD1_MASK:
            mods.append("Alt")
        if state & Gdk.ModifierType.SHIFT_MASK:
            mods.append("Shift")
        return kb.canonical_combo(mods, key)

    def _on_key_pressed(self, controller, keyval, keycode, state):
        if self._listen_mode is None:
            return False
        name = Gdk.keyval_name(keyval) or ""
        if self._listen_mode == "add":
            if name == "Escape":
                self._stop_add_listening()
                self._update_add_panel()
                return True
            combo = self._combo_from_event(keyval, state)
            if combo is None:
                return True  # still waiting for a real key
            self._stop_add_listening()
            self._set_add_combo(combo)
            return True
        if name == "Escape":
            self._cancel_listening()
            return True
        combo = self._combo_from_event(keyval, state)
        if combo is None:
            return True  # still waiting for a real key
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
                    self._listen_mode = None
                    self.conflict_box.set_visible(False)
                    self.status_label.set_label(msg_del)
                    self._reload()
                    return
            ok, msg = kb.add_action_binding(entry["action_id"], combo, self.compositor)
        else:
            ok, msg = kb.apply_change(entry, combo, replace_entry=conflict)
        self._listening_entry = None
        self._listen_mode = None
        self._pending_combo = None
        self._pending_conflict = None
        self.conflict_box.set_visible(False)
        self._reload()
        self.status_label.set_label(msg)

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
