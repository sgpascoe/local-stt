import logging
from typing import Callable, Optional, Union
from pynput import keyboard
from .config import HotkeyConfig

logger = logging.getLogger("stt.hotkey")

class HotkeyManager:
    def __init__(self, config: HotkeyConfig, on_trigger: Callable[[str], None]):
        """
        :param on_trigger: Callback with 'start' or 'stop' argument
        """
        self.config = config
        self.on_trigger = on_trigger
        self.listener: Optional[keyboard.Listener] = None
        self.is_recording = False
        
        self.target_key = self._resolve_target_key(config.keycode)
        if not self.target_key:
             logger.warning(f"Invalid or missing keycode config: {config.keycode}")

    def _resolve_target_key(self, code: Union[int, str, None]):
        if code is None:
            return None
        
        # Handle "F1" to "F20"
        if isinstance(code, str) and code.upper().startswith("F"):
            try:
                num = int(code[1:])
                # pynput.keyboard.Key.f1 ... f20
                if 1 <= num <= 20:
                    return getattr(keyboard.Key, code.lower())
            except ValueError:
                pass
        
        # Handle raw integer keycode
        if isinstance(code, int):
            return code
            
        return None

    def start(self) -> None:
        """Start global keyboard listener."""
        logger.info(f"Starting hotkey listener for {self.config.keycode}...")
        self.listener = keyboard.Listener(
            on_press=self._on_press,
            on_release=self._on_release
        )
        self.listener.start()

    def stop(self) -> None:
        """Stop listener."""
        if self.listener:
            self.listener.stop()
            self.listener = None

    def _matches(self, key):
        # Check special key (e.g. Key.f14)
        if self.target_key == key:
            return True
            
        # Check raw keycode (vk)
        if hasattr(key, 'vk') and key.vk == self.target_key:
            return True
            
        return False

    def _on_press(self, key):
        try:
            if self._matches(key):
                self._handle_trigger(pressed=True)
            # Enter key stops recording if currently recording
            elif self.is_recording and key == keyboard.Key.enter:
                logger.info("Enter key pressed - stopping recording")
                self.is_recording = False
                self.on_trigger("stop")
        except Exception as e:
            logger.error(f"Error in key press handler: {e}")

    def _on_release(self, key):
        try:
            if self._matches(key):
                self._handle_trigger(pressed=False)
        except Exception as e:
            logger.error(f"Error in key release handler: {e}")

    def _handle_trigger(self, pressed: bool) -> None:
        if self.config.mode == "push":
            if pressed and not self.is_recording:
                self.is_recording = True
                self.on_trigger("start")
            elif not pressed and self.is_recording:
                self.is_recording = False
                self.on_trigger("stop")
        
        elif self.config.mode == "toggle":
            if pressed:
                if self.is_recording:
                    self.is_recording = False
                    self.on_trigger("stop")
                else:
                    self.is_recording = True
                    self.on_trigger("start")
