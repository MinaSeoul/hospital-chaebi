"""Hospital notice field definitions for the Content Understanding experiment."""
from server.services.vision import (
    DOC_TYPES, EVENT_KINDS, INSTRUCTION_CATEGORIES, TIME_KINDS,
)


def string(description, *, choices=None, method='extract'):
    field = {'type': 'string', 'method': method, 'description': description}
    if choices:
        field['enum'] = choices
    return field


def obj(properties, description=''):
    return {'type': 'object', 'method': 'extract', 'properties': properties, 'description': description}


def array(items, description):
    return {'type': 'array', 'method': 'extract', 'items': items, 'description': description}


SCHEMA_VERSION = 2


def issue():
    return string('원문의 실제 판독 문제. 명확하면 none, 판독 불가 illegible, 여러 해석 ambiguous, '
                  '서로 다른 지시가 공존하면 conflict. 일정 연결 미정이나 비어 있는 칸은 판독 문제가 아니다.',
                  choices=['none', 'illegible', 'ambiguous', 'conflict'], method='classify')


def selection_refs():
    return array(string('관련 선택표시의 id', method='generate'),
                 '이 값을 결정한 choice 표시의 id. 강조·목록 기호이면 빈 배열.')


POLICY = '''개인정보를 가린 한국어 병원 안내문에서 실제 일정, 준비·생활 안내, 문의처를 추출한다.
문서에 없는 의료 지침, 날짜, 연도, 장소를 추측하지 않는다. 손글씨·동그라미·체크·취소선을 이미지에서 함께 판단한다.
출력일·현재 진료일·운영시간·소요시간은 다음 예약이 아니다. 예약표·선택된 시행 검사만 events에 넣는다.
실제 검사표 각 행은 시각이 없어도 보존한다. 동일 날짜의 서로 다른 검사명을 합치지 않는다.
환자별 시행 근거가 없는 일반 안내는 events=[]로 남긴다. 공란 날짜·불명확한 오전/오후는 확인 필요다.
날짜는 연월일이 모두 있을 때 YYYY-MM-DD, 시각은 확실할 때만 24시간 HH:MM. 상대 시각은 계산하지 않는다.
인쇄값과 손글씨가 충돌하면 하나를 임의 확정하지 않는다. 실제 선택과 단순 강조·목록 기호를 구분한다.
준비 안내는 원문을 보존하며 조건·예외·부정어·수치·순서를 생략하지 않는다. '가능하면' 단독은 대상 조건이 아니다.
표 안내는 검사명·열 머리글·셀 값을 함께 읽는다. '불필요'만으로 행동 카드를 만들지 않는다.
공통 안내는 근거가 있는 모든 해당 일정에 연결하되 금식·복약을 다른 검사로 확대하지 않는다.
applies_to는 이 응답의 event_id 목록이다. 연결 근거가 없으면 빈 목록. 내용을 모르겠다는 의미와 연결 불명을 구분한다.
문의처는 병원 연락처만 추출한다. 환자 개인정보와 가려진 글자를 복원하지 않는다.'''


