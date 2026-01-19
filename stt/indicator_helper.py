#!/usr/bin/python3
"""
Floating recording indicator & OSD helper using system GTK.
Communicates via JSON-lines on stdin.
"""
import sys
import json
import threading
import gi
gi.require_version('Gtk', '3.0')
from gi.repository import Gtk, Gdk, GLib
import cairo

class FloatingWindow(Gtk.Window):
    def __init__(self, monitor_idx, geometry, is_message=False):
        super().__init__(type=Gtk.WindowType.POPUP)
        self.set_title(f"STT Overlay {monitor_idx}")
        self.set_decorated(False)
        self.set_keep_above(True)
        self.set_skip_taskbar_hint(True)
        self.set_accept_focus(False)
        self.set_focus_on_map(False)
        
        # Transparent visual
        screen = self.get_screen()
        visual = screen.get_rgba_visual()
        if visual:
            self.set_visual(visual)
            
        self.set_app_paintable(True)
        self.connect("draw", self._on_draw)
        
        self.label = Gtk.Label()
        self.add(self.label)
        
        self.geometry = geometry
        self.is_message = is_message
        self.bg_color = (0.9, 0.1, 0.1, 0.85) # Red default
        self.text_markup = ""
        
        if is_message:
            # Center of screen for messages
            width = 600
            height = 100
            self.move(geometry.x + (geometry.width - width)//2, 
                      geometry.y + (geometry.height - height)//2)
            self.set_size_request(width, height)
        else:
            # Top right for REC - adjust width for spaced letters
            # Using a smaller fixed size and centering the label
            self.move(geometry.x + geometry.width - 150, geometry.y + 60)
            self.set_size_request(100, 42)
            self.label.set_xalign(0.5)
            self.label.set_yalign(0.5)
            
    def update_content(self, text, color_rgba):
        self.bg_color = color_rgba
        self.label.set_markup(f'<span foreground="white" font="bold 22">{text}</span>')
        self.queue_draw()
        
    def _on_draw(self, widget, cr):
        width = widget.get_allocated_width()
        height = widget.get_allocated_height()
        radius = 15
        
        cr.set_source_rgba(*self.bg_color)
        
        # Rounded corners
        cr.new_sub_path()
        cr.arc(width - radius, radius, radius, -1.57, 0)
        cr.arc(width - radius, height - radius, radius, 0, 1.57)
        cr.arc(radius, height - radius, radius, 1.57, 3.14)
        cr.arc(radius, radius, radius, 3.14, 4.71)
        cr.close_path()
        cr.fill()
        return False

class MouseIndicatorWindow(Gtk.Window):
    def __init__(self):
        super().__init__(type=Gtk.WindowType.POPUP)
        self.set_decorated(False)
        self.set_keep_above(True)
        self.set_skip_taskbar_hint(True)
        self.set_accept_focus(False)
        self.visible_enabled = False
        self.is_processing = False
        
        screen = self.get_screen()
        visual = screen.get_rgba_visual()
        if visual:
            self.set_visual(visual)
            
        self.set_app_paintable(True)
        self.set_size_request(16, 16)
        self.connect("draw", self._on_draw)
        
        self.display = Gdk.Display.get_default()
        self.seat = self.display.get_default_seat()
        
        GLib.timeout_add(10, self._update_position)

    def set_visible_enabled(self, enabled):
        self.visible_enabled = enabled
        if enabled:
            self.show_all()
        else:
            self.hide()

    def set_processing(self, processing):
        self.is_processing = processing
        self.queue_draw()

    def _update_position(self):
        if not self.visible_enabled: return True
        
        pointer = self.seat.get_pointer()
        if pointer:
            screen, x, y = pointer.get_position()
            self.move(x + 20, y + 20)
            self.display.flush()
        return True

    def _on_draw(self, widget, cr):
        cr.set_antialias(cairo.ANTIALIAS_BEST)
        width = widget.get_allocated_width()
        height = widget.get_allocated_height()
        center_x, center_y = width / 2, height / 2
        
        cr.set_source_rgba(0, 0, 0, 0.3)
        cr.arc(center_x, center_y, 7, 0, 2 * 3.14159)
        cr.fill()
        
        cr.set_source_rgba(1.0, 1.0, 1.0, 1.0)
        cr.arc(center_x, center_y, 6, 0, 2 * 3.14159)
        cr.fill()
        
        # Color: Red for recording, Orange for processing
        if self.is_processing:
            cr.set_source_rgba(1.0, 0.6, 0.0, 1.0) # Orange
        else:
            cr.set_source_rgba(1.0, 0.0, 0.0, 1.0) # Red
            
        cr.arc(center_x, center_y, 4.5, 0, 2 * 3.14159)
        cr.fill()
        
        cr.set_source_rgba(1.0, 1.0, 1.0, 0.6)
        cr.arc(center_x - 1.5, center_y - 1.5, 1.2, 0, 2 * 3.14159)
        cr.fill()
        return False

class DictationWindow(Gtk.Window):
    """Cursor-attached subtitle window for live transcription."""
    def __init__(self):
        super().__init__(type=Gtk.WindowType.POPUP)
        self.set_decorated(False)
        self.set_keep_above(True)
        self.set_skip_taskbar_hint(True)
        self.set_accept_focus(False)
        
        screen = self.get_screen()
        visual = screen.get_rgba_visual()
        if visual:
            self.set_visual(visual)
            
        self.set_app_paintable(True)
        self.connect("draw", self._on_draw)
        
        self.label = Gtk.Label()
        self.label.set_line_wrap(True)
        self.label.set_line_wrap_mode(Gtk.WrapMode.WORD)
        self.label.set_xalign(0)
        self.label.set_margin_start(10)
        self.label.set_margin_end(10)
        self.label.set_margin_top(6)
        self.label.set_margin_bottom(6)
        self.add(self.label)
        
        self.text = ""
        self.visible_enabled = False
        self.has_text = False
        self.max_px = 500
        
        self.display = Gdk.Display.get_default()
        self.seat = self.display.get_default_seat()
        GLib.timeout_add(50, self._update_position)
        
    def set_visible_enabled(self, enabled):
        self.visible_enabled = enabled
        if not enabled:
            self.hide()
            
    def _update_position(self):
        if not self.visible_enabled or not self.has_text:
            return True
        pointer = self.seat.get_pointer()
        if pointer:
            screen, x, y = pointer.get_position()
            alloc = self.get_allocation()
            # Position relative to red dot (x+20, y+20, size 16x16)
            # Align bottom-left of text with bottom-right of red dot (x+36, y+36)
            self.move(x + 38, y + 36 - alloc.height)
            self.display.flush()
        return True
        
    def update_text(self, text):
        self.text = text
        self.has_text = bool(text.strip())
        
        if self.has_text:
            escaped = GLib.markup_escape_text(text)
            markup = f'<span foreground="white" font="Sans Bold 8">{escaped}</span>'
            self.label.set_markup(markup)
            
            # Temporarily disable wrap to measure true natural width
            self.label.set_line_wrap(False)
            _, natural_width = self.label.get_preferred_width()
            
            if natural_width > self.max_px:
                self.label.set_line_wrap(True)
                self.label.set_max_width_chars(60) # Approx 500px
                target_width = self.max_px
            else:
                target_width = natural_width + 24 # text + margins
            
            # Force resize and show
            self.resize(target_width, 1)
            if self.visible_enabled:
                self.show_all()
        else:
            self.hide()
        self.queue_draw()
        
    def _on_draw(self, widget, cr):
        width = widget.get_allocated_width()
        height = widget.get_allocated_height()
        radius = 8
        
        # Rounded dark background
        cr.set_source_rgba(0.0, 0.0, 0.0, 0.75)
        cr.new_sub_path()
        cr.arc(width - radius, radius, radius, -1.57, 0)
        cr.arc(width - radius, height - radius, radius, 0, 1.57)
        cr.arc(radius, height - radius, radius, 1.57, 3.14)
        cr.arc(radius, radius, radius, 3.14, 4.71)
        cr.close_path()
        cr.fill()
        return False

class IndicatorManager:
    def __init__(self):
        self.rec_windows = []
        self.msg_windows = []
        
        display = Gdk.Display.get_default()
        n_monitors = display.get_n_monitors()
        
        for i in range(n_monitors):
            monitor = display.get_monitor(i)
            geometry = monitor.get_geometry()
            
            # REC overlay (Top Right)
            rw = FloatingWindow(i, geometry, is_message=False)
            self.rec_windows.append(rw)
            
            # Message overlay (Center)
            mw = FloatingWindow(i, geometry, is_message=True)
            self.msg_windows.append(mw)
            
        self.mouse_win = MouseIndicatorWindow()
        self.dictation_win = DictationWindow()
        
        # Start Input Thread
        self.input_thread = threading.Thread(target=self._read_stdin, daemon=True)
        self.input_thread.start()

    def _read_stdin(self):
        for line in sys.stdin:
            try:
                cmd = json.loads(line)
                GLib.idle_add(self._handle_command, cmd)
            except Exception:
                pass

    def _handle_command(self, cmd):
        c = cmd.get("command")
        if c == "show_rec":
            for w in self.rec_windows:
                w.update_content("R E C", (0.9, 0.1, 0.1, 0.85))
                w.show_all()
            self.mouse_win.set_visible_enabled(True)
            self.mouse_win.set_processing(False)
            self.dictation_win.set_visible_enabled(True)
            
        elif c == "hide_rec":
            for w in self.rec_windows:
                w.hide()
            self.mouse_win.set_visible_enabled(False)
            self.mouse_win.set_processing(False)
            self.dictation_win.set_visible_enabled(False)
            
        elif c == "set_processing":
            enabled = cmd.get("enabled", False)
            self.mouse_win.set_processing(enabled)
            
        elif c == "show_message":
            text = cmd.get("text", "")
            # Blue-ish for info
            color = (0.1, 0.4, 0.8, 0.9)
            for w in self.msg_windows:
                w.update_content(text, color)
                w.show_all()
                
        elif c == "hide_message":
            for w in self.msg_windows:
                w.hide()
                
        elif c == "update_dictation":
            text = cmd.get("text", "")
            self.dictation_win.update_text(text)
        
        elif c == "quit":
            Gtk.main_quit()

if __name__ == "__main__":
    try:
        manager = IndicatorManager()
        Gtk.main()
    except KeyboardInterrupt:
        pass
