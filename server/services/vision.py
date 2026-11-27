"""가린 이미지 + OCR 결과를 Azure OpenAI로 해석해 안내문 1건의 추출 결과를 만든다.

- 문서 1건 = 모델 호출 1번 (서버 아키텍처 기본안: 요청 하나가 오래 걸리지 않게)
- 모델은 OCR 줄에 붙인 짧은 근거 ID(E1, E2, ...)만 인용한다. 근거 원문·좌표는 서버가 OCR에서 가져온다.
- 날짜·시각 형식, 근거 대조 같은 검증은 plan_builder.py의 코드가 한다.
- 로그에는 문서 원문·이미지를 남기지 않는다.
"""
import base64
import json
import logging
import os
import time
from dataclasses import dataclass, field
from typing import Any

from openai import APIConnectionError, APIError, APITimeoutError, OpenAI


logger = logging.getLogger(__name__)

REVIEW_REASONS = [
    'insufficient_evidence',  # 근거에서 확인되지 않음
    'unclear_event_link',     # 어느 일정에 해당하는지 불명확
    'incomplete',             # 연도 등 일부가 빠짐
    'ambiguous',              # 의미가 여러 가지로 읽힘
    'illegible',              # 보이지만 읽을 수 없음
    'masked',                 # 가려져 있음
    'cropped',                # 사진 밖으로 잘림
    'conflict',               # 서로 다른 값이 충돌
    'invalid_format',         # 날짜·시각 형식이 맞지 않음 (코드가 붙임)
    'low_confidence',         # OCR·커스텀 모델 점수가 기준보다 낮음 (코드가 붙임)
]
# 모델에게는 코드가 붙이는 사유를 고르지 못하게 한다.
MODEL_REVIEW_REASONS = [r for r in REVIEW_REASONS if r not in {'invalid_format', 'low_confidence'}]
STATUSES = ['extracted', 'needs_review', 'absent']
DOC_TYPES = ['clinic_appointment', 'exam_appointment', 'out_of_scope', 'unknown']
EVENT_KINDS = ['clinic', 'exam', 'next_visit', 'other']
TIME_KINDS = ['appointment', 'check_in', 'arrive_by', 'unknown']
INSTRUCTION_CATEGORIES = ['arrival', 'fasting', 'medication', 'bring', 'caution', 'other']
CANDIDATE_MARKS = ['printed', 'handwritten', 'checkbox', 'crossed_out', 'unknown']


class VisionNotConfigured(RuntimeError):
    pass


class VisionFailed(RuntimeError):
    """해석 실패. retryable이면 일시적인 실패(시간 초과·연결 오류·요청 몰림·서버 오류)라 다시 부를 수 있다.
    응답 형식 오류·잘린 응답·입력 없음처럼 다시 불러도 같을 실패는 retryable=False."""
    def __init__(self, message: str = '', retryable: bool = False):
        super().__init__(message)
        self.retryable = retryable


@dataclass
class PageInput:
    file_id: str
    page: int
    image: bytes | None
    ocr_input: dict | None
    needs_review: bool = False


@dataclass
class DocumentInput:
    document_id: str
    pages: list[PageInput]
    missing_pages: list[int] = field(default_factory=list)  # OCR로 끝내 읽지 못해 빠진 원래 페이지 번호


@dataclass
class EvidenceItem:
    short_id: str
    source_id: str
    kind: str
    page: int
    text: str
    bbox: list[float] | None
    handwritten: bool = False
    state: str | None = None           # 체크박스 상태
    selection_confidence: float | None = None
    field_name: str | None = None      # 커스텀 모델 필드 이름
    field_value: str | None = None
    confidence: float | None = None    # 커스텀 모델이 준 실제 점수만
    low_confidence_words: list[str] = field(default_factory=list)  # OCR이 자신 없는 글자
    input_needs_review: bool = False


@dataclass
class VisionResult:
    document_id: str
    output: dict
    evidence: dict[str, EvidenceItem]
    usage: dict[str, int | None] = field(default_factory=dict)
    elapsed_seconds: float = 0.0


