import logging
import subprocess
import json
import time
import threading
from pathlib import Path

logger = logging.getLogger("stt.indicator")

class RecordingIndicator:
    def __init__(self):
        self.process = None
        self.helper_path = Path(__file__).parent / "indicator_helper.py"
        self._ensure_process()

    def _ensure_process(self):
        if self.process and self.process.poll() is None:
            return
            
        try:
            # Use system python to ensure GTK (gi) is available
            self.process = subprocess.Popen(
                ["/usr/bin/python3", str(self.helper_path)],
                stdin=subprocess.PIPE,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL
            )
            logger.debug("Recording indicator process started")
        except Exception as e:
            logger.error(f"Failed to start indicator process: {e}")

    def _send_command(self, cmd):
        self._ensure_process()
        if self.process:
            try:
                msg = json.dumps(cmd) + "\n"
                self.process.stdin.write(msg.encode('utf-8'))
                self.process.stdin.flush()
            except Exception as e:
                logger.error(f"Failed to send to indicator: {e}")
                self.process = None # Restart next time

    def show(self):
        """Show recording indicator."""
        self._send_command({"command": "show_rec"})

    def hide(self):
        """Hide recording indicator."""
        self._send_command({"command": "hide_rec"})
        
    def set_processing(self, enabled: bool):
        """Set processing state (changes dot color)."""
        self._send_command({"command": "set_processing", "enabled": enabled})
        
    def show_message(self, text: str, duration: float = 0):
        """
        Show a large OSD message.
        If duration > 0, hide automatically after duration seconds.
        """
        self._send_command({"command": "show_message", "text": text})
        
        if duration > 0:
            threading.Timer(duration, self.hide_message).start()

    def hide_message(self):
        self._send_command({"command": "hide_message"})
        
    def update_dictation(self, text: str):
        """Update the live dictation text overlay."""
        self._send_command({"command": "update_dictation", "text": text})

    def stop(self):
        if self.process:
            try:
                self._send_command({"command": "quit"})
                self.process.wait(timeout=1)
            except:
                self.process.terminate()
            self.process = None
