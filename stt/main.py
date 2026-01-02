import sys
import os
import time
import logging
import threading
import queue
from pathlib import Path

# Ensure nVidia libraries are found (common issue with pip-installed ctranslate2)
try:
    import site
    site_packages = site.getsitepackages()[0]
    nvidia_libs = os.path.join(site_packages, "nvidia")
    if os.path.exists(nvidia_libs):
        for lib in ["cudnn", "cublas", "cudart"]:
            lib_path = os.path.join(nvidia_libs, lib, "lib")
            if os.path.exists(lib_path):
                current_ld = os.environ.get("LD_LIBRARY_PATH", "")
                os.environ["LD_LIBRARY_PATH"] = f"{lib_path}:{current_ld}"
except Exception:
    pass

from .config import load_config, setup_logging
from .audio import AudioRecorder
from .transcriber import Transcriber
from .hotkey import HotkeyManager
from .injector import TextInjector
from .tray import TrayManager
from .indicator import RecordingIndicator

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
        
        # Audio with streaming callback
        vad = self.config.audio.vad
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
            on_reload=self.reload_config
        )
        
        # Visual recording indicator
        self.indicator = RecordingIndicator()
        
        # State
        self.running = True
        self.recording_state = False
        self.enabled = True
        
        # Processing Queue & Worker
        self.queue = queue.Queue()
        self.worker_thread = threading.Thread(target=self._worker_loop, daemon=True)
        self.worker_thread.start()

    def _worker_loop(self):
        """Dedicated thread for model loading and inference."""
        self.logger.info("Worker thread started. Initializing model...")
        try:
            # Initialize model here to ensure CUDA context belongs to this thread
            self.transcriber = Transcriber(self.config.transcriber)
            self.logger.info("Model ready.")
        except Exception as e:
            self.logger.error(f"Failed to load model in worker: {e}")
            self.tray.update_status(recording=False, processing=False, error=True)
            return

        while self.running:
            try:
                # Wait for audio buffer
                audio = self.queue.get(timeout=1.0)
                if audio is None: continue # Sentinel or timeout handling
                
                self._process_transcription(audio)
                self.queue.task_done()
            except queue.Empty:
                continue
            except Exception as e:
                self.logger.error(f"Worker error: {e}")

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
            text = self.transcriber.transcribe(audio_buffer)
            
            if text:
                # Hallucination Filter: Whisper Tiny/Large sometimes outputs 'you' or 'you.' 
                # for noise/silence on short clips.
                # segments = self.audio.frames # Not really accessible like this, but we can check duration
                clean_text = text.lower().strip(" .?!")
                if clean_text == "you" and len(audio_buffer) / self.config.audio.sample_rate < 1.0:
                    self.logger.info("Hallucination filtered: 'you'")
                    self.tray.update_status(recording=self.recording_state, processing=False)
                    return # Use return instead of continue to exit this function

                self.logger.info(f"Injecting: '{text}'")
                self.tray.update_status(recording=self.recording_state, processing=True)
                self.injector.inject(text + " ")
                self.tray.update_status(recording=self.recording_state, processing=False)
            
        except Exception as e:
            self.logger.error(f"Error processing audio: {e}")
            self.tray.update_status(recording=False, processing=False, error=True)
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

    def _on_toggle_enabled(self, enabled: bool):
        """Toggle enabled state."""
        self.enabled = enabled
        self.logger.info(f"System {'enabled' if enabled else 'disabled'}")
        self.tray.update_enabled(enabled)
        
        # If disabled while recording, stop immediately
        if not enabled and self.recording_state:
            self.toggle_recording()

    def _on_hotkey_trigger(self, action: str):
        if not self.enabled:
            return  # Ignore hotkeys when disabled
            
        if action == "start":
            self.logger.info(">>> START RECORDING")
            self.recording_state = True
            self.tray.update_status(recording=True, processing=False)
            self.indicator.show()  # Show visual indicator
            if self.config.feedback.beep_on_start:
                 print("\a", end="", flush=True)
            self.audio.start()
            
        elif action == "stop":
            self.logger.info("<<< STOP RECORDING")
            self.recording_state = False
            self.tray.update_status(recording=False, processing=True)
            self.indicator.hide()  # Hide visual indicator
            if self.config.feedback.beep_on_stop:
                 print("\a", end="", flush=True)
            
            # Stop audio and put in queue
            # We do this in a distinct thread to not block the hotkey listener 
            # while waiting for audio.stop logic? 
            # Actually audio.stop is fast. But putting to queue is fast too.
            # Let's do it safely.
            threading.Thread(target=self._collect_and_queue).start()

    def _collect_and_queue(self):
        try:
            audio_buffer = self.audio.stop()
            self.queue.put(audio_buffer)
        except Exception as e:
            self.logger.error(f"Error collecting audio: {e}")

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
