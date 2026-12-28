from __future__ import annotations

from . import __version__
from .gtk_runtime import Gtk, Pango
from .ui_editor_widgets import EditorWidgetsMixin


class TimingPage(Gtk.Box):
    def __init__(self, controller) -> None:
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        self.controller = controller
        self._loading = False
        self.set_margin_top(24)
        self.set_margin_bottom(24)
        self.set_margin_start(24)
        self.set_margin_end(24)

        title = Gtk.Label(label="Timing")
        title.add_css_class("title-2")
        title.set_xalign(0.0)
        self.append(title)

        intro = Gtk.Label(
            label="Flash length is measured in display frames, not arbitrary milliseconds."
        )
        intro.set_xalign(0.0)
        intro.set_wrap(True)
        intro.add_css_class("dim-label")
        self.append(intro)

        refresh_section = Gtk.Box(
            orientation=Gtk.Orientation.VERTICAL,
            spacing=3,
        )
        refresh_label = Gtk.Label(label="Display refresh")
        refresh_label.add_css_class("dim-label")
        refresh_label.set_xalign(0.0)
        refresh_section.append(refresh_label)

        self.refresh_value = Gtk.Label()
        self.refresh_value.set_xalign(0.0)
        self.refresh_value.set_wrap(True)
        self.refresh_value.set_max_width_chars(80)
        refresh_section.append(self.refresh_value)
        self.append(refresh_section)

        controls = Gtk.Grid(column_spacing=12, row_spacing=4)
        controls.set_column_homogeneous(False)
        controls.set_halign(Gtk.Align.START)
        controls.set_hexpand(False)
        self.append(controls)

        frames_label = Gtk.Label(label="Visible for")
        frames_label.add_css_class("dim-label")
        frames_label.set_xalign(0.0)
        break_label = Gtk.Label(label="Break after flash")
        break_label.add_css_class("dim-label")
        break_label.set_xalign(0.0)
        order_label = Gtk.Label(label="Scene order")
        order_label.add_css_class("dim-label")
        order_label.set_xalign(0.0)
        controls.attach(frames_label, 0, 0, 1, 1)
        controls.attach(break_label, 1, 0, 1, 1)
        controls.attach(order_label, 2, 0, 1, 1)

        self.visible_frames = Gtk.SpinButton.new_with_range(1, 120, 1)
        self.visible_frames.set_width_chars(7)

        self.break_seconds = Gtk.SpinButton.new_with_range(0.1, 3600, 0.1)
        self.break_seconds.set_digits(1)
        self.break_seconds.set_width_chars(8)

        self.break_frames = Gtk.SpinButton.new_with_range(1, 3600, 1)
        self.break_frames.set_width_chars(8)

        self.break_value_stack = Gtk.Stack()
        self.break_value_stack.set_hhomogeneous(True)
        self.break_value_stack.set_vhomogeneous(True)
        self.break_value_stack.set_transition_type(Gtk.StackTransitionType.NONE)
        self.break_value_stack.add_named(self.break_seconds, "seconds")
        self.break_value_stack.add_named(self.break_frames, "frames")

        self.break_unit = Gtk.DropDown.new_from_strings(["Seconds", "Frames"])

        break_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        break_box.append(self.break_value_stack)
        break_box.append(self.break_unit)

        self.selection = Gtk.DropDown.new_from_strings(["Random", "Sequential"])
        controls.attach(self.visible_frames, 0, 1, 1, 1)
        controls.attach(break_box, 1, 1, 1, 1)
        controls.attach(self.selection, 2, 1, 1, 1)

        self.units = Gtk.Label(
            label="Frames are synchronized to the display. Break time is in seconds."
        )
        self.units.add_css_class("dim-label")
        self.units.set_xalign(0.0)
        self.units.set_wrap(True)
        self.units.set_max_width_chars(80)
        self.append(self.units)

        self.hint = Gtk.Label()
        self.hint.set_xalign(0.0)
        self.hint.set_wrap(True)
        self.hint.set_max_width_chars(80)
        self.hint.set_selectable(True)
        self.hint.add_css_class("dim-label")
        self.append(self.hint)

        self.break_seconds.connect("value-changed", self._changed)
        self.break_frames.connect("value-changed", self._changed)
        self.break_unit.connect("notify::selected", self._changed)
        self.visible_frames.connect("value-changed", self._changed)
        self.selection.connect("notify::selected", self._changed)

    def refresh(self) -> None:
        self._loading = True
        cfg = self.controller.config.schedule
        self.break_seconds.set_value(cfg.break_ms / 1000.0)
        self.break_frames.set_value(cfg.break_frames)
        unit = "frames" if cfg.break_unit == "frames" else "seconds"
        self.break_unit.set_selected(1 if unit == "frames" else 0)
        self.break_value_stack.set_visible_child_name(unit)
        self.visible_frames.set_value(cfg.visible_frames)
        self.selection.set_selected(0 if cfg.selection == "random" else 1)
        self._loading = False
        self._refresh_summary()

    def _refresh_summary(self) -> None:
        cfg = self.controller.config.schedule
        frame_break = cfg.break_unit == "frames"
        if frame_break:
            self.units.set_label(
                "Visible duration and break are both synchronized to the display frame clock. "
                "The click-through overlay stays mapped and transparent between flashes."
            )
        else:
            self.units.set_label(
                "Frames are synchronized to the display. Break time is in wall-clock seconds."
            )

        monitors = self.controller.overlay.monitors()
        refreshes = [
            (m.connector, m.refresh_hz)
            for m in monitors
            if m.refresh_hz
        ]
        if not refreshes:
            hz = 60.0
            self.refresh_value.set_label("Not detected (60 Hz reference)")
            frame_ms = 1000.0 / hz
            visible_ms = cfg.visible_frames * frame_ms
            if frame_break:
                break_ms = cfg.break_frames * frame_ms
                cycle_ms = visible_ms + break_ms
                rate = 1000.0 / cycle_ms
                self.hint.set_label(
                    f"60 Hz reference: visible {cfg.visible_frames} frame(s) ≈ {visible_ms:.2f} ms · "
                    f"break {cfg.break_frames} frame(s) ≈ {break_ms:.2f} ms · "
                    f"cycle ≈ {cycle_ms:.2f} ms ({rate:.1f} flashes/s)."
                )
            else:
                self.hint.set_label(
                    f"{cfg.visible_frames} frame(s) at 60 Hz ≈ {visible_ms:.1f} ms visible."
                )
            return

        self.refresh_value.set_label(
            ", ".join(
                f"{connector}: {hz:.1f} Hz"
                for connector, hz in refreshes
            )
        )
        lines = []
        for connector, hz in refreshes:
            frame_ms = 1000.0 / hz
            visible_ms = cfg.visible_frames * frame_ms
            if frame_break:
                break_ms = cfg.break_frames * frame_ms
                cycle_ms = visible_ms + break_ms
                rate = 1000.0 / cycle_ms
                lines.append(
                    f"{connector}: visible {cfg.visible_frames} frame(s) ≈ {visible_ms:.2f} ms · "
                    f"break {cfg.break_frames} frame(s) ≈ {break_ms:.2f} ms · "
                    f"cycle ≈ {cycle_ms:.2f} ms ({rate:.1f} flashes/s)."
                )
            else:
                lines.append(
                    f"{connector}: 1 frame ≈ {frame_ms:.2f} ms; "
                    f"{cfg.visible_frames} frame(s) ≈ {visible_ms:.1f} ms."
                )
        self.hint.set_label("\n".join(lines))

    def _changed(self, *_args) -> None:
        if self._loading:
            return
        cfg = self.controller.config.schedule
        cfg.break_unit = (
            "frames"
            if self.break_unit.get_selected() == 1
            else "seconds"
        )
        self.break_value_stack.set_visible_child_name(cfg.break_unit)
        cfg.break_ms = max(
            100,
            round(self.break_seconds.get_value() * 1000),
        )
        cfg.break_frames = max(
            1,
            min(3600, self.break_frames.get_value_as_int()),
        )
        cfg.visible_frames = max(
            1,
            self.visible_frames.get_value_as_int(),
        )
        cfg.selection = (
            "random"
            if self.selection.get_selected() == 0
            else "sequential"
        )
        self.controller.config_changed("timing")
        self._refresh_summary()


