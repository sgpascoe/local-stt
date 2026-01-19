#!/usr/bin/env python3
import sys
import yaml
import os
import shutil
from pathlib import Path
from stt.utils.discovery import discover_hardware
def check_dependencies():
    """Check for required system binaries."""
    print("\n--- System Dependency Check ---")
    session_type = os.environ.get("XDG_SESSION_TYPE", "").lower()
    
    deps = ["ffmpeg"]
    if session_type == "wayland":
        deps.append("wtype")
    else:
        deps.append("xdotool")
        
    missing = []
    for dep in deps:
        if shutil.which(dep):
            print(f" [V] {dep} found.")
        else:
            print(f" [X] {dep} NOT FOUND.")
            missing.append(dep)
            
    if missing:
        print("\nWarning: Some system tools are missing.")
        install = input(f"Would you like me to try and install {' '.join(missing)} automatically? (Y/n): ")
        if install.lower() != 'n':
            pkg_manager = None
            if shutil.which("apt"):
                pkg_manager = "apt"
                cmd = ["sudo", "apt", "update", "&&", "sudo", "apt", "install", "-y"] + missing
            elif shutil.which("pacman"):
                pkg_manager = "pacman"
                cmd = ["sudo", "pacman", "-Sy", "--noconfirm"] + missing
            elif shutil.which("dnf"):
                pkg_manager = "dnf"
                cmd = ["sudo", "dnf", "install", "-y"] + missing
                
            if pkg_manager:
                print(f"Installing missing tools via {pkg_manager}...")
                try:
                    # pkg_manager commands might need shell=True for '&&' in apt
                    cmd_str = " ".join(cmd)
                    subprocess.run(cmd_str, shell=True, check=True)
                    print("Installation successful!")
                except Exception as e:
                    print(f"Failed to install tools: {e}")
                    print("Please install them manually using the appropriate package manager for your system.")
            else:
                print("Could not detect a supported package manager (apt, pacman, dnf). Please install tools manually.")
    else:
        print(" All system dependencies satisfied.")

def main():
    print("=== Local Speech-To-Text Setup Wizard ===\n")
    
    BASE_DIR = Path(__file__).parent
    CONFIG_PATH = BASE_DIR / "config.yaml"
    
    check_dependencies()
    
    if CONFIG_PATH.exists():
        resp = input(f"\nConfig already exists at {CONFIG_PATH}. Overwrite? (y/N): ")
        if resp.lower() != 'y':
            print("Setup cancelled.")
            return

    print("\nDiscovering hardware...")
    hw = discover_hardware()
    
    print(f"\nHardware Found:")
    print(f" - GPU VRAM: {hw['vram_gb']:.2f} GB")
    print(f" - Recommended Model: {hw['recommended_model']}")
    print(f" - Device: {hw['device']}")
    
    # Model Selection
    print("\n[1/4] Model Selection")
    print(f"Recommended for you: {hw['recommended_model']}")
    use_rec = input("Use recommendation? (Y/n): ")
    if use_rec.lower() == 'n':
        print("\nAvailable Models (approx. download size):")
        print("1. base.en (~140MB) - Lowest quality, very fast")
        print("2. small.en (~460MB) - Good for most systems")
        print("3. medium.en (~1.5GB) - High accuracy")
        print("4. large-v3 (~1.5GB) - Maximum accuracy (X11 only)")
        print("5. large-v3-turbo (~1.5GB) - Maximum speed + accuracy [Best for 3090/4090/5090]")
        choice = input("Select (1-5): ")
        models = {
            "1": "Systran/faster-whisper-base.en",
            "2": "Systran/faster-whisper-small.en",
            "3": "Systran/faster-whisper-medium.en",
            "4": "Systran/faster-whisper-large-v3",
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

    # Model Download
    print("\n[3/4] Model Download")
    print(f"The system will now verify/download the selected model: {selected_model}")
    print("Note: This may take several minutes depending on your internet speed.")
    
    do_download = input("Start download/verification now? (Y/n): ")
    if do_download.lower() != 'n':
        try:
            from faster_whisper import WhisperModel
            import os
            
            # Use CPU for download to avoid CUDA dependencies during setup
            # This will download and cache the model in ~/.cache/huggingface/hub
            print(f"Downloading {selected_model}...")
            # We don't need to keep the object, just trigger the download
            WhisperModel(selected_model, device="cpu", compute_type="int8")
            print("Model download/verification complete!")
        except ImportError:
            print("Error: faster-whisper not installed. Skipping download (will happen at runtime).")
        except Exception as e:
            print(f"Model download encountered an issue: {e}")
            print("The system will try again when you start the service.")
    else:
        print("Skipping download. The model will be downloaded automatically when you first start the system.")

    # Final Config Generation
    print("\n[4/4] Generating config.yaml...")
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
