"""Starlight Control Center widgets.

Layout:
  - Internet and Bluetooth as two big tiles (side by side).  Clicking a
    tile toggles it; right-clicking (or the chevron) opens a small
    detail popover *inside* the Control Center instead of expanding the
    panel with a dropdown list.
  - Quick-settings row: compact audio tile, Night Light tile and Dark
    Mode tile.  Each supports the same right-click detail popover.
  - Optional extra tiles (Caffeine, Airplane, DND, ...) chosen from the
    edit panel behind the header pencil button.

All controls are wired to real services/backends; unavailable ones are hidden.
"""

import asyncio
import shutil
import subprocess

from gi.repository import GLib, Gtk
from ignis import widgets, utils
from ignis.window_manager import WindowManager
from ignis.services.network import NetworkService
from ignis.services.bluetooth import BluetoothService
from modules.m3components import Button
from modules.shell_manager import open_exclusive
from user_settings import user_settings

window_manager = WindowManager.get_default()
network_service = NetworkService.get_default()
bluetooth_service = BluetoothService.get_default()

_nightlight_proc = None
_caffeine_proc = None
_airplane_on = False


def _kids(box):
    """All children of a GtkBox (GTK4 removed get_children())."""
    out = []
    child = box.get_first_child()
    while child is not None:
        out.append(child)
        child = child.get_next_sibling()
    return out


def _cc():
    return user_settings.remix.control_center


def _proc_alive(proc) -> bool:
    return proc is not None and proc.poll() is None


def night_light_temperature() -> int:
    try:
        return int(_cc().night_light_temperature or 4000)
    except Exception:
        return 4000


def _show_detail_popover(owner, anchor, build_content, width=300):
    """Open (or close, if already open) a small popover attached to `anchor`.

    `build_content` is called on every open so the popover always shows
    current state.  The previous popover is popped down first.
    """
    pop = getattr(owner, "_popover", None)
    if pop is not None:
        try:
            if pop.get_visible():
                pop.popdown()
                return pop
            pop.popdown()
        except Exception:
            pass
        owner._popover = None
    content = build_content()
    wrapper = widgets.Box(
        vertical=True, spacing=6, css_classes=["cc-detail-popover"],
        width_request=width, child=[content],
    )
    pop = Gtk.Popover()
    pop.set_parent(anchor)
    pop.set_position(Gtk.PositionType.BOTTOM)
    pop.set_child(wrapper)
    pop.add_css_class("cc-detail-popover-window")
    owner._popover = pop
    if anchor.get_root() is not None:
        try:
            pop.popup()
        except Exception:
            pass
    return pop


def _detail_button(on_click, tooltip):
    return widgets.Button(
        css_classes=["unset", "cc-detail-btn"],
        child=widgets.Label(label="expand_more", css_classes=["m3-icon", "cc-detail-icon"],
                            halign="center", valign="center"),
        valign="center", tooltip_text=tooltip,
        on_click=on_click,
    )


def _close_detail_popover(owner):
    pop = getattr(owner, "_popover", None)
    if pop is not None:
        try:
            pop.popdown()
        except Exception:
            pass
        owner._popover = None


# ---------------------------------------------------------------------------
# Wi-Fi / Internet (big tile + detail popover)
# ---------------------------------------------------------------------------

