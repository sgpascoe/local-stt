import yaml
import logging
from pathlib import Path
from dataclasses import dataclass
from typing import Optional, Literal

@dataclass
class HotkeyConfig:
    keycode: Optional[int | str]
    mode: Literal["toggle", "push"]

@dataclass
class VADConfig:
    enabled: bool = True
    silence_threshold: float = 0.01
    silence_duration: float = 0.7
    max_chunk_duration: float = 3.0

@dataclass
class AudioConfig:
    device: str # index or name or "auto"
    sample_rate: int
    channels: int
    vad: Optional[VADConfig] = None

@dataclass
class TranscriberConfig:
    model: str # model name or "auto"
    device: str # "cuda", "cpu", or "auto"
    beam_size: int
    vad_filter: bool
    language: str

@dataclass
class InjectorConfig:
    backend: str
    char_delay_ms: int

@dataclass
class FeedbackConfig:
    beep_on_start: bool
    beep_on_stop: bool
    desktop_notifications: bool

@dataclass
class LoggingConfig:
    level: str
    file: Optional[str]

@dataclass
class Config:
    hotkey: HotkeyConfig
    audio: AudioConfig
    transcriber: TranscriberConfig
    injector: InjectorConfig
    feedback: FeedbackConfig
    logging: LoggingConfig

def load_config(path: Path) -> Config:
    """Load configuration from a YAML file."""
    if not path.exists():
        raise FileNotFoundError(f"Config file not found: {path}")

    with open(path, "r") as f:
        data = yaml.safe_load(f)

    # Parse audio config with nested VAD
    audio_data = data["audio"].copy()
    vad_data = audio_data.pop("vad", None)
    vad_config = VADConfig(**vad_data) if vad_data else None

    return Config(
        hotkey=HotkeyConfig(**data["hotkey"]),
        audio=AudioConfig(**audio_data, vad=vad_config),
        transcriber=TranscriberConfig(**data["transcriber"]),
        injector=InjectorConfig(**data["injector"]),
        feedback=FeedbackConfig(**data["feedback"]),
        logging=LoggingConfig(**data["logging"]),
    )

def setup_logging(config: LoggingConfig) -> None:
    """Configure logging based on settings."""
    handlers = [logging.StreamHandler()]
    if config.file:
        handlers.append(logging.FileHandler(config.file))

    logging.basicConfig(
        level=getattr(logging, config.level.upper()),
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        handlers=handlers
    )
