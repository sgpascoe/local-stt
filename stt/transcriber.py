import logging
from typing import Optional
import numpy as np
from faster_whisper import WhisperModel

logger = logging.getLogger("stt.transcriber")

class Transcriber:
    def __init__(self, config):
        self.config = config
        logger.info(f"Loading model: {config.model} on {config.device}...")
        
        device = config.device
        # Use float16 on CUDA for speed/memory efficiency, float32 on CPU
        compute_type = "float16" if device == "cuda" else "float32"

        try:
            self.model = WhisperModel(
                config.model, 
                device=device, 
                compute_type=compute_type
            )
            logger.info("Model loaded successfully.")
        except Exception as e:
            logger.error(f"Failed to load faster-whisper model: {e}")
            raise e

    def transcribe(self, audio_data, initial_prompt: Optional[str] = None):
        """
        Transcribe audio data (numpy array).
        """
        if len(audio_data) == 0:
            return ""

        try:
            # faster-whisper transcribe accepts numpy array (float32, 16kHz)
            # Returns a generator of segments
            segments, info = self.model.transcribe(
                audio_data, 
                beam_size=getattr(self.config, 'beam_size', 5),
                language=getattr(self.config, 'language', "en"),
                vad_filter=getattr(self.config, 'vad_filter', True),
                initial_prompt=initial_prompt or getattr(self.config, 'initial_prompt', None)
            )
            
            # Combine all segments into one string
            text_segments = [segment.text.strip() for segment in segments]
            text = " ".join(text_segments).strip()
            
            if text:
                logger.debug(f"Transcribed: '{text}' (Prob: {info.language_probability:.2f})")
                
            return text
        except Exception as e:
            logger.error(f"Transcription error: {e}")
            return ""