class WifiSection(widgets.Box):
    def __init__(self):
        super().__init__(
            vertical=True, spacing=8, hexpand=True, halign="fill",
            css_classes=["cc-section", "cc-big-tile", "cc-net-tile"],
        )
        self._popover = None
        self.wifi = network_service.wifi

        self.icon_label = widgets.Label(
            label="wifi", css_classes=["m3-icon", "cc-icon-circle"], halign="center", valign="center")
        self.icon_label.set_size_request(34, 34)
        self.status_label = widgets.Label(
            label="", css_classes=["cc-tile-status"], halign="start", ellipsize="end", max_width_chars=14)
        title_box = widgets.Box(vertical=True, spacing=0, halign="start", hexpand=True, child=[
            widgets.Label(label="Internet", css_classes=["cc-big-title"], halign="start",
                          ellipsize="end", max_width_chars=9),
            self.status_label,
        ])
        self._detail_btn = _detail_button(
            lambda *_: self._open_details(),
            "Networks — right-click tile for details")
        self._main_btn = widgets.Button(
            child=widgets.Box(spacing=8, hexpand=True, halign="fill",
                              child=[self.icon_label, title_box]),
            css_classes=["unset", "cc-tile-main"],
            hexpand=True, halign="fill", valign="center",
            tooltip_text="Toggle Wi-Fi (right-click for networks)",
            on_click=lambda *_: self._toggle_enabled(),
            on_right_click=lambda *_: self._open_details(),
        )
        row = widgets.Box(vertical=False, spacing=4, hexpand=True, halign="fill", valign="center",
                          child=[self._main_btn, self._detail_btn])
        self.append(row)

        self.wifi.connect("notify::enabled", lambda *_: self._sync())
        self.wifi.connect("notify::is-connected", lambda *_: self._sync())
        if self.wifi.devices:
            try:
                self.wifi.devices[0].connect("notify::active-access-point", lambda *_: self._sync())
            except Exception:
                pass
        self._sync()

    # compat: older code toggled an inline expanded list
    @property
    def _expanded(self):
        pop = self._popover
        return bool(pop is not None and pop.get_visible())

    def _set_enabled(self, active):
        try:
            self.wifi.enabled = bool(active)
        except Exception as e:
            print(f"[starlight-cc] wifi toggle failed: {e}", flush=True)

    def _toggle_enabled(self):
        self._set_enabled(not bool(self.wifi.enabled))

    def _current_ssid(self):
        try:
            if self.wifi.devices and self.wifi.devices[0].ap:
                return self.wifi.devices[0].ap.ssid or ""
        except Exception:
            pass
        return ""

    def _sync(self):
        if self.wifi.enabled:
            self.add_css_class("active")
        else:
            self.remove_css_class("active")
        if not self.wifi.enabled:
            self.status_label.set_label("Off")
            self.icon_label.set_label("wifi_off")
        elif self.wifi.is_connected:
            self.status_label.set_label(self._current_ssid() or "Connected")
            self.icon_label.set_label("wifi")
        else:
            self.status_label.set_label("On — not connected")
            self.icon_label.set_label("wifi_off")

    def _open_details(self):
        def build():
            self.list_box = widgets.Box(vertical=True, spacing=4, css_classes=["cc-device-list"])
            refresh = Button.button(
                icon="refresh", size="xs", type="text", tooltip_text="Refresh networks",
                on_click=lambda *_: asyncio.create_task(self.refresh_list()))
            header = widgets.Box(spacing=6, child=[
                widgets.Label(label="Networks", css_classes=["cc-list-title"], hexpand=True, halign="start"),
                refresh,
            ])
            scroll = widgets.Scroll(child=self.list_box, propagate_natural_height=True,
                                    max_content_height=260,
                                    hscrollbar_policy="never", vscrollbar_policy="automatic")
            asyncio.create_task(self.refresh_list())
            return widgets.Box(vertical=True, spacing=6, child=[header, scroll])
        _show_detail_popover(self, self._detail_btn, build, width=300)

    def _toggle_expand(self):
        _close_detail_popover(self) if self._expanded else self._open_details()

    async def refresh_list(self):
        list_box = getattr(self, "list_box", None)
        if list_box is None:
            return
        for child in _kids(list_box):
            list_box.remove(child)
        if not self.wifi.enabled:
            list_box.append(widgets.Label(label="Wi-Fi is off.", css_classes=["cc-empty"], halign="start"))
            return
        list_box.append(widgets.Label(label="Scanning…", css_classes=["cc-empty"], halign="start"))
        seen = {}
        for device in self.wifi.devices:
            try:
                await device.scan()
                for ap in device.access_points:
                    ssid = ap.ssid or ""
                    if ssid and (ssid not in seen or ap.strength > seen[ssid].strength):
                        seen[ssid] = ap
            except Exception:
                continue
        aps = sorted(seen.values(), key=lambda a: -a.strength)
        for child in _kids(list_box):
            list_box.remove(child)
        if not aps:
            list_box.append(widgets.Label(label="No networks found.", css_classes=["cc-empty"], halign="start"))
            return
        for ap in aps:
            list_box.append(self._ap_row(ap))

    def _ap_row(self, ap):
        secured = bool(getattr(ap, "security", ""))
        strength = ap.strength or 0
        if strength > 75:
            icon = "wifi_lock" if secured else "wifi"
        elif strength > 50:
            icon = "network_wifi_3_bar_lock" if secured else "network_wifi_3_bar"
        elif strength > 25:
            icon = "network_wifi_2_bar_lock" if secured else "network_wifi_2_bar"
        elif strength > 0:
            icon = "network_wifi_1_bar_lock" if secured else "network_wifi_1_bar"
        else:
            icon = "wifi_1_bar_lock" if secured else "wifi_1_bar"

        text = widgets.Box(vertical=True, spacing=0, hexpand=True, child=[
            widgets.Label(label=ap.ssid or "Hidden", css_classes=["cc-device-name"], halign="start", ellipsize="end"),
            widgets.Label(label=("Connected" if ap.is_connected else f"{strength}%"),
                          css_classes=["cc-device-meta"], halign="start"),
        ])
        row = widgets.Box(spacing=6, child=[
            widgets.Label(label=icon, css_classes=["m3-icon"], valign="center"), text])
        if ap.is_connected:
            row.append(Button.button(icon="link_off", size="xs", type="text", tooltip_text="Disconnect",
                                     on_click=lambda *_: asyncio.create_task(self._disconnect(ap))))
        else:
            row.append(Button.button(icon="link", size="xs", type="tonal", tooltip_text="Connect",
                                     on_click=lambda *_: asyncio.create_task(self._connect(ap))))
        return widgets.Box(css_classes=["cc-device-row"], spacing=6, child=[row])

    async def _connect(self, ap):
        try:
            await ap.connect_to_graphical()
        except Exception as e:
            print(f"[starlight-cc] wifi connect failed: {e}", flush=True)
        self._sync()
        await self.refresh_list()

    async def _disconnect(self, ap):
        try:
            await ap.disconnect_from()
        except Exception:
            pass
        self._sync()
        await self.refresh_list()


# ---------------------------------------------------------------------------
# Bluetooth (big tile + detail popover)
# ---------------------------------------------------------------------------

