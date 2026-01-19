#!/usr/bin/env python3
import sys
import yaml
from pathlib import Path
from stt.utils.discovery import discover_hardware

def main():
    print("=== Local Speech-To-Text Setup Wizard ===\n")
    
    BASE_DIR = Path(__file__).parent
    CONFIG_PATH = BASE_DIR / "config.yaml"
    
    if CONFIG_PATH.exists():
        resp = input(f"Config already exists at {CONFIG_PATH}. Overwrite? (y/N): ")
        if resp.lower() != 'y':
            print("Setup cancelled.")
            return

    print("Discovering hardware...")
    hw = discover_hardware()
    
    print(f"\nHardware Found:")
    print(f" - GPU VRAM: {hw['vram_gb']:.2f} GB")
    print(f" - Recommended Model: {hw['recommended_model']}")
    print(f" - Device: {hw['device']}")
    
    # Model Selection
    print("\n[1/3] Model Selection")
    print(f"Recommended for you: {hw['recommended_model']}")
    use_rec = input("Use recommendation? (Y/n): ")
    if use_rec.lower() == 'n':
        print("\nAvailable Models (approx VRAM req):")
        print("1. tiny.en (~1GB)")
        print("2. base.en (~1GB)")
        print("3. small.en (~2GB)")
        print("4. medium.en (~5GB)")
        print("5. large-v3-turbo (~10GB) [Recommended for 4090/5090]")
        choice = input("Select (1-5): ")
        models = {
            "1": "Systran/faster-whisper-tiny.en",
            "2": "Systran/faster-whisper-base.en",
            "3": "Systran/faster-whisper-small.en",
            "4": "Systran/faster-whisper-medium.en",
            "5": "deepdml/faster-whisper-large-v3-turbo-ct2"
        }
        selected_model = models.get(choice, hw['recommended_model'])
    else:
        selected_model = hw['recommended_model']

    # Audio Selection
    print("\n[2/3] Audio Selection")
    devices = hw['audio_devices']
    for i, dev in enumerate(devices):
        print(f"{i+1}. {dev['name']} (Ch: {dev['channels']}, Rate: {dev['rate']})")
    
    print(f"{len(devices)+1}. Auto-select (find working device at startup)")
    
    audio_choice = input(f"Select input device (1-{len(devices)+1}): ")
    try:
        idx = int(audio_choice) - 1
        if idx < len(devices):
            selected_audio = devices[idx]['name']
        else:
            selected_audio = "auto"
    except ValueError:
        selected_audio = "auto"

    # Final Config Generation
    print("\n[3/3] Generating config.yaml...")
    config = {
        "hotkey": {
            "keycode": "F14",
            "mode": "toggle"
        },
        "audio": {
            "device": selected_audio,
            "sample_rate": 16000,
            "channels": 1,
            "vad": {
                "enabled": True,
                "silence_threshold": 0.01,
                "silence_duration": 1.2,
                "max_chunk_duration": 15.0
            }
        },
        "transcriber": {
            "model": selected_model,
            "device": hw['device'],
            "beam_size": 5,
            "vad_filter": True,
            "language": "en"
        },
        "injector": {
            "backend": "xdotool",
            "char_delay_ms": 1
        },
        "feedback": {
            "beep_on_start": True,
            "beep_on_stop": True,
            "desktop_notifications": True
        },
        "logging": {
            "level": "INFO",
            "file": "stt.log"
        }
    }

    with open(CONFIG_PATH, "w") as f:
        yaml.dump(config, f, default_flow_style=False)
    
    print(f"\nSuccess! Config saved to {CONFIG_PATH}")
    print("\nYou can now start the STT service with:")
    print("  systemctl --user restart stt")

if __name__ == "__main__":
    main()
