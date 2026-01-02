# Requirements Document

## Overview

A local speech-to-text daemon that provides system-wide voice dictation with high accuracy using GPU-accelerated Whisper models.

---

## Functional Requirements

### FR-1: Audio Capture
- **FR-1.1**: Capture audio exclusively from Focusrite Scarlett Solo USB interface
- **FR-1.2**: Use PipeWire/PulseAudio for audio routing
- **FR-1.3**: Record at 16kHz sample rate (Whisper native format)
- **FR-1.4**: Support configurable silence detection threshold

### FR-2: Hotkey Control
- **FR-2.1**: Listen for global hotkey from any application
- **FR-2.2**: Support toggle mode (press to start, press to stop)
- **FR-2.3**: Accept custom keycode from keyboard (mic key)
- **FR-2.4**: Provide audio feedback (optional beep) on state change

### FR-3: Transcription
- **FR-3.1**: Use faster-whisper with GPU acceleration (CUDA)
- **FR-3.2**: Support multiple model sizes (medium.en, large-v3-turbo)
- **FR-3.3**: Keep model loaded in VRAM for instant inference
- **FR-3.4**: Process audio immediately after recording stops

### FR-4: Text Injection
- **FR-4.1**: Type transcribed text into currently focused application
- **FR-4.2**: Support both X11 (xdotool) and Wayland (wtype/ydotool)
- **FR-4.3**: Handle special characters and punctuation correctly
- **FR-4.4**: Configurable typing delay for compatibility

### FR-5: Configuration
- **FR-5.1**: YAML-based configuration file
- **FR-5.2**: Hot-reload configuration without restart
- **FR-5.3**: Command-line argument overrides

---

## Non-Functional Requirements

### NFR-1: Performance
- **NFR-1.1**: Transcription latency < 500ms for 10-second audio
- **NFR-1.2**: Model loading < 3 seconds on RTX 5090
- **NFR-1.3**: Idle memory usage < 100MB (model in VRAM)

### NFR-2: Reliability
- **NFR-2.1**: Graceful recovery from audio device disconnect
- **NFR-2.2**: Automatic reconnection to Scarlett Solo
- **NFR-2.3**: No data loss on unexpected shutdown

### NFR-3: Accuracy
- **NFR-3.1**: Target WER < 8% for clear English speech
- **NFR-3.2**: Support punctuation and capitalization
- **NFR-3.3**: Handle natural speech patterns (hesitation, correction)

### NFR-4: Maintainability
- **NFR-4.1**: Modular architecture with clear separation of concerns
- **NFR-4.2**: Comprehensive logging with configurable levels
- **NFR-4.3**: Type hints throughout codebase
- **NFR-4.4**: Unit test coverage > 80%

### NFR-5: Usability
- **NFR-5.1**: Single command to start daemon
- **NFR-5.2**: Systemd service for autostart
- **NFR-5.3**: Desktop notification on state changes

---

## Hardware Requirements

| Component | Specification |
|-----------|--------------|
| **GPU** | NVIDIA RTX 5090 (32GB VRAM) |
| **Audio** | Focusrite Scarlett Solo USB |
| **OS** | Linux (Wayland/X11) |

---

## Model Selection

Based on January 2025 benchmarks:

| Model | WER | Speed | VRAM | Selection |
|-------|-----|-------|------|-----------|
| Canary Qwen 2.5B | 5.63% | Fast | ~5GB | Best accuracy but NeMo dependency issues with RTX 5090 |
| **Whisper large-v3-turbo** | 7.75% | 8x faster | ~2GB | **PRIMARY CHOICE** |
| Distil-Whisper large-v3.en | ~8% | 6x faster | ~1GB | Fallback for speed |

**Decision**: Use `deepdml/faster-whisper-large-v3-turbo-ct2` for optimal accuracy/speed on RTX 5090.

---

## Audio Device Configuration

```
Device: Focusrite Scarlett Solo USB
PipeWire Source: alsa_input.usb-Focusrite_Scarlett_Solo_USB_Y714MAU0C6FEDB-00.iec958-stereo
Format: s32le 2ch 48000Hz (resampled to 16kHz)
```
