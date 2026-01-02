import logging
import subprocess
import time
import os
import shutil

logger = logging.getLogger("stt.injector")

class TextInjector:
    def __init__(self, backend: str = "auto", char_delay_ms: int = 0):
        self.char_delay_ms = char_delay_ms
        self.backend = self._resolve_backend(backend)
        logger.info(f"Initialized text injector with backend: {self.backend}")

    def _resolve_backend(self, backend: str) -> str:
        if backend != "auto":
            return backend

        # Auto-detection
        session_type = os.environ.get("XDG_SESSION_TYPE", "").lower()
        if session_type == "wayland":
            if shutil.which("wtype"):
                return "wtype"
            elif shutil.which("ydotool"):
                return "ydotool"
            else:
                logger.warning("Wayland detected but no Wayland-native tools found. Trying xdotool (might fail).")
                return "xdotool"
        else:
            return "xdotool"

    def inject(self, text: str) -> None:
        """Inject text into the active window."""
        if not text:
            return

        logger.debug(f"Injecting text: {text[:20]}...")
        
        try:
            if self.backend == "wtype":
                self._inject_wtype(text)
            elif self.backend == "ydotool":
                self._inject_ydotool(text)
            elif self.backend == "xdotool":
                self._inject_xdotool(text)
            else:
                logger.error(f"Unknown backend: {self.backend}")
        except Exception as e:
            logger.error(f"Injection failed: {e}")

    def _inject_wtype(self, text: str) -> None:
        # wtype handles unicode well locally
        # -d is delay between keystrokes
        cmd = ["wtype"]
        if self.char_delay_ms > 0:
            cmd.extend(["-d", str(self.char_delay_ms)])
        cmd.append(text)
        subprocess.run(cmd, check=True)

    def _inject_ydotool(self, text: str) -> None:
        # ydotool requires the daemon to be running
        # It types string: ydotool type "text"
        cmd = ["ydotool", "type", text]
        if self.char_delay_ms > 0:
            # ydotool uses -d for delay in milliseconds
            cmd[2:2] = ["-d", str(self.char_delay_ms)]
        subprocess.run(cmd, check=True)

    def _inject_xdotool(self, text: str) -> None:
        # xdotool sometimes struggles with direct unicode, but 'type' usually works
        # --clearmodifiers prevents stuck keys (like Control) from interfering
        cmd = ["xdotool", "type", "--clearmodifiers"]
        if self.char_delay_ms > 0:
            cmd.extend(["--delay", str(self.char_delay_ms)])
        cmd.append(text)
        subprocess.run(cmd, check=True)
