import asyncio

from gi.repository import GLib
from ignis import widgets
from ignis.services.audio import AudioService
from ignis.services.backlight import BacklightService
from ignis.window_manager import WindowManager
from user_settings import user_settings


class OSD(widgets.RevealerWindow):
    def __init__(self):
        self.wm = WindowManager.get_default()
        self.icon = widgets.Label(label="", css_classes=["osd-icon", "m3-icon"])
        self.progress = widgets.Scale(
            css_classes=["osd-progress"],
            draw_value=False,
            min=0,
            max=1,
            sensitive=False,
        )
        main_box = widgets.Box(
            valign="center",
            halign="center",
            css_classes=["osd"],
            spacing=12,
            child=[self.icon, self.progress],
        )

        # Slide in/out horizontally (direction follows the anchor,
        # chosen in update_layout); duration also delays the window
        # hide in RevealerWindow, so the slide-out finishes on screen.
        revealer = widgets.Revealer(
            child=main_box,
            transition_duration=300,
            transition_type="slide_left",
            halign="center",
            valign="center",
        )

        super().__init__(
            revealer=revealer,
            # RevealerWindow warns against a bare Revealer child.
            child=widgets.Box(child=[revealer]),
            kb_mode="none",
            namespace="OSD",
            exclusivity="normal",
            visible=False,
            layer="overlay",
            margin_top=20,
            margin_bottom=20,
            margin_left=20,
            margin_right=20,
        )

        self.main_box = main_box
        self.revealer = revealer
        self.hide_task = None
        self._value_anim = None
        self._seeded = False

        self.connect("notify::visible", self._toggle_revealer)

        self.audio = AudioService.get_default()
        self.backlight = BacklightService.get_default()

        self.audio.speaker.connect("notify::volume", self._on_volume_changed)
        self.audio.speaker.connect("notify::is-muted", self._on_volume_changed)
        self.backlight.connect("notify::brightness", self._on_brightness_changed)
        user_settings.services.osd.connect_option(
            "anchor", lambda: self.update_layout()
        )
        user_settings.services.osd.connect_option(
            "vertical", lambda: self.update_layout()
        )

        self.update_layout()

        # Seed the UI without flashing the OSD window at startup.
        self._set_volume_ui(self.audio.speaker)
        self._set_brightness_ui(self.backlight)
        self._seeded = True

    def _toggle_revealer(self, *_):
        self.revealer.reveal_child = self.visible

    def _animate_progress_to(self, target: float):
        """Glide the fill to `target` (0..1) instead of jumping to it,
        so keyboard volume/brightness steps sweep smoothly."""
        target = max(0.0, min(1.0, float(target)))
        if self._value_anim is not None:
            GLib.Source.remove(self._value_anim)
            self._value_anim = None
        start = self.progress.get_value()
        if not self._seeded or abs(target - start) < 0.001:
            self.progress.set_value(target)
            return
        duration_ms = 180
        start_ms = GLib.get_monotonic_time() // 1000

        def step():
            elapsed = GLib.get_monotonic_time() // 1000 - start_ms
            t = min(1.0, elapsed / duration_ms)
            # Ease-in-out cubic: the fill sweeps steadily across the
            # whole duration instead of jumping most of the way early.
            eased = 4 * t ** 3 if t < 0.5 else 1 - ((-2 * t + 2) ** 3) / 2
            self.progress.set_value(start + (target - start) * eased)
            if t >= 1.0:
                self._value_anim = None
                return False
            return True

        self._value_anim = GLib.timeout_add(16, step)

    def _set_volume_ui(self, stream):
        if stream.is_muted:
            self.icon.set_label("volume_off")
            self._animate_progress_to(0)
        else:
            self.icon.set_label("volume_up")
            self._animate_progress_to(stream.volume / 100)

    def _set_brightness_ui(self, backlight):
        if not backlight.max_brightness:
            return
        self.icon.set_label("brightness_medium")
        self._animate_progress_to(backlight.brightness / backlight.max_brightness)

    def _on_volume_changed(self, stream, *_):
        self._set_volume_ui(stream)
        self.show_osd()

    def _on_brightness_changed(self, backlight, *_):
        if not backlight.max_brightness:
            return
        self._set_brightness_ui(backlight)
        self.show_osd()

    def show_osd(self):
        if hasattr(self.wm, "suppress_osd") and self.wm.suppress_osd:
            return
        self.visible = True
        if self.hide_task:
            self.hide_task.cancel()
        self.hide_task = asyncio.create_task(self._hide_osd())

    async def _hide_osd(self):
        await asyncio.sleep(2)
        self.visible = False

    def update_layout(self):
        settings = user_settings.services.osd

        self.set_anchor(None)
        self.set_anchor(settings.anchor)
        # Slide in from (and back out to) the anchored edge: anchored
        # right slides in from the right, anchored left from the left,
        # purely top/bottom anchors slide vertically.
        anchor = [str(side).lower() for side in (settings.anchor or [])]
        if "right" in anchor:
            transition = "slide_left"
        elif "left" in anchor:
            transition = "slide_right"
        elif "top" in anchor:
            transition = "slide_down"
        elif "bottom" in anchor:
            transition = "slide_up"
        else:
            transition = "crossfade"
        self.revealer.transition_type = transition
        if settings.anchor not in [["left"], ["right"], ["top"], ["bottom"]]:
            vertical = settings.vertical
        elif settings.anchor in [["top"], ["bottom"]]:
            vertical = False
        elif settings.anchor in [["left"], ["right"]]:
            vertical = True
        self.main_box.set_vertical(vertical)
        self.progress.set_vertical(vertical)
        if vertical:
            self.add_css_class("vertical")
            self.progress.set_height_request(200)
            self.progress.set_width_request(20)
        else:
            self.remove_css_class("vertical")
            self.progress.set_height_request(20)
            self.progress.set_width_request(200)
