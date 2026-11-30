"""가린 이미지 + OCR 결과를 Azure OpenAI로 해석해 안내문 1건의 추출 결과를 만든다.

- 문서 1건 = 모델 호출 1번 (서버 아키텍처 기본안: 요청 하나가 오래 걸리지 않게)
- 모델은 OCR 줄에 붙인 짧은 근거 ID(E1, E2, ...)만 인용한다. 근거 원문·좌표는 서버가 OCR에서 가져온다.
- 날짜·시각 형식, 근거 대조 같은 검증은 plan_builder.py의 코드가 한다.
- 로그에는 문서 원문·이미지를 남기지 않는다.
"""
import base64
import json
import logging
import math
import os
import time
from email.utils import parsedate_to_datetime
from dataclasses import dataclass, field
from typing import Any

from openai import APIConnectionError, APIError, APITimeoutError, OpenAI

from .evidence_text import TablePosition, table_positions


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
DOC_TYPES = ['clinic_appointment', 'exam_appointment', 'preparation_guide', 'care_guide', 'out_of_scope', 'unknown']
EVENT_KINDS = ['clinic', 'exam', 'next_visit', 'other']
TIME_KINDS = ['appointment', 'check_in', 'arrive_by', 'unknown']
INSTRUCTION_CATEGORIES = ['arrival', 'fasting', 'medication', 'bring', 'caution', 'care', 'other']
CANDIDATE_MARKS = ['printed', 'handwritten', 'checkbox', 'crossed_out', 'unknown']


class VisionNotConfigured(RuntimeError):
    pass


class VisionFailed(RuntimeError):
    """해석 실패. retryable이면 일시적인 실패(시간 초과·연결 오류·요청 몰림·서버 오류)라 다시 부를 수 있다.
    응답 형식 오류·잘린 응답·입력 없음처럼 다시 불러도 같을 실패는 retryable=False."""
    def __init__(self, message: str = '', retryable: bool = False, retry_after_seconds: int = 0):
        super().__init__(message)
        self.retryable = retryable
        self.retry_after_seconds = retry_after_seconds


def rate_limit_delay(headers) -> int:
    """Keep only a bounded duration, never provider headers or credentials."""
    headers = headers or {}
    for name, divisor in [('retry-after-ms', 1000), ('x-ms-retry-after-ms', 1000), ('retry-after', 1)]:
        value = headers.get(name)
        if value is None:
            continue
        try:
            seconds = float(value) / divisor
            if math.isfinite(seconds) and seconds >= 0:
                return max(1, min(86400, math.ceil(seconds)))
        except (ValueError, TypeError, OverflowError):
            pass
    try:
        seconds = parsedate_to_datetime(headers.get('retry-after')).timestamp() - time.time()
        if math.isfinite(seconds) and seconds >= 0:
            return max(1, min(86400, math.ceil(seconds)))
    except (ValueError, TypeError, AttributeError, OverflowError, OSError):
        pass
    return 60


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
    table_position: TablePosition | None = None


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
        'basis': {'type': 'string', 'enum': ['reservation', 'selected_exam', 'unknown']},
        'basis_evidence_ids': _IDS,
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
        'context_evidence_ids': _IDS,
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

목표: 진료예약·검사예약·방문 준비·퇴원 후 생활 안내문에서 일정(날짜·시각·진료과·검사명·장소), 준비사항과 생활 안내, 문의처를 찾아 정해진 JSON으로 돌려준다.

반드시 지킬 규칙
1. 문서에 실제로 있는 내용만 쓴다. 추측하거나 상식으로 채우지 않는다. 확실하지 않으면 status="needs_review"와 review_reason을 쓴다.
2. 값마다 근거가 되는 OCR 줄의 ID를 evidence_ids에 넣는다. 목록에 없는 ID는 만들지 않는다.
  a. 병원명은 발행 기관의 이름으로 판단한다. 같은 병원명이 로고·본문·하단에 반복되면 작은 로고 한 곳만 인용하지 말고 같은 전체 이름을 확인할 수 있는 본문·하단 근거도 함께 인용한다. 다른 병원 방문 안내나 지점명이 다른 이름은 같은 근거로 합치지 않는다. 이미지에서 발행 기관을 구분할 수 없으면 확인 필요로 남긴다.
