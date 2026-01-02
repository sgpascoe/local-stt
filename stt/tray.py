import logging
import threading
from typing import Callable
from PIL import Image, ImageDraw
import pystray

logger = logging.getLogger("stt.tray")

class TrayManager:
    def __init__(self, 
                 on_quit: Callable[[], None], 
                 on_toggle: Callable[[], None],
                 on_reload: Callable[[], None]):
        self.on_quit = on_quit
        self.on_toggle = on_toggle
        self.on_reload = on_reload
        self.icon = None
        self.recording = False
        self.processing = False

    def _create_image(self, color="gray"):
        """Create a simple circle icon."""
        width = 64
        height = 64
        image = Image.new('RGB', (width, height), (0, 0, 0, 0))
        dc = ImageDraw.Draw(image)
        
        # Draw circle
        dc.ellipse((8, 8, 56, 56), fill=color)
        
        return image

    def update_status(self, recording: bool, processing: bool, error: bool = False):
        """Update icon state."""
        self.recording = recording
        self.processing = processing
        
        if self.icon:
            if error:
                self.icon.icon = self._create_image("red")
                self.icon.title = "STT: Error/Disabled"
            elif recording:
                self.icon.icon = self._create_image("green")
                self.icon.title = "STT: Listening"
            elif processing:
                self.icon.icon = self._create_image("yellow")
                self.icon.title = "STT: Processing"
            else:
                self.icon.icon = self._create_image("gray")
                self.icon.title = "STT: Idle"
        
        logger.debug(f"Tray status updated: rec={recording}, proc={processing}, err={error}")

    def _on_clicked(self, icon, item):
        if str(item) == "Quit":
            self.on_quit()
            icon.stop()
        elif str(item) == "Toggle Recording":
            self.on_toggle()
        elif str(item) == "Reload Config":
            self.on_reload()

    def run(self):
        """Run the system tray icon (blocking)."""
        logger.info("Starting system tray...")
        
        menu = pystray.Menu(
            pystray.MenuItem("Status: Idle", None, enabled=False),
            pystray.MenuItem("Toggle Recording", self._on_clicked),
            pystray.MenuItem("Reload Config", self._on_clicked),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem("Quit", self._on_clicked)
        )

        self.icon = pystray.Icon(
            "stt_daemon",
            self._create_image("gray"),
            "STT Daemon",
            menu
        )
        
        self.icon.run()

    def stop(self):
        if self.icon:
            self.icon.stop()
