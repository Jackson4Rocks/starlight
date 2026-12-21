import asyncio
from gi.repository import GLib
from ignis import utils, widgets
from ignis.window_manager import WindowManager
from user_settings import user_settings
from .send_notification import send_notification

window_manager = WindowManager.get_default()


class Timer:
    def __init__(self):
        self.duration = 0
        self.remaining = 0
        self.running = False
        self.paused = False
        self.callback = None
        self._timer_id = None

    def set_duration(self, seconds: int):
        self.duration = seconds
        self.remaining = seconds

    def start(self, callback=None):
        if self.running:
            return
        self.running = True
        self.paused = False
        self.callback = callback
        self._tick()

    def pause(self):
        if self.running and not self.paused:
            self.paused = True
            if self._timer_id:
                GLib.source_remove(self._timer_id)
                self._timer_id = None

    def resume(self):
        if self.running and self.paused:
            self.paused = False
            self._tick()

    def reset(self):
        self.running = False
        self.paused = False
        self.remaining = self.duration
        if self._timer_id:
            GLib.source_remove(self._timer_id)
            self._timer_id = None

    def _tick(self):
        if not self.running or self.paused:
            return

        if self.remaining > 0:
            self.remaining -= 1
            self._timer_id = GLib.timeout_add_seconds(1, self._tick)
        else:
            self.running = False
            self._timer_id = None
            if self.callback:
                self.callback()
            send_notification("Timer", "Timer finished!")

    def get_formatted_time(self) -> str:
        h = self.remaining // 3600
        m = (self.remaining % 3600) // 60
        s = self.remaining % 60
        if h > 0:
            return f"{h:02d}:{m:02d}:{s:02d}"
        return f"{m:02d}:{s:02d}"

    def get_progress(self) -> float:
        if self.duration == 0:
            return 0.0
        return (self.duration - self.remaining) / self.duration


class Stopwatch:
    def __init__(self):
        self.elapsed = 0
        self.running = False
        self.laps = []
        self._timer_id = None

    def start(self):
        if self.running:
            return
        self.running = True
        self._tick()

    def stop(self):
        if self.running:
            self.running = False
            if self._timer_id:
                GLib.source_remove(self._timer_id)
                self._timer_id = None

    def reset(self):
        self.stop()
        self.elapsed = 0
        self.laps = []

    def lap(self):
        if self.running:
            self.laps.append(self.elapsed)

    def _tick(self):
        if not self.running:
            return
        self.elapsed += 1
        self._timer_id = GLib.timeout_add_seconds(1, self._tick)

    def get_formatted_time(self) -> str:
        h = self.elapsed // 3600
        m = (self.elapsed % 3600) // 60
        s = self.elapsed % 60
        ms = 0
        if h > 0:
            return f"{h:02d}:{m:02d}:{s:02d}"
        return f"{m:02d}:{s:02d}.{ms:02d}"


class Pomodoro:
    def __init__(self):
        self.work_duration = 25 * 60
        self.short_break_duration = 5 * 60
        self.long_break_duration = 15 * 60
        self.sessions_before_long_break = 4

        self.state = "idle"
        self.session_count = 0
        self.timer = Timer()
        self.timer.callback = self._on_timer_complete

    def _on_timer_complete(self):
        if self.state == "work":
            self.session_count += 1
            if self.session_count % self.sessions_before_long_break == 0:
                self.state = "long_break"
                self.timer.set_duration(self.long_break_duration)
                send_notification("Pomodoro", "Long break started!")
            else:
                self.state = "short_break"
                self.timer.set_duration(self.short_break_duration)
                send_notification("Pomodoro", "Short break started!")
        else:
            self.state = "work"
            self.timer.set_duration(self.work_duration)
            send_notification("Pomodoro", "Work session started!")

        self.timer.start(self._on_timer_complete)

    def start_work(self):
        self.state = "work"
        self.timer.set_duration(self.work_duration)
        self.timer.start(self._on_timer_complete)

    def start_break(self, long=False):
        self.state = "long_break" if long else "short_break"
        self.timer.set_duration(self.long_break_duration if long else self.short_break_duration)
        self.timer.start(self._on_timer_complete)

    def pause(self):
        self.timer.pause()

    def resume(self):
        self.timer.resume()

    def reset(self):
        self.timer.reset()
        self.state = "idle"
        self.session_count = 0

    def skip(self):
        self.timer.reset()
        self._on_timer_complete()

    def get_formatted_time(self) -> str:
        return self.timer.get_formatted_time()

    def get_progress(self) -> float:
        return self.timer.get_progress()

    def get_state_label(self) -> str:
        labels = {
            "idle": "Ready",
            "work": "Focus",
            "short_break": "Short Break",
            "long_break": "Long Break",
        }
        return labels.get(self.state, "Ready")


