from gi.repository import GLib

from ignis.css_manager import CssManager
from ignis.window_manager import WindowManager
from scripts import BarStyles
from scripts.recorder import set_indicator
from user_settings import user_settings

from ignis import widgets

from .widgets import (
    Clock,
    Launcher,
    Media,
    SystemInfoTray,
    Tasks,
    WindowInfo,
    Workspaces,
)
from .widgets.recording_indicator import RecordingIndicator

css_manager = CssManager.get_default()
window_manager = WindowManager.get_default()


class Bar:
    def __init__(self, monitor: int = 0):
        self.monitor = monitor
        self.__wins = {}
        self.media = Media()
        self.window_info = WindowInfo()
        self.workspaces = Workspaces()
        self.recording_indicator = RecordingIndicator()
        self.systeminfotray = SystemInfoTray()
        self.clock = Clock()
        self.tasks = Tasks()
        self.launcher = Launcher()
        set_indicator(self.recording_indicator)

        self.left_widgets = None
        self.center_widgets = None
        self.right_widgets = None
        self.left_widgets2 = None
        self.center_widgets2 = None
        self.right_widgets2 = None

        self.media_widget = self.media.widget()
        self.window_info_widget = self.window_info.widget()
        self.workspaces_widget = self.workspaces.widget()
        self.recording_indicator_widget = self.recording_indicator.widget()
        self.systeminfotray_widget = self.systeminfotray.widget()
        self.clock_widget = self.clock.widget()
        self.tasks_widget = self.tasks.widget()
        self.launcher_widget = self.launcher.widget()

    def build(self):
        side = user_settings.interface.bar.side
        vertical = user_settings.interface.bar.vertical
        compact_mode = user_settings.interface.bar.density

        height = 32
        width = 32
        if compact_mode == 1:
            height = 28
            width = 28
        elif compact_mode == 2:
            height = 24
            width = 24
        elif compact_mode == 3:
            height = 20
            width = 20

        anchors = (
            [side]
            if user_settings.interface.bar.centered
            else (["top", "bottom", side] if vertical else ["left", "right", side])
        )

        if vertical:
            size_request = {"width_request": width}
        else:
            size_request = {"height_request": height}

        self.left_widgets = widgets.Box(
            vertical=vertical,
            spacing=2,
            css_classes=["left-widgets"],
        )

        self.center_widgets = widgets.Box(
            vertical=vertical,
            spacing=2,
            css_classes=["center-widgets"],
        )

        self.right_widgets = widgets.Box(
            vertical=vertical,
            spacing=2,
            css_classes=["right-widgets"],
        )

        self.__wins[0] = widgets.Window(
            namespace="Bar" + str(self.monitor),
            monitor=self.monitor,
            anchor=anchors,
            css_classes=["bar"],
            exclusivity="exclusive",
            **size_request,
            child=widgets.CenterBox(
                vertical=vertical,
                css_classes=["bar-widgets"],
                start_widget=self.left_widgets,
                center_widget=self.center_widgets,
                end_widget=self.right_widgets,
            ),
        )
        # The bar itself never translates on workspace switches; the
        # workspace strip animates its own active highlight (see
        # modules.bar.widgets.workspaces.Workspaces._slide_active).
        return self.__wins[0]

    def _attach_workspace_transition(self):
        """No-op retained for API compatibility.

        Workspace changes no longer glide the whole bar (that caused
        instability and fought the sliding workspace indicator). The
        workspace strip animates its own active highlight instead.
        """

    def build2(self):
        side = user_settings.interface.bar2.side
        vertical = user_settings.interface.bar2.vertical
        compact_mode = user_settings.interface.bar2.density

        height = 32
        width = 32
        if compact_mode == 1:
            height = 28
            width = 28
        elif compact_mode == 2:
            height = 24
            width = 24
        elif compact_mode == 3:
            height = 20
            width = 20

        anchors = (
            [side]
            if user_settings.interface.bar2.centered
            else (["top", "bottom", side] if vertical else ["left", "right", side])
        )

        if vertical:
            size_request = {"width_request": width}
        else:
            size_request = {"height_request": height}

        self.left_widgets2 = widgets.Box(
            vertical=vertical,
            spacing=2,
            css_classes=["left-widgets"],
        )

        self.center_widgets2 = widgets.Box(
            vertical=vertical,
            spacing=2,
            css_classes=["center-widgets"],
        )

        self.right_widgets2 = widgets.Box(
            vertical=vertical,
            spacing=2,
            css_classes=["right-widgets"],
        )

        self.__wins[1] = widgets.Window(
            namespace="Bar2" + str(self.monitor),
            monitor=self.monitor,
            anchor=anchors,
            css_classes=["bar"],
            exclusivity="exclusive",
            visible=user_settings.interface.bar2.enabled,
            **size_request,
            child=widgets.CenterBox(
                vertical=vertical,
                css_classes=["bar-widgets"],
                start_widget=self.left_widgets2,
                center_widget=self.center_widgets2,
                end_widget=self.right_widgets2,
            ),
        )

        self.update_layout()

        return self.__wins[1]

    def update_layout(self):
        for area in [
            self.left_widgets,
            self.center_widgets,
            self.right_widgets,
            self.left_widgets2,
            self.center_widgets2,
            self.right_widgets2,
        ]:
            area.set_child([])

        location_setting = user_settings.interface.modules.location
        visibility_setting = user_settings.interface.modules.visibility
        bar_id_setting = user_settings.interface.modules.bar_id

        module_widgets = {
            "launcher": {
                "name": "launcher",
                "widget": self.launcher_widget,
            },
            "window_info": {
                "name": "window_info",
                "widget": self.window_info_widget,
            },
            "media": {
                "name": "media",
                "widget": self.media_widget,
            },
            "workspaces": {
                "name": "workspaces",
                "widget": self.workspaces_widget,
            },
            "tasks": {
                "name": "tasks",
                "widget": self.tasks_widget,
            },
            "recording_indicator": {
                "name": "recording_indicator",
                "widget": self.recording_indicator_widget,
            },
            "systeminfotray": {
                "name": "systeminfotray",
                "widget": self.systeminfotray_widget,
            },
            "clock": {
                "name": "clock",
                "widget": self.clock_widget,
            },
        }

        def location(location, bar_id):
            if bar_id == 0:
                if location == 0:
                    return self.left_widgets
                elif location == 1:
                    return self.center_widgets
                elif location == 2:
                    return self.right_widgets
                else:
                    raise ValueError("Invalid location")
            elif bar_id == 1:
                if location == 0:
                    return self.left_widgets2
                elif location == 1:
                    return self.center_widgets2
                elif location == 2:
                    return self.right_widgets2
                else:
                    raise ValueError("Invalid location")
            else:
                raise ValueError("Invalid bar id")

        # Join the clock and the system-info tray into one pill when they
        # share a bar area and both are visible (their default placement):
        # one container, one background, instead of two separate pills.
        def _placement(name):
            return (
                getattr(location_setting, name),
                getattr(bar_id_setting, name),
                bool(getattr(visibility_setting, name)),
            )

        tray_loc, tray_bar, tray_vis = _placement("systeminfotray")
        clock_loc, clock_bar, clock_vis = _placement("clock")
        joined = tray_vis and clock_vis and tray_loc == clock_loc and tray_bar == clock_bar
        joined_done = False

        def _detach(widget):
            parent = widget.get_parent()
            if parent is not None:
                try:
                    parent.remove(widget)
                except Exception:
                    widget.unparent()

        for widget in module_widgets.values():
            name = widget["name"]
            a, b, vis = _placement(name)
            wdig = widget["widget"]

            if joined and name in ("systeminfotray", "clock"):
                if not joined_done:
                    bar_settings = (
                        user_settings.interface.bar2 if b == 1 else user_settings.interface.bar
                    )
                    wrapper = widgets.Box(
                        vertical=bool(bar_settings.vertical),
                        spacing=4,
                        # Fill the bar height so the joined hover
                        # highlight paints the whole pill, not just
                        # the content-height band.
                        valign="fill",
                        vexpand=True,
                        halign="center",
                        css_classes=["joined-clock-tray"],
                    )
                    for pair_name in ("systeminfotray", "clock"):
                        pair_widget = module_widgets[pair_name]["widget"]
                        _detach(pair_widget)
                        wrapper.append(pair_widget)
                    location(a, b).append(wrapper)
                    joined_done = True
                wdig.set_visible(vis)
                continue

            area = location(a, b)
            if wdig.get_parent() is not area:
                _detach(wdig)
            area.append(wdig)
            if name == "media":
                # Media hides itself while no player is Playing/Paused;
                # forcing it visible here resurrected the empty slot.
                wdig.set_visible(vis and self.media.has_active_player())
            else:
                wdig.set_visible(vis)

        # Workspaces/window-info are driven by Niri/Hyprland IPC. On other
        # compositors they can only ever show empty placeholders, so hide
        # them instead of leaving dead space on the bar.
        try:
            from ignis.services.niri import NiriService
            from ignis.services.hyprland import HyprlandService

            _has_compositor = (
                NiriService.get_default().is_available
                or HyprlandService.get_default().is_available
            )
        except Exception:
            _has_compositor = True
        if not _has_compositor:
            self.workspaces_widget.set_visible(False)
            self.window_info_widget.set_visible(False)

        # Re-apply the media widget's own visibility (hidden unless a
        # player is Playing/Paused) so layout passes cannot resurrect
        # its empty segment.
        if self.media.main_box is not None:
            self.media.refresh()
        else:
            self.media_widget.set_visible(
                visibility_setting.media and self.media.has_active_player()
            )

        for area in [
            self.left_widgets,
            self.center_widgets,
            self.right_widgets,
            self.left_widgets2,
            self.center_widgets2,
            self.right_widgets2,
        ]:
            if len(area.child) == 0:
                area.add_css_class("empty")
            else:
                area.remove_css_class("empty")

        if (
            len(self.left_widgets2.child) == 0
            and len(self.center_widgets2.child) == 0
            and len(self.right_widgets2.child) == 0
        ):
            user_settings.interface.bar2.set_enabled(False)
            self.__wins[1].set_visible(False)
        else:
            user_settings.interface.bar2.set_enabled(True)
            self.__wins[1].set_visible(True)

    def get_window(self, bar_id: int):
        return self.__wins.get(bar_id)
