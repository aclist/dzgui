import logging
import os

from pathlib import Path
from typing import Literal, TYPE_CHECKING

from dzgui.const.constants import (
    APP_NAME,
)
from dzgui.const.enum import ServerTab
from dzgui.managers.update import UpdateManager
from dzgui.strings.buttons import update_button, version_notifier, version_tooltip
from dzgui.util.clip import copy_clipboard
from dzgui.util.file import is_writeable
from dzgui.views.components.buttonbox import ButtonBox
from dzgui.views.components.filter_panel import FilterPanel
from dzgui.views.components.mod_panel import ModSelectionPanel
from dzgui.views.components.buttons import IconTextButton, RefreshButton, KeysButton

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import Gtk, Gdk, GLib

if TYPE_CHECKING:
    from dzgui.controllers.mc import Controller
    from dzgui.controllers.emitter import Emitter
    from dzgui.views.trees.tree_servers import ServerTreeView

logger = logging.getLogger(APP_NAME)


class RightPanel(Gtk.Box):
    def __init__(self, controller: "Controller"):
        super().__init__(spacing=6, orientation=Gtk.Orientation.VERTICAL)

        self.controller = controller
        self.controller.register_widget("right_panel", self)

        emitter = controller.get_emitter()
        emitter.connect("servers_loaded", self._on_servers_loaded)
        emitter.connect("server_page_changed", self._on_server_page_changed)
        emitter.connect("lan_page_initialized", self._on_lan_page_init)
        emitter.connect("lan_servers_timed_out", self._on_lan_timeout)

        self.button_vbox = ButtonBox(controller)
        self.filters_vbox = FilterPanel(controller)

        self.sel_panel = ModSelectionPanel(controller)

        self.refresh_button = RefreshButton(controller)
        self.refresh_button.toggle_sensitivity(False)
        self.keys = KeysButton(controller)

        self.copying = False

        prefs = self.controller.get_prefs()
        version = prefs.version
        update = prefs.latest_release

        self.version_label = Gtk.Label(
            label=version,
            hexpand=True,
            vexpand=True,
            halign=Gtk.Align.END,
            valign=Gtk.Align.END,
            tooltip_text=version_tooltip,
        )
        eb = Gtk.EventBox(halign=Gtk.Align.END, valign=Gtk.Align.END)
        eb.add(self.version_label)
        eb.connect("button-press-event", self._on_version_clicked)

        for el in self.button_vbox, self.keys, self.filters_vbox, self.refresh_button:
            self.pack_start(el, expand=False, fill=True, padding=0)

        self.pack_start(self.sel_panel, expand=False, fill=False, padding=0)

        self.update_button = IconTextButton(
            "dialog-information-symbolic", label=update_button
        )

        self.gutter_box = Gtk.Box(
            orientation=Gtk.Orientation.HORIZONTAL,
            halign=Gtk.Align.END,
            valign=Gtk.Align.END,
            spacing=10,
        )
        exe_path = os.getenv("PYAPP")
        if exe_path and update is not None:
            if is_writeable(Path(exe_path)) is True:
                self.update_button.set_halign(Gtk.Align.END)
                self.gutter_box.add(self.update_button)
                self.update_button.connect(
                    "clicked", self._on_update_button_clicked, exe_path, update
                )
        self.gutter_box.add(eb)
        self.pack_start(self.gutter_box, expand=False, fill=True, padding=0)

    def _on_lan_timeout(self, emitter: "Emitter") -> None:
        self.filters_vbox.toggle_sensitivity(False)
        self.refresh_button.toggle_sensitivity(False)

    def _on_update_button_clicked(
        self, button: Gtk.Button, exe_path: str, url: str
    ) -> None:
        UpdateManager(self.controller).update_version(exe_path, url)

    def _on_server_page_changed(
        self, emitter: "Emitter", page: "ServerTreeView"
    ) -> None:
        """Initially set filter area to disabled"""
        self.filters_vbox.toggle_sensitivity(page.loaded)
        self.refresh_button.toggle_sensitivity(page.loaded)

    def _on_lan_page_init(self, emitter: "Emitter") -> None:
        self.filters_vbox.set_sensitive(False)

    def _on_servers_loaded(self, emitter: "Emitter", context: "ServerTab") -> None:
        # TODO: similar logic on notebook page change
        # TODO: wipe maps store when changing tabs if model is None
        state = self.controller.has_server_model()
        self.filters_vbox.toggle_sensitivity(state)
        self.refresh_button.toggle_sensitivity(state)

    def _on_version_clicked(self, widget: Gtk.EventBox, event: Gdk.EventButton) -> None:
        def revert() -> Literal[False]:
            self.copying = False
            self.version_label.set_text(version)
            return False

        if self.copying:
            return
        self.copying = True
        version = self.version_label.get_text()
        self.version_label.set_text(version_notifier)
        copy_clipboard(version)
        GLib.timeout_add_seconds(1, revert)