class BluetoothSection(widgets.Box):
    def __init__(self):
        super().__init__(
            vertical=True, spacing=8, hexpand=True, halign="fill",
            css_classes=["cc-section", "cc-big-tile", "cc-net-tile"],
        )
        self._popover = None
        self._scanning = False

        self.icon_label = widgets.Label(
            label="bluetooth", css_classes=["m3-icon", "cc-icon-circle"], halign="center", valign="center")
        self.icon_label.set_size_request(34, 34)
        self.status_label = widgets.Label(
            label="", css_classes=["cc-tile-status"], halign="start", ellipsize="end", max_width_chars=14)
        title_box = widgets.Box(vertical=True, spacing=0, halign="start", hexpand=True, child=[
            widgets.Label(label="Bluetooth", css_classes=["cc-big-title"], halign="start",
                          ellipsize="end", max_width_chars=9),
            self.status_label,
        ])
        self._detail_btn = _detail_button(
            lambda *_: self._open_details(),
            "Devices — right-click tile for details")
        self._main_btn = widgets.Button(
            child=widgets.Box(spacing=8, hexpand=True, halign="fill",
                              child=[self.icon_label, title_box]),
            css_classes=["unset", "cc-tile-main"],
            hexpand=True, halign="fill", valign="center",
            tooltip_text="Toggle Bluetooth (right-click for devices)",
            on_click=lambda *_: self._toggle_enabled(),
            on_right_click=lambda *_: self._open_details(),
        )
        row = widgets.Box(vertical=False, spacing=4, hexpand=True, halign="fill", valign="center",
                          child=[self._main_btn, self._detail_btn])
        self.append(row)

        bluetooth_service.connect("notify::powered", lambda *_: self._sync_and_list())
        bluetooth_service.connect("notify::devices", lambda *_: self._sync_and_list())
        bluetooth_service.connect("notify::connected-devices", lambda *_: self._sync_and_list())
        self._sync()

    @property
    def _expanded(self):
        pop = self._popover
        return bool(pop is not None and pop.get_visible())

    def _set_powered(self, active):
        try:
            bluetooth_service.powered = bool(active)
        except Exception as e:
            print(f"[starlight-cc] bluetooth toggle failed: {e}", flush=True)

    def _toggle_enabled(self):
        self._set_powered(not bool(bluetooth_service.powered))

    def _sync(self):
        if bluetooth_service.powered:
            self.add_css_class("active")
        else:
            self.remove_css_class("active")
        if not bluetooth_service.powered:
            self.status_label.set_label("Off")
            self.icon_label.set_label("bluetooth_disabled")
        else:
            connected = bluetooth_service.connected_devices
            if connected:
                self.status_label.set_label(", ".join(d.alias for d in connected[:2]))
                self.icon_label.set_label("bluetooth_connected")
            else:
                self.status_label.set_label("On")
                self.icon_label.set_label("bluetooth")

    def _sync_and_list(self):
        self._sync()
        if self._expanded:
            self._rebuild_list()

    def _open_details(self):
        def build():
            self.list_box = widgets.Box(vertical=True, spacing=4, css_classes=["cc-device-list"])
            scan = Button.button(
                icon="bluetooth_searching", size="xs", type="text",
                tooltip_text="Scan for devices",
                on_click=lambda *_: asyncio.create_task(self._scan()))
            header = widgets.Box(spacing=6, child=[
                widgets.Label(label="Devices", css_classes=["cc-list-title"], hexpand=True, halign="start"),
                scan,
            ])
            scroll = widgets.Scroll(child=self.list_box, propagate_natural_height=True,
                                    max_content_height=260,
                                    hscrollbar_policy="never", vscrollbar_policy="automatic")
            self._rebuild_list()
            return widgets.Box(vertical=True, spacing=6, child=[header, scroll])
        _show_detail_popover(self, self._detail_btn, build, width=300)

    def _toggle_expand(self):
        _close_detail_popover(self) if self._expanded else self._open_details()

    async def _scan(self):
        if self._scanning:
            return
        self._scanning = True
        try:
            bluetooth_service.setup_mode = True
            await asyncio.sleep(12)
        finally:
            try:
                bluetooth_service.setup_mode = False
            except Exception:
                pass
            self._scanning = False
            self._rebuild_list()

    def _rebuild_list(self):
        list_box = getattr(self, "list_box", None)
        if list_box is None:
            return
        for child in _kids(list_box):
            list_box.remove(child)
        if not bluetooth_service.powered:
            list_box.append(widgets.Label(label="Bluetooth is off.", css_classes=["cc-empty"], halign="start"))
            return
        devices = list(bluetooth_service.devices)
        if not devices:
            list_box.append(widgets.Label(label="No devices. Press scan.", css_classes=["cc-empty"], halign="start"))
            return
        for device in devices:
            list_box.append(self._device_row(device))

    def _device_row(self, device):
        addr = getattr(device, "address", "") or ""
        text = widgets.Box(vertical=True, spacing=0, hexpand=True, child=[
            widgets.Label(label=device.alias or addr or "Device", css_classes=["cc-device-name"],
                          halign="start", ellipsize="end"),
            widgets.Label(label=("Connected" if device.connected else ("Paired" if device.paired else "Not paired")),
                          css_classes=["cc-device-meta"], halign="start"),
        ])
        row = widgets.Box(spacing=6, child=[
            widgets.Label(label="bluetooth", css_classes=["m3-icon"], valign="center"), text])
        if device.connected:
            row.append(Button.button(icon="link_off", size="xs", type="text", tooltip_text="Disconnect",
                                     on_click=lambda *_: asyncio.create_task(device.disconnect_from())))
        else:
            row.append(Button.button(icon="link", size="xs", type="tonal", tooltip_text="Connect",
                                     on_click=lambda *_: asyncio.create_task(device.connect_to())))
        return widgets.Box(css_classes=["cc-device-row"], spacing=6, child=[row])


# ---------------------------------------------------------------------------
# Quick tiles: audio / night light / dark mode + extras + edit panel
# ---------------------------------------------------------------------------

def _toggle_night_light(active: bool, temperature: int | None = None):
    global _nightlight_proc
    temp = int(temperature if temperature is not None else night_light_temperature())
    if active:
        cmd = None
        if shutil.which("hyprsunset"):
            cmd = ["hyprsunset", "-t", str(temp)]
        elif shutil.which("wlsunset"):
            cmd = ["wlsunset", "-t", str(temp)]
        if cmd:
            try:
                _nightlight_proc = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            except Exception as e:
                print(f"[starlight-cc] night light failed: {e}", flush=True)
    else:
        if _proc_alive(_nightlight_proc):
            _nightlight_proc.terminate()
        _nightlight_proc = None


