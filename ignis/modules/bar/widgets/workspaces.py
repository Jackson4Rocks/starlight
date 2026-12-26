from gi.repository import GLib
from ignis import widgets, utils
from ignis.services.niri import NiriService, NiriWorkspace, NiriWindow
from ignis.services.hyprland import HyprlandService, HyprlandWindow
from ignis.services.applications import ApplicationsService
from user_settings import user_settings
from modules.shared_modules import AppIcon

SERVICE = None
if NiriService.get_default().is_available:
    SERVICE = NiriService.get_default()
elif HyprlandService.get_default().is_available:
    SERVICE = HyprlandService.get_default()

APPLICATIONS = ApplicationsService.get_default()


def switch_to_workspace_id(workspace_id: int):
    """Switch workspace, working around Hyprland 0.55+ Lua dispatch.

    Ignis' HyprlandService sends the legacy `dispatch workspace N`
    string, which Hyprland's Lua config rejects ("')' expected near
    'N'"). The Lua dispatcher form works over the same IPC socket.
    """
    if not SERVICE:
        return
    if isinstance(SERVICE, HyprlandService):
        try:
            resp = SERVICE.send_command(
                f"dispatch hl.dsp.focus({{ workspace = {workspace_id} }})")
            if resp and "error" not in str(resp).lower():
                return
        except Exception:
            pass
    try:
        SERVICE.switch_to_workspace(workspace_id)
    except Exception:
        pass


def switch_to_workspace_obj(workspace):
    if isinstance(workspace, NiriWorkspace):
        switch_to_workspace_id(workspace.idx)
    else:
        switch_to_workspace_id(workspace.id)


class DummyWorkspace:
    def __init__(self, id: int):
        self.id = id
        self.idx = id

    def switch_to(self):
        switch_to_workspace_id(self.id)


def get_active_workspace():
    if not SERVICE:
        return None
    if isinstance(SERVICE, NiriService):
        for workspace in SERVICE.workspaces:
            if workspace.is_active:
                return workspace
        return None
    elif isinstance(SERVICE, HyprlandService):
        return SERVICE.active_workspace
    return None


class WorkspaceButton(widgets.Button):
    def __init__(self, workspace) -> None:
        bar = (
            user_settings.interface.bar
            if user_settings.interface.modules.bar_id.workspaces == 0
            else user_settings.interface.bar2
        )
        style = user_settings.interface.modules.options.workspaces_style

        if isinstance(workspace, NiriWorkspace):
            label_text = str(workspace.idx)
        else:
            label_text = str(workspace.id)

        self.workspace = workspace
        self._slide_suppressed = False
        self._label = widgets.Label(label=label_text, halign="center", valign="center")

        children = [self._label]
        self._icons_box = None

        if style == "windows":
            self._icons_box = widgets.Box(spacing=5, css_classes=["workspace-icons"])
            children.append(self._icons_box)

        self._main_content_box = widgets.Box(
            halign="center", valign="center", spacing=4, child=children
        )

        super().__init__(
            css_classes=["workspace"],
            on_click=lambda x: switch_to_workspace_obj(self.workspace),
            child=self._main_content_box,
        )

        def update_css_classes(*args):
            active_workspace = get_active_workspace()
            if (
                active_workspace
                and self.workspace.id == active_workspace.id
                and not self._slide_suppressed
            ):
                self.add_css_class("active")
            else:
                self.remove_css_class("active")
            if not self._get_windows_for_workspace():
                self.add_css_class("empty")
            else:
                self.remove_css_class("empty")

        if SERVICE:
            SERVICE.connect("notify::workspaces", update_css_classes)
            if isinstance(SERVICE, HyprlandService):
                SERVICE.connect("notify::active-workspace", update_css_classes)
            update_css_classes()
        self._update_css_classes = update_css_classes

        self.update_layout()
        if style == "windows":
            self._update_icons()
            if SERVICE:
                SERVICE.connect("notify::windows", lambda *args: self._update_icons())

    def set_slide_suppressed(self, suppressed: bool):
        self._slide_suppressed = suppressed
        self._update_css_classes()

    def _get_windows_for_workspace(self):
        if isinstance(SERVICE, NiriService):
            return [w for w in SERVICE.windows if w.workspace_id == self.workspace.id]
        elif isinstance(SERVICE, HyprlandService):
            return SERVICE.get_windows_on_workspace(self.workspace.id)
        return []

    def _is_same_app(self, id1: str, id2: str):
        if not id1 or not id2:
            return False
        id1_lower = id1.lower()
        id2_lower = id2.lower()
        return id1_lower in id2_lower or id2_lower in id1_lower

    def _update_icons(self):
        if not self._icons_box:
            return

        last_child = self._icons_box.get_last_child()
        while last_child:
            self._icons_box.remove(last_child)
            last_child = self._icons_box.get_last_child()

        windows = self._get_windows_for_workspace()

        self._icons_box.set_visible(bool(windows))

        for window in windows:
            app_id = None
            if isinstance(window, NiriWindow):
                app_id = window.app_id
            elif isinstance(window, HyprlandWindow):
                app_id = window.class_name

            icon_widget = AppIcon(app_id=app_id, name=window.title, pixel_size=16)
            self._icons_box.append(icon_widget)

        self._main_content_box.queue_resize()

    def update_layout(self):
        bar = (
            user_settings.interface.bar
            if user_settings.interface.modules.bar_id.workspaces == 0
            else user_settings.interface.bar2
        )
        vertical = bar.vertical
        style = user_settings.interface.modules.options.workspaces_style

        if self._icons_box:
            self._icons_box.set_vertical(vertical)

        if vertical:
            self._main_content_box.set_vertical(True)
            self.set_halign("center")
            if style == "dots":
                self.set_valign("center")
            else:
                self.set_valign("fill")
        else:
            self._main_content_box.set_vertical(False)
            self.set_valign("center")
            if style == "dots":
                self.set_halign("center")
            else:
                self.set_halign("fill")

        if style == "dots":
            self._main_content_box.set_spacing(0)