def analyzer_definition(completion_model: str, embedding_model: str) -> dict:
    fields = {
        'doc_type': string('문서 종류. 실제 예약이 없는 안내문은 preparation_guide 또는 care_guide.',
                           choices=DOC_TYPES, method='classify'),
        'hospital_name': string('발행 병원 이름. 제목이나 진료과를 병원명으로 쓰지 않는다.'),
        'selections': array(obj({
            'id': string('이 응답 내 선택표시 ID: s1, s2 순서.', method='generate'),
            'role': string('choice=선택, emphasis=강조, list_marker=목록, unclear=불명확.',
                           choices=['choice', 'emphasis', 'list_marker', 'unclear'], method='classify'),
            'state': string('선택 상태.', choices=['selected', 'unselected', 'not_applicable', 'unclear'], method='classify'),
            'target_text': string('선택 또는 강조된 대상 단어만. 예: (상의/하의)에서 상의에 원이 있으면 상의. '
                                  '체크 기호 자체가 아니라 그 기호 옆 검사명·장소·옷 이름이다.', method='generate'),
            'source_text': string('표시와 대상의 관계를 보여 주는 원문. 괄호 속 선택지 전체도 보존한다.'),
            'group_id': string('같은 선택지 묶음 ID. 없으면 생략.', method='generate'),
            'cardinality': string('선택지 묶음에서 가능한 선택 개수.', choices=['single', 'multiple', 'none'], method='classify'),
        }), '선택표시와 단순 강조를 구분한다.'),
        'events': array(obj({
            'event_id': string('이 응답 내 일정 ID: a1, a2 순서.', method='generate'),
            'kind': string('일정 종류.', choices=EVENT_KINDS, method='classify'),
            'basis': string('명시된 예약은 reservation, 환자별 선택 시행 검사는 selected_exam.',
                            choices=['reservation', 'selected_exam', 'unknown'], method='classify'),
            'basis_text': string('실제 예약·시행을 입증하는 원문 제목·행·시점.'),
            'appointment_date': string('실제 예약 날짜. 연월일이 모두 있을 때만 YYYY-MM-DD. 없거나 연도가 빠지면 생략한다.'),
            'department_name': string('이 일정의 진료과. 다음 예약에 현재 진료과를 근거 없이 복사하지 않는다.'),
            'exam_name': string('검사명 또는 진료명. 실제 검사 항목을 생략하지 않는다.'),
            'visit_location': string('이 일정의 방문 장소. 선택된 곳만, 서로 충돌하면 확인 필요.'),
            'selection_ids': selection_refs(),
            'uncertainties': array(obj({
                'field': string('문제가 있는 필드.', choices=['date', 'department', 'exam_name', 'location', 'time'], method='classify'),
                'reason': issue(),
                'source_text': string('서로 충돌하거나 판독이 모호한 원문 구절.'),
            }), '실제 판독 문제가 있는 필드만. 없는 날짜·시각 때문에 항목을 만들지 않는다.'),
            'times': array(obj({
                'kind': string('시각의 역할.', choices=TIME_KINDS, method='classify'),
                'start_time': string('확실한 시각 HH:MM. 불명확한 오전·오후, 예상 시각은 확정하지 않는다.'),
                'end_time': string('명시된 범위의 끝 HH:MM. 없으면 생략.'),
                'raw_text': string('시각 근거 원문. 약·예상·오전·오후 등 문맥을 보존.'),
                'issue': issue(),
            }), '명시된 예약·접수·도착 시각만. 시각이 없으면 빈 배열. 날짜만 있는 행에는 빈 시각 객체를 만들지 않는다. '
                '운영시간·소요시간은 일정 시각이 아니다. 약·예상이나 불명확한 오전/오후는 원문을 보존하고 issue에 표시.'),
        }), '문서의 실제 시행 검사·진료 일정. 일반 설명·미선택 옵션·행정 절차는 제외.'),
        'instructions': array(obj({
            'category': string('실제 행동 기준 분류.', choices=INSTRUCTION_CATEGORIES, method='classify'),
            'text': string('환자가 실행할 안내 한 문장. 일반 문장은 원문 그대로 옮기며 콜론이나 제목을 덧붙이지 않는다. '
                           '표는 검사명 + 열 제목 + 값으로 완전한 안내를 구성한다. '
                           '예: 검사 A / 금식 / 6시간 → 검사 A는 6시간 금식. '
                           '원문의 조건·예외·부정어·숫자를 모두 유지하며 의료 지식을 추가하지 않는다. '
                           '각 행의 불필요·수납상태·환자정보 항목명만으로는 행동 안내를 만들지 않는다.', method='generate'),
            'body_text': string('위 안내의 실제 본문 또는 표 셀 원문. 생성한 문장이 아니라 눈에 보이는 글자 그대로.'),
            'condition': string('이 안내를 적용할 환자나 상황을 한정하는 구절 원문: ~인 경우, ~복용 중인 분, ~대상자, 단 ~제외. '
                                '행동 그 자체(공복 후 채혈), 단순 실행시점(검사 전), 권고 부사(가능하면)는 본문에 남긴다. 조건이 없으면 생략.'),
            'context_quotes': array(string('제목·대상 검사명·열 머리글 중 한 원문 구절'),
                                    '본문 밖 적용 범위를 나타내는 원문 구절들. 표라면 같은 행 검사명과 해당 열 제목을 각각 포함한다. '
                                    '순서대로 원문만 나열하며 새 문장을 생성하지 않는다.'),
            'scope': string('적용 범위: named_events=특정 검사·진료, document_events=문서의 모든 해당 일정, '
                            'standalone=예약과 독립된 생활 안내, unresolved=대상을 알 수 없음.',
                            choices=['named_events', 'document_events', 'standalone', 'unresolved'], method='classify'),
            'applies_to': array(string('해당 event_id', method='generate'), '확실히 해당하는 일정 ID 전부. 연결 근거가 없으면 빈 목록.'),
            'selection_ids': selection_refs(),
            'issue': issue(),
        }), '준비·생활 안내. 검사 설명과 수납상태, 불완전한 표 단어를 행동 안내로 만들지 않는다.'),
        'contacts': array(obj({
            'contact_name': string('병원 문의처 이름'), 'phone_number': string('병원 문의 전화번호'),
        }), '환자 개인 전화번호는 제외.'),
    }
    return {
        'baseAnalyzerId': 'prebuilt-document', 'description': POLICY,
        'config': {'enableOcr': True, 'enableLayout': True, 'enableFormula': False,
                   'returnDetails': True, 'estimateFieldSourceAndConfidence': True},
        'models': {'completion': completion_model, 'embedding': embedding_model},
        'fieldSchema': {'name': 'HospitalNoticeV2', 'fields': fields},
    }
