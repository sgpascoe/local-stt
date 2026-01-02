# Local Speech-To-Text

A high-accuracy, system-wide speech-to-text daemon for Linux using local GPU inference.

## Features

- **Toggle hotkey**: Press custom key to start/stop recording
- **High accuracy**: Uses cutting-edge Whisper models on RTX 5090
- **System-wide**: Types transcribed text into any focused application
- **Privacy-first**: 100% local processing, no cloud APIs

## Quick Start

```bash
# Install dependencies
pip install -r requirements.txt

# Configure your settings
cp config.example.yaml config.yaml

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