class DisplaysPage(Gtk.Box):
    def __init__(self, controller) -> None:
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        self.controller = controller
        self._loading = False
        self.set_margin_top(24)
        self.set_margin_bottom(24)
        self.set_margin_start(24)
        self.set_margin_end(24)

        title = Gtk.Label(label="Displays")
        title.add_css_class("title-2")
        title.set_xalign(0.0)
        self.append(title)

        intro = Gtk.Label(
            label="Choose which connected displays receive the overlay."
        )
        intro.set_xalign(0.0)
        intro.set_wrap(True)
        intro.set_max_width_chars(80)
        intro.add_css_class("dim-label")
        self.append(intro)

        mode_title = Gtk.Label(label="Target displays")
        mode_title.add_css_class("heading")
        mode_title.set_xalign(0.0)
        mode_title.set_margin_top(4)
        self.append(mode_title)

        self.all_radio = Gtk.CheckButton(label="All displays")
        self.selected_radio = Gtk.CheckButton(label="Selected displays")
        self.selected_radio.set_group(self.all_radio)
        self.all_radio.connect("toggled", self._mode_changed)
        self.selected_radio.connect("toggled", self._mode_changed)
        self.append(self.all_radio)
        self.append(self.selected_radio)

        self.monitor_box = Gtk.Box(
            orientation=Gtk.Orientation.VERTICAL,
            spacing=6,
        )
        self.monitor_box.set_margin_start(18)
        self.append(self.monitor_box)

        refresh = Gtk.Button(label="Refresh displays")
        refresh.set_halign(Gtk.Align.START)
        refresh.connect("clicked", lambda *_: self.refresh())
        self.append(refresh)

    def refresh(self) -> None:
        self._loading = True
        cfg = self.controller.config.display
        self.all_radio.set_active(cfg.mode == "all")
        self.selected_radio.set_active(cfg.mode == "selected")

        child = self.monitor_box.get_first_child()
        while child is not None:
            nxt = child.get_next_sibling()
            self.monitor_box.remove(child)
            child = nxt

        for info in self.controller.overlay.monitors():
            refresh = (
                f", {info.refresh_hz:.1f} Hz"
                if info.refresh_hz else ""
            )
            monitor_text = (
                f"{info.connector} — {info.description} — "
                f"{info.width}×{info.height}, scale {info.scale_factor}×"
                f"{refresh}"
            )
            check = Gtk.CheckButton(
                label=EditorWidgetsMixin._short_name(monitor_text, 100)
            )
            check.set_tooltip_text(monitor_text)
            check.connector = info.connector
            check.set_active(info.connector in cfg.connectors)
            check.set_sensitive(cfg.mode == "selected")
            check.connect("toggled", self._connector_changed)
            self.monitor_box.append(check)
        self._loading = False

    def _mode_changed(self, button, *_args) -> None:
        if self._loading or not button.get_active():
            return
        self.controller.config.display.mode = (
            "all" if self.all_radio.get_active() else "selected"
        )
        self.controller.config_changed("display")
        self.refresh()

    def _connector_changed(self, check) -> None:
        if self._loading:
            return
        connector = check.connector
        connectors = self.controller.config.display.connectors
        if check.get_active() and connector not in connectors:
            connectors.append(connector)
        elif not check.get_active() and connector in connectors:
            connectors.remove(connector)
        self.controller.config_changed("display")