timer = Timer()
stopwatch = Stopwatch()
pomodoro = Pomodoro()


class TimerWidget(widgets.Box):
    def __init__(self):
        super().__init__(vertical=True, spacing=12, css_classes=["timer-widget"])
        self.timer = timer

        self.time_label = widgets.Label(
            label="00:00",
            css_classes=["timer-time"],
            halign="center",
        )
        self.progress_bar = widgets.Scale(
            min=0,
            max=100,
            value=0,
            hexpand=True,
            css_classes=["timer-progress"],
        )

        presets_box = widgets.Box(vertical=False, spacing=4, halign="center")
        for label, seconds in [("1m", 60), ("5m", 300), ("10m", 600), ("25m", 1500), ("45m", 2700)]:
            btn = widgets.Button(
                label=label,
                size="xs",
                type="tonal",
                on_click=lambda _, s=seconds: self._set_preset(s),
            )
            presets_box.append(btn)

        controls_box = widgets.Box(vertical=False, spacing=8, halign="center")
        self.start_btn = widgets.Button(
            label="Start",
            size="m",
            type="filled",
            on_click=self._on_start,
        )
        self.pause_btn = widgets.Button(
            label="Pause",
            size="m",
            type="tonal",
            on_click=self._on_pause,
        )
        self.reset_btn = widgets.Button(
            label="Reset",
            size="m",
            type="text",
            on_click=self._on_reset,
        )
        controls_box.append(self.start_btn)
        controls_box.append(self.pause_btn)
        controls_box.append(self.reset_btn)

        custom_box = widgets.Box(vertical=False, spacing=4, halign="center")
        self.hour_spin = widgets.SpinButton(min=0, max=23, value=0, width_request=60)
        self.min_spin = widgets.SpinButton(min=0, max=59, value=25, width_request=60)
        self.sec_spin = widgets.SpinButton(min=0, max=59, value=0, width_request=60)
        custom_box.append(widgets.Label(label="H"))
        custom_box.append(self.hour_spin)
        custom_box.append(widgets.Label(label="M"))
        custom_box.append(self.min_spin)
        custom_box.append(widgets.Label(label="S"))
        custom_box.append(self.sec_spin)
        set_custom_btn = widgets.Button(
            label="Set",
            size="xs",
            type="tonal",
            on_click=self._on_set_custom,
        )
        custom_box.append(set_custom_btn)

        self.append(self.time_label)
        self.append(self.progress_bar)
        self.append(presets_box)
        self.append(controls_box)
        self.append(custom_box)

        GLib.timeout_add_seconds(1, self._update_ui)

    def _set_preset(self, seconds):
        self.timer.set_duration(seconds)
        self._update_ui()

    def _on_set_custom(self, _):
        h = int(self.hour_spin.value)
        m = int(self.min_spin.value)
        s = int(self.sec_spin.value)
        self.timer.set_duration(h * 3600 + m * 60 + s)
        self._update_ui()

    def _on_start(self, _):
        if not self.timer.running:
            self.timer.start(self._on_complete)
        self._update_buttons()

    def _on_pause(self, _):
        if self.timer.running:
            if self.timer.paused:
                self.timer.resume()
            else:
                self.timer.pause()
        self._update_buttons()

    def _on_reset(self, _):
        self.timer.reset()
        self._update_ui()
        self._update_buttons()

    def _on_complete(self):
        self._update_ui()
        self._update_buttons()

    def _update_buttons(self):
        if self.timer.running:
            if self.timer.paused:
                self.start_btn.label = "Resume"
            else:
                self.start_btn.label = "Running"
                self.start_btn.sensitive = False
        else:
            self.start_btn.label = "Start"
            self.start_btn.sensitive = True

    def _update_ui(self):
        self.time_label.label = self.timer.get_formatted_time()
        self.progress_bar.value = self.timer.get_progress() * 100
        return True


