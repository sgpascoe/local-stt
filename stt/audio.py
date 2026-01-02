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
        
        self._find_device()

    def _find_device(self) -> None:
        """Find the audio device ID by name substring."""
        devices = sd.query_devices()
        logger.debug(f"Available audio devices: {[d['name'] for d in devices]}")
        
        for idx, device in enumerate(devices):
            if self.device_name.lower() in device["name"].lower() and device["max_input_channels"] > 0:
                self.device_id = idx
                logger.info(f"Found audio device: {device['name']} (ID: {idx})")
                return
        
        logger.warning(f"Device '{self.device_name}' not found. Using default input device.")
        self.device_id = None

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
        
        # Flatten to mono
        if audio.ndim > 1:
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
            
            if audio.ndim > 1:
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
        
        try:
            self.stream = sd.InputStream(
                device=self.device_id,
                samplerate=self.sample_rate,
                channels=self.channels,
                callback=self._callback,
                blocksize=int(self.sample_rate * 0.1)  # 100ms blocks for responsive VAD
            )
            self.stream.start()
            logger.debug("Recording started (streaming mode)")
        except Exception as e:
            logger.error(f"Failed to start recording: {e}")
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
                
                if audio.ndim > 1:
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
