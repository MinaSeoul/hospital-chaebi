import io
import os
import re
import threading
import time
import wave
from dataclasses import dataclass, field
from pathlib import Path


MAX_AUDIO_BYTES = 2 * 1024 * 1024
MAX_AUDIO_SECONDS = 30
STT_TIMEOUT_SECONDS = 60
_slot = threading.BoundedSemaphore(1)
DEFAULT_MODEL_DIR = Path(__file__).resolve().parents[2] / 'data/models/whisper'


class SpeechError(Exception):
    def __init__(self, status_code: int, code: str, message: str):
        super().__init__(message)
        self.status_code = status_code
        self.code = code
        self.message = message


@dataclass(frozen=True)
class AudioClip:
    wav: bytes
    pcm: bytes
    duration_seconds: float


@dataclass(frozen=True)
class SpeechSettings:
    provider: str
    key: str = field(default='', repr=False)
    region: str = ''
    whisper_model: str = 'small'
    model_dir: Path = DEFAULT_MODEL_DIR

    @classmethod
    def from_environment(cls):
        provider = os.environ.get('STT_PROVIDER', 'azure').strip()
        if provider not in {'azure', 'faster-whisper'}:
            raise SpeechError(503, 'stt_not_configured', 'STT_PROVIDER 설정을 확인해 주세요.')
        key = os.environ.get('SPEECH_KEY', '').strip()
        region = os.environ.get('SPEECH_REGION', '').strip()
        if provider == 'azure' and (not key or not re.fullmatch(r'[a-z0-9]+', region)):
            raise SpeechError(503, 'stt_not_configured', 'SPEECH_KEY와 SPEECH_REGION 설정이 필요합니다.')
        model = os.environ.get('WHISPER_MODEL', 'small').strip()
        if provider == 'faster-whisper' and model not in {
            'tiny', 'base', 'small', 'medium', 'large-v2', 'large-v3', 'large-v3-turbo', 'turbo',
        }:
            raise SpeechError(503, 'stt_not_configured', 'WHISPER_MODEL에 지원하는 다국어 모델을 지정해 주세요.')
        directory = Path(os.environ.get('WHISPER_MODEL_DIR') or DEFAULT_MODEL_DIR).resolve()
        return cls(provider, key, region, model, directory)


def read_audio(data: bytes) -> AudioClip:
    if len(data) > MAX_AUDIO_BYTES:
        raise SpeechError(413, 'audio_too_large', '음성 파일은 2MB 이하여야 합니다.')
    try:
        with wave.open(io.BytesIO(data), 'rb') as source:
            if (source.getnchannels(), source.getsampwidth(), source.getframerate(), source.getcomptype()) != (1, 2, 16000, 'NONE'):
                raise SpeechError(415, 'unsupported_audio', '16kHz·16비트·모노 PCM WAV 파일이 필요합니다.')
            frames = source.getnframes()
            if frames == 0:
                raise SpeechError(400, 'empty_audio', '녹음된 음성이 없습니다.')
            if frames > 16000 * MAX_AUDIO_SECONDS:
                raise SpeechError(413, 'audio_too_long', '녹음은 30초 이하여야 합니다.')
            pcm = source.readframes(frames)
            if len(pcm) != frames * 2:
                raise SpeechError(400, 'invalid_audio', '음성 파일이 완전하지 않습니다. 다시 녹음해 주세요.')
    except (wave.Error, EOFError, OSError):
        raise SpeechError(415, 'unsupported_audio', '올바른 PCM WAV 파일이 필요합니다.') from None
    output = io.BytesIO()
    with wave.open(output, 'wb') as target:
        target.setparams((1, 2, 16000, frames, 'NONE', 'not compressed'))
        target.writeframes(pcm)
    return AudioClip(output.getvalue(), pcm, frames / 16000)


def transcribe(clip: AudioClip, settings: SpeechSettings, cancelled: threading.Event) -> dict:
    if not _slot.acquire(blocking=False):
        raise SpeechError(503, 'stt_busy', '다른 음성을 처리 중입니다. 잠시 후 다시 시도해 주세요.')
    started = time.perf_counter()
    try:
        if cancelled.is_set():
            raise SpeechError(504, 'stt_timeout', '음성 인식 시간이 초과되었습니다.')
        if not any(clip.pcm):
            text = ''
        elif settings.provider == 'azure':
            from .speech_azure import recognize
            text = recognize(clip, settings, cancelled)
        else:
            from .speech_whisper import recognize
            text = recognize(clip, settings, cancelled)
        if cancelled.is_set():
            raise SpeechError(504, 'stt_timeout', '음성 인식 시간이 초과되었습니다.')
        text = text.strip()
        return {
            'text': text, 'language': 'ko-KR', 'provider': settings.provider,
            'model': 'default' if settings.provider == 'azure' else settings.whisper_model,
            'status': 'recognized' if text else 'no_match',
            'audio_duration_seconds': round(clip.duration_seconds, 3),
            'processing_ms': round((time.perf_counter() - started) * 1000),
        }
    finally:
        _slot.release()
