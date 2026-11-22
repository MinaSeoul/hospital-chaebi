import asyncio
import threading
from typing import Annotated, Literal

from fastapi import APIRouter, File, UploadFile
from fastapi.responses import JSONResponse
from pydantic import BaseModel, WithJsonSchema

from ..services.speech import (
    MAX_AUDIO_BYTES, STT_TIMEOUT_SECONDS, SpeechError, SpeechSettings, read_audio, transcribe,
)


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
        return JSONResponse(status_code=error.status_code, content={
            'error_code': error.code, 'message': error.message, 'detail': None,
        })
    finally:
        cancelled.set()
        if audio is not None:
            await audio.close()
