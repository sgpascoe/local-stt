import logging
from typing import Callable, Optional, Union
from pynput import keyboard, mouse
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
        self.mouse_listener: Optional[mouse.Listener] = None
        self.is_recording = False
        self.suppress_any_key = False
        
        self.target_key = self._resolve_target_key(config.keycode)
        if not self.target_key:
             logger.warning(f"Invalid or missing keycode config: {config.keycode}")

    def set_recording_state(self, is_recording: bool):
        """External sync of recording state."""
        self.is_recording = is_recording

    def update_keycode(self, keycode: Union[int, str]):
        """Update the target keycode dynamically."""
        self.config.keycode = keycode
        self.target_key = self._resolve_target_key(keycode)
        logger.info(f"Hotkey updated to: {keycode}")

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
            
        # Handle string digits (e.g. from config file)
        if isinstance(code, str) and code.isdigit():
            try:
                return int(code)
            except ValueError:
                pass
            
        return None

    def start(self) -> None:
        """Start global keyboard and mouse listeners."""
        logger.info(f"Starting hotkey listener for {self.config.keycode}...")
        try:
            self.listener = keyboard.Listener(
                on_press=self._on_press,
                on_release=self._on_release
            )
            self.listener.start()
            
            self.mouse_listener = mouse.Listener(
                on_click=self._on_click
            )
            self.mouse_listener.start()
            
            logger.info("Hotkey and Mouse listeners started successfully.")
        except Exception as e:
            logger.error(f"Failed to start listeners: {e}")

    def stop(self) -> None:
        """Stop listeners."""
        if self.listener:
            self.listener.stop()
            self.listener = None
        if self.mouse_listener:
            self.mouse_listener.stop()
            self.mouse_listener = None

    def _matches(self, key):
        # logger.debug(f"Checking match: {key} (vk={getattr(key, 'vk', None)}) vs target={self.target_key}")
        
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
            elif self.is_recording and not self.suppress_any_key:
                # Any other key stops recording
                logger.info(f"Key {key} pressed - stopping recording")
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

    def _on_click(self, x, y, button, pressed):
        if pressed and self.is_recording and not self.suppress_any_key:
            logger.info(f"Mouse button {button} clicked at ({x}, {y}) - stopping recording")
            self.is_recording = False
            self.on_trigger("stop")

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

    def listen_for_single_press(self, callback: Callable[[Union[keyboard.Key, keyboard.KeyCode]], None]):
        """
        Stop current listener (if any), listen for one key press, 
        call callback with the key, then stop.
        Caller is responsible for restarting the main listener.
        """
        self.stop()
        
        def on_press(key):
            # Ignore modifier keys alone if desired, 
            # but for now let's accept any key.
            # We might want to canonicalize key names here.
            
            # Stop this temporary listener
            return False 

        # We need a way to pass the key back. 
        # pynput listener stop trigger is return False.
        # But we want to capture the key.
        
        captured_key = []

        def on_press_handler(key):
            captured_key.append(key)
            return False # Stop listener

        # Run blocking listener for simplicity in this context? 
        # Or non-blocking?
        # Since main.py deals with threads, non-blocking is better usually, 
        # but pynput listener is a thread.
        
        # Actually, let's make it simple:
        # Start a listener that calls the callback and stops itself.
        
        def internal_on_press(key):
            callback(key)
            return False # Stop listener

        temp_listener = keyboard.Listener(on_press=internal_on_press)
        temp_listener.start()

