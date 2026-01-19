import sys
import os
import time
import logging
import threading
import queue
from pathlib import Path

from .config import load_config, setup_logging
from .audio import AudioRecorder
from .transcriber import Transcriber
from .hotkey import HotkeyManager
from .injector import TextInjector
from .tray import TrayManager
from .indicator import RecordingIndicator
from .utils.discovery import discover_hardware
from pynput import keyboard
import yaml

BASE_DIR = Path(__file__).parent.parent
CONFIG_PATH = BASE_DIR / "config.yaml"

class SttDaemon:
    def __init__(self):
        if not CONFIG_PATH.exists():
            print(f"Config not found at {CONFIG_PATH}")
            sys.exit(1)

        self.config = load_config(CONFIG_PATH)
        setup_logging(self.config.logging)
        self.logger = logging.getLogger("stt.main")

        # Resolve "auto" configuration
        self._resolve_auto_config()
        
        # Audio with streaming callback
        vad = self.config.audio.vad
        # Always use system default for stability if not specified or as requested
        # 'default' in ALSA/Pulse follows Mint sound settings
        self.audio = AudioRecorder(
            self.config.audio.device, 
            self.config.audio.sample_rate,
            self.config.audio.channels,
            on_chunk_ready=self._on_audio_chunk,
            silence_threshold=vad.silence_threshold if vad else 0.01,
            silence_duration=vad.silence_duration if vad else 0.7,
            max_chunk_duration=vad.max_chunk_duration if vad else 3.0
        )
        # Transcriber - Will be initialized in worker thread
        self.transcriber = None
        
        # Injector
        self.injector = TextInjector(
            self.config.injector.backend,
            self.config.injector.char_delay_ms
        )
        
        # Hotkey
        self.hotkey = HotkeyManager(self.config.hotkey, self._on_hotkey_trigger)
        
        # Tray
        # Tray
        self.tray = TrayManager(
            on_quit=self.quit,
            on_toggle_recording=self.toggle_recording,
            on_toggle_enabled=self._on_toggle_enabled,
            on_detect_hotkey=self._on_detect_hotkey,
            on_toggle_autostart=self._on_toggle_autostart,
            on_reload=self.reload_config
        )
        
        # Visual recording indicator
        self.indicator = RecordingIndicator()
        
        # State
        self.running = True
        self.recording_state = False
        self.enabled = True
        self.streaming_stop_event = threading.Event()
        self.transcription_context = "" # Rolling buffer for context-aware transcription
        
        # Processing Queue & Worker
        self.queue = queue.Queue()
        self.worker_thread = threading.Thread(target=self._worker_loop, daemon=True)
        self.worker_thread.start()
        
        # Initial status push after starting tray
        self._check_initial_autostart()

    def _worker_loop(self):
        """Dedicated thread for model loading and inference."""
        self.logger.info("Worker thread started.")
        
        while self.running:
            if self.transcriber is None:
                try:
                    self.logger.info("Initializing model...")
                    self.transcriber = Transcriber(self.config.transcriber)
                    self.logger.info("Model ready.")
                except Exception as e:
                    self.logger.error(f"Failed to load model: {e}. Retrying in 30s...")
                    self.tray.update_status(recording=False, processing=False, error=True)
                    # Wait for 30s or until shutdown
                    for _ in range(30):
                        if not self.running: break
                        time.sleep(1)
                    continue

            try:
                # Wait for audio buffer
                audio = self.queue.get(timeout=1.0)
                if audio is None: continue
                
                self._process_transcription(audio)
                self.queue.task_done()
            except queue.Empty:
                continue
            except Exception as e:
                self.logger.error(f"Worker processing error: {e}")
                # If it's a critical CUDA error, we might want to reload the model
                if "CUDA" in str(e) or "cuBLAS" in str(e):
                    self.logger.warning("Potential CUDA error detected, forcing model reload.")
                    self.transcriber = None

    def _on_audio_chunk(self, audio_buffer):
        """Called by AudioRecorder when silence detected (streaming mode)."""
        if self.recording_state:
            self.queue.put(audio_buffer)

    def _process_transcription(self, audio_buffer):
        try:
            if len(audio_buffer) == 0:
                self.tray.update_status(recording=False, processing=False)
                return

            self.logger.info("Transcribing...")
            # Use rolling context as initial prompt for better punctuation/continuity
            text = self.transcriber.transcribe(audio_buffer, initial_prompt=self.transcription_context)
            
            if text:
                # Hallucination Filter: Whisper Tiny/Large sometimes outputs 'you' or 'you.' 
                # or noise/silence/short breathing on short clips.
                clean_text = text.lower().strip(" .?!")
                hallucinations = ["you", "i don't know", "thank you", "thanks for watching", "bye"]
                
                # Filter if it's just a hallucination and audio is short
                if clean_text in hallucinations and len(audio_buffer) / self.config.audio.sample_rate < 1.5:
                    self.logger.info(f"Hallucination filtered: '{clean_text}'")
                    self.tray.update_status(recording=self.recording_state, processing=False)
                    return # Use return instead of continue to exit this function

                self.logger.info(f"Injecting: '{text}'")
                self.tray.update_status(recording=self.recording_state, processing=True)
                
                # Prevent simulated keys from stopping recording
                self.hotkey.suppress_any_key = True
                try:
                    self.injector.inject(text + " ")
                    # Update context buffer (keep last ~150 chars for balance)
                    self.transcription_context = (self.transcription_context + " " + text).strip()[-150:]
                finally:
                    # Give OS a moment to clear the event queue before unsuppressing
                    time.sleep(0.05)
                    self.hotkey.suppress_any_key = False
                    
                self.tray.update_status(recording=self.recording_state, processing=False)
            
            # Hide indicator ONLY after final chunk processing is complete
            if not self.recording_state:
                self.indicator.set_processing(False) # Reset color
                self.indicator.hide()
            
        except Exception as e:
            self.logger.error(f"Error processing audio: {e}")
            self.tray.update_status(recording=False, processing=False, error=True)
            self.indicator.set_processing(False)
            self.indicator.hide() # Ensure it hides on error too
            time.sleep(2)
        finally:
            if not self.recording_state: 
                 self.tray.update_status(recording=False, processing=False)

    def start(self):
        """Start daemon components."""
        self.logger.info("Starting STT Daemon components...")
        self.hotkey.start()
        
        # Ensure initial status is correct
        self.tray.update_status(recording=False, processing=False)
        self.tray.update_hotkey_label(str(self.config.hotkey.keycode))
        
        # Run tray in main thread (blocking)
        try:
            self.tray.run()
        except KeyboardInterrupt:
            self.quit()

    def toggle_recording(self):
        """Manually toggle recording state."""
        if not self.enabled and not self.recording_state:
            return

        action = "stop" if self.recording_state else "start"
        self._on_hotkey_trigger(action)

    def _on_detect_hotkey(self):
        """Handle request to detect new hotkey."""
        self.logger.info("Preparing to detect new hotkey...")
        self.indicator.show_message("Press any key to set hotkey...", duration=0)
        # Start detection in a thread to not block the tray call
        threading.Thread(target=self._wait_for_hotkey, daemon=True).start()

    def _wait_for_hotkey(self):
        """Wait for a single keypress and update config."""
        found_event = threading.Event()
        captured_key = []

        def on_key(key):
            captured_key.append(key)
            found_event.set()

        self.hotkey.listen_for_single_press(on_key)
        
        # Wait for key press
        found_event.wait()
        
        if not captured_key:
            self.logger.error("No key captured?")
            self.hotkey.start()
            return
            
        key = captured_key[0]
        
        try:
            # Resolve key name
            new_code = None
            if isinstance(key, keyboard.Key):
                # enum like Key.f14
                new_code = key.name.upper()
            elif hasattr(key, 'char') and key.char:
                new_code = key.char.lower()
            elif hasattr(key, 'vk'):
                new_code = str(key.vk)
            else:
                new_code = str(key)
            
            if not new_code:
                new_code = str(key)

            self.logger.info(f"Detected new hotkey: {new_code}")
            
            # Feedback
            self.indicator.show_message(f"Hotkey Set: {new_code}", duration=2.0)
            
            # Update Runtime
            self.hotkey.update_keycode(new_code)
            self.tray.update_hotkey_label(str(new_code))
            
            # Update Config File
            self._save_hotkey_config(new_code)
            
            # Restart main listener safely
            self.hotkey.set_recording_state(False) # Ensure we don't start immediately
            time.sleep(0.5) # Extended pause to ensure key release and prevent repeat-trigger
            self.hotkey.start()
            
        except Exception as e:
            self.logger.error(f"Error setting hotkey: {e}")
            self.hotkey.start()

    def _save_hotkey_config(self, keycode):
        try:
            # Simple YAML update to avoid comment stripping if possible
            # But standard yaml library strips comments. 
            # For this user request, we just overwrite.
            # Ideally we'd use ruamel.yaml but let's stick to standard or simple replace
            
            # Read all lines
            with open(CONFIG_PATH, 'r') as f:
                lines = f.readlines()
            
            with open(CONFIG_PATH, 'w') as f:
                for line in lines:
                    if line.strip().startswith("keycode:"):
                        f.write(f"  keycode: \"{keycode}\"\n")
                    else:
                        f.write(line)
                        
            # Also update internal config object
            self.config.hotkey.keycode = keycode
            
        except Exception as e:
            self.logger.error(f"Failed to save config: {e}")


    def _on_toggle_enabled(self, enabled):
        """Toggle enabled state."""
        self.enabled = enabled
        self.tray.update_enabled(enabled)
        self.logger.info(f"STT Daemon {'Enabled' if enabled else 'Disabled'}")
        
        # If disabled while recording, stop immediately
        if not enabled and self.recording_state:
            self.toggle_recording()

    def _on_toggle_autostart(self, enabled):
        """Handle 'Start on Boot' toggle from tray."""
        try:
            cmd = "enable" if enabled else "disable"
            subprocess.run(["systemctl", "--user", cmd, "stt"], check=True)
            self.logger.info(f"Autostart {'Enabled' if enabled else 'Disabled'}")
        except Exception as e:
            self.logger.error(f"Failed to toggle autostart: {e}")

    def _check_initial_autostart(self):
        """Check if systemd service is currently enabled and update tray."""
        try:
            res = subprocess.run(["systemctl", "--user", "is-enabled", "stt"], 
                               capture_output=True, text=True)
            enabled = (res.stdout.strip() == "enabled")
            self.tray.update_autostart(enabled)
        except Exception:
            pass

    def _on_hotkey_trigger(self, action: str):
        if not self.enabled:
            return  # Ignore hotkeys when disabled
            
        if action == "start":
            self.logger.info(">>> START RECORDING")
            self.recording_state = True
            self.hotkey.set_recording_state(True)
            self.tray.update_status(recording=True, processing=False)
            self.indicator.show()  # Show visual indicator
            
            # Reset context when starting a NEW manual session (not already recording)
            self.transcription_context = "" 
            
            if self.config.feedback.beep_on_start:
                 print("\a", end="", flush=True)
            self.audio.start()
            
            # Start streaming preview
            self.streaming_stop_event.clear()
            threading.Thread(target=self._streaming_preview_loop, daemon=True).start()
            
        elif action == "stop":
            self.logger.info("<<< STOP RECORDING")
            self.recording_state = False
            self.hotkey.set_recording_state(False)
            self.streaming_stop_event.set()  # Stop preview loop
            self.tray.update_status(recording=False, processing=True)
            self.indicator.set_processing(True) # Turn dot orange while transcribing final chunk
            # self.indicator.hide()  # MOVED: Now hidden in _process_transcription after final chunk
            if self.config.feedback.beep_on_stop:
                 print("\a", end="", flush=True)
            
            # Stop audio and put in queue
            threading.Thread(target=self._collect_and_queue).start()

    def _streaming_preview_loop(self):
        """Periodically transcribe buffer and update dictation overlay."""
        preview_lock = threading.Lock()
        
        while not self.streaming_stop_event.wait(timeout=0.4):
            # Skip if already transcribing (non-blocking acquire)
            if not preview_lock.acquire(blocking=False):
                continue
            try:
                audio_data = self.audio.peek_buffer()
                # Need at least 0.5s of audio for meaningful transcription
                if len(audio_data) / 16000 > 0.5:
                    if hasattr(self, 'transcriber') and self.transcriber:
                        # Sync preview with the same context as final transcription
                        text = self.transcriber.transcribe(audio_data, initial_prompt=self.transcription_context)
                        if text:
                            self.indicator.update_dictation(text)
            except Exception as e:
                self.logger.debug(f"Streaming preview error: {e}")
            finally:
                preview_lock.release()
        
        # Clear dictation on stop
        self.indicator.update_dictation("")

    def _collect_and_queue(self):
        try:
            audio_buffer = self.audio.stop()
            self.queue.put(audio_buffer)
        except Exception as e:
            self.logger.error(f"Error collecting audio: {e}")

    def _resolve_auto_config(self):
        """Resolve any 'auto' configuration values using hardware discovery."""
        if self.config.transcriber.model == "auto" or \
           self.config.transcriber.device == "auto" or \
           self.config.audio.device == "auto":
            
            self.logger.info("Auto-configuration detected, discovering hardware...")
            hw = discover_hardware()
            
            if self.config.transcriber.model == "auto":
                self.config.transcriber.model = hw["recommended_model"]
                self.logger.info(f"Auto-selected model: {self.config.transcriber.model}")
                
            if self.config.transcriber.device == "auto":
                self.config.transcriber.device = hw["device"]
                self.logger.info(f"Auto-selected transcriber device: {self.config.transcriber.device}")
                
            if self.config.audio.device == "auto":
                if hw["default_audio"]:
                    self.config.audio.device = hw["default_audio"]["name"]
                    self.logger.info(f"Auto-selected audio device: {self.config.audio.device}")
                else:
                    self.logger.warning("Auto-audio requested but no input devices found!")
                    self.config.audio.device = "default"

    def reload_config(self):
        self.logger.info("Reloading config (not fully implemented for worker yet)...")
        # In full version, we'd signal worker to reload model

    def quit(self):
        self.logger.info("Quitting...")
        self.running = False
        self.hotkey.stop()
        self.tray.stop()
        sys.exit(0)

def main():
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--test", action="store_true")
    args = parser.parse_args()

    if args.test:
        print("Running self-test (headless)...")
        # Self test needs adaptations for worker thread... 
        # just skipping deep test for now or running minimal
        d = SttDaemon()
        time.sleep(5) # give time for worker to load
        d.quit()
        return

    daemon = SttDaemon()
    daemon.start()

if __name__ == "__main__":
    main()
