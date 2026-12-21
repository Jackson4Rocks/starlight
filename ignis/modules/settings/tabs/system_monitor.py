"""Starlight Settings — System Monitor tab.

Live system-resource cards (CPU / RAM / GPU / Disk) plus a Credits section.
Reads real statistics from /proc, /sys and vendor tools (no psutil, no fake
readings). Updates roughly every 2 seconds on the GTK main loop so the UI
never blocks.
"""

import glob
import os
import shutil
import subprocess
import time

from gi.repository import GLib
from ignis import widgets
from ..widgets import CategoryLabel

UPDATE_INTERVAL = 2  # seconds

_BRANDING = os.path.join(
    os.path.dirname(
        os.path.dirname(
            os.path.dirname(
                os.path.dirname(os.path.abspath(__file__))))), "branding")

_USER_PIC = os.path.join(_BRANDING, "gitpfp.jpg")
_DEBUGGYO_PIC = os.path.join(_BRANDING, "debuggyo.jpg")
_GITHUB_ICON = os.path.join(_BRANDING, "github-octocat.png")

_CPU_LAST = None


def _read_stats() -> dict:
    """Read CPU%, RAM%, and disk% directly from /proc and shutil."""
    data = {"cpu": None, "ram": None, "disk": None}
    try:
        with open("/proc/stat") as f:
            parts = f.readline().split()
        values = [int(v) for v in parts[1:]]
        total = sum(values)
        idle = values[3] + (values[4] if len(values) > 4 else 0)
        global _CPU_LAST
        if _CPU_LAST is not None:
            dt = total - _CPU_LAST[0]
            di = idle - _CPU_LAST[1]
            if dt > 0:
                data["cpu"] = max(0.0, min(100.0, (1 - di / dt) * 100))
        _CPU_LAST = (total, idle)
    except (OSError, ValueError, IndexError):
        pass
    try:
        mem_total = mem_avail = 0
        with open("/proc/meminfo") as f:
            for line in f:
                if line.startswith("MemTotal:"):
                    mem_total = int(line.split()[1])
                elif line.startswith("MemAvailable:"):
                    mem_avail = int(line.split()[1])
        if mem_total:
            data["ram"] = (1 - mem_avail / mem_total) * 100
    except (OSError, ValueError, IndexError):
        pass
    try:
        du = shutil.disk_usage("/")
        data["disk"] = (du.used / du.total) * 100
    except OSError:
        pass
    return data


_GPU_CACHE = {"value": None, "ts": 0.0}


def _gpu_info():
    """Return (util_percent, vram_used_mib, vram_total_mib, model) or None."""
    now = time.time()
    if _GPU_CACHE["value"] is not None and now - _GPU_CACHE["ts"] < 5.0:
        return _GPU_CACHE["value"]

    result = None

    if shutil.which("nvidia-smi"):
        try:
            out = subprocess.check_output(
                [
                    "nvidia-smi",
                    "--query-gpu=name,utilization.gpu,memory.used,memory.total",
                    "--format=csv,noheader,nounits",
                ],
                timeout=3,
            ).decode().strip()
            if out:
                line = out.splitlines()[0]
                parts = [p.strip() for p in line.split(",")]
                if len(parts) >= 4:
                    result = (
                        float(parts[1]),
                        int(parts[2]),
                        int(parts[3]),
                        parts[0],
                    )
        except (subprocess.SubprocessError, OSError, ValueError, IndexError):
            result = None

    if result is None:
        try:
            cards = glob.glob("/sys/class/drm/card*/device/")
            if cards:
                model = "GPU"
                vram_used = vram_total = None
                util = None
                for path in cards:
                    modalias = os.path.join(path, "modalias")
                    if os.path.exists(modalias):
                        try:
                            with open(modalias) as f:
                                model = f.read().strip() or model
                        except OSError:
                            pass
                        break
                busy_path = os.path.join(cards[0], "gpu_busy_percent")
                if os.path.exists(busy_path):
                    try:
                        with open(busy_path) as f:
                            util = float(f.read().strip())
                    except (OSError, ValueError):
                        pass
                result = (util, vram_used, vram_total, model)
        except (OSError, ValueError):
            result = None

    _GPU_CACHE["value"] = result
    _GPU_CACHE["ts"] = now
    return result