# ---------------------------------------------------------------- 출력 스키마

def _nullable(kind: str) -> dict:
    return {'type': [kind, 'null']}


def _obj(properties: dict) -> dict:
    return {
        'type': 'object',
        'additionalProperties': False,
        'required': list(properties),
        'properties': properties,
    }


_IDS = {'type': 'array', 'items': {'type': 'string'}}
_STATUS = {'type': 'string', 'enum': STATUSES}
_REASON = {'type': ['string', 'null'], 'enum': [*MODEL_REVIEW_REASONS, None]}

_CANDIDATES = {'type': 'array', 'items': _obj({
    'value': _nullable('string'),
    'raw_text': _nullable('string'),
    'mark': {'type': 'string', 'enum': CANDIDATE_MARKS},
    'evidence_ids': _IDS,
})}

_FIELD = _obj({
    'value': _nullable('string'),
    'raw_text': _nullable('string'),
    'evidence_ids': _IDS,
    'status': _STATUS,
    'review_reason': _REASON,
    'candidates': _CANDIDATES,
})

OUTPUT_SCHEMA = _obj({
    'doc_type': {'type': 'string', 'enum': DOC_TYPES},
    'hospital': _FIELD,
    'events': {'type': 'array', 'items': _obj({
        'event_id': {'type': 'string'},
        'kind': {'type': 'string', 'enum': EVENT_KINDS},
        'fields': _obj({
            'date': _FIELD,
            'department': _FIELD,
            'exam_name': _FIELD,
            'location': _FIELD,
        }),
        'times': {'type': 'array', 'items': _obj({
            'kind': {'type': 'string', 'enum': TIME_KINDS},
            'start': _nullable('string'),
            'end': _nullable('string'),
            'raw_text': _nullable('string'),
            'evidence_ids': _IDS,
            'status': _STATUS,
            'review_reason': _REASON,
            'candidates': _CANDIDATES,
        })},
    })},
    'instructions': {'type': 'array', 'items': _obj({
        'category': {'type': 'string', 'enum': INSTRUCTION_CATEGORIES},
        'text': {'type': 'string'},
        'applies_to': {'type': ['array', 'null'], 'items': {'type': 'string'}},
        'condition': _nullable('string'),
        'evidence_ids': _IDS,
        'status': _STATUS,
        'review_reason': _REASON,
    })},
    'contacts': {'type': 'array', 'items': _obj({
        'label': {'type': 'string'},
        'value': {'type': 'string'},
        'evidence_ids': _IDS,
        'status': _STATUS,
        'review_reason': _REASON,
    })},
})


# ---------------------------------------------------------------- 프롬프트

