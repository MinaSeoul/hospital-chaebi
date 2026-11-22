import io
import threading
from functools import lru_cache
from pathlib import Path

from .speech import AudioClip, SpeechError, SpeechSettings


def prepare_model(settings: SpeechSettings) -> Path:
    from faster_whisper.utils import download_model

    target = settings.model_dir / settings.whisper_model
    download_model(settings.whisper_model, output_dir=str(target), use_auth_token=False)
    return target


@lru_cache(maxsize=1)
def load_model(model: str, directory: Path):
    try:
        from faster_whisper import WhisperModel
    except ImportError:
        raise SpeechError(503, 'stt_dependency_missing', 'faster-whisper 실행 패키지가 필요합니다.') from None
    target = directory / model
    if not (target / 'model.bin').is_file():
        raise SpeechError(503, 'whisper_model_missing', 'Whisper 모델을 먼저 내려받아 주세요.')
    try:
        return WhisperModel(
            str(target), device='cpu', compute_type='int8', cpu_threads=4,
            num_workers=1, local_files_only=True,
        )
    except Exception:
        raise SpeechError(503, 'whisper_model_unavailable', 'Whisper 모델을 불러오지 못했습니다.') from None


def recognize(clip: AudioClip, settings: SpeechSettings, cancelled: threading.Event) -> str:
    model = load_model(settings.whisper_model, settings.model_dir)
    try:
        segments, _info = model.transcribe(
            io.BytesIO(clip.wav), language='ko', task='transcribe', beam_size=5,
            temperature=0, vad_filter=True, condition_on_previous_text=False,
        )
        texts = []
        for segment in segments:
            if cancelled.is_set():
                raise SpeechError(504, 'stt_timeout', '음성 인식 시간이 초과되었습니다.')
            if segment.text.strip():
                texts.append(segment.text.strip())
        return ' '.join(texts)
    except SpeechError:
        raise
    except Exception:
        raise SpeechError(502, 'stt_failed', 'Whisper 음성 인식에 실패했습니다.') from None