def _format_vram(mib):
    if mib is None:
        return "—"
    gib = mib / 1024
    return f"{gib:.1f} GiB" if gib >= 1 else f"{mib} MiB"


class ResourceCard(widgets.Box):
    """A single rounded system-monitor card with icon, value, detail and bar."""

    def __init__(self, icon, title, fetch_value, unit="%",
                 model=None, bar_max=100.0):
        self._fetch_value = fetch_value
        self._unit = unit
        self._bar_max = bar_max
        self._model = model

        self.value_label = widgets.Label(
            label=f"—{unit}", css_classes=["sysmon-value"], halign="start",
            hexpand=True,
        )
        self.detail_label = widgets.Label(
            label="Unavailable", css_classes=["sysmon-detail"], halign="start",
            hexpand=True, ellipsize="end",
        )
        self.model_label = widgets.Label(
            label=model or "—", css_classes=["sysmon-model"], halign="start",
            hexpand=True, ellipsize="end",
        ) if model else None
        self.scale = widgets.Scale(
            min=0, max=bar_max, value=0, step=1.0, draw_value=False,
            halign="fill", hexpand=True, valign="center",
            css_classes=["sysmon-progress"],
        )

        super().__init__(
            vertical=True, spacing=6, hexpand=True, halign="fill",
            css_classes=["sysmon-card"],
            child=[
                widgets.Box(
                    vertical=False, spacing=8, hexpand=True, halign="fill",
                    valign="center", child=[
                        widgets.Label(
                            label=icon, css_classes=["sysmon-icon"],
                            halign="start", valign="center",
                        ),
                        widgets.Box(
                            vertical=True, spacing=1, hexpand=True, halign="fill",
                            valign="center", child=[
                                widgets.Label(
                                    label=title, css_classes=["sysmon-title"],
                                    halign="start", hexpand=True,
                                ),
                                self.value_label,
                                self.detail_label,
                            ] + ([self.model_label] if self.model_label else []),
                        ),
                    ],
                ),
                widgets.Separator(),
                widgets.Box(
                    vertical=False, spacing=0, hexpand=True, halign="fill",
                    valign="center", css_classes=["sysmon-progress-bar"],
                    child=[self.scale],
                ),
            ],
        )

    def update(self):
        try:
            value, detail = self._fetch_value()
        except Exception:
            value, detail = None, "Unavailable"

        if value is None:
            self.value_label.set_label(f"—{self._unit}")
            self.detail_label.set_label("Unavailable")
            self.scale.set_value(0)
        else:
            self.value_label.set_label(f"{value:.0f}{self._unit}")
            self.detail_label.set_label(detail)
            try:
                self.scale.set_value(min(max(float(value), 0), self._bar_max))
            except Exception:
                pass


def _cpu_model() -> str:
    try:
        with open("/proc/cpuinfo") as f:
            for line in f:
                if line.startswith("model name"):
                    return line.split(":", 1)[1].strip()
    except (OSError, IndexError):
        pass
    return "CPU"


def _cpu_fetch():
    stats = _read_stats()
    cpu = stats.get("cpu")
    if cpu is None:
        return None, "Unavailable"
    return cpu, _cpu_model()


def _ram_fetch():
    stats = _read_stats()
    ram = stats.get("ram")
    if ram is None:
        return None, "Unavailable"
    try:
        mem_total = mem_avail = 0
        with open("/proc/meminfo") as f:
            for line in f:
                if line.startswith("MemTotal:"):
                    mem_total = int(line.split()[1])
                elif line.startswith("MemAvailable:"):
                    mem_avail = int(line.split()[1])
        if mem_total:
            used = (mem_total - mem_avail) / 1024 / 1024
            total = mem_total / 1024 / 1024
            return ram, f"{used:.1f} / {total:.1f} GiB"
    except (OSError, ValueError):
        pass
    return ram, f"{ram:.0f}%"


def _gpu_fetch():
    info = _gpu_info()
    if info is None:
        return None, "Unavailable"
    util, vram_used, vram_total, model = info
    if util is None:
        return None, model
    detail = model
    if vram_used is not None and vram_total is not None:
        detail = f"{model} · {_format_vram(vram_used)} / {_format_vram(vram_total)}"
    return util, detail


