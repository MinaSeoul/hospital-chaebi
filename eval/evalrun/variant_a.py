"""비교군 A: 가린 이미지 한 장을 상용 멀티모달 모델에 그대로 보내고, OCR·근거 ID·서버 검증 없이 받는다.

A는 "범용 AI 단독" 기준선이다 (11/26 정리안 7절). 그래서 우리 파이프라인의 OCR 줄 목록, 근거 ID, 도메인 규칙
(진료 후 안내문의 현재 진료일, 체크 선택 해석 등)과 검증을 쓰지 않는다. 같은 이미지와 같은 출력 항목을 요구하고,
확인 필요 표시는 요구하지 않는다(범용 AI가 보통 내지 않는 정보라서). 값이 있으면 채점기가 확정으로 본다.

프롬프트와 스키마는 한 번 정하면 바꾸지 않는다. 바꾸면 해시가 달라져 저장된 결과를 다시 쓰지 않고, 실행 기록에도 남는다.
"""
import base64
import hashlib
import json
import time

DOC_TYPES = ['clinic_appointment', 'exam_appointment', 'preparation_guide', 'care_guide', 'out_of_scope', 'unknown']
EVENT_KINDS = ['clinic', 'exam', 'next_visit', 'other']
TIME_KINDS = ['appointment', 'check_in', 'arrive_by', 'unknown']
INSTRUCTION_CATEGORIES = ['arrival', 'fasting', 'medication', 'bring', 'caution', 'care', 'other']


def _nullable_string() -> dict:
    return {'type': ['string', 'null']}


def _object(properties: dict) -> dict:
    return {'type': 'object', 'properties': properties, 'required': list(properties), 'additionalProperties': False}


A_SCHEMA = _object({
    'doc_type': {'type': 'string', 'enum': DOC_TYPES},
    'hospital': _nullable_string(),
    'events': {'type': 'array', 'items': _object({
        'kind': {'type': 'string', 'enum': EVENT_KINDS},
        'date': _nullable_string(),
        'department': _nullable_string(),
        'exam_name': _nullable_string(),
        'location': _nullable_string(),
        'times': {'type': 'array', 'items': _object({
            'kind': {'type': 'string', 'enum': TIME_KINDS},
            'start': _nullable_string(),
            'end': _nullable_string(),
        })},
    })},
    'instructions': {'type': 'array', 'items': _object({
        'category': {'type': 'string', 'enum': INSTRUCTION_CATEGORIES},
        'text': {'type': 'string'},
    })},
    'contacts': {'type': 'array', 'items': _object({
        'label': {'type': 'string'},
        'value': {'type': 'string'},
    })},
})

A_PROMPT = """너는 병원 안내문 사진을 읽는 도우미다. 환자 개인정보는 이미 검게 가려져 있다.
사진에 적힌 내용만 읽어 아래 항목을 JSON으로 만든다. 손글씨와 체크 표시도 읽는다.

- doc_type: 외래 진료 예약(clinic_appointment), 검사 예약(exam_appointment), 날짜 없는 준비 안내(preparation_guide), 퇴원·검사 후 생활 안내(care_guide), 병원 안내문이 아님(out_of_scope), 판단 불가(unknown)
- hospital: 병원 이름. 없으면 null
- events: 문서에 나온 예약·검사 일정을 일정마다 하나씩. 사진 한 장에 일정이 여럿일 수 있고 하나도 없을 수 있다.
  - kind: 진료(clinic), 검사(exam), 다음 진료(next_visit), 그 밖(other)
  - date: YYYY-MM-DD. 연도가 사진에 없으면 연도를 짐작하지 말고 null
  - department(진료과), exam_name(검사명), location(장소): 사진에 적힌 그대로. 없으면 null
  - times: 일정의 시각. kind는 예약 시각(appointment), 접수 시각(check_in), 도착해야 하는 시각(arrive_by), 알 수 없음(unknown). start와 end는 24시간 HH:MM. 오전·오후가 사진에 없으면 null
- instructions: 금식, 복약, 준비물, 도착·접수, 주의사항 같은 안내를 한 항목씩. category는 arrival, fasting, medication, bring, caution, care, other 중 하나. text는 사진의 문장을 숫자·조건·예외까지 그대로 옮긴다
- contacts: 전화번호 등 문의처

없는 값은 지어내지 말고 null이나 빈 배열로 둔다."""

