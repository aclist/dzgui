import gi

from typing import Self, Sequence, TYPE_CHECKING

from dzgui.const.enum import NotebookPage
from dzgui.const.icons import (
    ICON_ERROR,
    ICON_WARNING,
)
from dzgui.util.css import add_class
from dzgui.util.keys import is_ctrl_mask
from dzgui.util.localize import number
from dzgui.strings.server_mods import checkmark
from dzgui.strings import preconnect
from dzgui.views.dialogs.generic import DebugDialog
from dzgui.views.components.frame import HeadingFrame
from dzgui.views.components.box import VBox
from dzgui.views.pages.offline import FolderHBox, FolderError
from dzgui.views.trees.tree_server_mods import ServerModTreeView

gi.require_version("Gtk", "3.0")
from gi.repository import Gdk, Gtk

if TYPE_CHECKING:
    from dzgui.managers.connection import Prerequisites
    from dzgui.controllers.mc import Controller
    from dzgui.controllers.emitter import Emitter
    from dzgui.model.model_factory import FastInsertListStore


class Placeholder(Gtk.Label):
    def __init__(self, text: str) -> None:
        super().__init__(
            label=text,
            halign=Gtk.Align.START,
            valign=Gtk.Align.START,
            margin_start=10,
            margin_bottom=5,
        )


class PassFrame(VBox):
    def __init__(self) -> None:
        super().__init__(spacing=10)
        self.set_margin_start(10)
        self.set_margin_bottom(10)

        self.enabled = False

        self.label = Gtk.Label(
            label=preconnect.placeholder_password, halign=Gtk.Align.START
        )
        self.entry = Gtk.Entry(
            halign=Gtk.Align.START, hexpand=True, width_chars=50, max_length=128
        )
        self.add(self.label)
        self.add(self.entry)

    def get_entry(self) -> Gtk.Entry:
        return self.entry

    def get_password(self) -> str:
        return self.entry.get_text()

    def enable(self) -> None:
        self.enabled = True
        self.entry.set_text("")
        self.entry.grab_focus()
        self.show()

    def disable(self) -> None:
        self.enabled = False
        self.entry.set_text("")
        self.hide()


class MaskedTree(Gtk.TreeView):
    def __init__(self, icon: str) -> None:
        super().__init__(headers_visible=False, can_focus=False)

        self.icon = icon
        self.store = Gtk.ListStore(str, str)
        self.set_model(self.store)
        self.get_selection().set_mode(Gtk.SelectionMode.NONE)

        icon_renderer = Gtk.CellRendererPixbuf()
        # NOTE: adjust vertical offset between columns
        icon_renderer.set_property("yalign", 0.6)
        icon_column = Gtk.TreeViewColumn("", icon_renderer)
        icon_column.add_attribute(icon_renderer, "icon-name", 0)
        icon_column.set_fixed_width(50)

        text_renderer = Gtk.CellRendererText()
        text_column = Gtk.TreeViewColumn("", text_renderer, text=1)

        self.append_column(icon_column)
        self.append_column(text_column)
        add_class(self, "masked-tree")

    def append(self, item: Sequence[str]) -> None:
        if len(item) > 1:
            raise ValueError("This method only accepts one item")
        self.store.append([self.icon, item])

    def extend(self, items: list[str]) -> None:
        self.store.clear()
        for item in items:
            self.store.append([self.icon, item])