3. raw_text에는 근거 줄의 글자를 고치지 않고 그대로 옮긴다(띄어쓰기 포함). 근거 줄 전체가 아니라 값에 해당하는 부분만 옮겨도 된다.
4. 날짜 value는 YYYY-MM-DD. 연·월·일이 문서에 모두 있을 때만 채운다. 연도가 없으면 value=null, status="needs_review", review_reason="incomplete". 오늘 날짜나 올해를 넣지 않는다.
5. 시각 start/end는 24시간제 HH:MM. "오후 2시"는 14:00이다. 범위("10:00~10:30")면 start와 end를 모두 쓴다.
  a. "오후3시15분~3시30분"처럼 하나의 순방향 범위에 붙은 오전·오후는 양 끝에 적용한다. 단독 "3시", "3시~4시", "오후11시~1시"처럼 오전·오후나 날짜 경계가 불분명하면 임의 확정하지 않는다. 서로 다른 문장의 오전·오후를 빌려 쓰지 않는다.
6. 시각 종류: 예약·진료·검사 시각은 appointment, 접수 시각은 check_in, "8시까지 오세요" 같은 도착 기한은 arrive_by, 알 수 없으면 unknown.
7. 예약 일시가 아닌 것: 출력일시, 문자 발송 시각, 접수처 운영시간, 검사 소요시간. 이런 값은 일정에 넣지 않는다.
  a. 진료 후 안내문 상단의 현재·이번 진료일은 다음 예약과 구분한다. 현재 진료일·진료과만으로 별도 clinic 일정을 만들지 않으며, 날짜 공란인 검사나 다음 예약에 복사하지 않는다. 진료예약증 자체의 진료일은 실제 예약일이므로 보존한다. 날짜가 과거인지 미래인지로 구분하지 말고 문서에서의 역할을 따른다.
  b. '약', '경', '쯤', '전후', '예상'이 붙은 시각은 확정 예약이 아니다. 원문 그대로 별도 안내에 남긴다. 명시된 예약 시각을 예상 시각으로 바꾸지 않는다. times에도 남겨야 하면 status="needs_review", review_reason="ambiguous"로 둔다. '약 3시간' 같은 소요시간과 예약 범위도 구분한다.
8. "검사 30분 전 도착", "검사 4시간 전부터 금식"처럼 다른 시각을 기준으로 한 상대 시각은 계산하지 않는다. 시각으로 바꾸지 말고 준비사항 원문으로 남긴다.
9. 한 장에 예약이 여러 개면 events를 여러 개 만든다. event_id는 a1, a2, ... 순서로 붙인다. 다음 진료 예약은 kind="next_visit".
  a. basis는 명시된 예약이면 reservation, 환자별 검사표에서 선택된 시행 검사면 selected_exam, 불명확하면 unknown이다. basis_evidence_ids에는 그 판단을 입증하는 예약 제목·행 또는 선택표시와 검사명 근거를 함께 넣는다.
  b. 환자별 검사표의 '해야 할 검사', '검사 일정', '진료 당일 검사'에서 선택된 검사는 날짜·시각이 비어 있어도 각각 exam 일정으로 남긴다. 체크된 검사명을 instructions에만 넣고 events에서 빠뜨리지 않는다. 관련 금식·준비물·도착 안내는 그 검사에 연결한다. 공란 날짜는 null·incomplete이고, '진료 1주일 전' 같은 상대 날짜는 계산하지 않는다.
  c. 예약 데스크로 가라는 절차, 검사명만 적힌 설명, 검사 후 생활 안내, 미선택 옵션은 예약 근거가 아니다. 선택표시가 OCR에 없거나 이미지와 다르면 선택된 것으로 보이는 검사 후보를 확인 필요로 남기고 확정하지 않는다. 같은 검사를 받기 위한 예약·수납 절차의 반복 설명만 중복으로 본다. '진료 당일 검사'와 '다음 검사/다음 진료 전 검사'처럼 시행 시점이 다르면 검사명이 같아도 events를 따로 만든다. 한 event의 basis_evidence_ids에 두 시점의 선택 행을 섞지 말고, 해당 시점·표 머리글도 포함한다. 준비사항은 같은 시점의 검사에만 연결한다.
