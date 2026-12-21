"""Desktop overview (Super+O on Hyprland; Niri uses its native overview).

Lists workspaces from the compositor's real IPC state. Clicking a
workspace switches to it; clicking a window switches to its workspace
and focuses it. On Hyprland there is no core overview dispatcher, so
this Ignis panel provides the functionality; on Niri the native
toggle-overview bind is kept.
"""

import asyncio

from ignis import widgets, utils
from ignis.window_manager import WindowManager
from modules.m3components import Button

def _kids(box):
    """All children of a GtkBox (GTK4 removed get_children())."""
    out = []
    child = box.get_first_child()
    while child is not None:
        out.append(child)
        child = child.get_next_sibling()
    return out


window_manager = WindowManager.get_default()

SERVICE = None
try:
    from ignis.services.niri import NiriService
    from ignis.services.hyprland import HyprlandService

    if NiriService.get_default().is_available:
        SERVICE = NiriService.get_default()
    elif HyprlandService.get_default().is_available:
        SERVICE = HyprlandService.get_default()
except Exception:
    SERVICE = None


class Overview(widgets.RevealerWindow):
    def __init__(self):
        self.list_box = widgets.Box(vertical=True, spacing=12, css_classes=["overview-list"])
        self.heading = widgets.Label(label="Overview", css_classes=["overview-title"], halign="start")

        scroll = widgets.Scroll(child=self.list_box, vexpand=True, height_request=520)
        self.content_box = widgets.Box(
            vertical=True, spacing=12, css_classes=["overview-panel"],
            child=[self.heading, scroll])
        self.content_box.width_request = 640

        revealer = widgets.Revealer(child=self.content_box, transition_duration=250,
                                    transition_type="crossfade", halign="center", valign="center")
        close_button = widgets.Button(
            vexpand=True, hexpand=True, can_focus=False,
            on_click=lambda x: window_manager.close_window("Overview"))
        main_overlay = widgets.Overlay(css_classes=["popup-close"], child=close_button, overlays=[revealer])

        super().__init__(
            revealer=revealer, child=main_overlay, css_classes=["popup-close"],
            hide_on_close=True, visible=False, namespace="Overview",
            popup=True, layer="overlay", kb_mode="exclusive",
            anchor=["left", "right", "top", "bottom"])
        self.revealer = revealer
        self.connect("notify::visible", self._on_visible)

    def _on_visible(self, *_):
        self.revealer.reveal_child = self.visible
        if self.visible:
            self._rebuild()

    def _switch_workspace(self, wsion):
        ws_id = getattr(wsion, "idx", None) or getattr(wsion, "id", None)
        if ws_id is None or SERVICE is None:
            return
        try:
            from ignis.services.hyprland import HyprlandService

            if isinstance(SERVICE, HyprlandService):
                SERVICE.send_command(f"dispatch hl.dsp.focus({{ workspace = {ws_id} }})")
                return
        except Exception:
            pass
        try:
            SERVICE.switch_to_workspace(ws_id)
        except Exception:
            wsion.switch_to()

    def _focus_window(self, window):
        try:
            window_manager.close_window("Overview")
        except Exception:
            pass

        async def _focus():
            try:
                from ignis.services.niri import NiriWindow

                if isinstance(window, NiriWindow):
                    window.focus()
                    return
            except Exception:
                pass
            # Hyprland: switch workspace first, then focus by address.
            try:
                ws_id = getattr(window, "workspace_id", None)
                address = getattr(window, "address", "")
                if ws_id:
                    try:
                        SERVICE.send_command(
                            f"dispatch hl.dsp.focus({{ workspace = {ws_id} }})")
                    except Exception:
                        SERVICE.switch_to_workspace(ws_id)
                if address:
                    # Hyprland 0.55+ Lua dispatch form (legacy
                    # `focuswindow address:...` strings are rejected).
                    try:
                        SERVICE.send_command(
                            f'dispatch hl.dsp.focus({{ window = "address:{address}" }})')
                    except Exception:
                        await utils.exec_sh_async(
                            f"hyprctl dispatch focuswindow address:{address}")
            except Exception as e:
                print(f"[starlight-overview] focus failed: {e}", flush=True)

        asyncio.create_task(_focus())

    def _rebuild(self):
        for child in _kids(self.list_box):
            self.list_box.remove(child)
        if SERVICE is None:
            self.list_box.append(widgets.Label(
                label="Overview needs Hyprland or Niri IPC.", css_classes=["overview-empty"], halign="center"))
            return

        from ignis.services.niri import NiriService, NiriWindow
        from ignis.services.hyprland import HyprlandService

        is_niri = isinstance(SERVICE, NiriService)
        workspaces = list(SERVICE.workspaces)
        active_id = None
        if is_niri:
            for ws in workspaces:
                if ws.is_active:
                    active_id = ws.idx
        elif isinstance(SERVICE, HyprlandService) and SERVICE.active_workspace:
            active_id = SERVICE.active_workspace.id

        for ws in workspaces:
            ws_number = ws.idx if is_niri else ws.id
            ws_id = ws.id
            if is_niri:
                windows = [w for w in SERVICE.windows if w.workspace_id == ws_id]
            else:
                try:
                    windows = SERVICE.get_windows_on_workspace(ws_id)
                except Exception:
                    windows = []
            is_active = ws_number == active_id

            header = Button.button(
                icon="check" if is_active else "radio_button_unchecked",
                label=f"Workspace {ws_number}" + (" · current" if is_active else ""),
                type="tonal" if is_active else "text", size="s", halign="start",
                on_click=lambda *_, w=ws: (self._switch_workspace(w), window_manager.close_window("Overview")))
            section = widgets.Box(vertical=True, spacing=4, css_classes=["overview-workspace"],
                                  child=[header])
            if not windows:
                section.append(widgets.Label(label="Empty", css_classes=["overview-empty-window"], halign="start"))
            for win in windows:
                from ignis.services.hyprland import HyprlandWindow

                if isinstance(win, NiriWindow):
                    label = f"{win.app_id or 'App'} — {win.title or ''}"
                elif isinstance(win, HyprlandWindow):
                    label = f"{win.class_name or 'App'} — {win.title or ''}"
                else:
                    label = str(getattr(win, "title", "Window"))
                section.append(Button.button(
                    label=label[:90], icon="open_in_new", type="text", size="xs", halign="start",
                    hexpand=True, on_click=lambda *_, w=win: self._focus_window(w)))
            self.list_box.append(section)