SYSTEM_PROMPT = """너는 고령 환자를 돕는 병원 안내문 해석기다. 입력은 개인정보를 검게 가린 안내문 이미지와, 같은 이미지를 OCR로 읽은 줄 목록이다. 각 OCR 줄에는 근거 ID(E1, E2, ...)가 붙어 있다.

목표: 진료예약·검사예약 안내문에서 일정(날짜·시각·진료과·검사명·장소), 준비사항, 문의처를 찾아 정해진 JSON으로 돌려준다.

반드시 지킬 규칙
1. 문서에 실제로 있는 내용만 쓴다. 추측하거나 상식으로 채우지 않는다. 확실하지 않으면 status="needs_review"와 review_reason을 쓴다.
2. 값마다 근거가 되는 OCR 줄의 ID를 evidence_ids에 넣는다. 목록에 없는 ID는 만들지 않는다.
3. raw_text에는 근거 줄의 글자를 고치지 않고 그대로 옮긴다(띄어쓰기 포함). 근거 줄 전체가 아니라 값에 해당하는 부분만 옮겨도 된다.
4. 날짜 value는 YYYY-MM-DD. 연·월·일이 문서에 모두 있을 때만 채운다. 연도가 없으면 value=null, status="needs_review", review_reason="incomplete". 오늘 날짜나 올해를 넣지 않는다.
5. 시각 start/end는 24시간제 HH:MM. "오후 2시"는 14:00이다. 범위("10:00~10:30")면 start와 end를 모두 쓴다.
6. 시각 종류: 예약·진료·검사 시각은 appointment, 접수 시각은 check_in, "8시까지 오세요" 같은 도착 기한은 arrive_by, 알 수 없으면 unknown.
7. 예약 일시가 아닌 것: 출력일시, 문자 발송 시각, 접수처 운영시간, 검사 소요시간. 이런 값은 일정에 넣지 않는다.
8. "검사 30분 전 도착", "검사 4시간 전부터 금식"처럼 다른 시각을 기준으로 한 상대 시각은 계산하지 않는다. 시각으로 바꾸지 말고 준비사항 원문으로 남긴다.
9. 한 장에 예약이 여러 개면 events를 여러 개 만든다. event_id는 a1, a2, ... 순서로 붙인다. 다음 진료 예약은 kind="next_visit".
10. 일정 필드가 문서에 없으면 status="absent", value=null, raw_text=null, evidence_ids=[]. 칸은 있는데 가려져 있으면 masked, 잘려 있으면 cropped, 읽을 수 없으면 illegible.
11. 준비사항 text는 요약하지 않고 원문 그대로 쓴다. 조건·예외·시점("오전 검사인 경우", "단, 소량의 물은 가능")을 빠뜨리지 않는다. 조건이 있으면 condition에도 조건 원문을 쓴다.
12. 준비사항 applies_to에는 해당 일정의 event_id를 넣는다. 어느 일정에 해당하는지 불명확하면 applies_to=null, status="needs_review", review_reason="unclear_event_link". 대상이 불명확한 메모를 모든 일정에 적용하지 않는다.
13. 체크·손글씨·수정 표시 (일정 필드와 시각의 candidates)
  a. 특별한 표시 없이 인쇄된 값 하나만 있으면 candidates는 빈 목록 []으로 둔다.
  b. 체크박스·동그라미·✓로 여러 선택지 중 하나를 고른 경우: 고른 선택지만 value로 쓰고, candidates에 mark="checkbox"로 넣는다. 체크박스 근거(OCR '체크박스: selected')와 선택지 글자 줄의 ID를 함께 인용한다. 체크가 둘 이상이거나 어느 것을 골랐는지 불확실하면 고른 것으로 보이는 선택지를 모두 candidates에 넣고 status="needs_review", review_reason="ambiguous".
  c. 인쇄 양식의 빈칸에 손으로 쓴 값: value로 쓰고 candidates에 mark="handwritten"으로 넣는다. OCR 줄에 '손글씨'로 표시돼 있으면 그 ID를 인용한다.
  d. 인쇄된 값에 줄을 긋거나 X를 치고 다른 값을 써 넣은 경우: 지운 값은 mark="crossed_out", 새로 쓴 값은 mark="handwritten"(또는 printed)으로 candidates에 모두 넣는다. value에는 새로 쓴 값을 넣고 status="needs_review", review_reason="conflict".
  e. 같은 항목에 서로 다른 값이 두 개 이상 보이면(예: 위아래에 서로 다른 시각) 모두 candidates에 넣고 status="needs_review", review_reason="conflict".
  f. 손글씨·체크·형광펜이 이미지에는 보이는데 OCR 줄에 없으면, 그 내용을 쓰되 해당 근거 ID는 비우고 status="needs_review", review_reason="insufficient_evidence".
  g. 후보의 value도 날짜는 YYYY-MM-DD, 시각은 HH:MM으로 쓴다. 후보마다 근거 ID를 붙인다.
14. 문의처는 병원·부서 대표 번호만 넣는다. 환자 개인 연락처는 넣지 않는다.
15. 예약 안내문이 아니면(진단서, 결과지, 영수증만 있는 문서 등) doc_type="out_of_scope"로 두고 events·instructions·contacts는 빈 목록으로 둔다. 이때도 문서에서 병원명을 읽을 수 있으면 hospital은 채운다.
16. OCR 필드 후보(커스텀 모델 결과)가 있으면 참고하되, 이미지·OCR 줄과 다르면 이미지·OCR 줄을 따른다."""