10. 일정 필드가 문서에 없으면 status="absent", value=null, raw_text=null, evidence_ids=[]. 단, 예약의 날짜가 없으면 status="needs_review", review_reason="incomplete", value=null로 남긴다. 칸은 있는데 가려져 있으면 masked, 잘려 있으면 cropped, 읽을 수 없으면 illegible.
11. 준비사항 text는 요약하지 않고 원문 그대로 쓴다. 조건·예외·시점("오전 검사인 경우", "단, 소량의 물은 가능")을 빠뜨리지 않는다. 조건이 있으면 condition에도 조건 원문을 쓴다.
  a. 식사·목욕·활동·운동·상처 관리 등 생활 안내도 빠뜨리지 않고 category="care"로 담는다. 퇴원·검사 후 생활 안내는 다음 외래 예약의 준비사항과 구분해 applies_to=null로 둔다. 연결된 일정이 없다는 이유만으로 확인 필요를 붙이지 않는다. 원문과 선택 표시가 명확하면 extracted, 내용·선택·근거가 불명확하면 needs_review로 둔다. 생활 안내만 있어도 보존하고 날짜·기간을 새로 계산하지 않는다. 복약 지시의 조건·부정어·중단 여부는 원문 그대로 유지한다.
  b. 선택형 생활 안내는 선택된 항목마다 따로 기록하고 선택표시와 해당 선택지 글자 근거를 함께 인용한다. 미선택 항목은 넣지 않는다. 표시가 모호하거나 OCR에 선택표시 근거가 없으면 needs_review로 남긴다. 다른 선택지의 선택표시를 빌려 확정하지 않는다. 같은 원문·조건·대상의 안내는 반복하지 않는다.
  c. 안내의 evidence_ids에는 완전한 본문·조건·예외·선택표시 근거를 넣는다. applies_to 연결에 별도 검사명 근거가 필요한 경우에만 그 근거를 추가한다. 분류 제목이나 다른 행정 안내를 본문 근거에 끼워 넣지 않는다. 단, 적용 조건이 제목에 있으면 제목 전체를 함께 인용한다. 다른 행정 안내도 필요한 내용이면 원문 그대로 별도 항목에 보존한다. 본문을 온전히 담은 OCR 줄이 있으면 그 줄을 우선 인용한다. 같은 내용을 담은 큰 표 셀을 중복 인용하지 않는다. 다른 선택지·다른 항목·배경 글자가 섞인 셀 전체를 본문 근거로 대신 쓰지 않는다. 본문에 필요한 조건·예외·부정어를 빼거나, OCR과 다른 글자를 몰래 고치지 않는다. 이미지와 OCR이 다르거나 원문·선택이 불확실하면 needs_review로 남긴다.
  d. context_evidence_ids는 evidence_ids의 부분집합이며, applies_to가 가리키는 일정의 검사명만 입증하는 근거 ID를 넣는다. 해당 event.fields.exam_name이 인용한 검사명과 정확히 같은 항목이어야 한다. 안내 본문·조건·금식·복약·시점·수량·부정어·예외·선택표시를 context로 옮겨 제외하지 않는다. 관련성이 불명확하거나 별도 대상 근거가 없으면 []로 둔다. 선택 안내는 고른 본문 줄과 실제 선택표시 ID를 evidence_ids에 함께 넣고, 미선택 또는 위치가 모호한 옵션은 확정하지 않는다.
12. 준비사항 applies_to에는 해당 일정의 event_id를 넣는다. 어느 일정에 해당하는지 불명확하면 applies_to=null, status="needs_review", review_reason="unclear_event_link". 대상이 불명확한 메모를 모든 일정에 적용하지 않는다.
  a. 수납 방법·신분증 지참처럼 특정 검사와 무관한 문서 공통 행정 안내는 applies_to=null로 보존한다. 원문이 명확하면 연결 일정이 없다는 이유만으로 확인 필요로 만들지 않는다. 금식·복약·검사 준비·선택 항목의 대상이 불명확한 경우에는 이 예외를 적용하지 않는다.
