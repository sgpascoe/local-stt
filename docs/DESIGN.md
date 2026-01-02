# Design Document

## 1. Architecture Overview

```
┌─────────────────────────────────────────────────────────────────┐
│                        STT Daemon                               │
├─────────────────────────────────────────────────────────────────┤
│                                                                 │
│  ┌──────────────┐    ┌──────────────┐    ┌──────────────────┐  │
│  │   HotkeyMgr  │───▶│   Recorder   │───▶│   Transcriber    │  │
│  │  (pynput)    │    │ (sounddevice)│    │ (faster-whisper) │  │
│  └──────────────┘    └──────────────┘    └──────────────────┘  │
│         │                                         │             │
│         │                                         ▼             │
│         │                              ┌──────────────────┐     │
│         │                              │    Injector      │     │
│         │                              │ (xdotool/wtype)  │     │
│         │                              └──────────────────┘     │
│         │                                         │             │
│         ▼                                         ▼             │
│  ┌──────────────────────────────────────────────────────────┐  │
│  │                    ConfigManager                         │  │
│  │                    (YAML config)                         │  │
│  └──────────────────────────────────────────────────────────┘  │
│                                                                 │
└─────────────────────────────────────────────────────────────────┘
```

---

## 2. Component Design

### 2.1 HotkeyManager (`hotkey.py`)

**Responsibility**: Listen for global keyboard events, detect custom mic key.

```python
class HotkeyManager:
    def __init__(self, keycode: int, callback: Callable)
    def start(self) -> None
    def stop(self) -> None
```

**Implementation Notes**:
- Uses `pynput.keyboard.Listener` for X11
- Falls back to `evdev` for Wayland if needed
- Maintains toggle state (recording/idle)
- Emits events: `on_start_recording`, `on_stop_recording`

### 2.2 AudioRecorder (`audio.py`)

**Responsibility**: Capture audio from Scarlett Solo, buffer until transcription.

```python
class AudioRecorder:
    def __init__(self, device: str, sample_rate: int = 16000)
    def start(self) -> None
    def stop(self) -> np.ndarray  # Returns audio buffer
    def get_buffer(self) -> np.ndarray
```

**Implementation Notes**:
- Uses `sounddevice` with PipeWire backend
- Resamples from 48kHz to 16kHz (Whisper native)
- Stores audio in circular buffer during recording
- Returns float32 numpy array normalized to [-1, 1]

### 2.3 Transcriber (`transcriber.py`)

**Responsibility**: Convert audio to text using Whisper.

```python
class Transcriber:
    def __init__(self, model_name: str, device: str = "cuda")
    def load_model(self) -> None
    def transcribe(self, audio: np.ndarray) -> str
    def unload_model(self) -> None
```

**Implementation Notes**:
- Model loaded at daemon start, kept in VRAM
- Uses `faster-whisper` with CTranslate2 backend
- Beam search with size 5 for accuracy
- VAD filter enabled to skip silence
- Returns punctuated, capitalized text

### 2.4 TextInjector (`injector.py`)

**Responsibility**: Type text into focused application.

```python
class TextInjector:
    def __init__(self, backend: Literal["xdotool", "wtype", "ydotool"])
    def inject(self, text: str, delay_ms: int = 0) -> None
```

**Implementation Notes**:
- Auto-detects display server (X11/Wayland)
- Escapes special characters for shell safety
- Configurable inter-character delay for slow apps
- Handles Unicode via clipboard fallback if needed

### 2.5 ConfigManager (`config.py`)

**Responsibility**: Load, validate, and provide configuration.

```python
@dataclass
class Config:
    hotkey_code: int
    audio_device: str
    model_name: str
    injector_backend: str
    beep_enabled: bool
    log_level: str

def load_config(path: Path) -> Config
```

---

## 3. Data Flow

```
1. User presses mic key
   └─▶ HotkeyManager.on_key_press()
       └─▶ Toggle state: IDLE → RECORDING
           └─▶ AudioRecorder.start()
               └─▶ [optional] Play start beep

2. User presses mic key again
   └─▶ HotkeyManager.on_key_press()
       └─▶ Toggle state: RECORDING → PROCESSING
           └─▶ AudioRecorder.stop() → audio_buffer
               └─▶ Transcriber.transcribe(audio_buffer) → text
                   └─▶ TextInjector.inject(text)
                       └─▶ Toggle state: PROCESSING → IDLE
                           └─▶ [optional] Play complete beep
```

---

## 4. Error Handling Strategy

| Error | Recovery |
|-------|----------|
| Audio device not found | Retry with exponential backoff, notify user |
| CUDA out of memory | Log error, suggest smaller model |
| Transcription timeout | Return partial result, notify user |
| Injection failure | Copy to clipboard as fallback |
| Config parse error | Use defaults, log warning |

---

## 5. Logging Strategy

```python
# Log levels by component
stt.main       - INFO   # Startup, shutdown
stt.hotkey     - DEBUG  # Key events
stt.audio      - DEBUG  # Buffer sizes, device events
stt.transcribe - INFO   # Transcription results, timing
stt.inject     - DEBUG  # Injection commands
```

Output format:
```
2025-01-02 14:40:00 [INFO] stt.main: Daemon started, model loaded in 2.3s
2025-01-02 14:40:05 [DEBUG] stt.hotkey: Toggle ON (keycode 125)
2025-01-02 14:40:08 [DEBUG] stt.hotkey: Toggle OFF (keycode 125)
2025-01-02 14:40:08 [INFO] stt.transcribe: "Hello world" (350ms, 2.1s audio)
```

---

## 6. Testing Strategy

### Unit Tests
- Each module has isolated tests with mocks
- Audio tests use pre-recorded WAV fixtures
- Hotkey tests simulate key events

### Integration Tests
- End-to-end with test audio files
- Verify transcription accuracy against ground truth
- Measure latency benchmarks

### Manual Verification
- Test across different applications (terminal, browser, LibreOffice)
- Verify Wayland and X11 compatibility
- Confirm Scarlett Solo detection and reconnection

---

## 7. Future Enhancements

1. **Voice commands**: "Delete that", "New line", "Period"
2. **Continuous mode**: Real-time streaming transcription
3. **Speaker adaptation**: Fine-tune on user's voice
4. **GUI tray app**: Visual indicator and settings
5. **Model hot-swap**: Change models without restart
