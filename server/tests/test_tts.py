import os
import secrets
import threading
import unittest
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from fastapi.testclient import TestClient

from server.main import create_app
from server.services import speech_tts
from server.services.speech import SpeechError, SpeechSettings
from server.services.speech_tts import TtsSettings, build_ssml


MP3 = b'ID3-fake-mp3'


class TtsApiTests(unittest.TestCase):
    def setUp(self):
        self.key = secrets.token_urlsafe(24)
        self.enterContext(patch.dict(os.environ, {
            'API_KEY': self.key, 'STT_PROVIDER': 'azure', 'SPEECH_KEY': 'test-only',
            'SPEECH_REGION': 'koreacentral', 'TTS_VOICE_FEMALE': '', 'TTS_VOICE_MALE': '',
        }))
        speech_tts.cache.clear()
        self.addCleanup(speech_tts.cache.clear)
        self.client = self.enterContext(TestClient(create_app(), raise_server_exceptions=False))
        self.headers = {'X-API-Key': self.key}
        self.azure = self.enterContext(patch.object(speech_tts, 'synthesize_azure', return_value=MP3))

    def post(self, body=None, headers=None):
        return self.client.post('/api/speech/tts', headers=self.headers if headers is None else headers,
                                json={'text': '내일 오전 9시에 채혈실로 가세요.'} if body is None else body)

    def ssml(self):
        return self.azure.call_args.args[0]

    def assert_error(self, response, status, code):
        self.assertEqual(response.status_code, status, response.text)
        self.assertEqual(response.json()['error_code'], code)

    def test_returns_mp3_with_female_voice_and_slightly_slow_rate_by_default(self):
        response = self.post()
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.headers['content-type'], 'audio/mpeg')
        self.assertEqual(response.content, MP3)
        self.assertEqual(response.headers['x-tts-voice'], 'ko-KR-JiMinNeural')
        self.assertEqual(response.headers['cache-control'], 'no-store')
        self.assertIn('<voice name="ko-KR-JiMinNeural">', self.ssml())
        self.assertIn('<prosody rate="-15%">', self.ssml())

    def test_rate_maps_to_prosody(self):
        for rate, prosody in (('slow', '-30%'), ('normal', '-15%'), ('fast', '0%')):
            self.post({'text': f'{rate} 속도로 읽어요.', 'rate': rate})
            self.assertIn(f'<prosody rate="{prosody}">', self.ssml())

    def test_voice_choice(self):
        for voice, name in (('female', 'ko-KR-JiMinNeural'), ('male', 'ko-KR-GookMinNeural')):
            response = self.post({'text': '읽어 주세요.', 'voice': voice})
            self.assertEqual(response.headers['x-tts-voice'], name)
            self.assertIn(f'<voice name="{name}">', self.ssml())

    def test_voice_names_come_from_settings(self):
        with patch.dict(os.environ, {'TTS_VOICE_FEMALE': 'ko-KR-SunHiNeural', 'TTS_VOICE_MALE': 'ko-KR-InJoonNeural'}):
            self.assertEqual(self.post().headers['x-tts-voice'], 'ko-KR-SunHiNeural')
            self.assertEqual(self.post({'text': '읽어 주세요.', 'voice': 'male'}).headers['x-tts-voice'], 'ko-KR-InJoonNeural')

    def test_same_text_voice_and_rate_is_synthesized_once(self):
        first, second = self.post(), self.post()
        self.assertEqual((first.headers['x-tts-cache'], second.headers['x-tts-cache']), ('miss', 'hit'))
        self.assertEqual(second.content, MP3)
        self.azure.assert_called_once()
        self.assertEqual(self.post({'text': '내일 오전 9시에 채혈실로 가세요.', 'rate': 'slow'}).headers['x-tts-cache'], 'miss')
        self.assertEqual(self.post({'text': '내일 오전 9시에 채혈실로 가세요.', 'voice': 'male'}).headers['x-tts-cache'], 'miss')
        with patch.dict(os.environ, {'TTS_VOICE_FEMALE': 'ko-KR-SunHiNeural'}):
            self.assertEqual(self.post().headers['x-tts-cache'], 'miss')
        self.assertEqual(self.azure.call_count, 4)

    def test_surrounding_spaces_share_the_cache(self):
        self.post({'text': '  채혈실로 가세요.  '})
        self.assertEqual(self.post({'text': '채혈실로 가세요.'}).headers['x-tts-cache'], 'hit')
        self.azure.assert_called_once()

    def test_failure_is_not_cached(self):
        self.azure.side_effect = SpeechError(502, 'tts_failed', 'Azure에서 음성을 만들지 못했습니다.')
        self.assert_error(self.post(), 502, 'tts_failed')
        self.azure.side_effect = None
        response = self.post()
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.headers['x-tts-cache'], 'miss')

    def test_authentication_required(self):
        self.assertEqual(self.post(headers={}).status_code, 401)
        self.azure.assert_not_called()

    def test_invalid_requests_have_error_codes(self):
        self.assert_error(self.post({'text': '   '}), 400, 'text_required')
        self.assert_error(self.post({}), 400, 'text_required')
        self.assert_error(self.post({'text': '가' * 501}), 413, 'text_too_long')
        self.assert_error(self.post({'text': '읽어 주세요.', 'rate': 'very-slow'}), 400, 'invalid_rate')
        self.assert_error(self.post({'text': '읽어 주세요.', 'voice': 'child'}), 400, 'invalid_voice')
        self.azure.assert_not_called()

    def test_missing_settings(self):
        for env in ({'SPEECH_KEY': ''}, {'SPEECH_REGION': ''}, {'SPEECH_REGION': 'Korea Central'},
                    {'TTS_VOICE_FEMALE': 'ko-KR"/><bad'}, {'TTS_VOICE_MALE': 'GookMin'}):
            with self.subTest(env=env), patch.dict(os.environ, env):
                self.assert_error(self.post(), 503, 'tts_not_configured')
        self.azure.assert_not_called()

    def test_works_when_stt_uses_whisper(self):
        with patch.dict(os.environ, {'STT_PROVIDER': 'faster-whisper', 'WHISPER_MODEL': 'not-a-model'}):
            self.assertEqual(self.post().status_code, 200)

    def test_timeout(self):
        release = threading.Event()
        self.addCleanup(release.set)
        self.azure.side_effect = lambda *_: release.wait(1) and MP3
        with patch('server.routers.speech.TTS_TIMEOUT_SECONDS', 0.02):
            self.assert_error(self.post(), 504, 'tts_timeout')


