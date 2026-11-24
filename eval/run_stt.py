"""같은 WAV 파일을 지정한 STT 엔진으로 실행한다."""

import argparse
import json
import os
import sys
import threading
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from server.services.speech import MAX_AUDIO_BYTES, SpeechError, SpeechSettings, read_audio, transcribe  # noqa: E402


def main():
    parser = argparse.ArgumentParser(description='한국어 WAV STT 실행')
    parser.add_argument('audio', nargs='?', type=Path)
    parser.add_argument('--provider', choices=('azure', 'faster-whisper'))
    parser.add_argument('--compare', action='store_true', help='같은 파일을 두 엔진으로 실행')
    parser.add_argument('--prepare-whisper', action='store_true', help='설정한 Whisper 모델 다운로드')
    args = parser.parse_args()
    load_dotenv(ROOT / '.env', encoding='utf-8-sig')
    if args.prepare_whisper:
        from server.services.speech_whisper import prepare_model
        os.environ['STT_PROVIDER'] = 'faster-whisper'
        settings = SpeechSettings.from_environment()
        print(f'모델 다운로드: {settings.whisper_model}')
        prepare_model(settings)
        print('완료.')
        return
    if args.audio is None:
        parser.error('음성 파일을 지정하세요.')
    with args.audio.open('rb') as source:
        clip = read_audio(source.read(MAX_AUDIO_BYTES + 1))
    providers = ['azure', 'faster-whisper'] if args.compare else [args.provider or os.getenv('STT_PROVIDER', 'azure')]
    output = ROOT / 'data/stt-results'
    output.mkdir(parents=True, exist_ok=True)
    failed = False
    for provider in providers:
        os.environ['STT_PROVIDER'] = provider
        try:
            result = transcribe(clip, SpeechSettings.from_environment(), threading.Event())
        except SpeechError as error:
            failed = True
            result = {'provider': provider, 'error_code': error.code, 'message': error.message}
        target = output / f'{args.audio.stem}.{provider}.json'
        target.write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
        print(json.dumps(result, ensure_ascii=False))
        print(f'저장: {target}')
    if failed:
        raise SystemExit(1)


if __name__ == '__main__':
    try:
        main()
    except SpeechError as error:
        raise SystemExit(f'{error.code}: {error.message}') from None
