"""Interpret masked documents and confirm uncertain printed text within the request budget."""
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

from .event_kinds import EVENT_KINDS
from .evidence_text import EvidenceStructure, TablePosition, cell_line_ids, selection_links, table_positions
from .ocr_recheck import confirmed_word
from .reading_uncertainty import word_range
from .visual_reading import confirm_reading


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
DOC_TYPES = ['clinic_appointment', 'exam_appointment', 'admission_notice', 'preparation_guide', 'care_guide',
             'out_of_scope', 'unknown']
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
    low_confidence_ranges: list[list[int] | None] = field(default_factory=list)
    reading_confirmation: dict | None = None
    reading_observation: dict | None = None


@dataclass
class VisionResult:
    document_id: str
    output: dict
    evidence: dict[str, EvidenceItem]
    usage: dict[str, int | None] = field(default_factory=dict)
    elapsed_seconds: float = 0.0
    image_pages: list[int] = field(default_factory=list)
    reading_check: dict = field(default_factory=dict)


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
    'selection_ids': _IDS,
})

OUTPUT_SCHEMA = _obj({
    'doc_type': {'type': 'string', 'enum': DOC_TYPES},
    'selections': {'type': 'array', 'items': _obj({
        'id': {'type': 'string'},
        'role': {'type': 'string', 'enum': ['choice', 'list_marker', 'emphasis', 'unclear']},
        'state': {'type': 'string', 'enum': ['selected', 'unselected', 'not_applicable', 'unclear']},
        'target_text': {'type': 'string'},
        'evidence_ids': _IDS,
        'group_id': _nullable('string'),
        'cardinality': {'type': 'string', 'enum': ['single', 'multiple', 'none']},
    })},
    'hospital': _FIELD,
    'title': _nullable('string'),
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
            'selection_ids': _IDS,
        })},
    })},
    'instructions': {'type': 'array', 'items': _obj({
        'category': {'type': 'string', 'enum': INSTRUCTION_CATEGORIES},
        'applies_to': {'type': ['array', 'null'], 'items': {'type': 'string'}},
        'body_evidence_ids': _IDS,
        'condition_evidence_ids': _IDS,
        'context_evidence_ids': _IDS,
        'selection_evidence_ids': _IDS,
        'selection_ids': _IDS,
        'evidence_ids': _IDS,
        'condition': _nullable('string'),
        'text': {'type': 'string'},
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

목표: 진료예약·검사예약·입원 안내·방문 준비·퇴원 후 생활 안내문에서 일정(날짜·시각·진료과·검사명·장소), 준비사항과 생활 안내, 문의처를 찾아 정해진 JSON으로 돌려준다.

반드시 지킬 규칙
1. 문서에 실제로 있는 내용만 쓴다. 추측하거나 상식으로 채우지 않는다. 확실하지 않으면 status="needs_review"와 review_reason을 쓴다.
2. 값마다 근거가 되는 OCR 줄의 ID를 evidence_ids에 넣는다. 목록에 없는 ID는 만들지 않는다.
  a. 병원명은 발행 기관의 이름으로 판단한다. 같은 병원명이 로고·본문·하단에 반복되면 작은 로고 한 곳만 인용하지 말고 같은 전체 이름을 확인할 수 있는 본문·하단 근거도 함께 인용한다. 다른 병원 방문 안내나 지점명이 다른 이름은 같은 근거로 합치지 않는다. 이미지에서 발행 기관을 구분할 수 없으면 확인 필요로 남긴다.
3. raw_text에는 이미지에서 읽은 원문을 그대로 옮긴다. 이미지가 없으면 OCR 원문을 쓴다. OCR과 다르더라도 이미지에서 분명하면 보이는 글자를 쓰고 같은 위치의 OCR 근거 ID를 유지한다. 근거 줄 전체가 아니라 값에 해당하는 부분만 옮겨도 된다. 철자·의학 지식으로 보정하지 않는다.
  a. 병원명·진료과·검사명·장소의 value도 원문의 명칭을 보존한다. 같은 이름의 줄바꿈과 항목명 접두어만 정리할 수 있다. 의학 지식으로 번역·확장하거나 원문에 없는 신체 부위·검사 방식을 덧붙이지 않는다. 쉬운말 풀이는 추출 이후의 별도 단계가 담당한다.
4. 날짜 value는 YYYY-MM-DD. 연·월·일이 문서에 모두 있을 때만 채운다. 연도가 없으면 value=null, status="needs_review", review_reason="incomplete". 오늘 날짜나 올해를 넣지 않는다. 날짜를 없다고 정하기 전에 해당 예약 행의 진료일시 칸·줄바꿈·표 머리글을 확인한다. 아래쪽 다음 진료일은 그 외래 예약에 연결하고, 위쪽 현재 진료일이나 다른 검사의 날짜와 구분한다. 시각이 없다는 이유만으로 명확한 날짜에 확인 필요를 붙이지 않는다.
5. 시각 start/end는 24시간제 HH:MM. "오후 2시"는 14:00이다. 범위("10:00~10:30")면 start와 end를 모두 쓴다.
  a. "오후3시15분~3시30분"처럼 하나의 순방향 범위에 붙은 오전·오후는 양 끝에 적용한다. 단독 "3시", "3시~4시", "오후11시~1시"처럼 오전·오후나 날짜 경계가 불분명하면 임의 확정하지 않는다. 서로 다른 문장의 오전·오후를 빌려 쓰지 않는다.
6. 시각 종류: 예약·진료·검사 시각은 appointment, 접수 시각은 check_in, "8시까지 오세요" 같은 도착 기한은 arrive_by, 알 수 없으면 unknown.
7. 예약 일시가 아닌 것: 출력일시, 문자 발송 시각, 접수처 운영시간, 검사 소요시간. 이런 값은 일정에 넣지 않는다.
  a. 진료 후 안내문 상단의 현재·이번 진료일은 다음 예약과 구분한다. 현재 진료일·진료과만으로 별도 clinic 일정을 만들지 않으며, 날짜 공란인 검사나 다음 예약에 복사하지 않는다. 예외는 해당 검사 행의 머리글이 명시적으로 '진료 당일 검사'인 경우다. 그 행의 머리글과 현재 진료일 근거를 함께 인용한다. 다른 구역의 '다음 검사'에는 적용하지 않는다. 진료예약증 자체의 진료일은 실제 예약일이므로 보존한다. 날짜가 과거인지 미래인지로 구분하지 말고 문서에서의 역할을 따른다.
  b. '약', '경', '쯤', '전후', '예상'이 붙은 시각은 확정 예약이 아니다. 원문 그대로 별도 안내에 남긴다. 명시된 예약 시각을 예상 시각으로 바꾸지 않는다. times에도 남겨야 하면 status="needs_review", review_reason="ambiguous"로 둔다. '약 3시간' 같은 소요시간과 예약 범위도 구분한다.
8. "검사 30분 전 도착", "검사 4시간 전부터 금식"처럼 다른 시각을 기준으로 한 상대 시각은 계산하지 않는다. 시각으로 바꾸지 말고 준비사항 원문으로 남긴다.
9. 한 장에 예약이 여러 개면 events를 여러 개 만든다. event_id는 a1, a2, ... 순서로 붙인다. 다음 진료 예약은 kind="next_visit". 수술·시술 예약은 kind="surgery"이고 수술명은 exam_name에 넣는다. 수술 전 검사는 exam, 수술 후 외래는 next_visit 또는 clinic이다. 한 문서에 입원·수술·검사·진료 일정이 함께 적혀 있으면 안내문 전체 맥락으로 판단해 실제 예정된 일정마다 event를 각각 만든다. 생활 안내의 대상 수술·검사를 알려 주는 날짜는 15e를 따른다.
  0. 실제 시행할 검사표의 각 행은 별도 event로 보존한다. 같은 날·같은 장소의 CBC, LDL 등 채혈 항목을 하나의 검사명으로 합치지 않는다. 시각이 없는 실제 검사도 남기고 times=[]로 둔다. 병원·검사실 운영시간을 대신 넣지 않는다. 날짜·시각·장소가 같아도 다른 검사명은 합치지 않는다. 화면에서 묶어 보여주는 것은 앱이 처리한다.
  a. basis는 명시된 예약이면 reservation, 환자별 검사표에서 선택된 시행 검사면 selected_exam, 불명확하면 unknown이다. basis_evidence_ids에는 그 판단을 입증하는 예약 제목·행 또는 선택표시와 검사명 근거를 함께 넣는다.
  b. 환자별 검사표의 '해야 할 검사', '검사 일정', '진료 당일 검사'에서 선택된 검사는 날짜·시각이 비어 있어도 각각 exam 일정으로 남긴다. 체크된 검사명을 instructions에만 넣고 events에서 빠뜨리지 않는다. 관련 금식·준비물·도착 안내는 그 검사에 연결한다. 공란 날짜는 null·incomplete이고, '진료 1주일 전' 같은 상대 날짜는 계산하지 않는다.
  c. 예약 데스크로 가라는 절차, 검사명만 적힌 설명, 검사 후 생활 안내, 미선택 옵션은 예약 근거가 아니다. 선택 여부는 이미지에서 판단하고 selections에 기록한다. 표시가 불명확하거나 서로 충돌할 때만 확인 필요로 남긴다. 같은 검사를 받기 위한 예약·수납 절차의 반복 설명만 중복으로 본다. '진료 당일 검사'와 '다음 검사/다음 진료 전 검사'처럼 시행 시점이 다르면 검사명이 같아도 events를 따로 만든다. 한 event의 basis_evidence_ids에 두 시점의 선택 행을 섞지 말고, 해당 시점·표 머리글도 포함한다. 준비사항은 같은 시점의 검사에만 연결한다.
  d. 날짜가 없다는 이유만으로 일반 준비 안내문으로 분류하지 않는다. 환자가 시행할 검사가 예약표·검사 지시·선택 표시로 명시되어 있으면 exam_appointment의 event로 남기고 날짜는 incomplete로 둔다. 특정 환자의 시행 근거 없이 준비물·주의사항·검사 설명만 있는 일반 안내문은 preparation_guide, events=[]다. 실제 예약표의 행에는 체크표시가 없어도 된다. 미선택임이 명확한 선택지만 제외한다.
10. 일정 필드가 문서에 없으면 status="absent", value=null, raw_text=null, evidence_ids=[]. 단, 예약의 날짜가 없으면 status="needs_review", review_reason="incomplete", value=null로 남긴다. 칸은 있는데 가려져 있으면 masked, 잘려 있으면 cropped, 읽을 수 없으면 illegible.
11. 준비사항 text는 요약하지 않고 원문 그대로 쓴다. 조건·예외·시점("오전 검사인 경우", "단, 소량의 물은 가능")을 빠뜨리지 않는다. condition은 뒤따르는 행동을 누구에게·어떤 상황에서 적용할지 좁히는 짧은 대상·상황 조건의 원문이다(예: '당뇨약을 드시는 분은', '오전 검사인 경우', '조영제 부작용이 있었던 분'). '단, 소량의 물은 가능'처럼 예외·허용을 알리는 문장, 문장의 주어인 약 이름, '상황에 따라'·'금식이라도' 같은 사정·양보 표현, 제목, 기준표, 허용·대상 목록 전체는 condition이 아니며 text에만 둔다. 행동의 시작 시각·기간만인 '8시 이후', '2시간 동안'은 text에 남기고 condition에 중복해서 넣지 않는다. 서로 다른 문장의 조건을 이어 붙여 하나의 조건으로 만들지 않는다. '가능하면', '가급적', '되도록' 같은 권고 표현만 있으면 본문에는 보존하고 condition=null로 둔다. '가능하면' 뒤에 실제 대상 조건이 있으면 그 조건을 생략하지 않는다.
  0. 표의 칸 값만 준비사항으로 만들지 않는다. '불필요'는 해당 행의 검사와 '금식' 머리글을 함께 읽어야 한다. 필요한 머리글과 원문을 text에 줄바꿈으로 함께 보존하고 해당 검사에만 연결한다. '금', '약간', '결과'처럼 불완전한 낱말이나 의료진 메모를 완성된 환자 행동으로 해석하지 않는다. 필요한 안내가 잘렸다면 원문을 보존해 확인 필요로 남기고 임의로 '금식' 등으로 완성하지 않는다. 준비 행동이 없는 빈 칸·수납 상태·단순 검사명은 instructions로 만들지 않는다.
  0-1. category는 실제 행동 기준이다. 미리 도착·접수하라는 문장은 arrival, 지참은 bring, 식사 제한은 fasting, 복약은 medication이다. 같은 문장·대상·조건을 caution과 arrival 등 여러 분류로 중복 생성하지 않는다. '검사를 위해 내원하실 때 이 안내문을 지참'처럼 표 전체의 안내는 특정 행 하나에 붙이지 않고 해당 표의 모든 검사에 연결한다. 문서 전체를 근거 없이 같은 금식·복약 대상으로 확대하지 않는다.
  0-2. 날짜가 명확하고 시각이 기재되지 않은 실제 검사도 events에 보존하고 times=[]로 둔다. 시각이나 운영시간을 예약시각으로 만들지 않는다. 일반 검사 소개와 실제 예약표를 구분한다. 한 번의 채혈을 구성하는 검사 항목인지 서로 다른 방문인지는 행의 날짜·장소·검사분류·시점을 함께 보고, 원문 검사 항목을 누락하지 않는다. 다음 진료의 진료과는 그 예약 행이나 명시적인 같은 진료과 연결 근거가 있을 때 채우고 현재 진료과를 무조건 복사하지 않는다.
  a. 식사·목욕·활동·운동·상처 관리 등 생활 안내도 빠뜨리지 않고 category="care"로 담는다. 퇴원·검사 후 생활 안내는 다음 외래 예약의 준비사항과 구분해 applies_to=null로 둔다. 연결된 일정이 없다는 이유만으로 확인 필요를 붙이지 않는다. 원문과 선택 표시가 명확하면 extracted, 내용·선택·근거가 불명확하면 needs_review로 둔다. 생활 안내만 있어도 보존하고 날짜·기간을 새로 계산하지 않는다. 복약 지시의 조건·부정어·중단 여부는 원문 그대로 유지한다.
  b. 선택형 생활 안내는 선택된 항목마다 따로 기록하고 선택표시와 해당 선택지 글자 근거를 함께 인용한다. 미선택 항목은 넣지 않는다. 이미지에서 표시가 모호하면 needs_review로 남긴다. OCR 표시 근거 유무는 선택 판단 조건이 아니다. 다른 선택지의 선택표시를 빌려 확정하지 않는다. 같은 원문·조건·대상의 안내는 반복하지 않는다.
  c. 안내의 evidence_ids에는 완전한 본문·조건·예외·선택표시 근거를 넣는다. applies_to 연결에 별도 검사명 근거가 필요한 경우에만 그 근거를 추가한다. 분류 제목이나 다른 행정 안내를 본문 근거에 끼워 넣지 않는다. 단, 적용 조건이 제목에 있으면 제목 전체를 함께 인용한다. 다른 행정 안내도 필요한 내용이면 원문 그대로 별도 항목에 보존한다. 본문을 온전히 담은 OCR 줄이 있으면 그 줄을 우선 인용한다. 같은 내용을 담은 큰 표 셀을 중복 인용하지 않는다. 다른 선택지·다른 항목·배경 글자가 섞인 셀 전체를 본문 근거로 대신 쓰지 않는다. 본문에 필요한 조건·예외·부정어를 빼지 않는다. 글자는 이미지 원문대로 읽고 OCR은 위치를 찾는 데 사용한다. OCR 점수나 두 판독의 차이만으로 needs_review를 붙이지 않는다. 이미지 자체가 불명확하거나 원문 안의 중요한 내용이 충돌할 때만 needs_review로 남긴다. 서버가 차이가 있는 근거를 독립 재판독하여 검증한다. 선택표시 판정은 이미지에 따른다.
  c-1. 표의 행·열·머리글과 포함 줄 정보는 인용 범위를 고르는 보조 자료다. 선택 여부나 임상 의미를 보증하지 않는다. 본문을 여러 안내로 나누어도 같은 줄의 조건·예외가 빠지면 안 된다. 같은 대상의 문장들이 한 표 칸에서 이어지면 한 안내로 원문 전체를 보존한다. 검사명이나 장소가 본문 줄에 섞여 분리할 수 없으면 그 줄 전체를 안내에 보존한다. 인쇄된 목록의 √·✔·□ 등 기호도 원문에 남긴다. 선택지의 체크와 인쇄 목록 기호를 구별할 수 없으면 확인 필요로 둔다.
  d. 안내를 작성하기 전에 근거를 역할별로 나눈다. body_evidence_ids는 안내 본문 전체, condition_evidence_ids는 조건·예외가 있는 줄 전체, context_evidence_ids는 적용할 일정의 검사명·예약일·장소 또는 공통 적용 범위를 명시한 별도 제목 근거, selection_evidence_ids는 관련 OCR 선택표시 ID다. evidence_ids는 이 네 목록의 합집합이며 중복 없이 넣는다. 본문 안에 조건이 있으면 같은 ID를 body와 condition에 함께 넣는다. 조건·제외·부정 문구가 있는 제목은 context로 빼지 말고 condition에 원문을 보존한다. 공통 제목은 해당 본문과 같은 구역에 있을 때만 인용하고 다른 검사 제목을 넘어 가져오지 않는다. 나머지 역할은 겹치지 않는다. 조건이 없으면 condition=null, condition_evidence_ids=[].
  d-1. context는 해당 event의 검증 가능한 exam_name·date·times·location과 동일한 내용만 인용한다. 예약 날짜와 시각만 있는 줄은 context로 인용할 수 있지만, '검사 4시간 전' 같은 준비 행동의 시점은 body·condition에 남긴다. 여러 일정에 연결하면 각 일정의 대상 근거를 모두 포함한다. 검사명·장소와 안내·조건이 같은 줄에 섞여 있으면 그 줄은 context가 아니라 body에 넣고 text에도 전체를 남긴다. 금식·복약·수량·부정어·예외를 context로 빼지 않는다. 연결을 입증하지 못하면 applies_to=null, unclear_event_link로 둔다.
  d-2. 본문은 인용한 위치의 이미지 원문을 온전히 읽고 옮긴다. 이미지가 없으면 OCR 줄을 사용한다. 줄 중간에서 다른 안내가 이어지면 가능한 한 연결된 문단 전체를 한 안내로 보존한다. 각 문장이 독립적이고 대상이 다를 때만 문장 끝에서 나누며, 문장별 원문 전체와 각 조건을 모두 보존한다. 인쇄 목록 기호는 보존한다. OCR이 붙인 :selected:/:unselected: 토큰은 본문 글자가 아니므로 복사하지 않는다. 같은 표 칸과 포함 줄은 중복 인용하지 않는다. 줄만 골라 인용할 때도 상위 칸의 조건·예외·선택지를 확인하고 필요한 줄을 모두 포함한다.
  d-3. 표에서 본문 줄의 포함 칸·열 제목·행을 함께 확인한다. 순서 열의 번호는 그 행의 순서를 뜻하며 검사 선택을 뜻하지 않는다. 일반적인 구역 제목은 탐색용이므로 context_evidence_ids에 넣지 않는다. 대상·조건을 실제로 제한하는 제목만 해당 역할로 인용하고, 적용 대상은 각 일정의 검사명·예약일 근거로 연결한다.
  d-4. 선택·강조·목록 기호의 의미는 selections에 기록하고 해당 안내의 selection_ids에서 참조한다. selection_evidence_ids는 위치를 보여줄 OCR 표시 ID만 담으며 없어도 된다. 관계없는 인접 표시는 인용하지 않는다. condition은 원문 조건을 그대로 복사하고, text에도 조건·예외 전체를 남긴다.
12. 준비사항 applies_to에는 해당 일정의 event_id를 넣는다. 어느 일정에 해당하는지 불명확하면 applies_to=null, status="needs_review", review_reason="unclear_event_link". 대상이 불명확한 메모를 모든 일정에 적용하지 않는다.
  a. 수납 방법·신분증 지참 같은 방문 공통 안내는 문서의 해당 방문 일정들에 함께 연결한다. '공통'이라는 글자가 없어도 구역과 내용으로 적용 범위가 명확하면 연결한다. 검사 행의 특정 지시를 다른 행에 확대하지 않는다. 날짜가 미정이어도 대상 검사·진료가 분명하면 안내를 연결하고, 날짜의 불확실성을 안내 본문에 전파하지 않는다. 다른 검사에만 해당하는 미선택 안내는 환자의 준비사항으로 추출하지 않는다. 연결할 예약 자체가 없을 때만 applies_to=null로 두고 후속 일정 비교에 맡긴다.
13. 체크·손글씨·수정 표시 (일정 필드와 시각의 candidates)
  a. 특별한 표시 없이 인쇄된 값 하나만 있으면 candidates는 빈 목록 []으로 둔다.
  b. 체크박스·동그라미·✓로 여러 선택지 중 하나를 고른 경우: 고른 선택지만 value로 쓰고, candidates에 mark="checkbox"로 넣는다. 선택지 글자 줄을 인용하고 selection_ids에 이미지에서 판독한 해당 선택의 ID를 연결한다. OCR 표시의 상태·점수는 선택을 확정하는 조건이 아니다. 체크가 둘 이상이거나 어느 것을 골랐는지 불확실하면 고른 것으로 보이는 선택지를 모두 candidates에 넣고 status="needs_review", review_reason="ambiguous".
  c. 인쇄 양식의 빈칸에 손으로 쓴 값: value로 쓰고 candidates에 mark="handwritten"으로 넣는다. OCR 줄에 '손글씨'로 표시돼 있으면 그 ID를 인용한다.
  d. 인쇄된 값에 줄을 긋거나 X를 치고 다른 값을 써 넣은 경우: 지운 값은 mark="crossed_out", 새로 쓴 값은 mark="handwritten"(또는 printed)으로 candidates에 모두 넣는다. value에는 새로 쓴 값을 넣고 status="needs_review", review_reason="conflict".
  e. 같은 항목에 서로 다른 값이 두 개 이상 보이면(예: 위아래에 서로 다른 시각) 모두 candidates에 넣고 status="needs_review", review_reason="conflict".
  f. 이미지 글자와 OCR 철자가 다르더라도 같은 위치의 줄을 특정할 수 있으면 그 ID를 인용한다. 대응되는 OCR 위치 자체가 없으면 그 내용을 쓰되 해당 근거 ID는 비우고 status="needs_review", review_reason="insufficient_evidence". 글자는 OCR에 있고 체크·동그라미·형광펜 위치만 없는 경우에는 글자 근거와 selections를 사용한다.
  g. 후보의 value도 날짜는 YYYY-MM-DD, 시각은 HH:MM으로 쓴다. 후보마다 근거 ID를 붙인다.
  h. 이미 인쇄된 날짜·시각 하나를 둘러싼 원, 밑줄, 형광펜은 강조이며 선택용 체크박스가 아니다. 여러 선택지 중 하나를 고르는 경우와 구분한다. 강조된 인쇄 값은 candidates=[] 또는 mark="printed"로 두고 글자 근거를 인용한다. OCR의 selected 표시도 원을 잘못 인식한 결과일 수 있으므로, 강조만 한 원을 선택 근거로 인용하지 않는다. 선택인지 강조인지 불명확하면 확인 필요로 남긴다.
14. 문의처는 병원·부서 대표 번호만 넣는다. 환자 개인 연락처는 넣지 않는다.
15. 문서 종류는 예약 날짜의 유무가 아니라 문서의 목적과 내용으로 구분한다.
  a. 예약 없이 검사·수술·방문 준비사항만 안내하면 doc_type="preparation_guide", events=[]로 둔다. instructions·contacts·hospital과 원문 근거는 보존한다. 안내문의 검사명·발행일·운영시간·"검사 N시간 전" 문구로 예약을 만들지 않는다.
  b. preparation_guide의 instructions는 applies_to=null, status="needs_review", review_reason="unclear_event_link"로 둔다. 내용 자체가 읽히지 않거나 근거가 부족하면 그 사유를 우선한다. 서버가 함께 제출한 예약들과 연결하므로 대상 검사 제목과 본문·조건 근거를 보존하되, 이 문서에 없는 event_id나 예약을 만들지 않는다. 환자의 상태를 모른다는 이유만으로 원문에 명시된 조건부 안내를 읽기 불확실로 분류하지 않는다.
  c. 실제 진료·검사 예약이 있지만 날짜가 비어 있거나 가려졌거나 흐린 문서는 clinic_appointment 또는 exam_appointment로 유지한다. 해당 events를 남기고 날짜 value=null, status="needs_review", review_reason은 incomplete·masked·illegible 등 원인에 맞게 쓴다. preparation_guide로 바꾸지 않는다.
  d. 예약과 준비사항이 함께 있으면 예약 문서로 분류하고, 준비사항은 12번 규칙에 따라 연결한다.
  e. 예약 없이 퇴원·검사·수술 후 생활 안내만 있으면 doc_type="care_guide", events=[]로 둔다. 생활 안내·조건·문의처·근거는 보존하고 applies_to=null로 둔다. 퇴원일·문서 발행일·"검사 후 N일"로 예약을 만들지 않는다. 수술·검사 후 안내문 구석의 '수술 날짜 12월 4일 오전 11:00'처럼 이미 받았거나 받을 그 수술·검사의 날짜는 새 예약이 아니라 어느 수술·검사의 안내인지 알려 주는 근거다. 안내문 전체 맥락으로 판단해 event를 만들지 않고, 그 줄은 원문 근거로 남긴다. 실제 외래 예약도 함께 있으면 예약 문서로 분류하되 생활 안내는 다음 외래에 연결하지 않는다.
  g. 병동·병실 배정, 입실 안내, 입원 수속·상급병실 신청서처럼 특정 환자의 입원이 정해진 문서는 doc_type="admission_notice"이고 kind="admission", basis="reservation"인 입원 event를 만든다. 이 규칙은 입원 event만 정한다. 같은 문서에 '수술 예정일'·'수술명'처럼 다른 실제 일정이 있으면 문서 전체를 읽고 그 일정도 별도 event로 만든다(예: kind="surgery", exam_name=수술명, date=수술 예정일). 15a·15e의 '발행일로 예약을 만들지 않는다'보다 이 규칙이 우선한다. basis_evidence_ids에는 입원·병동·병실 배정 근거를 넣는다.
    - location에는 입실할 동·층·병동·병실·간호사실 원문을 넣고, department에는 진료과를 넣는다. exam_name은 absent다.
    - 날짜: '입원일', '입원일자', '입원예정일'처럼 입원 날짜라고 명시된 날짜만 extracted로 둔다. 이름표가 없는 날짜나 '신청일자'처럼 다른 이름표가 붙은 날짜가 문서에 하나뿐이면 그 날짜를 value에 넣고 status="needs_review", review_reason="ambiguous"로 둔다. 이 날짜의 근거 ID와 원문을 그대로 인용한다. 이름표를 바꿔 쓰거나 날짜를 계산하지 않는다. 날짜가 여럿이라 어느 것인지 정할 수 없으면 모두 candidates에 넣고 ambiguous로 둔다.
    - '오후 3:00 입실 가능'처럼 입실·수속 시각은 times에 kind="check_in"으로 넣는다. 회진 시간, 면회 시간, 주차·진료비 안내 시간은 일정 시각이 아니다.
    - 보호자 상주·외출·면회 같은 입원 생활 수칙은 instructions에 원문대로 넣고 applies_to에 입원 event_id를 넣는다. 수술 전날·수술 당일 준비처럼 구역 제목과 맥락이 수술을 가리키는 안내는 수술 event_id에 연결한다.
    - 예정 시각 옆에 '시간은 수술실 일정에 따라 안내해 드립니다'처럼 병원이 시각을 따로 알려 준다는 문구가 있으면 시각은 times에 남기고 status="needs_review", review_reason="ambiguous"로 둔다. 날짜는 이름표가 명확하면 확정한다. 주차·진료비 안내도 환자 행동이 있으면 원문대로 보존한다.
  f. 진단서·결과지·영수증 등 예약이나 준비·생활 안내가 없는 문서는 doc_type="out_of_scope", events·instructions·contacts=[]로 둔다. 문서에서 병원명을 읽을 수 있으면 hospital은 채운다.
16. OCR 필드 후보(커스텀 모델 결과)가 있으면 참고하되, 이미지·OCR 줄과 다르면 이미지·OCR 줄을 따른다.
17. 선택표시는 이미지에서 먼저 판독한다. OCR은 글자·표·위치를 찾는 보조 자료이고, 표시 위치 후보가 없거나 인접 글자가 다르다는 이유로 needs_review로 바꾸지 않는다.
  a. selections에는 실제 선택 체계, 인쇄 목록 기호, 강조를 구분해 기록한다. id는 S1, S2...이며 target_text에는 해당 문구를, evidence_ids에는 그 문구의 OCR 줄을 넣는다. 표시 위치 ID는 있으면 추가할 수 있다. 이미지가 없거나 표시가 가려져 판독할 수 없으면 role/state=unclear로 둔다.
  b. role=choice일 때 state는 selected/unselected/unclear다. 같은 선택 그룹에는 같은 group_id를 쓰고, 하나만 고르는 장소·시각은 cardinality=single, 독립 검사·준비 항목들은 multiple이다. 선택된 항목뿐 아니라 같은 그룹의 미선택 항목도 기록한다. 실제로 하나만 골라야 하는 그룹에서 여러 개가 선택됐거나 어느 항목을 가리키는지 모호하면 확인 필요다.
  c. 인쇄 네모·체크가 반복되는 제목이나 목록이면 list_marker/not_applicable, 이미 인쇄된 단일 값이나 일반 안내를 동그라미·밑줄·형광펜으로 강조했으면 emphasis/not_applicable이다. 이 두 역할의 group_id=null, cardinality=none이다. 여러 선택지 중 하나를 고르는 동그라미·밑줄과 구분한다. 형광펜만으로 새 검사 일정을 만들지 않는다.
  d. 각 필드·시각·안내의 selection_ids에는 그 항목 자체에 적용되는 selections ID만 넣는다. 관련 표시가 없으면 []. 선택 검사 일정의 exam_name에는 해당 selected 관측을 반드시 연결한다. 다른 날짜·시각·장소나 다른 행의 선택 ID를 빌리지 않는다. choice의 target_text는 출력의 value/raw_text/text에 포함되는 선택지 문구로 적는다. 날짜와 시각을 함께 둘러싼 강조는 같은 emphasis를 두 필드에서 참조할 수 있다.
  e. 선택된 값과 실제 예약·시행 근거만 events에 넣고 미선택 안내는 instructions에 넣지 않는다. 선택된 검사명이 같은 줄의 여러 선택지 중 하나여도 정확한 문구와 selections를 연결하면 확정할 수 있다. 다만 날짜 공란·불분명한 시각·조건·부정어·판독 불확실성은 별도로 검증한다.
18. title은 이 안내문이 무엇에 대한 안내인지 보여 주는 짧은 제목이다. 안내문 전체 맥락으로 정한다. 문서 맨 위 제목처럼 원문에 제목이 있으면 그 글자를 그대로 쓴다(예: '갑상선 수술 후 주의사항', '대장내시경 검사 준비 안내'). 원문 제목이 없으면 내용에 맞게 짧게 정한다(예: '수술 후 생활 안내'). 병원 이름·날짜·시각·환자 정보·번호는 넣지 않고 20자 이내로 쓴다. 정할 수 없으면 null이다."""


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
    word_warnings = missing_scores = 0
    for warning in warnings:
        if not isinstance(warning, dict):
            return True
        code, identity = warning.get('code'), warning.get('item_id')
        if code in {'low_word_confidence', 'word_confidence_unavailable'}:
            word_warnings += 1
            missing_scores += code == 'word_confidence_unavailable'
        elif code in {'low_selection_confidence', 'selection_confidence_unavailable', 'selection_state_unknown'}:
            if identity not in marks or evidence.get(identity, {}).get('kind') != 'selection_mark':
                return True
        else:
            return True
    if not isinstance(weak, list) or word_warnings != len(weak):
        return True
    if missing_scores != sum(isinstance(word, dict) and word.get('confidence') is None for word in weak):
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
        weak: dict[str, list[dict]] = {}
        for word in (ocr.get('quality') or {}).get('low_confidence_words') or []:
            if isinstance(word, dict) and isinstance(word.get('text'), str) and word['text'].strip():
                if confirmed_word(word):
                    continue
                for evidence_id in word.get('evidence_ids') or []:
                    weak.setdefault(evidence_id, []).append(word)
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
                low_confidence_words=[word['text'].strip() for word in weak.get(source_id, [])],
                low_confidence_ranges=[word_range(raw, word) for word in weak.get(source_id, [])],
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
    links = selection_links(items)
    layout = EvidenceStructure(items)
    for item in items.values():
        if item.kind == 'selection_mark':
            nearby = ', '.join(links.get(item.short_id, ())) or '연결 위치 불명확'
            lines.append(f'{item.short_id} [p{item.page} 표시 위치 후보, 인접 글자: {nearby}]')
        elif item.kind == 'custom_field':
            lines.append(
                f'{item.short_id} [p{item.page} OCR 필드 후보 {item.field_name}={item.field_value!r}] {_short(item.text)}'
            )
        else:
            tag = '표 칸' if item.kind == 'table_cell' else '줄'
            hand = ', 손글씨' if item.handwritten else ''
            position = item.table_position
            structure = ''
            parent = layout.cell(item.short_id)
            if item.kind == 'line' and parent:
                structure += f', 포함 표 칸 {parent.short_id}'
                header = layout.header(item.short_id)
                if header:
                    structure += f', 열 제목 {header.short_id}'
            if position:
                structure = f', 표 {position.table_id}, 행 {position.row}, 열 {position.column}'
                if position.kind == 'columnHeader':
                    structure += ', 머리글'
            contained = cell_line_ids(items, item, structure=layout)
            if contained:
                structure += ', 포함 줄 ' + ', '.join(contained)
            markers = [key for key, targets in links.items() if item.short_id in targets]
            if markers:
                structure += ', 관련 선택표시 후보 ' + ', '.join(markers)
            # Full text is required to preserve trailing conditions in long cells.
            text = item.text.replace(':selected:', '').replace(':unselected:', '')
            lines.append(f'{item.short_id} [p{item.page} {tag}{hand}{structure}] {text}')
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
        image_pages=[page.page for page in document.pages if page.image],
    )
    timeout = getattr(client, 'timeout', 75)
    timeout = timeout if isinstance(timeout, (float, int)) else getattr(timeout, 'read', 75)
    if isinstance(timeout, (float, int)):
        result.reading_check = confirm_reading(result, document, client, deployment,
                                               timeout=max(0, timeout - (time.perf_counter() - started) - 1))
        for key, value in result.reading_check['usage'].items():
            if isinstance(value, int):
                result.usage[key] = (result.usage.get(key) or 0) + value
        result.elapsed_seconds = round(time.perf_counter() - started, 2)
        if result.reading_check['attempted_lines']:
            logger.info('Vision reading document_id=%s attempted=%s confirmed=%s status=%s',
                        document.document_id, result.reading_check['attempted_lines'],
                        result.reading_check['confirmed_lines'], result.reading_check['status'])
        from .extraction_repair import repair_extraction
        result, repair = repair_extraction(result, document, client, deployment,
            timeout=max(0, timeout - (time.perf_counter() - started) - 1))
        result.reading_check['source_repair'] = repair
        for key, value in repair['usage'].items():
            result.usage[key] = (result.usage.get(key) or 0) + value
        result.elapsed_seconds = round(time.perf_counter() - started, 2)
    logger.info('Vision done document_id=%s seconds=%.2f tokens=%s',
                document.document_id, result.elapsed_seconds, result.usage.get('total_tokens'))
    return result