13. 체크·손글씨·수정 표시 (일정 필드와 시각의 candidates)
  a. 특별한 표시 없이 인쇄된 값 하나만 있으면 candidates는 빈 목록 []으로 둔다.
  b. 체크박스·동그라미·✓로 여러 선택지 중 하나를 고른 경우: 고른 선택지만 value로 쓰고, candidates에 mark="checkbox"로 넣는다. 선택표시 근거(OCR '선택표시 후보: selected')와 선택지 글자 줄의 ID를 함께 인용한다. 체크가 둘 이상이거나 어느 것을 골랐는지 불확실하면 고른 것으로 보이는 선택지를 모두 candidates에 넣고 status="needs_review", review_reason="ambiguous".
  c. 인쇄 양식의 빈칸에 손으로 쓴 값: value로 쓰고 candidates에 mark="handwritten"으로 넣는다. OCR 줄에 '손글씨'로 표시돼 있으면 그 ID를 인용한다.
  d. 인쇄된 값에 줄을 긋거나 X를 치고 다른 값을 써 넣은 경우: 지운 값은 mark="crossed_out", 새로 쓴 값은 mark="handwritten"(또는 printed)으로 candidates에 모두 넣는다. value에는 새로 쓴 값을 넣고 status="needs_review", review_reason="conflict".
  e. 같은 항목에 서로 다른 값이 두 개 이상 보이면(예: 위아래에 서로 다른 시각) 모두 candidates에 넣고 status="needs_review", review_reason="conflict".
  f. 손글씨·체크·형광펜이 이미지에는 보이는데 OCR 줄에 없으면, 그 내용을 쓰되 해당 근거 ID는 비우고 status="needs_review", review_reason="insufficient_evidence".
  g. 후보의 value도 날짜는 YYYY-MM-DD, 시각은 HH:MM으로 쓴다. 후보마다 근거 ID를 붙인다.
  h. 이미 인쇄된 날짜·시각 하나를 둘러싼 원, 밑줄, 형광펜은 강조이며 선택용 체크박스가 아니다. 여러 선택지 중 하나를 고르는 경우와 구분한다. 강조된 인쇄 값은 candidates=[] 또는 mark="printed"로 두고 글자 근거를 인용한다. OCR의 selected 표시도 원을 잘못 인식한 결과일 수 있으므로, 강조만 한 원을 선택 근거로 인용하지 않는다. 선택인지 강조인지 불명확하면 확인 필요로 남긴다.
14. 문의처는 병원·부서 대표 번호만 넣는다. 환자 개인 연락처는 넣지 않는다.
15. 문서 종류는 예약 날짜의 유무가 아니라 문서의 목적과 내용으로 구분한다.
  a. 예약 없이 검사·수술·방문 준비사항만 안내하면 doc_type="preparation_guide", events=[]로 둔다. instructions·contacts·hospital과 원문 근거는 보존한다. 안내문의 검사명·발행일·운영시간·"검사 N시간 전" 문구로 예약을 만들지 않는다.
  b. preparation_guide의 instructions는 applies_to=null, status="needs_review", review_reason="unclear_event_link"로 둔다. 내용 자체가 읽히지 않거나 근거가 부족하면 그 사유를 우선한다. 연결할 일정은 사용자가 선택하므로 임의로 연결하지 않는다.
  c. 실제 진료·검사 예약이 있지만 날짜가 비어 있거나 가려졌거나 흐린 문서는 clinic_appointment 또는 exam_appointment로 유지한다. 해당 events를 남기고 날짜 value=null, status="needs_review", review_reason은 incomplete·masked·illegible 등 원인에 맞게 쓴다. preparation_guide로 바꾸지 않는다.
  d. 예약과 준비사항이 함께 있으면 예약 문서로 분류하고, 준비사항은 12번 규칙에 따라 연결한다.
  e. 예약 없이 퇴원·검사·수술 후 생활 안내만 있으면 doc_type="care_guide", events=[]로 둔다. 생활 안내·조건·문의처·근거는 보존하고 applies_to=null로 둔다. 퇴원일·문서 발행일·"검사 후 N일"로 예약을 만들지 않는다. 실제 외래 예약도 함께 있으면 예약 문서로 분류하되 생활 안내는 다음 외래에 연결하지 않는다.
  f. 진단서·결과지·영수증 등 예약이나 준비·생활 안내가 없는 문서는 doc_type="out_of_scope", events·instructions·contacts=[]로 둔다. 문서에서 병원명을 읽을 수 있으면 hospital은 채운다.
