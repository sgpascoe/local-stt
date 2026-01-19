import logging
import threading
import sys
import subprocess
import json
from typing import Callable
from pathlib import Path

logger = logging.getLogger("stt.tray")

class TrayManager:
    def __init__(self, 
                 on_quit: Callable[[], None], 
                 on_toggle_recording: Callable[[], None],
                 on_toggle_enabled: Callable[[bool], None],
                 on_detect_hotkey: Callable[[], None],
                 on_toggle_autostart: Callable[[bool], None],
                 on_reload: Callable[[], None]):
        self.on_quit = on_quit
        self.on_toggle_recording = on_toggle_recording
        self.on_toggle_enabled = on_toggle_enabled
        self.on_detect_hotkey = on_detect_hotkey
        self.on_toggle_autostart = on_toggle_autostart
        self.on_reload = on_reload
        
        self.process = None
        self.running = False
        self.helper_path = Path(__file__).parent / "tray_helper.py"
        
        # State
        self.enabled = True
        self.recording = False
        self.processing = False
        self.autostart = False
        self.error = False

    def update_status(self, recording: bool, processing: bool, error: bool = False):
        self.recording = recording
        self.processing = processing
        self.error = error
        self._push_state()

    def update_enabled(self, enabled: bool):
        self.enabled = enabled
        self._push_state()

    def update_autostart(self, autostart: bool):
        self.autostart = autostart
        self._push_state()

    def update_hotkey_label(self, label: str):
        if not self.process: return
        try:
            msg = json.dumps({"hotkey_label": label}) + "\n"
            self.process.stdin.write(msg.encode('utf-8'))
            self.process.stdin.flush()
        except:
            pass


    def _push_state(self):
        """Send current state to helper process."""
        if not self.process: return
        
        state = {
            "enabled": self.enabled,
            "recording": self.recording,
            "processing": self.processing,
            "autostart": self.autostart,
            "error": self.error
        }
        try:
            msg = json.dumps(state) + "\n"
            self.process.stdin.write(msg.encode('utf-8'))
            self.process.stdin.flush()
        except Exception as e:
            logger.error(f"Failed to push state to tray: {e}")

    def run(self):
        """Start the helper process and listen for events with auto-restart."""
        self.running = True
        while self.running:
            logger.info("Starting system tray helper...")
            try:
                self.process = subprocess.Popen(
                    ["/usr/bin/python3", str(self.helper_path)],
                    stdin=subprocess.PIPE,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE
                )
                
                # Initial state push
                self._push_state()
                
                # Read loop
                while self.running and self.process.poll() is None:
                    line = self.process.stdout.readline()
                    if not line: break
                    
                    try:
                        data = json.loads(line.decode('utf-8'))
                        self._handle_event(data)
                    except json.JSONDecodeError:
                        pass
                    except Exception as e:
                        logger.error(f"Error handling tray event: {e}")
                
                if self.running and self.process.poll() is not None:
                    logger.warning(f"Tray helper exited unexpectedly with code {self.process.returncode}. Restarting in 5s...")
                    time.sleep(5)
                        
            except Exception as e:
                logger.error(f"Failed to run tray helper: {e}. Retrying in 10s...")
                time.sleep(10)
            finally:
                if self.process:
                    try:
                        self.process.terminate()
                    except:
                        pass
                    self.process = None

    def _handle_event(self, data):
        evt = data.get("event")
        logger.debug(f"Tray event: {evt}")
        
        if evt == "quit":
            self.on_quit()
        elif evt == "toggle_recording":
            self.on_toggle_recording()
        elif evt == "toggle_enabled":
            self.on_toggle_enabled(data.get("value", True))
        elif evt == "detect_hotkey":
            self.on_detect_hotkey()
        elif evt == "toggle_autostart":
            self.on_toggle_autostart(data.get("value", False))

    def stop(self):
        self.running = False
        if self.process:
            try:
                self.process.terminate()
                self.process.wait(timeout=2)
            except:
                pass
            self.process = None