class SettingsPage(Gtk.Box):
    def __init__(self, controller) -> None:
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        self.controller = controller
        self._loading = False
        self.set_margin_top(24)
        self.set_margin_bottom(24)
        self.set_margin_start(24)
        self.set_margin_end(24)

        title = Gtk.Label(label="Settings")
        title.add_css_class("title-2")
        title.set_xalign(0.0)
        self.append(title)

        startup_title = Gtk.Label(label="Startup")
        startup_title.add_css_class("heading")
        startup_title.set_xalign(0.0)
        startup_title.set_margin_top(4)
        self.append(startup_title)

        self.start_on_launch = Gtk.CheckButton(
            label="Start flashing automatically when the app launches"
        )
        self.autostart = Gtk.CheckButton(
            label="Launch Subliminal when I log in"
        )
        self.start_on_launch.connect("toggled", self._changed)
        self.autostart.connect("toggled", self._changed)
        self.append(self.start_on_launch)
        self.append(self.autostart)

        self.autostart_hint = Gtk.Label(
            label=(
                "Note: launching on login starts in the background. Enable "
                "'Start flashing automatically' too if you want flashing to begin on login."
            )
        )
        self.autostart_hint.set_wrap(True)
        self.autostart_hint.set_xalign(0.0)
        self.autostart_hint.set_max_width_chars(80)
        self.autostart_hint.add_css_class("warning-banner")
        self.autostart_hint.set_visible(False)
        self.append(self.autostart_hint)

        data_title = Gtk.Label(label="Application")
        data_title.add_css_class("heading")
        data_title.set_xalign(0.0)
        data_title.set_margin_top(8)
        self.append(data_title)

        version_label = Gtk.Label(label=f"Version: {__version__}")
        version_label.set_selectable(True)
        version_label.set_xalign(0.0)
        version_label.add_css_class("dim-label")
        self.append(version_label)

        cfg_text = f"Configuration: {self.controller.store.path}"
        cfg_label = Gtk.Label(label=cfg_text)
        cfg_label.set_selectable(True)
        cfg_label.set_xalign(0.0)
        cfg_label.set_ellipsize(Pango.EllipsizeMode.MIDDLE)
        cfg_label.set_max_width_chars(80)
        cfg_label.set_tooltip_text(cfg_text)
        cfg_label.add_css_class("dim-label")
        self.append(cfg_label)

        export_note = Gtk.Label(
            label=(
                "Import/Export saves the full JSON configuration. "
                "Image paths remain references to files on disk and are not copied."
            )
        )
        export_note.set_wrap(True)
        export_note.set_xalign(0.0)
        export_note.set_max_width_chars(80)
        export_note.add_css_class("dim-label")
        self.append(export_note)

        note = Gtk.Label(
            label=(
                "Closing the window hides it while the scheduler keeps running. "
                "Launch Subliminal again to reopen it, or use Quit to exit."
            )
        )
        note.set_wrap(True)
        note.set_xalign(0.0)
        note.set_max_width_chars(80)
        self.append(note)

    def _update_autostart_hint(self) -> None:
        self.autostart_hint.set_visible(
            self.controller.config.autostart
            and not self.controller.config.start_on_launch
        )

    def refresh(self) -> None:
        self._loading = True
        self.start_on_launch.set_active(
            self.controller.config.start_on_launch
        )
        self.autostart.set_active(self.controller.config.autostart)
        self._loading = False
        self._update_autostart_hint()

    def _changed(self, *_args) -> None:
        if self._loading:
            return
        previous_autostart = self.controller.config.autostart
        self.controller.config.start_on_launch = (
            self.start_on_launch.get_active()
        )
        self.controller.config.autostart = self.autostart.get_active()
        if self.controller.config.autostart != previous_autostart:
            self.controller.set_autostart(self.controller.config.autostart)
        self._update_autostart_hint()
        self.controller.config_changed("settings")