class StopwatchWidget(widgets.Box):
    def __init__(self):
        super().__init__(vertical=True, spacing=12, css_classes=["stopwatch-widget"])
        self.stopwatch = stopwatch

        self.time_label = widgets.Label(
            label="00:00.00",
            css_classes=["stopwatch-time"],
            halign="center",
        )

        self.laps_list = widgets.Box(vertical=True, spacing=4, css_classes=["stopwatch-laps"])
        self.laps_scroll = widgets.Scroll(
            height_request=200,
            child=self.laps_list,
        )

        controls_box = widgets.Box(vertical=False, spacing=8, halign="center")
        self.start_btn = widgets.Button(
            label="Start",
            size="m",
            type="filled",
            on_click=self._on_start,
        )
        self.lap_btn = widgets.Button(
            label="Lap",
            size="m",
            type="tonal",
            on_click=self._on_lap,
        )
        self.reset_btn = widgets.Button(
            label="Reset",
            size="m",
            type="text",
            on_click=self._on_reset,
        )
        controls_box.append(self.start_btn)
        controls_box.append(self.lap_btn)
        controls_box.append(self.reset_btn)

        self.append(self.time_label)
        self.append(self.laps_scroll)
        self.append(controls_box)

        GLib.timeout_add(100, self._update_ui)

    def _on_start(self, _):
        if not self.stopwatch.running:
            self.stopwatch.start()
            self.start_btn.label = "Stop"
        else:
            self.stopwatch.stop()
            self.start_btn.label = "Start"

    def _on_lap(self, _):
        if self.stopwatch.running:
            self.stopwatch.lap()
            self._update_laps()

    def _on_reset(self, _):
        self.stopwatch.reset()
        self._update_ui()
        self.start_btn.label = "Start"

    def _update_laps(self):
        while self.laps_list.get_first_child():
            self.laps_list.remove(self.laps_list.get_first_child())

        for i, lap_time in enumerate(self.stopwatch.laps):
            h = lap_time // 3600
            m = (lap_time % 3600) // 60
            s = lap_time % 60
            lap_str = f"{m:02d}:{s:02d}" if h == 0 else f"{h:02d}:{m:02d}:{s:02d}"
            self.laps_list.append(
                widgets.Label(
                    label=f"Lap {i + 1}: {lap_str}",
                    css_classes=["stopwatch-lap"],
                    halign="start",
                )
            )

    def _update_ui(self):
        self.time_label.label = self.stopwatch.get_formatted_time()
        if self.stopwatch.running:
            self._update_laps()
        return True