class SsmlTests(unittest.TestCase):
    def test_text_is_escaped(self):
        ssml = build_ssml('혈압 <140 & 금식', 'ko-KR-JiMinNeural', 'normal')
        self.assertIn('혈압 &lt;140 &amp; 금식', ssml)
        self.assertIn('xml:lang="ko-KR"', ssml)


class AzureSynthesisTests(unittest.TestCase):
    settings = TtsSettings(SpeechSettings('azure', 'key', 'koreacentral'),
                           {'female': 'ko-KR-JiMinNeural', 'male': 'ko-KR-GookMinNeural'})

    def run_engine(self, result):
        sdk = MagicMock()
        sdk.ResultReason.SynthesizingAudioCompleted = 'completed'
        sdk.CancellationErrorCode.TooManyRequests = 'too_many'
        sdk.CancellationErrorCode.AuthenticationFailure = 'auth'
        synthesizer = sdk.SpeechSynthesizer.return_value
        synthesizer.speak_ssml_async.return_value.get.return_value = result
        with patch.dict('sys.modules', {'azure.cognitiveservices.speech': sdk}):
            audio = speech_tts.synthesize_azure('<speak/>', self.settings)
        sdk.SpeechConfig.assert_called_once_with(subscription='key', region='koreacentral')
        sdk.SpeechConfig.return_value.set_speech_synthesis_output_format.assert_called_once_with(
            sdk.SpeechSynthesisOutputFormat.Audio24Khz48KBitRateMonoMp3)
        self.assertIsNone(sdk.SpeechSynthesizer.call_args.kwargs['audio_config'])
        synthesizer.speak_ssml_async.assert_called_once_with('<speak/>')
        return audio

    def test_returns_mp3_bytes(self):
        self.assertEqual(self.run_engine(SimpleNamespace(reason='completed', audio_data=MP3)), MP3)

    def canceled(self, error_code):
        result = SimpleNamespace(reason='canceled', audio_data=b'',
                                 cancellation_details=SimpleNamespace(error_code=error_code, error_details='secret-key'))
        with self.assertRaises(SpeechError) as context:
            self.run_engine(result)
        self.assertNotIn('secret-key', str(context.exception))
        return context.exception.status_code, context.exception.code

    def test_cancellation_is_sanitized(self):
        self.assertEqual(self.canceled('connection'), (502, 'tts_failed'))

    def test_quota_exceeded_has_its_own_code(self):
        self.assertEqual(self.canceled('too_many'), (429, 'tts_quota_exceeded'))

    def test_authentication_failure_is_a_setting_problem(self):
        self.assertEqual(self.canceled('auth'), (503, 'tts_not_configured'))

    def test_sdk_exception_is_sanitized(self):
        sdk = MagicMock()
        sdk.SpeechConfig.side_effect = RuntimeError('secret-key')
        with patch.dict('sys.modules', {'azure.cognitiveservices.speech': sdk}), self.assertRaises(SpeechError) as context:
            speech_tts.synthesize_azure('<speak/>', self.settings)
        self.assertEqual(context.exception.code, 'tts_failed')
        self.assertNotIn('secret-key', str(context.exception))

    def test_missing_sdk(self):
        with patch.object(speech_tts, 'import_module', side_effect=ImportError), self.assertRaises(SpeechError) as context:
            speech_tts.synthesize_azure('<speak/>', self.settings)
        self.assertEqual((context.exception.status_code, context.exception.code), (503, 'tts_dependency_missing'))


class CacheTests(unittest.TestCase):
    def test_evicts_oldest_by_count_and_size(self):
        cache = speech_tts._AudioCache(max_items=2, max_bytes=10)
        cache.put('a', b'1234')
        cache.put('b', b'1234')
        cache.get('a')
        cache.put('c', b'1234')
        self.assertEqual((cache.get('a'), cache.get('b'), cache.get('c')), (b'1234', None, b'1234'))
        cache.put('d', b'12345678')
        self.assertEqual((cache.get('a'), cache.get('c'), cache.get('d')), (None, None, b'12345678'))
        cache.put('e', b'x' * 11)
        self.assertIsNone(cache.get('e'))

    def test_key_does_not_contain_text(self):
        key = speech_tts._AudioCache.key('홍길동 님 내일 9시', 'ko-KR-JiMinNeural', 'normal')
        self.assertNotIn('홍길동', key)
        self.assertNotEqual(key, speech_tts._AudioCache.key('홍길동 님 내일 9시', 'ko-KR-JiMinNeural', 'slow'))


if __name__ == '__main__':
    unittest.main()
