import logging
import torch
import numpy as np
from transformers import pipeline

logger = logging.getLogger("stt.transcriber")

class Transcriber:
    def __init__(self, config):
        self.config = config
        logger.info(f"Loading model: {config.model} on {config.device}...")
        
        # Determine device for pipeline
        if config.device == "cuda":
            device = "cuda:0" 
        else:
            device = "cpu"
            
        torch_dtype = torch.float16 if config.device == "cuda" else torch.float32

        try:
            self.pipe = pipeline(
                "automatic-speech-recognition",
                model=config.model, 
                torch_dtype=torch_dtype,
                device=device,
                model_kwargs={"attn_implementation": "sdpa"},
                chunk_length_s=30, # Necessary for long audio
            )
            logger.info("Model loaded successfully.")
        except Exception as e:
            logger.error(f"Failed to load transformers pipeline: {e}")
            raise e

    def transcribe(self, audio_data):
        """
        Transcribe audio data (numpy array).
        """
        if len(audio_data) == 0:
            return ""

        try:
            # Transformers pipeline handles raw numpy arrays directly
            # It expects 16kHz audio
            result = self.pipe(
                audio_data, 
                batch_size=1, 
                return_timestamps=False,
                generate_kwargs={"language": self.config.language}
            )
            text = result["text"].strip()
            return text
        except Exception as e:
            logger.error(f"Transcription error: {e}")
            return ""