class Workspaces(widgets.EventBox):
    """Workspace strip with clickable workspaces, sliding active indicator
    and mouse-wheel navigation.

    Clicking a workspace switches through real compositor IPC. When the
    active workspace changes (click, keyboard, gesture, IPC) the active
    highlight slides across the strip instead of the whole bar moving.
    """

    def __init__(self):
        self._workspace_box = widgets.Box(
            css_classes=["workspaces"],
            halign="center",
            hexpand=True,
            valign="center",
            vexpand=True,
        )
        user_settings.interface.modules.options.connect_option(
            "workspaces_style", lambda: self.update_workspaces()
        )
        user_settings.interface.modules.options.connect_option(
            "fixed_workspaces_enabled", lambda: self.update_workspaces()
        )
        user_settings.interface.modules.options.connect_option(
            "fixed_workspaces_amount", lambda: self.update_workspaces()
        )

        super().__init__(
            child=[self._workspace_box],
            on_scroll_up=lambda self: self.workspaces_scroll(+1),
            on_scroll_down=lambda self: self.workspaces_scroll(-1),
        )

        self._last_style = None
        self._last_workspace_ids = []
        self._last_fixed_enabled = False
        self._last_page = None
        self._last_active_id = None
        self._slide_id = None
        self._slide_buttons = []
        self._slide_timer = None
        self._slide_target = None

        user_settings.remix.animations.connect_option(
            "workspace_switch", self._update_animation_class
        )
        self._update_animation_class()

        if SERVICE:
            SERVICE.connect("notify::workspaces", self.update_workspaces)
            SERVICE.connect("notify::active-workspace", self.update_workspaces)
            self.update_workspaces()
            self.update_layout()

    # -- animation -----------------------------------------------------------
    def _update_animation_class(self, *args):
        if user_settings.remix.animations.workspace_switch:
            self._workspace_box.remove_css_class("no-anim")
        else:
            self._workspace_box.add_css_class("no-anim")

    def _cancel_slide(self):
        if self._slide_timer is not None:
            GLib.source_remove(self._slide_timer)
            self._slide_timer = None
        for btn in self._slide_buttons:
            btn.remove_css_class("slide")
        if self._slide_target is not None:
            self._slide_target.set_slide_suppressed(False)
            self._slide_target = None
        self._slide_buttons = []

    def _slide_active(self, old_id, new_id, animate=True):
        """Move a sliding highlight from the old workspace to the new one.

        Stepping the ``slide`` class across the workspace buttons at ~60 fps
        (16 ms per step) makes the highlight visibly travel across the strip
        instead of popping at the destination. Each button's entry/exit uses
        the ``slide`` CSS transition (70 ms) so the add/remove of the class
        at each step blends smoothly rather than snapping.

        For left/right bars this is what makes the switch feel like a slide
        rather than a scale pop: the highlight actually moves from the old
        button to the new one across the intermediate buttons.
        """
        self._cancel_slide()
        buttons = [c for c in self._workspace_box if isinstance(c, WorkspaceButton)]
        ids = [c.workspace.id for c in buttons]
        if old_id not in ids or new_id not in ids or old_id == new_id:
            return
        if not animate or not user_settings.remix.animations.workspace_switch:
            return

        start, end = ids.index(old_id), ids.index(new_id)
        direction = 1 if end > start else -1
        scale = user_settings.remix.animations.duration_scale or 1.0
        # ~60 fps stepping so the highlight glides across the strip instead
        # of stuttering at the older 45-55 ms rate (scaled by the user's
        # duration_scale, but never slower than 16 ms).
        step_ms = max(16, int(16 * scale))
        timeout_ms = int(200 * scale)

        target = buttons[end]
        target.set_slide_suppressed(True)

        # The old workspace button is no longer ``active`` but carries the
        # ``slide`` highlight so its highlight exits smoothly as the class
        # moves on to the next button.
        buttons[start].remove_css_class("active")
        buttons[start].add_css_class("slide")

        self._slide_target = target
        self._slide_buttons = [buttons[start]]

        def tick():
            index = state["index"]
            buttons[index].add_css_class("slide")
            self._slide_buttons = [buttons[index]]
            previous = index - direction
            if 0 <= previous < len(buttons):
                buttons[previous].remove_css_class("slide")
            if index == end:
                self._slide_timer = None

                def clear():
                    for btn in buttons:
                        try:
                            btn.remove_css_class("slide")
                        except Exception:
                            pass
                    self._slide_buttons = []
                    try:
                        target.set_slide_suppressed(False)
                    except Exception:
                        pass
                    self._slide_target = None
                    self._slide_timer = None
                    return False

                self._slide_timer = GLib.timeout_add(timeout_ms, clear)
                return False
            state["index"] = index + direction
            return True

        state = {"index": start}
        self._slide_timer = GLib.timeout_add(step_ms, tick)

    # -- workspace updates ----------------------------------------------------
    def update_workspaces(self, *args):
        # Sliding highlight on active-workspace change (clicks, keyboard,
        # gestures or compositor IPC all funnel through the service signal).
        active_ws = get_active_workspace()
        active_id = active_ws.id if active_ws else None
        active_change = None
        if (
            active_id is not None
            and self._last_active_id is not None
            and active_id != self._last_active_id
        ):
            active_change = (self._last_active_id, active_id)
        if active_id is not None:
            self._last_active_id = active_id

        fixed_enabled = (
            user_settings.interface.modules.options.fixed_workspaces_enabled
        )
        bar = (
            user_settings.interface.bar
            if user_settings.interface.modules.bar_id.workspaces == 0
            else user_settings.interface.bar2
        )
        current_style = user_settings.interface.modules.options.workspaces_style

        current_workspace_ids = []
        page_key = None
        if SERVICE:
            if isinstance(SERVICE, NiriService):
                current_workspace_ids = [ws.idx for ws in SERVICE.workspaces]
            elif isinstance(SERVICE, HyprlandService):
                current_workspace_ids = [ws.id for ws in SERVICE.workspaces]

            if fixed_enabled != self._last_fixed_enabled:
                self._last_style = None
                self._last_fixed_enabled = fixed_enabled

            fixed_amount_now = int(
                user_settings.interface.modules.options.fixed_workspaces_amount
            )
            active_now = get_active_workspace()
            if fixed_enabled and fixed_amount_now > 0 and active_now:
                active_num = (
                    active_now.idx
                    if isinstance(active_now, NiriWorkspace)
                    else active_now.id
                )
                page_key = (active_num - 1) // fixed_amount_now

        if (
            current_style != self._last_style
            or page_key != self._last_page
            or (
                not fixed_enabled
                and current_workspace_ids != self._last_workspace_ids
            )
        ):
            self._last_style = current_style
            self._last_workspace_ids = current_workspace_ids
            self._last_page = page_key

            fixed_enabled = (
                user_settings.interface.modules.options.fixed_workspaces_enabled
            )
            fixed_amount = int(
                user_settings.interface.modules.options.fixed_workspaces_amount
            )

            self._workspace_box.remove_css_class("dots")
            self._workspace_box.remove_css_class("windows")
            self._workspace_box.remove_css_class("numbers")

            if current_style == "dots":
                self._workspace_box.add_css_class("dots")
            elif current_style == "windows":
                self._workspace_box.add_css_class("windows")
            elif current_style == "numbers":
                self._workspace_box.add_css_class("numbers")

            if SERVICE:
                last_child = self._workspace_box.get_last_child()
                while last_child:
                    self._workspace_box.remove(last_child)
                    last_child = self._workspace_box.get_last_child()

                workspaces_to_display = []
                if SERVICE:
                    all_workspaces_map = {}
                    if isinstance(SERVICE, NiriService):
                        for ws in SERVICE.workspaces:
                            all_workspaces_map[ws.idx] = ws
                    elif isinstance(SERVICE, HyprlandService):
                        for ws in SERVICE.workspaces:
                            all_workspaces_map[ws.id] = ws

                    if fixed_enabled and fixed_amount > 0:
                        active_workspace = get_active_workspace()
                        if active_workspace:
                            if isinstance(SERVICE, NiriService):
                                active_workspace_id = active_workspace.idx
                            elif isinstance(SERVICE, HyprlandService):
                                active_workspace_id = active_workspace.id
                            else:
                                active_workspace_id = None

                            if active_workspace_id is not None:
                                if fixed_amount == 1:
                                    page_base_id = active_workspace_id
                                else:
                                    page_base_id = (
                                        (active_workspace_id - 1) // fixed_amount
                                    ) * fixed_amount + 1

                                start_id = page_base_id
                                end_id = page_base_id + fixed_amount - 1
                                for i in range(start_id, end_id + 1):
                                    if i in all_workspaces_map:
                                        workspaces_to_display.append(all_workspaces_map[i])
                                    else:
                                        workspaces_to_display.append(DummyWorkspace(i))
                        else:
                            for i in range(1, fixed_amount + 1):
                                if i in all_workspaces_map:
                                    workspaces_to_display.append(all_workspaces_map[i])
                                else:
                                    workspaces_to_display.append(DummyWorkspace(i))
                    else:
                        workspaces_to_display = sorted(
                            list(all_workspaces_map.values()),
                            key=lambda ws: ws.idx
                            if isinstance(SERVICE, NiriService)
                            else ws.id,
                        )

                for workspace in workspaces_to_display:
                    self._workspace_box.append(WorkspaceButton(workspace))
            else:
                pass
        elif SERVICE and current_style == "windows":
            for child in self._workspace_box:
                if isinstance(child, WorkspaceButton):
                    child._update_icons()

        if active_change is not None:
            old_id, new_id = active_change

            def start_slide():
                self._slide_active(old_id, new_id)
                return False

            GLib.timeout_add(16, start_slide)

    def update_layout(self):
        bar = (
            user_settings.interface.bar
            if user_settings.interface.modules.bar_id.workspaces == 0
            else user_settings.interface.bar2
        )
        vertical = bar.vertical
        style = user_settings.interface.modules.options.workspaces_style

        if style == "windows":
            spacing = 2
        else:
            spacing = 5

        self._workspace_box.set_vertical(vertical)
        self._workspace_box.set_spacing(spacing)

        for child in self._workspace_box:
            if isinstance(child, WorkspaceButton):
                child.update_layout()

    def workspaces_scroll(self, difference: int):
        if not SERVICE:
            return

        fixed_enabled = user_settings.interface.modules.options.fixed_workspaces_enabled
        fixed_amount = user_settings.interface.modules.options.fixed_workspaces_amount

        active_workspace_id = None

        if isinstance(SERVICE, NiriService):
            active_workspace_niri = next(
                (ws for ws in SERVICE.workspaces if ws.is_active), None
            )
            if active_workspace_niri:
                active_workspace_id = active_workspace_niri.idx
            else:
                print("No active Niri workspace found.")
                return

        elif isinstance(SERVICE, HyprlandService):
            active_workspace_hyprland = SERVICE.active_workspace
            if active_workspace_hyprland:
                active_workspace_id = active_workspace_hyprland.id
            else:
                print("No active Hyprland workspace found.")
                return

        if active_workspace_id is not None:
            new_workspace_id = active_workspace_id + difference
            switch_to_workspace_id(new_workspace_id)

    def widget(self):
        return self
