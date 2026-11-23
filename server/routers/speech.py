import asyncio
import threading
from typing import Annotated, Literal

from fastapi import APIRouter, File, UploadFile
from fastapi.responses import JSONResponse, Response
from pydantic import BaseModel, Field, WithJsonSchema

from ..services.speech import (
    MAX_AUDIO_BYTES, STT_TIMEOUT_SECONDS, SpeechError, SpeechSettings, read_audio, transcribe,
)
from ..services.speech_tts import MAX_TEXT_CHARS, TTS_TIMEOUT_SECONDS, TtsSettings, synthesize, validate_request


router = APIRouter(prefix='/api/speech', tags=['speech'])


class Transcript(BaseModel):
    text: str
    language: Literal['ko-KR']
    provider: Literal['azure', 'faster-whisper']
    model: str
    status: Literal['recognized', 'no_match']
    audio_duration_seconds: float
    processing_ms: int


@router.post('/stt', response_model=Transcript)
async def speech_to_text(audio: Annotated[
    UploadFile | None, File(), WithJsonSchema({'type': 'string', 'format': 'binary'}),
] = None):
    cancelled = threading.Event()
    try:
        if audio is None:
            raise SpeechError(400, 'audio_required', '음성 파일을 보내 주세요.')
        clip = read_audio(await audio.read(MAX_AUDIO_BYTES + 1))
        settings = SpeechSettings.from_environment()
        try:
            return await asyncio.wait_for(
                asyncio.to_thread(transcribe, clip, settings, cancelled), timeout=STT_TIMEOUT_SECONDS,
            )
        except TimeoutError:
            raise SpeechError(504, 'stt_timeout', '음성 인식 시간이 초과되었습니다.') from None
    except SpeechError as error:
        return error_response(error)
    finally:
        cancelled.set()
        if audio is not None:
            await audio.close()


class SpeechRequest(BaseModel):
    text: str = Field('', json_schema_extra={'maxLength': MAX_TEXT_CHARS})
    rate: str = Field('normal', json_schema_extra={'enum': ['slow', 'normal', 'fast']})
    voice: str = Field('female', json_schema_extra={'enum': ['female', 'male']})


def error_response(error: SpeechError) -> JSONResponse:
    return JSONResponse(status_code=error.status_code, content={
        'error_code': error.code, 'message': error.message, 'detail': None,
    })


@router.post('/tts', response_class=Response, responses={200: {'content': {'audio/mpeg': {}}}})
async def text_to_speech(body: SpeechRequest):
    try:
        text = validate_request(body.text, body.rate, body.voice)
        settings = TtsSettings.from_environment()
        try:
            audio, cached = await asyncio.wait_for(
                asyncio.to_thread(synthesize, text, body.rate, body.voice, settings), timeout=TTS_TIMEOUT_SECONDS,
            )
        except TimeoutError:
            raise SpeechError(504, 'tts_timeout', '음성 합성 시간이 초과되었습니다.') from None
    except SpeechError as error:
        return error_response(error)
    return Response(content=audio, media_type='audio/mpeg', headers={
        'Cache-Control': 'no-store',
        'X-TTS-Cache': 'hit' if cached else 'miss',
        'X-TTS-Voice': settings.voices[body.voice],
    })