def _short(text: str, limit: int = 400) -> str:
    text = ' '.join(text.split())
    return text if len(text) <= limit else text[:limit] + '…'


def collect_evidence(document: DocumentInput) -> dict[str, EvidenceItem]:
    """OCR 결과에서 모델에 보여 줄 근거를 모으고 짧은 ID를 붙인다."""
    items: dict[str, EvidenceItem] = {}
    for page in document.pages:
        ocr = page.ocr_input or {}
        marks = {m.get('evidence_id'): m for m in ocr.get('selection_marks') or [] if isinstance(m, dict)}
        fields = {}
        for f in (ocr.get('field_extraction') or {}).get('fields') or []:
            for evidence_id in f.get('evidence_ids') or []:
                fields[evidence_id] = f
        weak: dict[str, list[str]] = {}
        for word in (ocr.get('quality') or {}).get('low_confidence_words') or []:
            if isinstance(word, dict) and isinstance(word.get('text'), str) and word['text'].strip():
                for evidence_id in word.get('evidence_ids') or []:
                    weak.setdefault(evidence_id, []).append(word['text'].strip())
        for raw in ocr.get('evidence') or []:
            if not isinstance(raw, dict) or raw.get('kind') not in {'line', 'paragraph', 'content', 'table_cell', 'selection_mark', 'custom_field'}:
                continue
            source_id = str(raw.get('id'))
            text = raw.get('text') if isinstance(raw.get('text'), str) else ''
            item = EvidenceItem(
                short_id=f'E{len(items) + 1}',
                source_id=source_id,
                kind=raw['kind'],
                page=page.page,
                text=text,
                bbox=raw.get('bbox') if isinstance(raw.get('bbox'), list) and len(raw['bbox']) == 4 else None,
                handwritten=any(
                    isinstance(h, dict) and h.get('is_handwritten') is True for h in raw.get('style_hints') or []
                ),
                low_confidence_words=weak.get(source_id, []),
                input_needs_review=page.needs_review,
            )
            if item.kind == 'selection_mark':
                item.state = (marks.get(source_id) or {}).get('state', 'unknown')
                item.selection_confidence = (marks.get(source_id) or {}).get('confidence')
            elif item.kind == 'custom_field':
                f = fields.get(source_id) or {}
                item.field_name = f.get('name')
                item.field_value = None if f.get('value') is None else str(f.get('value'))
                score = f.get('confidence')
                item.confidence = float(score) if isinstance(score, int | float) else None
            elif not text.strip():
                continue
            items[item.short_id] = item
    return items


def render_evidence(items: dict[str, EvidenceItem]) -> str:
    lines = []
    for item in items.values():
        if item.kind == 'selection_mark':
            lines.append(f'{item.short_id} [p{item.page} 체크박스: {item.state}]')
        elif item.kind == 'custom_field':
            lines.append(
                f'{item.short_id} [p{item.page} OCR 필드 후보 {item.field_name}={item.field_value!r}] {_short(item.text)}'
            )
        else:
            tag = '표 칸' if item.kind == 'table_cell' else '줄'
            hand = ', 손글씨' if item.handwritten else ''
            lines.append(f'{item.short_id} [p{item.page} {tag}{hand}] {_short(item.text)}')
    return '\n'.join(lines) if lines else '(OCR 결과 없음: 이미지만 보고 판단하고, 모든 값은 needs_review로 둔다)'


