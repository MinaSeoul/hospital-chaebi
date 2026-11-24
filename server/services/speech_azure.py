import threading
import time
from contextlib import suppress
from importlib import import_module

from .speech import AudioClip, SpeechError, SpeechSettings


def recognize(clip: AudioClip, settings: SpeechSettings, cancelled: threading.Event) -> str:
    try:
        sdk = import_module('azure.cognitiveservices.speech')
    except ImportError:
        raise SpeechError(503, 'stt_dependency_missing', 'Azure Speech 실행 패키지가 필요합니다.') from None

    finished = threading.Event()
    segments = []
    failed = []
    stream = None
    recognizer = None
    started = False
    try:
        config = sdk.SpeechConfig(subscription=settings.key, region=settings.region)
        config.speech_recognition_language = 'ko-KR'
        stream = sdk.audio.PushAudioInputStream(
            stream_format=sdk.audio.AudioStreamFormat(samples_per_second=16000, bits_per_sample=16, channels=1),
        )
        recognizer = sdk.SpeechRecognizer(speech_config=config, audio_config=sdk.audio.AudioConfig(stream=stream))

        def recognized(event):
            if event.result.reason == sdk.ResultReason.RecognizedSpeech and event.result.text:
                segments.append((event.result.offset, event.result.text))

        def stopped(_event):
            finished.set()

        def canceled(event):
            if event.reason == sdk.CancellationReason.Error:
                failed.append(True)
            finished.set()

        recognizer.recognized.connect(recognized)
        recognizer.session_stopped.connect(stopped)
        recognizer.canceled.connect(canceled)
        recognizer.start_continuous_recognition_async().get()
        started = True
        stream.write(clip.pcm)
        stream.close()
        deadline = time.monotonic() + 50
        while not finished.wait(0.1):
            if cancelled.is_set() or time.monotonic() >= deadline:
                raise SpeechError(504, 'stt_timeout', '음성 인식 시간이 초과되었습니다.')
        if failed:
            raise SpeechError(502, 'stt_failed', 'Azure에서 음성을 인식하지 못했습니다. 잠시 후 다시 시도해 주세요.')
        return ' '.join(text for _, text in sorted(segments, key=lambda item: item[0]))
    except SpeechError:
        raise
    except Exception:
        raise SpeechError(502, 'stt_failed', 'Azure 음성 인식 요청에 실패했습니다.') from None
    finally:
        if stream is not None:
            with suppress(Exception):
                stream.close()
        if recognizer is not None and started:
            with suppress(Exception):
                recognizer.stop_continuous_recognition_async().get()