def _disk_fetch():
    stats = _read_stats()
    disk = stats.get("disk")
    if disk is None:
        return None, "Unavailable"
    try:
        du = shutil.disk_usage("/")
        used = du.used / 1024 / 1024 / 1024
        total = du.total / 1024 / 1024 / 1024
        return disk, f"{used:.1f} / {total:.1f} GiB"
    except OSError:
        pass
    return disk, f"{disk:.0f}%"


def _pic(path, size=28):
    """Return a Picture widget for the given image path, or None if missing."""
    if path and os.path.exists(path):
        return widgets.Picture(
            image=path,
            content_fit="cover",
            height=size,
            width=size,
            halign="center", valign="center",
            css_classes=["credits-pic"],
        )
    return None


def _credits_row(role, name, url, pic_path):
    """A contributor row: role | profile pic | name | GitHub Profile button."""
    gh_pic = widgets.Picture(
        image=_GITHUB_ICON,
        content_fit="cover",
        height=16,
        width=16,
        halign="center", valign="center",
    ) if os.path.exists(_GITHUB_ICON) else None
    gh_label = widgets.Label(label="GitHub Profile", css_classes=["m3-button-label"])
    btn_child = widgets.Box(
        vertical=False, spacing=4, halign="center", valign="center",
        child=[w for w in [gh_pic, gh_label] if w is not None],
    )
    btn = widgets.Button(
        child=btn_child,
        css_classes=["credits-github-btn", "m3-button", "tonal", "xs", "round"],
        on_click=lambda *_: GLib.spawn_command_line_async(f"xdg-open {url}"),
        tooltip_text=f"Open {name}'s GitHub profile",
        halign="end", valign="center",
    )
    profile_pic = _pic(pic_path)
    return widgets.Box(
        vertical=False, spacing=10, hexpand=True, halign="fill",
        valign="center", css_classes=["credits-row"],
        child=[
            widgets.Label(label=role, css_classes=["credits-role"],
                          halign="start"),
            profile_pic,
            widgets.Label(label=name, css_classes=["credits-name"],
                          halign="start", hexpand=True, ellipsize="end"),
            btn,
        ],
    )


class SystemMonitorCards(widgets.Box):
    """The four live resource cards (CPU / RAM / GPU / Disk), no outer heading."""

    def __init__(self):
        self._cards = [
            ResourceCard(
                icon="computer", title="CPU",
                fetch_value=_cpu_fetch, unit="%",
                model="CPU",
            ),
            ResourceCard(
                icon="memory", title="RAM",
                fetch_value=_ram_fetch, unit="%",
            ),
            ResourceCard(
                icon="monitor", title="GPU",
                fetch_value=_gpu_fetch, unit="%",
            ),
            ResourceCard(
                icon="storage", title="Disk",
                fetch_value=_disk_fetch, unit="%",
            ),
        ]
        super().__init__(
            vertical=False, spacing=12, hexpand=True, halign="fill",
            valign="start", css_classes=["sysmon-cards"], child=self._cards,
        )

        self.update()
        GLib.timeout_add_seconds(
            UPDATE_INTERVAL, lambda: (self.update(), True)[1])

    def update(self):
        for card in self._cards:
            card.update()


class CreditsSection(widgets.Box):
    """Contributor rows: Project Maintainer + Special Thanks with GitHub buttons."""

    def __init__(self):
        super().__init__(
            vertical=True, spacing=6, hexpand=True, halign="fill",
            css_classes=["credits-section"],
            child=[
                CategoryLabel("Credits", icon="people"),
                _credits_row(
                    "Project Maintainer", "Leon Sony (Jackson4Rocks)",
                    "https://github.com/Jackson4Rocks", _USER_PIC,
                ),
                widgets.Separator(),
                _credits_row(
                    "Special Thanks — Exo Shell", "debuggyo",
                    "https://github.com/debuggyo", _DEBUGGYO_PIC,
                ),
            ],
        )


class SystemMonitorTab(widgets.Box):
    def __init__(self):
        cards = SystemMonitorCards()
        credits = CreditsSection()

        super().__init__(
            css_classes=["settings-body"], vertical=True, spacing=8,
            hexpand=False, halign="center", width_request=800, child=[
                CategoryLabel("System Monitor", icon="memory"),
                cards,
                widgets.Separator(),
                credits,
            ],
        )

        self._cards = cards

    def _update(self):
        self._cards.update()
