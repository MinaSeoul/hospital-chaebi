import hashlib
import os
import re
import threading
from collections import OrderedDict
from dataclasses import dataclass
from importlib import import_module
from xml.sax.saxutils import escape

from .speech import SpeechError, SpeechSettings


MAX_TEXT_CHARS = 500
TTS_TIMEOUT_SECONDS = 30
DEFAULT_VOICES = {'female': 'ko-KR-JiMinNeural', 'male': 'ko-KR-GookMinNeural'}
VOICE_ENV = {'female': 'TTS_VOICE_FEMALE', 'male': 'TTS_VOICE_MALE'}
RATES = {'slow': '-30%', 'normal': '-15%', 'fast': '0%'}
VOICE_PATTERN = re.compile(r'[a-z]{2,3}-[A-Z]{2}-[A-Za-z0-9]+Neural')

CACHE_MAX_ITEMS = 256
CACHE_MAX_BYTES = 32 * 1024 * 1024


@dataclass(frozen=True)
class TtsSettings:
    speech: SpeechSettings
    voices: dict[str, str]

    @classmethod
    def from_environment(cls):
        key = os.environ.get('SPEECH_KEY', '').strip()
        region = os.environ.get('SPEECH_REGION', '').strip()
        if not key or not re.fullmatch(r'[a-z0-9]+', region):
            raise SpeechError(503, 'tts_not_configured', 'SPEECH_KEY와 SPEECH_REGION 설정이 필요합니다.')
        voices = {}
        for gender, env in VOICE_ENV.items():
            voice = os.environ.get(env, '').strip() or DEFAULT_VOICES[gender]
            if not VOICE_PATTERN.fullmatch(voice):
                raise SpeechError(503, 'tts_not_configured', f'{env}에 Azure 신경망 음성 이름을 지정해 주세요.')
            voices[gender] = voice
        return cls(SpeechSettings('azure', key, region), voices)


def validate_request(text: str, rate: str, voice: str) -> str:
    text = text.strip()
    if not text:
        raise SpeechError(400, 'text_required', '읽을 문장을 보내 주세요.')
    if len(text) > MAX_TEXT_CHARS:
        raise SpeechError(413, 'text_too_long', f'문장은 {MAX_TEXT_CHARS}자 이하여야 합니다.')
    if rate not in RATES:
        raise SpeechError(400, 'invalid_rate', 'rate는 slow, normal, fast 중 하나여야 합니다.')
    if voice not in DEFAULT_VOICES:
        raise SpeechError(400, 'invalid_voice', 'voice는 female, male 중 하나여야 합니다.')
    return text


def build_ssml(text: str, voice: str, rate: str) -> str:
    return (
        '<speak version="1.0" xmlns="http://www.w3.org/2001/10/synthesis" xml:lang="ko-KR">'
        f'<voice name="{voice}"><prosody rate="{RATES[rate]}">{escape(text)}</prosody></voice></speak>'
    )


class _AudioCache:

    def __init__(self, max_items: int, max_bytes: int):
        self.max_items = max_items
        self.max_bytes = max_bytes
        self._items: OrderedDict[str, bytes] = OrderedDict()
        self._bytes = 0
        self._lock = threading.Lock()

    @staticmethod
    def key(text: str, voice: str, rate: str) -> str:
        return hashlib.sha256('\0'.join((voice, rate, text)).encode('utf-8')).hexdigest()

    def get(self, key: str) -> bytes | None:
        with self._lock:
            audio = self._items.get(key)
            if audio is not None:
                self._items.move_to_end(key)
            return audio

    def put(self, key: str, audio: bytes) -> None:
        if len(audio) > self.max_bytes:
            return
        with self._lock:
            if key in self._items:
                self._bytes -= len(self._items.pop(key))
            self._items[key] = audio
            self._bytes += len(audio)
            while len(self._items) > self.max_items or self._bytes > self.max_bytes:
                _, old = self._items.popitem(last=False)
                self._bytes -= len(old)

    def clear(self) -> None:
        with self._lock:
            self._items.clear()
            self._bytes = 0


cache = _AudioCache(CACHE_MAX_ITEMS, CACHE_MAX_BYTES)


def synthesize(text: str, rate: str, voice: str, settings: TtsSettings) -> tuple[bytes, bool]:
    name = settings.voices[voice]
    key = cache.key(text, name, rate)
    audio = cache.get(key)
    if audio is not None:
        return audio, True
    audio = synthesize_azure(build_ssml(text, name, rate), settings)
    cache.put(key, audio)
    return audio, False


def synthesize_azure(ssml: str, settings: TtsSettings) -> bytes:
    try:
        sdk = import_module('azure.cognitiveservices.speech')
    except ImportError:
        raise SpeechError(503, 'tts_dependency_missing', 'Azure Speech 실행 패키지가 필요합니다.') from None

    try:
        config = sdk.SpeechConfig(subscription=settings.speech.key, region=settings.speech.region)
        config.set_speech_synthesis_output_format(sdk.SpeechSynthesisOutputFormat.Audio24Khz48KBitRateMonoMp3)
        synthesizer = sdk.SpeechSynthesizer(speech_config=config, audio_config=None)
        result = synthesizer.speak_ssml_async(ssml).get()
        if result.reason != sdk.ResultReason.SynthesizingAudioCompleted or not result.audio_data:
            code = getattr(getattr(result, 'cancellation_details', None), 'error_code', None)
            if code == sdk.CancellationErrorCode.TooManyRequests:
                raise SpeechError(429, 'tts_quota_exceeded', 'Azure 음성 사용량 한도를 넘었습니다. 기기 음성을 사용해 주세요.')
            if code == sdk.CancellationErrorCode.AuthenticationFailure:
                raise SpeechError(503, 'tts_not_configured', 'Azure 음성 인증에 실패했습니다. SPEECH_KEY와 SPEECH_REGION을 확인해 주세요.')
            raise SpeechError(502, 'tts_failed', 'Azure에서 음성을 만들지 못했습니다. 잠시 후 다시 시도해 주세요.')
        return bytes(result.audio_data)
    except SpeechError:
        raise
    except Exception:
        raise SpeechError(502, 'tts_failed', 'Azure 음성 합성 요청에 실패했습니다.') from None
