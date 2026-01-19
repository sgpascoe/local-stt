import logging
import sounddevice as sd
import numpy as np
import threading
import scipy.signal
from typing import Optional, Callable
import time

logger = logging.getLogger("stt.audio")

class AudioRecorder:
    """Audio recorder with VAD-based streaming support."""
    
    def __init__(
        self, 
        device_name: str, 
        sample_rate: int = 16000, 
        channels: int = 1,
        on_chunk_ready: Optional[Callable[[np.ndarray], None]] = None,
        silence_threshold: float = 0.01,
        silence_duration: float = 0.7,
        max_chunk_duration: float = 3.0  # Force flush every N seconds even during speech
    ):
        self.device_name = device_name
        self.sample_rate = sample_rate
        self.channels = channels
        self.on_chunk_ready = on_chunk_ready
        self.silence_threshold = silence_threshold
        self.silence_duration = silence_duration
        self.max_chunk_duration = max_chunk_duration
        
        self.frames: list[np.ndarray] = []
        self.recording = False
        self.lock = threading.Lock()
        self.stream: Optional[sd.InputStream] = None
        
        # VAD state
        self.last_voice_time = 0.0
        self.has_voice_activity = False
        self.chunk_start_time = 0.0  # Track when current chunk started
        
        self.device_id = self._find_device()
        # Only warn if we specifically asked for a device and didn't find it
        is_default = not self.device_name or self.device_name.lower() in ["system default", "default", "pulse"]
        if self.device_id is None and not is_default:
            logger.warning(f"Device '{self.device_name}' not found during initialization. Will retry on start.")

    def _find_device(self) -> tuple[Optional[int], bool]:
        """Find the audio device ID, preferring standard bridges for stability.
        Returns (device_id, is_preferred)
        """
        target_name = (self.device_name or "default").lower()
        is_default_request = target_name in ["system default", "default", "pulse"]
        
        try:
            # Force a fresh query to see newly connected/initialized hardware
            devices = sd.query_devices()
            
            if is_default_request:
                # Returning None forces sounddevice to use the system default
                logger.info("Using native system default audio device (None)")
                return None, True

            # Look for a specific device by name
            import re
            def clean_name(name):
                # Remove (hw:X,Y) patterns which are volatile across reboots
                return re.sub(r'\s*\(hw:\d+,\d+\)', '', name).lower().strip()

            target_clean = clean_name(target_name)
            for idx, device in enumerate(devices):
                device_raw_name = device["name"]
                device_clean = clean_name(device_raw_name)
                
                if (target_clean in device_clean) and device["max_input_channels"] > 0:
                    logger.info(f"Found specific audio device: {device_raw_name} (ID: {idx})")
                    return idx, True
            
            # If specific device not found, try to find the PulseAudio/Pipewire bridge
            for idx, device in enumerate(devices):
                if "pulse" in device["name"].lower() and device["max_input_channels"] > 0:
                    logger.warning(f"Target device '{self.device_name}' not found. Falling back to PulseAudio bridge (ID: {idx})")
                    return idx, False

            # Last resort fallback to ALSA default (often silent/dummy on boot)
            for idx, device in enumerate(devices):
                if "default" in device["name"].lower() and device["max_input_channels"] > 0:
                    logger.warning(f"Target device '{self.device_name}' not found. Falling back to ALSA default (ID: {idx})")
                    return idx, False
                    
        except Exception as e:
            logger.error(f"Error querying audio devices: {e}")
            
        return None, False

    def set_device(self, device_name: str) -> bool:
        """Update the target device dynamically. Returns True."""
        self.device_name = device_name
        self.device_id, self.is_preferred = self._find_device()
        return True

    def _callback(self, indata, frames, time_info, status):
        """Audio stream callback with VAD logic."""
        if status:
            logger.warning(f"Audio status: {status}")
        
        if not self.recording:
            return
            
        # Calculate RMS for voice activity detection
        rms = np.sqrt(np.mean(indata**2))
        current_time = time.time()
        
        # Debug: Log RMS every ~0.5s (every 5 blocks at 100ms each)
        if not hasattr(self, '_rms_log_counter'):
            self._rms_log_counter = 0
        self._rms_log_counter += 1
        if self._rms_log_counter % 5 == 0:
            logger.debug(f"RMS: {rms:.4f} (threshold: {self.silence_threshold})")
        
        with self.lock:
            self.frames.append(indata.copy())
            
            if rms > self.silence_threshold:
                # Voice detected
                self.has_voice_activity = True
                self.last_voice_time = current_time
            
            # Check for flush conditions
            should_flush = False
            chunk_elapsed = current_time - self.chunk_start_time
            
            # Condition 1: Silence after voice activity
            if self.has_voice_activity and rms <= self.silence_threshold:
                silence_elapsed = current_time - self.last_voice_time
                if silence_elapsed >= self.silence_duration:
                    logger.info(f"Silence detected ({silence_elapsed:.2f}s), flushing buffer")
                    should_flush = True
            
            # Condition 2: Max duration exceeded (force flush during continuous speech)
            if self.has_voice_activity and chunk_elapsed >= self.max_chunk_duration:
                logger.info(f"Max duration ({chunk_elapsed:.1f}s), flushing buffer")
                should_flush = True
            
            if should_flush:
                self._flush_buffer()

    def _flush_buffer(self) -> None:
        """Extract current buffer and send for transcription."""
        if not self.frames or not self.on_chunk_ready:
            return
            
        # Collect frames
        audio = np.concatenate(self.frames, axis=0)
        self.frames = []
        self.has_voice_activity = False
        self.chunk_start_time = time.time()  # Reset for next chunk
        
        # Downmix to mono if needed
        if audio.ndim > 1 and audio.shape[1] > 1:
            audio = audio.mean(axis=1)
        elif audio.ndim > 1:
            audio = audio.flatten()
        
        # Resample to 16kHz if needed
        if self.sample_rate != 16000:
            num_samples = int(len(audio) * 16000 / self.sample_rate)
            audio = scipy.signal.resample(audio, num_samples)
        
        audio = audio.astype(np.float32)
        
        # Only send if meaningful audio (>0.5s to avoid hallucination)
        if len(audio) / 16000 > 0.5:
            logger.debug(f"Flushing {len(audio) / 16000:.2f}s audio chunk")
            # Call the callback in a separate thread to not block audio
            threading.Thread(target=self.on_chunk_ready, args=(audio,), daemon=True).start()

    def peek_buffer(self) -> np.ndarray:
        """Get a copy of current buffer WITHOUT clearing it. Used for streaming preview."""
        with self.lock:
            if not self.frames:
                return np.array([], dtype=np.float32)
            
            audio = np.concatenate(self.frames, axis=0)
            
            if audio.ndim > 1 and audio.shape[1] > 1:
                audio = audio.mean(axis=1)
            elif audio.ndim > 1:
                audio = audio.flatten()
                
            if self.sample_rate != 16000:
                num_samples = int(len(audio) * 16000 / self.sample_rate)
                audio = scipy.signal.resample(audio, num_samples)
                
            return audio.astype(np.float32)

    def start(self) -> None:
        """Start recording."""
        with self.lock:
            self.frames = []
            self.recording = True
            self.has_voice_activity = False
            self.last_voice_time = time.time()
            self.chunk_start_time = time.time()  # Start timer for max duration
            
            # Always attempt to re-resolve the device if we aren't using the preferred one.
            # This allows the daemon to "recover" once the USB device is plugged in or ready.
            if not getattr(self, 'is_preferred', False) or self.device_id is None:
                new_id, is_preferred = self._find_device()
                if is_preferred or new_id != self.device_id:
                    if is_preferred and not getattr(self, 'is_preferred', False):
                        logger.info(f"Target audio device '{self.device_name}' recovered! Switching to ID: {new_id}")
                    self.device_id = new_id
                    self.is_preferred = is_preferred
        
        try:
            self.stream = sd.InputStream(
                device=self.device_id,
                samplerate=self.sample_rate,
                channels=self.channels,
                callback=self._callback,
                blocksize=int(self.sample_rate * 0.1)  # 100ms blocks for responsive VAD
            )
            self.stream.start()
            logger.debug(f"Recording started on device ID: {self.device_id} (Preferred: {self.is_preferred})")
        except Exception as e:
            logger.warning(f"Initial attempt to start recording failed: {e}. Retrying device resolution...")
            try:
                # One-time retry: Re-resolve device and try again
                self.device_id, self.is_preferred = self._find_device()
                self.stream = sd.InputStream(
                    device=self.device_id,
                    samplerate=self.sample_rate,
                    channels=self.channels,
                    callback=self._callback,
                    blocksize=int(self.sample_rate * 0.1)
                )
                self.stream.start()
                logger.info(f"Successfully started recording after device re-resolution (ID: {self.device_id})")
            except Exception as e2:
                logger.error(f"Failed to start recording after retry: {e2}")
                self.recording = False
                raise


    def stop(self) -> np.ndarray:
        """Stop recording and return any remaining audio buffer."""
        logger.debug("Stopping recording...")
        
        with self.lock:
            self.recording = False
            remaining_audio = None
            
            if self.frames:
                audio = np.concatenate(self.frames, axis=0)
                self.frames = []
                
                if audio.ndim > 1 and audio.shape[1] > 1:
                    audio = audio.mean(axis=1)
                elif audio.ndim > 1:
                    audio = audio.flatten()
                
                if self.sample_rate != 16000:
                    num_samples = int(len(audio) * 16000 / self.sample_rate)
                    audio = scipy.signal.resample(audio, num_samples)
                
                remaining_audio = audio.astype(np.float32)
        
        if self.stream:
            self.stream.stop()
            self.stream.close()
            self.stream = None
        
        if remaining_audio is not None and len(remaining_audio) / 16000 > 0.3:
            logger.info(f"Returning final {len(remaining_audio) / 16000:.2f}s of audio")
            return remaining_audio
        
        return np.array([], dtype=np.float32)
