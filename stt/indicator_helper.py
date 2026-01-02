#!/usr/bin/python3
"""
Floating recording indicator using system GTK.
Supports multi-monitor display and a refined red dot following the mouse cursor.
Balanced for responsiveness (100Hz) and efficiency.
"""
import sys
import gi
gi.require_version('Gtk', '3.0')
from gi.repository import Gtk, Gdk, GLib
import cairo

class RecordingIndicatorWindow(Gtk.Window):
    def __init__(self, monitor_idx, geometry):
        super().__init__(type=Gtk.WindowType.POPUP)
        self.set_title(f"STT Recording {monitor_idx}")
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
        
        # UI: Large "REC" label
        self.label = Gtk.Label()
        self.label.set_markup('<span foreground="white" font="bold 22">🎤 REC</span>')
        # Removed deprecated set_padding
        
        self.add(self.label)
        
        # Position: top right of this monitor
        self.move(geometry.x + geometry.width - 220, geometry.y + 60)
        
        self.show_all()

    def _on_draw(self, widget, cr):
        width = widget.get_allocated_width()
        height = widget.get_allocated_height()
        radius = 15
        
        # Red background with transparency
        cr.set_source_rgba(0.9, 0.1, 0.1, 0.85)
        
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
        
        screen = self.get_screen()
        visual = screen.get_rgba_visual()
        if visual:
            self.set_visual(visual)
            
        self.set_app_paintable(True)
        # Slightly larger request for the border
        self.set_size_request(16, 16)
        self.connect("draw", self._on_draw)
        
        self.show_all()
        
        self.display = Gdk.Display.get_default()
        self.seat = self.display.get_default_seat()
        
        # 10ms = 100Hz (Better responsiveness than 20ms/50Hz)
        GLib.timeout_add(10, self._update_position)

    def _update_position(self):
        pointer = self.seat.get_pointer()
        if pointer:
            screen, x, y = pointer.get_position()
            # Offset slightly from the cursor tip
            self.move(x + 20, y + 20)
            # Flush X11 commands to reduce lag
            self.display.flush()
        return True

    def _on_draw(self, widget, cr):
        # Enable antialiasing
        cr.set_antialias(cairo.ANTIALIAS_BEST)
        
        width = widget.get_allocated_width()
        height = widget.get_allocated_height()
        center_x, center_y = width / 2, height / 2
        
        # 1. Subtle Outer Glow/Shadow (Dark Red/Black)
        cr.set_source_rgba(0, 0, 0, 0.3)
        cr.arc(center_x, center_y, 7, 0, 2 * 3.14159)
        cr.fill()
        
        # 2. White Border (Makes it pop on dark backgrounds)
        cr.set_source_rgba(1.0, 1.0, 1.0, 1.0)
        cr.arc(center_x, center_y, 6, 0, 2 * 3.14159)
        cr.fill()
        
        # 3. Inner Red Core
        cr.set_source_rgba(1.0, 0.0, 0.0, 1.0)
        cr.arc(center_x, center_y, 4.5, 0, 2 * 3.14159)
        cr.fill()
        
        # 4. Tiny Highlight (Adds a bit of "premium" 3D look)
        cr.set_source_rgba(1.0, 1.0, 1.0, 0.6)
        cr.arc(center_x - 1.5, center_y - 1.5, 1.2, 0, 2 * 3.14159)
        cr.fill()
        
        return False

class IndicatorManager:
    def __init__(self):
        self.windows = []
        display = Gdk.Display.get_default()
        
        # Multi-monitor static indicators
        n_monitors = display.get_n_monitors()
        for i in range(n_monitors):
            monitor = display.get_monitor(i)
            geometry = monitor.get_geometry()
            win = RecordingIndicatorWindow(i, geometry)
            self.windows.append(win)
            
        # Mouse-following indicator
        self.mouse_win = MouseIndicatorWindow()
        self.windows.append(self.mouse_win)

if __name__ == "__main__":
    try:
        manager = IndicatorManager()
        Gtk.main()
    except KeyboardInterrupt:
        pass
