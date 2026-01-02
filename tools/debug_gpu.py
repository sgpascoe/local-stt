import torch
from transformers import pipeline
import numpy as np
import logging

logging.basicConfig(level=logging.INFO)

print("Check CUDA available:", torch.cuda.is_available())
if torch.cuda.is_available():
    print("Device:", torch.cuda.get_device_name(0))

from transformers import WhisperProcessor, WhisperForConditionalGeneration

print("Loading model/processor explicitly (Specific Classes)...")
try:
    model_id = "openai/whisper-tiny"
    processor = WhisperProcessor.from_pretrained(model_id, use_fast=False)
    model = WhisperForConditionalGeneration.from_pretrained(
        model_id, 
        torch_dtype=torch.float16, 
        low_cpu_mem_usage=True, 
        use_safetensors=True
    ).to("cuda")

    print("Model loaded. Transcribing silence...")
    
    # Generate dummy input features
    audio = np.zeros(16000*2, dtype=np.float32)
    input_features = processor(audio, sampling_rate=16000, return_tensors="pt").input_features.to("cuda").to(torch.float16) # Cast input to float16
    
    predicted_ids = model.generate(input_features)
    transcription = processor.batch_decode(predicted_ids, skip_special_tokens=True)[0]
    
    print(f"Result: '{transcription}'")

except Exception as e:
    print(f"Error: {e}")
