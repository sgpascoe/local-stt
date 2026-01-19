#!/usr/bin/python3
"""
System Tray Helper for STT Daemon.
Runs in system python to access GI/AppIndicator libraries for transparent icons.
Communicates via JSON-lines on stdin/stdout.
"""
import sys
import os
import json
import threading
import signal
import gi
from pathlib import Path

# Try to import AppIndicator
try:
    gi.require_version('AyatanaAppIndicator3', '0.1')
    from gi.repository import AyatanaAppIndicator3 as AppIndicator
except ValueError:
    try:
        gi.require_version('AppIndicator3', '0.1')
        from gi.repository import AppIndicator3 as AppIndicator
    except ValueError:
        print(json.dumps({"error": "No AppIndicator library found"}))
        sys.exit(1)

gi.require_version('Gtk', '3.0')
from gi.repository import Gtk, GLib
from PIL import Image, ImageDraw

ICON_DIR = Path("/tmp/stt_icons")
ICON_DIR.mkdir(parents=True, exist_ok=True)

class TrayHelper:
    def __init__(self):
        self.enabled = True
        self.recording = False
        self.processing = False
        
        # Generate icons
        self.icons = {
            "idle": self._generate_icon("gray", "idle.png"),
            "recording": self._generate_icon("green", "recording.png"),
            "processing": self._generate_icon("yellow", "processing.png"),
            "disabled": self._generate_icon((100, 100, 100, 128), "disabled.png"), # Transparent gray
            "error": self._generate_icon("red", "error.png")
        }
        
        # Init Indicator
        self.ind = AppIndicator.Indicator.new(
            "stt_daemon_indicator",
            str(self.icons["idle"]),
            AppIndicator.IndicatorCategory.APPLICATION_STATUS
        )
        self.ind.set_status(AppIndicator.IndicatorStatus.ACTIVE)
        
        # Init Menu
        self.menu = Gtk.Menu()
        
        self.item_enabled = Gtk.CheckMenuItem(label="Enabled")
        self.item_enabled.set_active(True)
        self.item_enabled.connect("toggled", self._on_toggle_enabled)
        self.menu.append(self.item_enabled)
        
        self.item_record = Gtk.MenuItem(label="Start Recording")
        self.item_record.connect("activate", self._on_toggle_recording)
        self.menu.append(self.item_record)
        
        self.item_autostart = Gtk.CheckMenuItem(label="Start on Boot")
        self.item_autostart.connect("toggled", self._on_toggle_autostart)
        self.menu.append(self.item_autostart)
        
        self.menu.append(Gtk.SeparatorMenuItem())
        
        # Hotkey Label / Detector
        self.item_hotkey = Gtk.MenuItem(label="Hotkey: ???")
        self.item_hotkey.connect("activate", self._on_detect_hotkey)
        self.menu.append(self.item_hotkey)
        
        self.menu.append(Gtk.SeparatorMenuItem())
        
        self.menu.append(Gtk.SeparatorMenuItem())
        
        item_quit = Gtk.MenuItem(label="Quit")
        item_quit.connect("activate", self._on_quit)
        self.menu.append(item_quit)
        
        self.menu.show_all()
        self.ind.set_menu(self.menu)
        
        # Start Input Thread
        self.input_thread = threading.Thread(target=self._read_stdin, daemon=True)
        self.input_thread.start()

    def _generate_icon(self, color, filename):
        path = ICON_DIR / filename
        # RGBA 64x64
        image = Image.new('RGBA', (64, 64), (0, 0, 0, 0))
        dc = ImageDraw.Draw(image)
        # Draw anti-aliased circle
        # PIL drawing is average, but good enough for 64px
        if isinstance(color, str):
            fill = color
        else:
            fill = color
            
        dc.ellipse((8, 8, 56, 56), fill=fill)
        image.save(path, "PNG")
        return path

    def _update_ui(self):
        # Update Icon
        if not self.enabled:
            icon_path = self.icons["disabled"]
            title = "STT: Disabled"
        elif self.recording:
            icon_path = self.icons["recording"]
            title = "STT: Recording"
        elif self.processing:
            icon_path = self.icons["processing"]
            title = "STT: Processing"
        else:
            icon_path = self.icons["idle"]
            title = "STT: Idle"
            
        self.ind.set_icon_full(str(icon_path), title)
        
        # Update Menu Labels
        # Block signals to prevent loops
        self.item_enabled.handler_block_by_func(self._on_toggle_enabled)
        self.item_enabled.set_active(self.enabled)
        self.item_enabled.handler_unblock_by_func(self._on_toggle_enabled)
        
        if self.recording:
            self.item_record.set_label("Stop Recording")
        else:
            self.item_record.set_label("Start Recording")
            
        self.item_record.set_sensitive(self.enabled)

    def _on_event(self, event_type, data=None):
        msg = {"event": event_type}
        if data: msg.update(data)
        print(json.dumps(msg), flush=True)

    def _on_toggle_enabled(self, widget):
        self._on_event("toggle_enabled", {"value": widget.get_active()})

    def _on_toggle_autostart(self, widget):
        self._on_event("toggle_autostart", {"value": widget.get_active()})

    def _on_toggle_recording(self, widget):
        self._on_event("toggle_recording")

    def _on_detect_hotkey(self, widget):
        self._on_event("detect_hotkey")
        widget.set_label("Listening...")

        
    def _on_quit(self, widget):
        self._on_event("quit")
        Gtk.main_quit()

    def _read_stdin(self):
        for line in sys.stdin:
            try:
                data = json.loads(line)
                if "enabled" in data: self.enabled = data["enabled"]
                if "recording" in data: self.recording = data["recording"]
                if "processing" in data: self.processing = data["processing"]
                
                if "autostart" in data:
                    GLib.idle_add(self.item_autostart.set_active, data["autostart"])
                
                if "hotkey_label" in data:
                    GLib.idle_add(self.item_hotkey.set_label, f"Hotkey: {data['hotkey_label']}")


                if "error" in data: pass # Handle visual error state if needed
                
                GLib.idle_add(self._update_ui)
            except Exception as e:
                pass


if __name__ == "__main__":
    # Handle SIGINT
    signal.signal(signal.SIGINT, signal.SIG_DFL)
    
    app = TrayHelper()
    Gtk.main()