class PreConnectionAssistant(Gtk.Box):
    def __init__(self, controller: "Controller") -> None:
        super().__init__(orientation=Gtk.Orientation.VERTICAL)

        self.controller = controller
        self.controller.register_widget("preconnect", self)

        self.button_initial_state: tuple[bool, str]
        self.prereqs: "Prerequisites"
        self.back = Gtk.Button(
            label=preconnect.back, halign=Gtk.Align.START, hexpand=True
        )
        self.ok = Gtk.Button(label=preconnect.update_mods, halign=Gtk.Align.END)
        self.connect_last = Gtk.Button(
            label=preconnect.connect_last,
            halign=Gtk.Align.END,
            tooltip_text=preconnect.connect_last_tooltip,
        )

        self.button_box = Gtk.Box(
            orientation=Gtk.Orientation.VERTICAL,
            valign=Gtk.Align.END,
            vexpand=True,
            spacing=5,
        )
        box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=5)

        # NOTE: -d flag
        if self.controller.get_prefs().is_debug:
            debug = Gtk.Button(label=preconnect.debug, halign=Gtk.Align.START)
            debug.connect("clicked", self._on_debug_clicked)
            box.add(debug)
        for button in self.back, self.connect_last, self.ok:
            box.add(button)
        self.button_box.add(box)

        self.back.connect("clicked", self._on_back_clicked)
        self.connect_last.connect("clicked", self._on_connect_last_clicked)
        self.ok.connect("clicked", self._on_ok_clicked)

        self.title = Gtk.Label(label="")
        add_class(self.title, "preconnect-heading")

        self.tree = ServerModTreeView(self.controller)
        self.mod_count = Gtk.Label(
            label="",
            halign=Gtk.Align.START,
            margin_start=10,
            margin_top=10,
            margin_bottom=10,
        )
        self.progress_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=15)
        self.progress_box.add(self.mod_count)

        self.scrolled = Gtk.ScrolledWindow(margin_end=10)
        self.scrolled.add(self.tree)
        self.scrolled.set_size_request(600, 400)

        self.tree_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)

        self.custom_mods_hbox = FolderHBox(
            self.controller,
            preconnect.button_custom_mods,
            preconnect.button_custom_mods_tooltip,
            offline_mods=False,
        )
        self.custom_mods_hbox.set_margin_bottom(5)
        self.custom_mods_hbox.get_button().connect(
            "clicked", self._on_custom_button_clicked
        )

        self.tree_box.add(self.custom_mods_hbox)

        self.tree_box.add(self.scrolled)
        self.tree_box.add(self.progress_box)

        self.mods_placeholder = Placeholder(preconnect.placeholder_no_mods)
        self.tree_box.add(self.mods_placeholder)

        self.tree_frame = HeadingFrame.new_with_widget_and_label(
            self.tree_box, preconnect.mods
        )

        # TODO: abstract into components
        self.warning_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        self.warning_tree = MaskedTree(ICON_WARNING)
        self.warning_placeholder = Placeholder(preconnect.placeholder_no_warnings)
        self.warning_box.add(self.warning_tree)
        self.warning_box.add(self.warning_placeholder)
        self.warning_frame = HeadingFrame.new_with_widget_and_label(
            self.warning_box, preconnect.warnings
        )

        self.error_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        self.error_tree = MaskedTree(ICON_ERROR)
        self.error_placeholder = Placeholder(preconnect.no_errors)
        self.error_box.add(self.error_tree)
        self.error_box.add(self.error_placeholder)
        self.error_frame = HeadingFrame.new_with_widget_and_label(
            self.error_box, preconnect.errors
        )

        self.password = PassFrame()
        self.pass_frame = HeadingFrame.new_with_widget_and_label(
            self.password, "Password"
        )
        self.pass_frame.hide()

        self.box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        self.box.add(self.title)
        self.box.add(self.tree_frame)
        self.box.add(self.warning_frame)
        self.box.add(self.error_frame)
        self.box.add(self.pass_frame)

        self.scrolled_box = Gtk.ScrolledWindow(
            vexpand=True, propagate_natural_height=True
        )
        self.scrolled_box.add(self.box)
        self.add(self.scrolled_box)
        self.add(self.button_box)

        emitter = self.controller.get_emitter()
        emitter.connect("all_mods_synched", self._on_mods_synched)
        emitter.connect("custom-mods-unloaded", self._on_custom_mods_unloaded)
        emitter.connect("custom-mods-loaded", self._on_custom_mods_loaded)
        self.connect("key-press-event", self._on_keypress)
        self.connect("map", self._on_map)
        self.connect("unmap", self._on_unmap)

    def _on_custom_button_clicked(self, button: Gtk.Button) -> None:
        from dzgui.managers.offline import OfflineManager

        callback = self.custom_mods_hbox.start_spinner
        OfflineManager(self.controller).find_custom_mods(callback, preconnect=True)

    def _on_custom_mods_unloaded(self, emitter: "Emitter", widget: FolderHBox) -> None:
        self.revert_page_state()

    def revert_page_state(self) -> None:
        self.custom_mods_hbox.unset()
        for el in self.scrolled, self.mod_count:
            el.set_sensitive(True)
        state, label = self.button_initial_state
        self.ok.set_label(label)
        for b in self.connect_last, self.ok:
            b.set_sensitive(state)

    def set_page_state_custom(self) -> None:
        self.ok.set_label(preconnect.connect)
        for el in self.scrolled, self.mod_count:
            el.set_sensitive(False)
        # NOTE: conditions which necessarily block progress even when sideloading mods
        # mod version mismatches and out of sync mods are permissible here
        if (
            self.prereqs.steam_proc.is_running is False
            or self.prereqs.binary_missing
            or self.prereqs.local_version != self.prereqs.remote_version
        ):
            return
        for b in self.connect_last, self.ok:
            b.set_sensitive(True)

    def _on_custom_mods_loaded(
        self,
        emitter: "Emitter",
        store: "FastInsertListStore",
        folder: str,
    ) -> None:
        self.custom_mods_hbox.stop_spinner()
        if len(store) == 0:
            self.custom_mods_hbox.present_error(FolderError.NO_VALID_MODS, folder)
            self.revert_page_state()
        else:
            self.custom_mods_hbox.set_folder(folder)
            self.set_page_state_custom()
            self.password.get_entry().grab_focus()

    def _on_mods_synched(self, emitter: "Emitter") -> None:
        self.tree.mark_mods_synched()

    def _on_unmap(self, widget: Self) -> None:
        self.custom_mods_hbox.unset()

    def _on_map(self, widget: Self) -> None:
        widgets = (
            self.tree_frame,
            self.progress_box,
            self.error_placeholder,
            self.warning_placeholder,
            self.scrolled,
            self.mod_count,
        )
        for child in widgets:
            child.set_visible(True)
        for el in self.scrolled, self.mod_count, self.connect_last, self.ok:
            el.set_sensitive(True)
        self.ok.set_label(preconnect.update_mods)
        self.button_initial_state = (self.ok.is_sensitive(), self.ok.get_label())

    def _on_keypress(self, widget: Self, event: Gdk.EventKey) -> None:
        if event.keyval == Gdk.KEY_Escape:
            self.back.emit("clicked")
        if is_ctrl_mask(event):
            if event.keyval == Gdk.KEY_u:
                self.ok.emit("clicked")

    def _on_connect_last_clicked(self, button: Gtk.Button) -> None:
        mods_folder = self.custom_mods_hbox.get_folder()
        self.controller.update_and_load_to_menu(
            self.password.get_password(), mods_folder
        )

    def _on_debug_clicked(self, button: Gtk.Button) -> None:
        custom_folder = self.custom_mods_hbox.get_folder()
        args = self.controller.get_debug_args(custom_folder)
        d = DebugDialog(self.controller, args)
        d.show_all()
        d.run()  # type: ignore[no-untyped-call]

    def _on_ok_clicked(self, button: Gtk.Button) -> None:
        mods_folder = self.custom_mods_hbox.get_folder()
        self.controller.update_and_connect(self.password.get_password(), mods_folder)

    def _on_back_clicked(self, button: Gtk.Button) -> None:
        self.controller.open_page(NotebookPage.SERVERS)

    def _process_warnings(self, prereqs: "Prerequisites") -> None:
        warnings: list[str] = []
        errors: list[str] = []

        self.prereqs = prereqs

        resync_msg = preconnect.resync.format(prereqs.build)

        """Errors"""
        if len(prereqs.invalid_mods) > 0:
            pairs = [": ".join(sub) for sub in prereqs.invalid_mods]
            lines = "\n".join(pairs)
            msg = preconnect.invalid_mods.format(lines)
            errors.append(msg)
        if prereqs.binary_missing:
            msg = preconnect.version_missing.format(prereqs.build)
            msg += f"\n{resync_msg}"
            errors.append(msg)
        elif prereqs.local_version != prereqs.remote_version:
            msg = preconnect.version_mismatch.format(
                prereqs.local_version, prereqs.remote_version
            )
            msg += f"\n{resync_msg}"
            errors.append(msg)
        if prereqs.required_space > prereqs.available_space:
            required_pretty = number(prereqs.required_space)
            available_pretty = number(prereqs.available_space)
            msg = preconnect.not_enough_space.format(required_pretty, available_pretty)
            errors.append(msg)
        if len(prereqs.mods) > 0 and prereqs.game_mode:
            errors.append(preconnect.use_desktop_mode)

        if prereqs.steam_proc.is_running is False:
            client = prereqs.steam_proc.name
            msg = preconnect.steam_not_running.format(client)
            errors.append(msg)

        """Warnings"""
        if prereqs.passworded:
            self.pass_frame.show()
            self.password.enable()
        else:
            self.pass_frame.hide()
            self.password.disable()
        if prereqs.dayz_running is True:
            warnings.append(preconnect.dayz_running)
        if len(prereqs.mods) > 0 and prereqs.download_paused:
            warnings.append(preconnect.downloads_paused)

        allows_dl, running_app = prereqs.allows_downloads
        if len(prereqs.mods) > 0 and allows_dl is False:
            msg = preconnect.running_app.format(running_app)
            warnings.append(msg)

        self.add_warnings(warnings)
        self.add_errors(errors)

        if len(warnings) > 0:
            self.warning_placeholder.set_visible(False)
        if len(errors) > 0:
            self.error_placeholder.set_visible(False)
            self.connect_last.set_sensitive(False)
            self.ok.set_sensitive(False)

    def _hide_mod_area(self) -> None:
        self.scrolled.set_visible(False)
        self.progress_box.set_visible(False)
        self.custom_mods_hbox.set_visible(False)
        self.mods_placeholder.set_visible(True)

    def _show_mod_area(self) -> None:
        self.scrolled.set_visible(True)
        self.progress_box.set_visible(True)
        self.custom_mods_hbox.set_visible(True)
        self.mods_placeholder.set_visible(False)

    def populate(self, prereqs: "Prerequisites") -> None:
        mods = prereqs.mods
        self.tree.populate(mods)
        total_mods = len(mods)

        name = prereqs.name
        self.title.set_text(name)

        if total_mods < 1:
            self._hide_mod_area()
        else:
            self._show_mod_area()
            msg = preconnect.up_to_date
            self.mod_count.set_text(msg)

        if prereqs.required_space != 0:
            pretty = number(prereqs.required_space)
            suffix = preconnect.required_space.format(pretty)
            prefix = preconnect.total_mods
            self.mod_count.set_text(f"{prefix}{str(total_mods)}.{suffix}")
        else:
            self.ok.set_label(preconnect.connect)

        if prereqs.is_last_server:
            self.connect_last.show()
        else:
            self.connect_last.hide()

        self._process_warnings(prereqs)
        if self.password.enabled:
            return

        self.tree.grab_focus()
        self.button_initial_state = (self.ok.is_sensitive(), self.ok.get_label())

    def mark_finished(self) -> None:
        self.mod_count.set_label(preconnect.all_updated)
        model = self.tree.get_model()
        if model is None:
            return
        for row in model:
            row[2] = checkmark

    def add_errors(self, errors: list[str]) -> None:
        self.error_tree.extend(errors)

    def add_warnings(self, warnings: list[str]) -> None:
        self.warning_tree.extend(warnings)
