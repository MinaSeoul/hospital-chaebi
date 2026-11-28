"""B0 변환: 모델이 낸 원 출력(검증 전)을 채점기가 읽는 VisitPlan 모양으로 옮긴다.

값은 바꾸지 않는다. 모델의 status가 extracted가 아니면 needs_review로 옮길 뿐이고, 코드 검증은 하지 않는다.
"""


def _item(raw: dict | None) -> dict:
    item = dict(raw or {})
    # absent(문서에 없음)는 확인할 것이 아니다. extracted·absent 밖의 값은 확인 필요로 본다.
    item['needs_review'] = item.get('status') not in ('extracted', 'absent')
    return item


def raw_to_plan(raw: dict, document_id: str) -> dict:
    events = []
    for index, event in enumerate(raw.get('events') or [], 1):
        fields = event.get('fields') or {}
        events.append({
            'event_id': event.get('event_id') or f'a{index}',
            'kind': event.get('kind'),
            'fields': {name: _item(fields.get(name)) for name in ('date', 'department', 'exam_name', 'location')
                       if fields.get(name) is not None},
            'times': [_item(t) for t in event.get('times') or []],
        })
    return {
        'schema_version': 'raw-model-output',
        'document_id': document_id,
        'document': {'doc_type': raw.get('doc_type') or 'unknown', 'hospital': _item(raw.get('hospital'))},
        'events': events,
        'instructions': [_item(i) for i in raw.get('instructions') or []],
        'contacts': [_item(c) for c in raw.get('contacts') or []],
    }
