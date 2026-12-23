from ignis import widgets
from modules.m3components import Button, NavigationRail
from .tabs import (
    QuickTab,
    AppearanceTab,
    InterfaceTab,
    NetworkTab,
    BluetoothTab,
    AboutTab,
    ServicesTab,
    MiscTab,
    KeyboardTab,
)
from ignis.app import IgnisApp


class Settings(widgets.RegularWindow):
    def __init__(self):
        self.reload_button = Button.button(
            icon="restart_alt",
            type="tonal",
            size="s",
            visible=True,
            shape="round",
            on_click=lambda x: IgnisApp.get_initialized().reload(),
            css_classes=["settings-reload-btn"],
            tooltip_text="Reload Starlight",
        )

        self.content_scroll = widgets.Scroll(
            hexpand=True,
            vexpand=True,
            halign="fill",
            valign="fill",
            child=QuickTab(),
        )

        self.tabs = {
            "quick": ("bolt", "Quick"),
            "appearance": ("palette", "Appearance"),
            "interface": ("tune", "Interface"),
            "services": ("api", "Services"),
            "network": ("network_wifi", "Network"),
            "bluetooth": ("bluetooth", "Bluetooth"),
            "keyboard": ("keyboard", "Keyboard"),
            "misc": ("more_horiz", "Misc"),
            "about": ("info", "System"),
        }

        rail = NavigationRail(self.tabs, on_select=self.switch_tab, default="quick")
        rail.set_valign("start")

        rail_scroll = widgets.Scroll(
            hscrollbar_policy="never",
            vscrollbar_policy="automatic",
            vexpand=True,
            hexpand=False,
            child=rail,
        )

        super().__init__(
            css_classes=["settings-window"],
            default_width=1120,
            default_height=700,
            hide_on_close=True,
            visible=False,
            title="Starlight Settings",
            namespace="Settings",
            child=widgets.Box(
                vertical=True,
                vexpand=True,
                hexpand=True,
                valign="fill",
                child=[
                    widgets.Box(
                        css_classes=["header-bar"],
                        spacing=5,
                        hexpand=True,
                        child=[
                            widgets.Label(
                                label="settings", css_classes=["header-title-icon"]
                            ),
                            widgets.Label(
                                label="Starlight Settings", css_classes=["header-title"], hexpand=True, halign="start"
                            ),
                            self.reload_button,
                        ],
                    ),
                    widgets.Box(
                        vexpand=True,
                        hexpand=True,
                        child=[
                            rail_scroll,
                            self.content_scroll,
                        ],
                    ),
                ],
            ),
        )

    def switch_tab(self, key):
        if key == "quick":
            self.content_scroll.set_child(QuickTab())
        elif key == "appearance":
            self.content_scroll.set_child(AppearanceTab())
        elif key == "misc":
            self.content_scroll.set_child(MiscTab())
        elif key == "interface":
            self.content_scroll.set_child(InterfaceTab())
        elif key == "services":
            self.content_scroll.set_child(ServicesTab())
        elif key == "network":
            self.content_scroll.set_child(NetworkTab())
        elif key == "bluetooth":
            self.content_scroll.set_child(BluetoothTab())
        elif key == "keyboard":
            self.content_scroll.set_child(KeyboardTab())
        elif key == "about":
            self.content_scroll.set_child(AboutTab())
