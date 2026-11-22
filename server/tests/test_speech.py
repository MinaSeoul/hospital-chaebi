import io
import os
import secrets
import threading
import time
import unittest
import wave
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from fastapi.testclient import TestClient

from server.main import create_app
from server.services.speech import SpeechError, SpeechSettings, read_audio
from server.services import speech_azure, speech_whisper


def wav_bytes(seconds=0.1, *, rate=16000, channels=1, width=2, silent=False):
    output = io.BytesIO()
    with wave.open(output, 'wb') as stream:
        stream.setparams((channels, width, rate, 0, 'NONE', 'not compressed'))
        stream.writeframes((b'\0' * width if silent else b'\x01' * width) * int(rate * seconds) * channels)
    return output.getvalue()


class SpeechApiTests(unittest.TestCase):
    def setUp(self):
        self.key = secrets.token_urlsafe(24)
        self.enterContext(patch.dict(os.environ, {
            'API_KEY': self.key, 'STT_PROVIDER': 'azure', 'SPEECH_KEY': 'test-only',
            'SPEECH_REGION': 'eastus', 'WHISPER_MODEL': 'small', 'WHISPER_MODEL_DIR': '',
        }))
        self.client = self.enterContext(TestClient(create_app(), raise_server_exceptions=False))
        self.headers = {'X-API-Key': self.key}
        self.azure = self.enterContext(patch.object(speech_azure, 'recognize', return_value='내일 몇 시에 가야 해?'))
        self.whisper = self.enterContext(patch.object(speech_whisper, 'recognize', return_value='내일 몇 시에 가야 해?'))

    def post(self, data=None, headers=None, content_type='audio/wav'):
        return self.client.post('/api/speech/stt', headers=self.headers if headers is None else headers,
                                files={'audio': ('question.wav', wav_bytes() if data is None else data, content_type)})

    def test_same_api_and_contract_for_both_engines(self):
        results = []
        for provider in ('azure', 'faster-whisper'):
            with patch.dict(os.environ, {'STT_PROVIDER': provider}):
                response = self.post()
            self.assertEqual(response.status_code, 200, response.text)
            result = response.json()
            self.assertEqual(result['provider'], provider)
            self.assertEqual(result['text'], '내일 몇 시에 가야 해?')
            self.assertEqual(result['status'], 'recognized')
            self.assertEqual(result['language'], 'ko-KR')
            self.assertEqual(result['audio_duration_seconds'], 0.1)
            results.append(set(result))
        self.assertEqual(results[0], results[1])
        self.azure.assert_called_once()
        self.whisper.assert_called_once()

    def test_authentication_required(self):
        self.assertEqual(self.post(headers={}).status_code, 401)
        self.azure.assert_not_called()

    def test_missing_file(self):
        response = self.client.post('/api/speech/stt', headers=self.headers)
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()['error_code'], 'audio_required')

    def test_silence_returns_no_match_without_calling_engines(self):
        response = self.post(wav_bytes(silent=True))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()['status'], 'no_match')
        self.assertEqual(response.json()['text'], '')
        self.azure.assert_not_called()

    def test_provider_no_match_is_not_an_error(self):
        self.azure.return_value = ''
        response = self.post()
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()['status'], 'no_match')

    def test_rejects_non_wave_wrong_format_empty_and_truncated_files(self):
        cases = [(b'not wav', 415), (wav_bytes(rate=48000), 415),
                 (wav_bytes(channels=2), 415), (wav_bytes(width=1), 415),
                 (wav_bytes(seconds=0), 400), (wav_bytes()[:-2], 400)]
        for data, status in cases:
            with self.subTest(status=status, size=len(data)):
                self.assertEqual(self.post(data).status_code, status)
        self.azure.assert_not_called()

    def test_rejects_overlong_or_oversized_input(self):
        self.assertEqual(self.post(wav_bytes(seconds=30.1)).status_code, 413)
        self.assertEqual(self.post(b'x' * (2 * 1024 * 1024 + 1)).status_code, 413)

    def test_checks_audio_bytes_instead_of_filename_or_content_type(self):
        self.assertEqual(self.post(content_type='application/octet-stream').status_code, 200)

    def test_whisper_does_not_require_azure_credentials(self):
        with patch.dict(os.environ, {'STT_PROVIDER': 'faster-whisper', 'SPEECH_KEY': '', 'SPEECH_REGION': ''}):
            self.assertEqual(self.post().status_code, 200)
        self.azure.assert_not_called()

    def test_invalid_configuration_does_not_call_an_engine(self):
        for env in ({'STT_PROVIDER': 'unknown'}, {'SPEECH_KEY': ''},
                    {'STT_PROVIDER': 'faster-whisper', 'WHISPER_MODEL': 'small.en'}):
            with patch.dict(os.environ, env):
                self.assertEqual(self.post().status_code, 503)
        self.azure.assert_not_called()
        self.whisper.assert_not_called()

    def test_model_configuration_is_passed_to_whisper(self):
        with patch.dict(os.environ, {'STT_PROVIDER': 'faster-whisper', 'WHISPER_MODEL': 'large-v3-turbo'}):
            response = self.post()
        self.assertEqual(response.json()['model'], 'large-v3-turbo')
        self.assertEqual(self.whisper.call_args.args[1].whisper_model, 'large-v3-turbo')

    def test_no_automatic_fallback_to_other_engine(self):
        self.azure.side_effect = SpeechError(502, 'stt_failed', '음성 인식 실패')
        response = self.post()
        self.assertEqual(response.status_code, 502)
        self.whisper.assert_not_called()
        self.azure.side_effect = None
        self.assertEqual(self.post().status_code, 200)

    def test_timeout_signals_worker_cancellation_and_releases_slot(self):
        finished = threading.Event()

        def wait_for_cancel(_clip, _settings, cancelled):
            cancelled.wait(1)
            finished.set()
            return ''

        self.azure.side_effect = wait_for_cancel
        with patch('server.routers.speech.STT_TIMEOUT_SECONDS', 0.02):
            response = self.post()
        self.assertEqual(response.status_code, 504)
        self.assertTrue(finished.wait(1))
        self.azure.side_effect = None
        # 취소된 작업이 finally에서 처리 슬롯을 반환할 때까지 기다린다.
        for _ in range(50):
            response = self.post()
            if response.status_code == 200:
                break
            time.sleep(0.01)
        self.assertEqual(response.status_code, 200)

    def test_busy_returns_retryable_error(self):
        from server.services.speech import _slot
        _slot.acquire()
        try:
            response = self.post()
        finally:
            _slot.release()
        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.json()['error_code'], 'stt_busy')