class PomodoroWidget(widgets.Box):
    def __init__(self):
        super().__init__(vertical=True, spacing=12, css_classes=["pomodoro-widget"])
        self.pomodoro = pomodoro

        self.state_label = widgets.Label(
            label="Ready to focus",
            css_classes=["pomodoro-state"],
            halign="center",
        )
        self.time_label = widgets.Label(
            label="25:00",
            css_classes=["pomodoro-time"],
            halign="center",
        )
        self.progress_bar = widgets.Scale(
            min=0,
            max=100,
            value=0,
            hexpand=True,
            css_classes=["pomodoro-progress"],
        )
        self.session_label = widgets.Label(
            label="Session 0/4",
            css_classes=["pomodoro-sessions"],
            halign="center",
        )

        controls_box = widgets.Box(vertical=False, spacing=8, halign="center")
        self.start_btn = widgets.Button(
            label="Start Focus",
            size="m",
            type="filled",
            on_click=self._on_start,
        )
        self.pause_btn = widgets.Button(
            label="Pause",
            size="m",
            type="tonal",
            on_click=self._on_pause,
        )
        self.skip_btn = widgets.Button(
            label="Skip",
            size="m",
            type="text",
            on_click=self._on_skip,
        )
        self.reset_btn = widgets.Button(
            label="Reset",
            size="m",
            type="text",
            on_click=self._on_reset,
        )
        controls_box.append(self.start_btn)
        controls_box.append(self.pause_btn)
        controls_box.append(self.skip_btn)
        controls_box.append(self.reset_btn)

        settings_box = widgets.Box(vertical=False, spacing=8, halign="center", css_classes=["pomodoro-settings"])
        self.work_spin = widgets.SpinButton(min=1, max=60, value=25, width_request=60)
        self.short_spin = widgets.SpinButton(min=1, max=30, value=5, width_request=60)
        self.long_spin = widgets.SpinButton(min=1, max=60, value=15, width_request=60)
        settings_box.append(widgets.Label(label="Work"))
        settings_box.append(self.work_spin)
        settings_box.append(widgets.Label(label="Short"))
        settings_box.append(self.short_spin)
        settings_box.append(widgets.Label(label="Long"))
        settings_box.append(self.long_spin)
        apply_settings_btn = widgets.Button(
            label="Apply",
            size="xs",
            type="tonal",
            on_click=self._on_apply_settings,
        )
        settings_box.append(apply_settings_btn)

        self.append(self.state_label)
        self.append(self.time_label)
        self.append(self.progress_bar)
        self.append(self.session_label)
        self.append(controls_box)
        self.append(settings_box)

        GLib.timeout_add_seconds(1, self._update_ui)

    def _on_apply_settings(self, _):
        self.pomodoro.work_duration = int(self.work_spin.value) * 60
        self.pomodoro.short_break_duration = int(self.short_spin.value) * 60
        self.pomodoro.long_break_duration = int(self.long_spin.value) * 60
        if self.pomodoro.state == "idle":
            self._update_ui()

    def _on_start(self, _):
        if self.pomodoro.state == "idle":
            self.pomodoro.start_work()
        elif self.pomodoro.state in ("short_break", "long_break"):
            self.pomodoro.start_work()
        self._update_buttons()

    def _on_pause(self, _):
        if self.pomodoro.state in ("work", "short_break", "long_break"):
            if self.pomodoro.timer.paused:
                self.pomodoro.resume()
            else:
                self.pomodoro.pause()
        self._update_buttons()

    def _on_skip(self, _):
        if self.pomodoro.state in ("work", "short_break", "long_break"):
            self.pomodoro.skip()
        self._update_buttons()

    def _on_reset(self, _):
        self.pomodoro.reset()
        self._update_ui()
        self._update_buttons()

    def _update_buttons(self):
        state = self.pomodoro.state
        if state == "idle":
            self.start_btn.label = "Start Focus"
            self.start_btn.sensitive = True
            self.pause_btn.sensitive = False
            self.skip_btn.sensitive = False
        elif state == "work":
            if self.pomodoro.timer.paused:
                self.start_btn.label = "Resume Focus"
            else:
                self.start_btn.label = "Focusing..."
                self.start_btn.sensitive = False
            self.pause_btn.sensitive = True
            self.skip_btn.sensitive = True
        elif state in ("short_break", "long_break"):
            if self.pomodoro.timer.paused:
                self.start_btn.label = "Resume Break"
            else:
                self.start_btn.label = "On Break..."
                self.start_btn.sensitive = False
            self.pause_btn.sensitive = True
            self.skip_btn.sensitive = True

    def _update_ui(self):
        self.state_label.label = self.pomodoro.get_state_label()
        self.time_label.label = self.pomodoro.get_formatted_time()
        self.progress_bar.value = self.pomodoro.get_progress() * 100
        self.session_label.label = f"Session {self.pomodoro.session_count}/{self.pomodoro.sessions_before_long_break}"
        return True