def _toggle_caffeine(active: bool):
    global _caffeine_proc
    if active:
        if shutil.which("systemd-inhibit"):
            try:
                _caffeine_proc = subprocess.Popen(
                    ["systemd-inhibit", "--what=idle", "--who=Starlight", "--why=Caffeine",
                     "sleep", "infinity"],
                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            except Exception as e:
                print(f"[starlight-cc] caffeine failed: {e}", flush=True)
    else:
        if _proc_alive(_caffeine_proc):
            _caffeine_proc.terminate()
        _caffeine_proc = None


def _set_airplane(active: bool):
    global _airplane_on
    _airplane_on = bool(active)
    asyncio.create_task(utils.exec_sh_async(
        "nmcli radio all off" if active else "nmcli radio all on"))
    try:
        bluetooth_service.powered = not active
    except Exception:
        pass


def get_airplane_mode() -> bool:
    return bool(_airplane_on)


def toggle_airplane_mode() -> bool:
    _set_airplane(not _airplane_on)
    return _airplane_on


EXTRA_ORDER = [
    "caffeine", "airplane", "dnd", "mic_mute",
    "record", "color_picker", "lock", "clipboard",
]

EXTRA_META = {
    "caffeine": ("coffee", "Caffeine"),
    "airplane": ("flight", "Airplane mode"),
    "dnd": ("do_not_disturb_on", "Do not disturb"),
    "mic_mute": ("mic_off", "Mute microphone"),
    "record": ("screen_record", "Screen record"),
    "color_picker": ("colorize", "Color picker"),
    "lock": ("lock", "Lock screen"),
    "clipboard": ("content_paste", "Clipboard"),
}


def _long_tile(icon, title, state, on_click, on_right_click, tooltip):
    icon_label = widgets.Label(
        label=icon, css_classes=["m3-icon", "cc-tile-icon-circle"], halign="center", valign="center")
    icon_label.set_size_request(28, 28)
    state_label = widgets.Label(label=state, css_classes=["cc-tile-status"], halign="start",
                                ellipsize="end", max_width_chars=12)
    texts = widgets.Box(vertical=True, spacing=0, halign="start", hexpand=True, child=[
        widgets.Label(label=title, css_classes=["cc-big-title"], halign="start",
                      ellipsize="end", max_width_chars=12),
        state_label,
    ])
    btn = widgets.Button(
        child=widgets.Box(spacing=8, hexpand=True, halign="fill", child=[icon_label, texts]),
        css_classes=["unset", "cc-long-tile"],
        hexpand=True, halign="fill",
        tooltip_text=tooltip,
        on_click=on_click,
        on_right_click=on_right_click,
    )
    return btn, icon_label, state_label


class QuickTilesSection(widgets.Box):
    def __init__(self):
        super().__init__(vertical=True, spacing=8, hexpand=True, halign="fill")
        self._popover = None
        self._on_audio_tab = None  # legacy callback; None -> audio popover
        self._row1 = widgets.Box(vertical=False, spacing=8, hexpand=True, halign="fill")
        self._row2 = widgets.Box(vertical=False, spacing=8, hexpand=True, halign="fill")
        self._main_row = self._row1  # compat alias (edit-popover anchor fallback)
        self._extras_grid = widgets.Grid(column_spacing=8, row_spacing=8)
        self._extras_grid.set_halign("start")
        self._extras_box = widgets.Box(vertical=True, spacing=8, hexpand=True, halign="fill",
                                       visible=False, child=[self._extras_grid])
        # The edit panel now lives in a popover (see toggle_edit) so opening
        # it never grows the fixed-height Control Center.  This placeholder
        # keeps older callers that probe _edit_panel working.
        self._edit_panel = widgets.Box(vertical=True, visible=False)
        self._edit_popover = None
        self._edit_anchor = None
        self._edit_grid = None
        self._mic_tile = None
        self.append(self._row1)
        self.append(self._row2)
        self.append(self._extras_box)
        self._pp = None
        self._pp_tile = None
        self._nightlight_tile = None
        try:
            from ignis.services.power_profiles import PowerProfilesService
            pp = PowerProfilesService.get_default()
            if pp.is_available and pp.profiles:
                self._pp = pp
        except Exception:
            self._pp = None
        self._rebuild_tiles()
        try:
            from ignis.services.audio import AudioService
            svc = AudioService.get_default()
            if svc.speaker is not None:
                svc.speaker.connect("notify::is-muted", lambda *_: self._sync_tiles())
                svc.speaker.connect("notify::volume", lambda *_: self._sync_tiles())
            if svc.microphone is not None:
                svc.microphone.connect("notify::is-muted", lambda *_: self._sync_tiles())
                svc.microphone.connect("notify::volume", lambda *_: self._sync_tiles())
                svc.microphone.connect("notify::name", lambda *_: self._sync_tiles())
                svc.microphone.connect("notify::description", lambda *_: self._sync_tiles())
        except Exception:
            pass

    # -- config helpers ------------------------------------------------------
    def _extra_enabled(self) -> list[str]:
        raw = str(getattr(_cc(), "extra_tiles", "") or "")
        return [k for k in EXTRA_ORDER if k in [x.strip() for x in raw.split(",") if x.strip()]]

    def _set_extra_enabled(self, keys: list[str]):
        try:
            _cc().extra_tiles = ",".join(k for k in EXTRA_ORDER if k in keys)
        except Exception:
            pass

    # -- building ------------------------------------------------------------
    def _icon_tile(self, icon: str, tooltip: str, on_click, active: bool = False, key: str = ""):
        btn = Button.button(
            icon=icon, size="m", type="tonal",
            css_classes=["cc-icon-tile"],
            tooltip_text=tooltip,
            width_request=54, height_request=50,
            on_click=on_click,
        )
        if active:
            btn.add_css_class("active")
        btn._cc_key = key
        btn._cc_icon = icon
        return btn

    def _set_tile_icon(self, btn, icon: str):
        if btn is None:
            return
        try:
            btn.set_icon(icon)
        except Exception:
            pass

    def _build_edit_panel(self):
        """Content for the edit popover: extra-tile toggles + quick actions."""
        panel = widgets.Box(
            vertical=True, spacing=6, css_classes=["cc-edit-panel"],
            hexpand=True, halign="fill",
        )
        panel.append(widgets.Label(label="Add options", css_classes=["cc-list-title"], halign="start"))
        grid = widgets.Grid(column_spacing=8, row_spacing=8)
        grid.set_halign("start")
        self._edit_grid = grid
        enabled = set(self._extra_enabled())
        col = 0

        def _place(tile):
            nonlocal col
            grid.attach(tile, col % 4, col // 4, 1, 1)
            col += 1

        for key in EXTRA_ORDER:
            icon, title = EXTRA_META[key]
            btn = self._icon_tile(icon, title, None, active=key in enabled, key=key)
            btn.connect("clicked", lambda _b, k=key: self._toggle_extra(k))
            _place(btn)
        # Always-available actions live here now (not in a permanent row),
        # keeping the main quick row to audio / night light / dark mode.
        if shutil.which("starlight-screenshot") or (shutil.which("grim") and shutil.which("slurp")):
            _place(self._icon_tile(
                "screenshot_region", "Screenshot",
                lambda *_: self._take_screenshot(), key="screenshot"))
        if self._pp is not None:
            btn = self._icon_tile(
                self._pp_icon(), self._pp_tooltip(),
                lambda *_: self._cycle_profile(), key="power_profile")
            self._pp_tile = btn
            _place(btn)
        panel.append(grid)
        return panel

    def close_edit(self):
        if self._edit_popover is not None:
            try:
                self._edit_popover.popdown()
            except Exception:
                pass
            self._edit_popover = None

    def _mic_stream(self):
        try:
            from ignis.services.audio import AudioService
            return AudioService.get_default().microphone
        except Exception:
            return None

    def _mic_present(self) -> bool:
        mic = self._mic_stream()
        if mic is None:
            return False
        try:
            return bool(mic.name or mic.description
                        or (mic.volume is not None and mic.volume >= 0))
        except Exception:
            return False

    def _rebuild_tiles(self):
        for child in _kids(self._row1):
            self._row1.remove(child)
        for child in _kids(self._row2):
            self._row2.remove(child)

        # Row 1 (reference): Microphone (icon pill) | Audio output | Night Light
        if self._mic_present():
            mic_icon = widgets.Label(
                label="mic", css_classes=["m3-icon", "cc-tile-icon-circle"],
                halign="center", valign="center", width_request=28, height_request=28)
            btn = widgets.Button(
                css_classes=["unset", "cc-long-tile"],
                child=mic_icon, hexpand=True, halign="fill",
                tooltip_text="Microphone (right-click: mic volume)",
                on_click=lambda *_: self._toggle_mic_tile(),
                on_right_click=lambda *_: self._open_mic_popover(),
            )
            btn.set_size_request(64, -1)
            self._mic_tile = btn
            self._mic_icon = mic_icon
            self._row1.append(btn)
        else:
            self._mic_tile = None

        btn, icon, state = _long_tile(
            "volume_up", "Audio output", "",
            lambda *_: self._activate_audio(),
            lambda *_: self._open_audio_popover(),
            "Audio output (right-click: volume)")
        self._audio_tile = btn
        self._audio_icon = icon
        self._audio_state_label = state
        self._row1.append(btn)

        # Night Light long tile (only with a real backend)
        if shutil.which("hyprsunset") or shutil.which("wlsunset"):
            btn, _icon, state = _long_tile(
                "nightlight", "Night Light", "",
                lambda *_: self._toggle_nightlight_tile(),
                lambda *_: self._open_night_popover(),
                "Toggle night light (right-click: colour temperature)")
            self._nightlight_tile = btn
            self._night_state = state
            self._row1.append(btn)

        # Row 2 (reference): Notifications | Dark Mode | edit | add
        btn, icon, state = _long_tile(
            "notifications", "Notifications", "",
            lambda *_: self._toggle_dnd_tile(),
            lambda *_: self._toggle_dnd_tile(),
            "Toggle silent mode")
        self._dnd_tile = btn
        self._dnd_icon = icon
        self._dnd_state_label = state
        self._row2.append(btn)

        btn, _icon, state = _long_tile(
            "contrast", "Dark Mode", "",
            lambda *_: self._cycle_dark_tile(),
            lambda *_: self._open_dark_popover(),
            "Toggle dark mode (right-click: light/dark/automatic)")
        self._dark_tile = btn
        self._dark_state = state
        self._row2.append(btn)

        self._rebuild_extras()
        self._sync_tiles()

    def _open_mic_popover(self):
        mic = self._mic_stream()
        if mic is None:
            return

        def build():
            scale = widgets.Scale(min=0, max=100, step=1.0, hexpand=True,
                                  value=0 if mic.is_muted else float(mic.volume or 0))

            def _on_change(slider):
                window_manager.suppress_osd = True
                mic.volume = slider.get_value()
                asyncio.create_task(self._unsuppress_osd())

            scale.connect("value-changed", _on_change)
            mute_btn = Button.button(
                icon="mic_off" if mic.is_muted else "mic", size="xs", type="tonal",
                tooltip_text="Mute" if not mic.is_muted else "Unmute",
                on_click=lambda *_: self._toggle_mic_tile())
            return widgets.Box(vertical=True, spacing=6, child=[
                widgets.Label(label="Microphone", css_classes=["cc-list-title"], halign="start"),
                widgets.Box(spacing=8, child=[
                    widgets.Label(label=mic.description or mic.name or "Microphone",
                                  css_classes=["cc-device-name"], halign="start",
                                  hexpand=True, ellipsize="end", max_width_chars=24),
                    mute_btn,
                ]),
                widgets.Box(css_classes=["cc-slider"], hexpand=True, child=[scale]),
            ])

        _show_detail_popover(self, self._mic_tile, build, width=280)

    def _rebuild_extras(self):
        for child in _kids(self._extras_grid):
            self._extras_grid.remove(child)
        tiles = []
        for key in self._extra_enabled():
            tile = self._build_extra_tile(key)
            if tile is not None:
                tiles.append(tile)
        for i, tile in enumerate(tiles):
            self._extras_grid.attach(tile, i % 4, i // 4, 1, 1)
        self._extras_box.set_visible(bool(tiles))

    # compat alias: older name for the extras rebuild
    _rebuild_tiles_grid = _rebuild_extras

    def _build_extra_tile(self, key: str):
        icon, title = EXTRA_META[key]
        if key == "caffeine":
            active = _proc_alive(_caffeine_proc)
            return self._icon_tile(
                "coffee", f"Caffeine: {'on' if active else 'off'}",
                lambda *_: self._toggle_caffeine_tile(), active=active, key=key)
        if key == "airplane":
            return self._icon_tile(
                "flight", f"Airplane mode: {'on' if _airplane_on else 'off'}",
                lambda *_: self._toggle_airplane_tile(), active=_airplane_on, key=key)
        if key == "dnd":
            try:
                from ignis.options import options as ignis_options
                active = bool(ignis_options.notifications.dnd)
            except Exception:
                return None
            return self._icon_tile(
                "do_not_disturb_on", f"Do not disturb: {'on' if active else 'off'}",
                lambda *_: self._toggle_dnd_tile(), active=active, key=key)
        if key == "mic_mute":
            try:
                from ignis.services.audio import AudioService
                mic = AudioService.get_default().microphone
            except Exception:
                mic = None
            if mic is None:
                return None
            active = bool(mic.is_muted)
            return self._icon_tile(
                "mic_off", f"Microphone: {'muted' if active else 'live'}",
                lambda *_: self._toggle_mic_tile(), active=active, key=key)
        if key == "record":
            if not shutil.which("gpu-screen-recorder"):
                return None
            return self._icon_tile("screen_record", "Record screen",
                                   lambda *_: self._record_screen(), key=key)
        if key == "color_picker":
            if not shutil.which("hyprpicker"):
                return None
            return self._icon_tile("colorize", "Color picker",
                                   lambda *_: asyncio.create_task(utils.exec_sh_async("hyprpicker -a")), key=key)
        if key == "lock":
            return self._icon_tile("lock", "Lock screen",
                                   lambda *_: self._lock(), key=key)
        if key == "clipboard":
            return self._icon_tile("content_paste", "Clipboard",
                                   lambda *_: open_exclusive("Clipboard"), key=key)
        return None

    # -- edit popover ----------------------------------------------------------
    def toggle_edit(self) -> bool:
        if self._edit_popover is not None:
            try:
                if self._edit_popover.get_visible():
                    self.close_edit()
                    return False
                self._edit_popover.popdown()
            except Exception:
                pass
            self._edit_popover = None
        anchor = self._edit_anchor or self._main_row
        content = self._build_edit_panel()
        wrapper = widgets.Box(
            vertical=True, spacing=6, css_classes=["cc-detail-popover"],
            width_request=300, child=[content])
        pop = Gtk.Popover()
        pop.set_parent(anchor)
        pop.set_position(Gtk.PositionType.BOTTOM)
        pop.set_child(wrapper)
        pop.add_css_class("cc-detail-popover-window")
        self._edit_popover = pop
        if anchor.get_root() is not None:
            try:
                pop.popup()
            except Exception:
                pass
        return True

    def _toggle_extra(self, key: str):
        enabled = self._extra_enabled()
        if key in enabled:
            enabled.remove(key)
        else:
            enabled.append(key)
        self._set_extra_enabled(enabled)
        if self._edit_grid is not None:
            for btn in _kids(self._edit_grid):
                if getattr(btn, "_cc_key", None) == key:
                    if key in enabled:
                        btn.add_css_class("active")
                    else:
                        btn.remove_css_class("active")
        self._rebuild_tiles()

    # -- tile state sync -------------------------------------------------------
    def _sync_tiles(self):
        # Microphone may only become ready after startup (Gvc is async):
        # rebuild once so its tile appears (reference row 1).
        if getattr(self, "_mic_tile", None) is None and self._mic_present():
            self._rebuild_tiles()
            return
        # Audio output tile reflects the real output state.
        try:
            if hasattr(self, "_audio_icon"):
                from ignis.services.audio import AudioService
                spk = AudioService.get_default().speaker
                if spk is not None:
                    if spk.is_muted:
                        self._audio_icon.set_label("volume_off")
                        self._audio_state_label.set_label(f"Muted · {spk.volume:.0f}%")
                        self._audio_tile.remove_css_class("active")
                    elif spk.volume < 33:
                        self._audio_icon.set_label("volume_mute")
                        self._audio_state_label.set_label("Unmuted")
                        self._audio_tile.add_css_class("active")
                    elif spk.volume < 67:
                        self._audio_icon.set_label("volume_down")
                        self._audio_state_label.set_label("Unmuted")
                        self._audio_tile.add_css_class("active")
                    else:
                        self._audio_icon.set_label("volume_up")
                        self._audio_state_label.set_label("Unmuted")
                        self._audio_tile.add_css_class("active")
        except Exception:
            pass
        # Microphone tile (icon-only pill; state in tooltip).
        mic_tile = getattr(self, "_mic_tile", None)
        if mic_tile is not None:
            mic = self._mic_stream()
            if mic is not None and self._mic_present():
                mic_tile.set_visible(True)
                if mic.is_muted:
                    self._mic_icon.set_label("mic_off")
                    mic_tile.set_tooltip_text("Microphone: muted (right-click: mic volume)")
                    mic_tile.remove_css_class("active")
                else:
                    self._mic_icon.set_label("mic")
                    mic_tile.set_tooltip_text("Microphone: live (right-click: mic volume)")
                    mic_tile.add_css_class("active")
        # Notifications (silent/DND) tile.
        dnd_tile = getattr(self, "_dnd_tile", None)
        if dnd_tile is not None:
            try:
                from ignis.options import options as ignis_options
                silent = bool(ignis_options.notifications.dnd)
            except Exception:
                silent = False
            self._dnd_icon.set_label("notifications_off" if silent else "notifications")
            self._dnd_state_label.set_label("Silent" if silent else "On")
            if silent:
                dnd_tile.remove_css_class("active")
            else:
                dnd_tile.add_css_class("active")
        # Night light
        night = getattr(self, "_nightlight_tile", None)
        if night is not None:
            active = _proc_alive(_nightlight_proc)
            if active:
                night.add_css_class("active")
                self._night_state.set_label(f"On · {night_light_temperature()}K")
            else:
                night.remove_css_class("active")
                self._night_state.set_label("Off")
        # Dark mode (actual theme)
        dark = getattr(self, "_dark_tile", None)
        if dark is not None:
            auto = bool(user_settings.appearance.wallcolors.auto_dark.enabled)
            is_dark = bool(user_settings.appearance.wallcolors.dark_mode)
            if auto:
                self._dark_state.set_label("Auto")
            else:
                self._dark_state.set_label("Dark" if is_dark else "Light")
            if is_dark:
                dark.add_css_class("active")
            else:
                dark.remove_css_class("active")

    _sync = _sync_tiles

    # -- audio -----------------------------------------------------------------
    def _activate_audio(self):
        if self._on_audio_tab is not None:
            self._on_audio_tab()
        else:
            self._open_audio_popover()

    def _open_audio_popover(self):
        def build():
            from ignis.services.audio import AudioService
            audio = AudioService.get_default()
            spk = audio.speaker
            children = [widgets.Label(label="Volume", css_classes=["cc-list-title"], halign="start")]
            if spk is None:
                children.append(widgets.Label(label="No output device.", css_classes=["cc-empty"], halign="start"))
                return widgets.Box(vertical=True, spacing=6, child=children)
            scale = widgets.Scale(min=0, max=100, step=1.0, hexpand=True,
                                  value=0 if spk.is_muted else float(spk.volume or 0))

            def _on_change(slider):
                window_manager.suppress_osd = True
                spk.volume = slider.get_value()
                asyncio.create_task(self._unsuppress_osd())

            scale.connect("value-changed", _on_change)
            mute_btn = Button.button(
                icon="volume_off" if spk.is_muted else "volume_up", size="xs", type="tonal",
                tooltip_text="Mute" if not spk.is_muted else "Unmute",
                on_click=lambda *_: self._toggle_speaker_mute(spk))
            row = widgets.Box(spacing=8, child=[
                widgets.Label(label=spk.description or spk.name or "Output",
                              css_classes=["cc-device-name"], halign="start",
                              hexpand=True, ellipsize="end"),
                mute_btn,
            ])
            children.append(row)
            children.append(widgets.Box(css_classes=["cc-slider"], hexpand=True, child=[scale]))
            return widgets.Box(vertical=True, spacing=6, child=children)
        _show_detail_popover(self, self._audio_tile, build, width=280)

    async def _unsuppress_osd(self):
        await asyncio.sleep(0.1)
        window_manager.suppress_osd = False

    def _toggle_speaker_mute(self, spk):
        try:
            spk.is_muted = not bool(spk.is_muted)
        except Exception:
            pass
        self._sync_tiles()
        # Reopen so the mute icon reflects the new state.
        _close_detail_popover(self)

    # -- night light -------------------------------------------------------------
    def _toggle_nightlight_tile(self):
        active = not _proc_alive(_nightlight_proc)
        _toggle_night_light(active)
        self._sync_tiles()

    def _open_night_popover(self):
        def build():
            value_label = widgets.Label(
                label=f"{night_light_temperature()}K", css_classes=["cc-device-name"], halign="start")
            scale = widgets.Scale(min=2500, max=6500, step=100, hexpand=True,
                                  value=float(night_light_temperature()))

            def _on_change(slider):
                temp = int(slider.get_value())
                value_label.set_label(f"{temp}K")
                try:
                    _cc().night_light_temperature = temp
                except Exception:
                    pass
                if _proc_alive(_nightlight_proc):
                    _toggle_night_light(False)
                    _toggle_night_light(True, temperature=temp)
                self._sync_tiles()

            scale.connect("value-changed", _on_change)
            return widgets.Box(vertical=True, spacing=6, child=[
                widgets.Label(label="Colour temperature", css_classes=["cc-list-title"], halign="start"),
                widgets.Box(css_classes=["cc-slider"], hexpand=True, child=[scale]),
                value_label,
            ])
        _show_detail_popover(self, self._nightlight_tile, build, width=280)

    # -- dark mode ---------------------------------------------------------------
    def _apply_dark(self, value: bool):
        from scripts.wallpaper import Wallpaper
        if user_settings.appearance.wallcolors.wallpaper_path:
            Wallpaper.setDarkMode(bool(value))
        else:
            user_settings.appearance.wallcolors.dark_mode = bool(value)
            Wallpaper._apply_amoled_css()
        self._sync_tiles()

    def _set_dark_kind(self, kind: str):
        from scripts.auto_dark import setAutoDark
        if kind == "auto":
            setAutoDark(True)
        elif kind == "dark":
            setAutoDark(False)
            self._apply_dark(True)
            return
        else:
            setAutoDark(False)
            self._apply_dark(False)
            return
        self._sync_tiles()

    def _cycle_dark_tile(self):
        auto = bool(user_settings.appearance.wallcolors.auto_dark.enabled)
        is_dark = bool(user_settings.appearance.wallcolors.dark_mode)
        self._set_dark_kind("auto" if False else ("light" if is_dark else "dark"))
        _ = auto  # clicking always leaves Auto for an explicit mode

    def _open_dark_popover(self):
        def build():
            auto = bool(user_settings.appearance.wallcolors.auto_dark.enabled)
            is_dark = bool(user_settings.appearance.wallcolors.dark_mode)

            def kind_btn(label, kind, active_kind):
                btn = Button.button(
                    label=label, size="s",
                    type="filled" if kind == active_kind else "tonal",
                    hexpand=True, halign="fill",
                    on_click=lambda *_: (self._set_dark_kind(kind), _close_detail_popover(self)))
                return btn

            active_kind = "auto" if auto else ("dark" if is_dark else "light")
            return widgets.Box(vertical=True, spacing=6, child=[
                widgets.Label(label="Appearance", css_classes=["cc-list-title"], halign="start"),
                kind_btn("Light", "light", active_kind),
                kind_btn("Dark", "dark", active_kind),
                kind_btn("Automatic", "auto", active_kind),
            ])
        _show_detail_popover(self, self._dark_tile, build, width=240)

    # -- extra tile actions --------------------------------------------------------
    def _find_extra_tile(self, key):
        for child in _kids(self._extras_grid):
            if getattr(child, "_cc_key", "") == key:
                return child
        return None

    def _toggle_caffeine_tile(self):
        active = not _proc_alive(_caffeine_proc)
        _toggle_caffeine(active)
        btn = self._find_extra_tile("caffeine")
        if btn is not None:
            btn.toggle_css_class("active") if hasattr(btn, "toggle_css_class") else (
                btn.add_css_class("active") if active else btn.remove_css_class("active"))
            try:
                btn.set_tooltip_text(f"Caffeine: {'on' if active else 'off'}")
            except Exception:
                pass

    def _toggle_airplane_tile(self):
        active = toggle_airplane_mode()
        btn = self._find_extra_tile("airplane")
        if btn is not None:
            if active:
                btn.add_css_class("active")
            else:
                btn.remove_css_class("active")
            try:
                btn.set_tooltip_text(f"Airplane mode: {'on' if active else 'off'}")
            except Exception:
                pass

    def _toggle_dnd_tile(self):
        try:
            from ignis.options import options as ignis_options
            active = not bool(ignis_options.notifications.dnd)
            ignis_options.notifications.dnd = active
        except Exception:
            return
        btn = self._find_extra_tile("dnd")
        if btn is not None:
            if active:
                btn.add_css_class("active")
            else:
                btn.remove_css_class("active")
            try:
                btn.set_tooltip_text(f"Do not disturb: {'on' if active else 'off'}")
            except Exception:
                pass
        self._sync_tiles()

    def _toggle_mic_tile(self):
        try:
            from ignis.services.audio import AudioService
            mic = AudioService.get_default().microphone
            if mic is None:
                return
            active = not bool(mic.is_muted)
            mic.is_muted = active
        except Exception:
            return
        btn = self._find_extra_tile("mic_mute")
        if btn is not None:
            if active:
                btn.add_css_class("active")
            else:
                btn.remove_css_class("active")
            try:
                btn.set_tooltip_text(f"Microphone: {'muted' if active else 'live'}")
            except Exception:
                pass
        self._sync_tiles()
        _close_detail_popover(self)

    def _take_screenshot(self):
        try:
            window_manager.close_window("QuickCenter")
        except Exception:
            pass
        if shutil.which("starlight-screenshot"):
            cmd = "starlight-screenshot region"
        else:
            cmd = ("mkdir -p ~/Pictures/Screenshots; "
                   "f=~/Pictures/Screenshots/$(date +%s).png; "
                   "grim -g \"$(slurp)\" \"$f\" && wl-copy < \"$f\"")
        asyncio.create_task(utils.exec_sh_async(cmd))

    def _record_screen(self):
        try:
            window_manager.close_window("QuickCenter")
        except Exception:
            pass
        try:
            from scripts.recorder import record_screen
            record_screen()
        except Exception as e:
            print(f"[starlight-cc] record failed: {e}", flush=True)

    def _lock(self):
        try:
            window_manager.close_window("QuickCenter")
        except Exception:
            pass
        try:
            from scripts.lockscreen import lock_session
            lock_session()
        except Exception as e:
            print(f"[starlight-cc] lock failed: {e}", flush=True)

    # -- power profile -------------------------------------------------------
    def _pp_icon(self) -> str:
        pp = self._pp
        if pp is None:
            return "speed"
        profile = str(getattr(pp, "active_profile", "") or "").lower()
        if "power" in profile:
            return "eco"
        if "performance" in profile:
            return "speed"
        return "balance"

    def _pp_tooltip(self) -> str:
        pp = self._pp
        if pp is None:
            return "Power profile"
        return f"Power profile: {pp.active_profile} (click to change)"

    def _cycle_profile(self):
        pp = getattr(self, "_pp", None)
        if pp is None:
            return
        profiles = list(pp.profiles or [])
        if not profiles:
            return
        idx = profiles.index(pp.active_profile) if pp.active_profile in profiles else 0
        nxt = profiles[(idx + 1) % len(profiles)]
        try:
            pp.active_profile = nxt
        except Exception as e:
            print(f"[starlight-cc] power profile failed: {e}", flush=True)
            return
        self._set_tile_icon(self._pp_tile, self._pp_icon())
        if self._pp_tile is not None:
            try:
                self._pp_tile.set_tooltip_text(self._pp_tooltip())
            except Exception:
                pass