class AzureEngineTests(unittest.TestCase):
    def run_engine(self, mode='success'):
        sdk = MagicMock()
        sdk.ResultReason.RecognizedSpeech = 'recognized'
        sdk.CancellationReason.Error = 'error'
        recognizer = sdk.SpeechRecognizer.return_value
        stream = sdk.audio.PushAudioInputStream.return_value
        callbacks = {}
        for event in ('recognized', 'canceled', 'session_stopped'):
            getattr(recognizer, event).connect.side_effect = lambda fn, name=event: callbacks.update({name: fn})

        def write(pcm):
            if mode == 'error':
                callbacks['canceled'](SimpleNamespace(reason='error', error_details='secret-key'))
            elif mode == 'empty':
                callbacks['session_stopped'](None)
            else:
                for offset, text in ((20, '어디로 가야 하나요?'), (10, '내일 검사인데요.')):
                    callbacks['recognized'](SimpleNamespace(result=SimpleNamespace(reason='recognized', offset=offset, text=text)))
                callbacks['session_stopped'](None)

        stream.write.side_effect = write
        with patch.dict('sys.modules', {'azure.cognitiveservices.speech': sdk}):
            try:
                return speech_azure.recognize(read_audio(wav_bytes()), SpeechSettings('azure', 'key', 'eastus'), threading.Event())
            finally:
                recognizer.stop_continuous_recognition_async.assert_called_once()
                self.assertEqual(stream.write.call_args.args[0], read_audio(wav_bytes()).pcm)
                recognizer.recognize_once_async.assert_not_called()

    def test_keeps_all_utterances_in_order(self):
        self.assertEqual(self.run_engine(), '내일 검사인데요. 어디로 가야 하나요?')

    def test_empty_audio_match(self):
        self.assertEqual(self.run_engine('empty'), '')

    def test_cancellation_error_is_sanitized(self):
        with self.assertRaises(SpeechError) as context:
            self.run_engine('error')
        self.assertEqual(context.exception.status_code, 502)
        self.assertNotIn('secret-key', str(context.exception))


class WhisperEngineTests(unittest.TestCase):
    def test_consumes_lazy_segments_and_uses_korean_vad(self):
        model = MagicMock()
        model.transcribe.return_value = (iter([SimpleNamespace(text=' 내일 '), SimpleNamespace(text='어디로 가요?')]), None)
        with patch.object(speech_whisper, 'load_model', return_value=model):
            result = speech_whisper.recognize(read_audio(wav_bytes()), SpeechSettings('faster-whisper'), threading.Event())
        self.assertEqual(result, '내일 어디로 가요?')
        self.assertEqual(model.transcribe.call_args.kwargs['language'], 'ko')
        self.assertTrue(model.transcribe.call_args.kwargs['vad_filter'])

    def test_runtime_error_is_sanitized(self):
        model = MagicMock()
        model.transcribe.side_effect = RuntimeError('private-audio-path')
        with patch.object(speech_whisper, 'load_model', return_value=model), self.assertRaises(SpeechError) as context:
            speech_whisper.recognize(read_audio(wav_bytes()), SpeechSettings('faster-whisper'), threading.Event())
        self.assertEqual(context.exception.status_code, 502)
        self.assertNotIn('private-audio-path', str(context.exception))

    def test_cpu_int8_model_is_cached_and_never_downloaded_during_request(self):
        speech_whisper.load_model.cache_clear()
        self.addCleanup(speech_whisper.load_model.cache_clear)
        module = MagicMock()
        with patch.dict('sys.modules', {'faster_whisper': module}), patch.object(Path, 'is_file', return_value=True):
            first = speech_whisper.load_model('small', Path('models'))
            self.assertIs(first, speech_whisper.load_model('small', Path('models')))
        module.WhisperModel.assert_called_once_with('models\\small' if os.name == 'nt' else 'models/small',
            device='cpu', compute_type='int8', cpu_threads=4, num_workers=1, local_files_only=True)


if __name__ == '__main__':
    unittest.main()