16. OCR 필드 후보(커스텀 모델 결과)가 있으면 참고하되, 이미지·OCR 줄과 다르면 이미지·OCR 줄을 따른다."""


def _short(text: str, limit: int = 400) -> str:
    text = ' '.join(text.split())
    return text if len(text) <= limit else text[:limit] + '…'


def ocr_requires_page_review(ocr: dict) -> bool:
    """위치를 특정할 수 없는 경고와 부분 실패만 페이지 전체에 적용한다."""
    quality = ocr.get('quality') or {}
    warnings = ocr.get('warnings') or []
    if ocr.get('processing_status') in {'partial', 'failed'}:
        return True
    if not quality.get('needs_review') and not warnings:
        return False
    if ocr.get('processing_status') != 'succeeded' or not isinstance(warnings, list) or not warnings:
        return True
    evidence = {e.get('id'): e for e in ocr.get('evidence') or [] if isinstance(e, dict)}
    marks = {m.get('evidence_id'): m for m in ocr.get('selection_marks') or [] if isinstance(m, dict)}
    weak = quality.get('low_confidence_words') or []
    word_warnings = 0
    for warning in warnings:
        if not isinstance(warning, dict):
            return True
        code, identity = warning.get('code'), warning.get('item_id')
        if code == 'low_word_confidence':
            word_warnings += 1
        elif code in {'low_selection_confidence', 'selection_confidence_unavailable', 'selection_state_unknown'}:
            if identity not in marks or evidence.get(identity, {}).get('kind') != 'selection_mark':
                return True
        else:
            return True
    if not isinstance(weak, list) or word_warnings != len(weak):
        return True
    for word in weak:
        if not isinstance(word, dict) or not isinstance(word.get('text'), str) or not word['text'].strip():
            return True
        refs = word.get('evidence_ids')
        if not isinstance(refs, list) or not refs or any(
                not isinstance(ref, str) or ref not in evidence or evidence[ref].get('kind') == 'selection_mark'
                for ref in refs):
            return True
    return False


def collect_evidence(document: DocumentInput) -> dict[str, EvidenceItem]:
    """OCR 결과에서 모델에 보여 줄 근거를 모으고 짧은 ID를 붙인다."""
    items: dict[str, EvidenceItem] = {}
    for page in document.pages:
        ocr = page.ocr_input or {}
        positions = table_positions(ocr)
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
                table_position=positions.get(source_id) if raw['kind'] == 'table_cell' else None,
            )
            if item.kind == 'selection_mark':
                item.state = (marks.get(source_id) or {}).get('state', 'unknown')
                item.selection_confidence = (marks.get(source_id) or {}).get('confidence')
                threshold = (ocr.get('quality') or {}).get('review_threshold', 0.8)
                score = item.selection_confidence
                item.input_needs_review = page.needs_review or item.state != 'selected' or not (
                    type(score) in (int, float) and type(threshold) in (int, float)
                    and 0 <= threshold <= score <= 1)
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
            lines.append(f'{item.short_id} [p{item.page} OCR 선택표시 후보: {item.state}, 점수 {item.selection_confidence}]')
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
        delay = rate_limit_delay(getattr(getattr(exc, 'response', None), 'headers', None)) if status == 429 else 0
        raise VisionFailed(type(exc).__name__, retryable=transient, retry_after_seconds=delay) from exc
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