A_PROMPT_SHA = hashlib.sha256(A_PROMPT.encode('utf-8')).hexdigest()
A_SCHEMA_SHA = hashlib.sha256(json.dumps(A_SCHEMA, sort_keys=True).encode('utf-8')).hexdigest()


def build_messages(image: bytes, detail: str = 'auto') -> list[dict]:
    encoded = base64.b64encode(image).decode('ascii')
    mime = 'image/png' if image.startswith(b'\x89PNG') else 'image/jpeg'
    return [
        {'role': 'system', 'content': A_PROMPT},
        {'role': 'user', 'content': [
            {'type': 'text', 'text': '안내문 사진 한 장이다. 개인정보는 검게 가려져 있다.'},
            {'type': 'image_url', 'image_url': {'url': f'data:{mime};base64,{encoded}', 'detail': detail}},
        ]},
    ]


class AFailed(RuntimeError):
    pass


def call_model(client, deployment: str, image: bytes, detail: str = 'auto', max_tokens: int = 8000):
    """모델을 한 번 부른다. 재시도하지 않는다. (출력 dict, 사용량 dict, 걸린 초)를 돌려준다."""
    started = time.perf_counter()
    try:
        response = client.chat.completions.create(
            model=deployment,
            messages=build_messages(image, detail),
            response_format={'type': 'json_schema', 'json_schema': {
                'name': 'hospital_notice_a', 'strict': True, 'schema': A_SCHEMA}},
            max_completion_tokens=max_tokens,
        )
    except Exception as error:  # SDK 오류 종류가 많아 이름만 남긴다 (메시지에 요청 내용이 섞일 수 있음)
        raise AFailed(type(error).__name__) from error
    elapsed = round(time.perf_counter() - started, 2)
    choice = response.choices[0]
    if choice.finish_reason != 'stop' or getattr(choice.message, 'refusal', None):
        raise AFailed(f'finish_reason={choice.finish_reason}')
    try:
        output = json.loads(choice.message.content or '')
    except json.JSONDecodeError as error:
        raise AFailed('invalid JSON') from error
    usage = response.usage
    return output, {
        'prompt_tokens': getattr(usage, 'prompt_tokens', None),
        'completion_tokens': getattr(usage, 'completion_tokens', None),
    }, elapsed


def a_to_plan(raw: dict, document_id: str) -> dict:
    """A의 출력을 채점기가 읽는 VisitPlan 모양으로 옮긴다. 확인 필요 표시는 넣지 않는다(값이 있으면 확정으로 채점)."""
    events = []
    for index, event in enumerate(raw.get('events') or [], 1):
        fields = {}
        for name in ('date', 'department', 'exam_name', 'location'):
            value = event.get(name)
            if value not in (None, ''):
                fields[name] = {'value': value}
        events.append({
            'event_id': f'a{index}',
            'kind': event.get('kind'),
            'fields': fields,
            'times': [{'kind': t.get('kind'), 'start': t.get('start'), 'end': t.get('end')}
                      for t in event.get('times') or []],
        })
    return {
        'schema_version': 'variant-a-raw',
        'document_id': document_id,
        'document': {'doc_type': raw.get('doc_type') or 'unknown', 'hospital': {'value': raw.get('hospital')}},
        'events': events,
        'instructions': [{'category': i.get('category'), 'text': i.get('text')} for i in raw.get('instructions') or []],
        'contacts': [{'label': c.get('label'), 'value': c.get('value')} for c in raw.get('contacts') or []],
    }
