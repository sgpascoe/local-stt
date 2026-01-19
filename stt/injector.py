import logging
import subprocess
import time
import os
import shutil
from pynput.keyboard import Controller
keyboard_controller = Controller()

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
                logger.debug("Wayland detected but no native tools found, falling back to pynput.")
                return "pynput"
        else:
            if shutil.which("xdotool"):
                return "xdotool"
            else:
                return "pynput"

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
            elif self.backend == "pynput":
                self._inject_pynput(text)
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
        if not text:
            return

        # If user explicitly set a non-zero delay, use it for everything
        if self.char_delay_ms > 0:
            cmd = ["xdotool", "type", "--clearmodifiers", "--delay", str(self.char_delay_ms), text]
            subprocess.run(cmd, check=True)
            return

        # Implement the "rhythmic" injection via xdotool script mode: 
        # 0ms for characters, 1ms for spaces/newlines.
        import re
        tokens = re.split(r'(\s+)', text)
        
        # Build lines for xdotool script
        script_lines = []
        for token in tokens:
            if not token:
                continue
            is_whitespace = bool(re.match(r'\s+', token))
            delay = 25 if is_whitespace else 0
            
            # Escape " for xdotool argument
            safe_token = token.replace('"', '\\"')
            script_lines.append(f'type --clearmodifiers --delay {delay} "{safe_token}"')
        
        # Run xdotool in script mode (-)
        script = "\n".join(script_lines) + "\n"
        subprocess.run(["xdotool", "-"], input=script.encode(), check=True)

    def _inject_pynput(self, text: str) -> None:
        """Fallback injection using pynput (cross-platform Linux)."""
        keyboard_controller.type(text)
