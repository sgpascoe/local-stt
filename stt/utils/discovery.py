import logging
import shutil
import subprocess
import torch
import sounddevice as sd
from typing import Dict, Any, List, Optional

logger = logging.getLogger("stt.discovery")

def get_vram_gb() -> float:
    """Get total VRAM in GB."""
    if torch.cuda.is_available():
        try:
            # torch returns bytes
            return torch.cuda.get_device_properties(0).total_memory / (1024**3)
        except Exception as e:
            logger.debug(f"Torch VRAM detection failed: {e}")
    
    # Fallback to nvidia-smi
    if shutil.which("nvidia-smi"):
        try:
            cmd = "nvidia-smi --query-gpu=memory.total --format=csv,noheader,nounits"
            res = subprocess.check_output(cmd.split()).decode().strip()
            # nvidia-smi returns MiB
            return float(res.split('\n')[0]) / 1024.0
        except Exception as e:
            logger.debug(f"nvidia-smi VRAM detection failed: {e}")
            
    return 0.0

def get_audio_devices() -> List[Dict[str, Any]]:
    """List all available audio input devices."""
    devices = []
    try:
        sd_devices = sd.query_devices()
        for i, dev in enumerate(sd_devices):
            if dev.get('max_input_channels', 0) > 0:
                devices.append({
                    "id": i,
                    "name": dev.get('name'),
                    "channels": dev.get('max_input_channels'),
                    "rate": int(dev.get('default_samplerate'))
                })
    except Exception as e:
        logger.error(f"Error querying audio devices: {e}")
    return devices

def recommend_model(vram_gb: float) -> str:
    """Recommend a Whisper model based on VRAM."""
    if vram_gb >= 12.0:
        # High end cards (3090/4090/5090)
        return "deepdml/faster-whisper-large-v3-turbo-ct2"
    elif vram_gb >= 6.0:
        # Mid-high end
        return "Systran/faster-whisper-large-v3"
    elif vram_gb >= 3.5:
        # Mid range
        return "Systran/faster-whisper-medium.en"
    elif vram_gb >= 1.5:
        # Low range
        return "Systran/faster-whisper-small.en"
    else:
        # Very low VRAM or CPU-only
        return "Systran/faster-whisper-base.en"

def discover_hardware() -> Dict[str, Any]:
    """Perform full hardware discovery."""
    vram = get_vram_gb()
    audio = get_audio_devices()
    
    return {
        "vram_gb": vram,
        "recommended_model": recommend_model(vram),
        "device": "cuda" if vram > 0 else "cpu",
        "audio_devices": audio,
        "default_audio": audio[0] if audio else None
    }

if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    info = discover_hardware()
    print("\n--- Hardware Discovery ---")
    print(f"VRAM: {info['vram_gb']:.2f} GB")
    print(f"Device: {info['device']}")
    print(f"Recommended Model: {info['recommended_model']}")
    print(f"Audio Devices Found: {len(info['audio_devices'])}")
    if info['default_audio']:
        print(f"Default Audio: {info['default_audio']['name']}")
