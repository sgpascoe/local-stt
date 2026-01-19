# Local Speech-To-Text

A high-accuracy, system-wide speech-to-text daemon for Linux (Mint, Ubuntu, Fedora, Arch, etc.) using local GPU/CPU inference.

## Features

- **Toggle hotkey**: Press custom key to start/stop recording (Keyboard & Mouse click supported).
- **Universal Linux**: Hardware-aware setup automatically recommends the best Whisper model based on your VRAM.
- **High accuracy**: Uses `faster-whisper` for near-instant transcription.
- **System-wide**: Types transcribed text into any focused application.
- **Privacy-first**: 100% local processing, no cloud APIs.

## Quick Start

```bash
# Install dependencies
pip install -r requirements.txt

# Run the interactive setup wizard
# This scans your hardware (VRAM/CPU), recommends and HELPS DOWNLOAD the best model.
python setup.py

# Run the daemon
python -m stt.main
```

## Project Structure

```
Local Speech To Text/
├── docs/                    # Documentation
│   ├── DESIGN.md           # Architecture & design decisions
│   └── REQUIREMENTS.md     # Functional & non-functional requirements
├── stt/                    # Source code
│   ├── __init__.py
│   ├── main.py             # Entry point
│   ├── config.py           # Configuration loader
│   ├── audio.py            # Audio capture (Scarlett Solo)
│   ├── transcriber.py      # Whisper transcription engine
│   ├── hotkey.py           # Global hotkey listener
│   └── injector.py         # Text injection (xdotool/wtype)
├── tests/                  # Unit tests
├── config.example.yaml     # Example configuration
├── requirements.txt        # Python dependencies
└── README.md              # This file
```

## License

MIT