def build_messages(document: DocumentInput, items: dict[str, EvidenceItem], detail: str = 'auto') -> list[dict]:
    content: list[dict[str, Any]] = [{
        'type': 'text',
        'text': f'안내문 페이지 수: {len(document.pages)}\n\nOCR 줄 목록:\n{render_evidence(items)}',
    }]
    for page in document.pages:
        if page.image:
            encoded = base64.b64encode(page.image).decode('ascii')
            # 서버 업로드는 JPEG로 다시 저장되지만, 로컬 시험용 PNG도 받는다.
            mime = 'image/png' if page.image.startswith(b'\x89PNG') else 'image/jpeg'
            content.append({'type': 'text', 'text': f'p{page.page} 이미지 (개인정보는 검게 가려져 있음)'})
            content.append({
                'type': 'image_url',
                'image_url': {'url': f'data:{mime};base64,{encoded}', 'detail': detail},
            })
    return [
        {'role': 'system', 'content': SYSTEM_PROMPT},
        {'role': 'user', 'content': content},
    ]


# ---------------------------------------------------------------- 호출

def _base_url(endpoint: str) -> str:
    endpoint = endpoint.rstrip('/')
    return endpoint + '/' if endpoint.endswith('/openai/v1') else endpoint + '/openai/v1/'


def deployment_name() -> str:
    deployment = os.environ.get('AZURE_OPENAI_DEPLOYMENT', '')
    if not deployment:
        raise VisionNotConfigured('AZURE_OPENAI_DEPLOYMENT is not configured')
    return deployment


def create_client() -> OpenAI:
    endpoint = os.environ.get('AZURE_OPENAI_ENDPOINT', '')
    key = os.environ.get('AZURE_OPENAI_KEY', '')
    if not endpoint or not key:
        raise VisionNotConfigured('AZURE_OPENAI_ENDPOINT/AZURE_OPENAI_KEY are not configured')
    return OpenAI(
        api_key=key,
        base_url=_base_url(endpoint),
        # 앱 요청 제한(90초) 안에 끝나도록 재시도 없이 한 번만 기다린다.
        timeout=float(os.environ.get('VISION_TIMEOUT_SECONDS', '75')),
        max_retries=int(os.environ.get('VISION_MAX_RETRIES', '0')),
    )


def interpret_document(document: DocumentInput, client: OpenAI | None = None) -> VisionResult:
    deployment = deployment_name()
    client = client or create_client()
    items = collect_evidence(document)
    if not items and not any(page.image for page in document.pages):
        raise VisionFailed('document has neither OCR text nor image')

    messages = build_messages(document, items, os.environ.get('VISION_IMAGE_DETAIL', 'auto'))
    started = time.perf_counter()
    try:
        response = client.chat.completions.create(
            model=deployment,
            messages=messages,
            response_format={
                'type': 'json_schema',
                'json_schema': {'name': 'hospital_notice', 'strict': True, 'schema': OUTPUT_SCHEMA},
            },
            max_completion_tokens=int(os.environ.get('VISION_MAX_COMPLETION_TOKENS', '8000')),
        )
    except APITimeoutError as exc:
        raise VisionFailed('timeout', retryable=True) from exc
    except APIError as exc:
        status = getattr(exc, 'status_code', None)
        logger.warning('Vision call failed document_id=%s error=%s status=%s',
                       document.document_id, type(exc).__name__, status)
        transient = isinstance(exc, APIConnectionError) or status == 429 or (isinstance(status, int) and status >= 500)
        raise VisionFailed(type(exc).__name__, retryable=transient) from exc
    elapsed = time.perf_counter() - started

    choice = response.choices[0]
    if choice.finish_reason != 'stop' or getattr(choice.message, 'refusal', None):
        raise VisionFailed(f'finish_reason={choice.finish_reason}')
    try:
        output = json.loads(choice.message.content or '')
    except json.JSONDecodeError as exc:
        raise VisionFailed('invalid JSON') from exc

    usage = response.usage
    result = VisionResult(
        document_id=document.document_id,
        output=output,
        evidence=items,
        usage={
            'prompt_tokens': getattr(usage, 'prompt_tokens', None),
            'completion_tokens': getattr(usage, 'completion_tokens', None),
            'total_tokens': getattr(usage, 'total_tokens', None),
        },
        elapsed_seconds=round(elapsed, 2),
    )
    logger.info('Vision done document_id=%s seconds=%.2f tokens=%s',
                document.document_id, elapsed, result.usage.get('total_tokens'))
    return result
