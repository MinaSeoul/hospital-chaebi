import unittest

from server.services.event_merge import merge_contacts, merge_events, same_event
from server.tests.test_plans import ABSENT, document, field, model_output, plan_from


def visit(doc_id, *, day='25', time_raw='오전 9시 30분', start='09:30', dept='내과', exam=None,
          location='본관 2층 내과 접수', kind='clinic', note='준비물: 예약 안내문을 가져오세요.', date=True):
    lines = [f'예약일: 2026년 11월 {day}일', f'시각: {time_raw}', f'진료과: {dept}', f'장소: {location}',
             note, '문의: 02-1234-5678', '가상병원', f'검사명: {exam or ""}']
    fields = {
        'date': field(f'2026-11-{day}', f'2026년 11월 {day}일', ['E1']) if date else ABSENT,
        'department': field(dept, dept, ['E3']),
        'exam_name': field(exam, exam, ['E8']) if exam else ABSENT,
        'location': field(location, location, ['E4']),
    }
    times = [{'kind': 'appointment', 'start': start, 'end': None, 'raw_text': time_raw,
              'evidence_ids': ['E2'], 'status': 'extracted', 'review_reason': None}] if start else []
    out = model_output(
        hospital=field('가상병원', '가상병원', ['E7']),
        events=[{'event_id': 'a1', 'kind': kind, 'fields': fields, 'times': times}],
        instructions=[{'category': 'bring', 'text': note, 'applies_to': ['a1'], 'condition': None,
                       'evidence_ids': ['E5'], 'status': 'extracted', 'review_reason': None}],
    )
    return document(doc_id, lines=lines), out


def meta(ids, reason=None, candidates=None):
    item = {'confidence': None, 'status': 'needs_review' if reason else 'extracted', 'evidence_ids': ids,
            'needs_review': bool(reason), 'review_reason': reason}
    if candidates is not None:
        item['candidates'] = candidates
    return item


def cand(value, mark, ids):
    return {'value': value, 'raw_text': value, 'mark': mark, 'evidence_ids': ids}


def slot(start, end=None, ids=('t',), **kwargs):
    return {'kind': 'appointment', 'start': start, 'end': end, **meta(list(ids), **kwargs)}


def event(event_id, *, location=None, times=(), department='내과'):
    fields = {'date': {'value': '2026-11-25', **meta([f'{event_id}d'])},
              'department': {'value': department, **meta([f'{event_id}p'])}}
    if location is not None:
        fields['location'] = location
    return {'event_id': event_id, 'kind': 'clinic', 'fields': fields, 'times': list(times)}


def merge_two(a, b):
    events, _ = merge_events([a, b], [], {a['event_id']: 0, b['event_id']: 1})
    return events


class ReviewRegressionTests(unittest.TestCase):
    def test_time_candidates_are_preserved_in_both_document_orders(self):
        from copy import deepcopy
        confirmed = slot('09:30', ids=['a'])
        uncertain = slot(None, ids=['b'], reason='ambiguous', candidates=[
            cand('09:30', 'printed', ['b']), cand('10:30', 'handwritten', ['b'])])
        for left, right in ((confirmed, uncertain), (uncertain, confirmed)):
            with self.subTest(first=left['start']):
                merged = merge_two(event('a1', times=[deepcopy(left)]), event('a2', times=[deepcopy(right)]))
                time = merged[0]['times'][0]
                self.assertIsNone(time['start'])
                self.assertEqual(time['review_reason'], 'conflict')
                self.assertEqual({c['value'] for c in time['candidates']}, {'09:30', '10:30'})
                self.assertEqual(set(time['evidence_ids']), {'a', 'b'})

    def test_two_unclear_times_keep_both_sources_and_candidates(self):
        left = slot(None, ids=['a'], reason='ambiguous', candidates=[cand('09:30', 'printed', ['a'])])
        right = slot(None, ids=['b'], reason='ambiguous', candidates=[cand('10:30', 'printed', ['b'])])
        merged = merge_two(event('a1', times=[left]), event('a2', times=[right]))
        time = merged[0]['times'][0]
        self.assertTrue(time['needs_review'])
        self.assertEqual({c['value'] for c in time['candidates']}, {'09:30', '10:30'})
        self.assertEqual(set(time['evidence_ids']), {'a', 'b'})

    def test_shared_instruction_retains_content_and_linking_reviews(self):
        items = [
            {'instruction_id': 'i1', 'category': 'bring', 'text': '안내문 지참', 'condition': None,
             'applies_to': ['a1'], 'timing': None, **meta(['e1'], 'unclear_event_link'),
             'review_details': {'content': None, 'linking': 'unclear_event_link'}},
            {'instruction_id': 'i2', 'category': 'bring', 'text': '안내문 지참', 'condition': None,
             'applies_to': ['a2'], 'timing': None, **meta(['e2'], 'low_confidence'),
             'review_details': {'content': 'low_confidence', 'linking': None}},
        ]
        _, merged = merge_events([event('a1'), event('a2')], items, {'a1': 0, 'a2': 1})
        self.assertEqual(len(merged), 1)
        self.assertEqual(merged[0]['review_details'], {'content': 'low_confidence', 'linking': 'unclear_event_link'})
        self.assertEqual(merged[0]['review_reason'], 'low_confidence')

    def test_time_candidates_on_one_side_do_not_break_the_plan(self):
        handwritten = slot('09:30', ids=['a'], candidates=[cand('09:30', 'handwritten', ['a'])])
        events = merge_two(event('a1', times=[handwritten]), event('a2', times=[slot('09:30', ids=['b'])]))
        self.assertEqual(len(events), 1)
        time = events[0]['times'][0]
        self.assertEqual([(c['value'], c['mark']) for c in time['candidates']], [('09:30', 'handwritten')])
        self.assertEqual(time['candidates'][0]['evidence_ids'], ['a', 'b'])

    def test_unread_side_with_competing_candidates_keeps_review(self):
        unclear = {'value': None, **meta(['a'], 'conflict', [cand('본관 2층', 'printed', ['a']),
                                                               cand('신관 1층', 'handwritten', ['a'])])}
        events = merge_two(event('a1', location=unclear),
                           event('a2', location={'value': '본관 2층', **meta(['b'])}))
        location = events[0]['fields']['location']
        self.assertIsNone(location['value'])
        self.assertEqual(location['review_reason'], 'conflict')
        self.assertEqual({c['value'] for c in location['candidates']}, {'본관 2층', '신관 1층'})

    def test_unread_side_without_candidates_is_filled_from_the_other_document(self):
        events = merge_two(event('a1', location={'value': None, **meta([], 'illegible')}),
                           event('a2', location={'value': '본관 2층', **meta(['b'])}))
        location = events[0]['fields']['location']
        self.assertEqual(location['value'], '본관 2층')
        self.assertFalse(location['needs_review'])

    def test_same_start_is_one_slot_and_missing_end_is_filled(self):
        events = merge_two(event('a1', times=[slot('09:30', '10:00')]), event('a2', times=[slot('09:30')]))
        self.assertEqual([(t['start'], t['end']) for t in events[0]['times']], [('09:30', '10:00')])

    def test_different_end_for_same_start_needs_review(self):
        events = merge_two(event('a1', times=[slot('09:30', '10:00')]),
                           event('a2', times=[slot('09:30', '10:30')]))
        time = events[0]['times'][0]
        self.assertEqual((time['start'], time['end'], time['review_reason']), ('09:30', None, 'conflict'))

    def test_same_value_with_and_without_candidates_is_listed_once(self):
        left = {'value': '내과', **meta(['a'], candidates=[cand('내과', 'handwritten', ['a'])])}
        a, b = event('a1'), event('a2')
        a['fields']['department'] = left
        events = merge_two(a, b)
        self.assertEqual([(c['value'], c['mark']) for c in events[0]['fields']['department']['candidates']],
                         [('내과', 'handwritten')])

    def test_contacts_without_numbers_are_compared_by_text(self):
        contacts = [{'label': '문의처', 'value': '홈페이지 참조', **meta(['a'])},
                    {'label': '문의처', 'value': '원무과 방문', **meta(['b'])},
                    {'label': '문의처', 'value': '원무과  방문', **meta(['c'])}]
        self.assertEqual([c['value'] for c in merge_contacts(contacts)], ['홈페이지 참조', '원무과 방문'])


class SameEventRuleTests(unittest.TestCase):
    def event(self, kind='clinic', **fields):
        return {'kind': kind, 'times': fields.pop('times', []),
                'fields': {k: {'value': v} for k, v in fields.items()}}

    def test_same_date_alone_is_not_the_same_reservation(self):
        a = self.event(date='2026-11-25', department='내과')
        self.assertEqual(same_event(a, self.event(date='2026-11-25', department='안과')), 'different')
        self.assertEqual(same_event(a, self.event('exam', date='2026-11-25', department='내과')), 'different')

    def test_missing_date_or_one_sided_exam_name_cannot_be_confirmed(self):
        a = self.event(date='2026-11-25', department='내과', exam_name='위내시경')
        self.assertEqual(same_event(self.event(department='내과'), self.event(department='내과')), 'different')
        self.assertEqual(same_event(a, self.event(date='2026-11-25', department='내과')), 'different')

    def test_next_visit_is_a_clinic_visit_and_spacing_is_ignored(self):
        a = self.event('next_visit', date='2026-11-25', exam_name='위 내시경')
        self.assertEqual(same_event(a, self.event('clinic', date='2026-11-25', exam_name='위내시경')), 'same')


class MergeInPlanTests(unittest.TestCase):
    def test_same_reservation_from_two_documents_becomes_one_event_with_both_sources(self):
        plan = plan_from(visit('doc_a'), visit('doc_b', note='준비물: 신분증을 가져오세요.'))
        self.assertEqual(len(plan['events']), 1)
        event = plan['events'][0]
        self.assertEqual(len(event['fields']['date']['evidence_ids']), 2)
        self.assertEqual(len(event['times']), 1)
        self.assertEqual(len(event['times'][0]['evidence_ids']), 2)
        self.assertEqual([i['applies_to'] for i in plan['instructions']], [[event['event_id']]] * 2)
        self.assertEqual([i['instruction_id'] for i in plan['instructions']], ['i1', 'i2'])

    def test_same_instruction_written_on_both_documents_is_kept_once(self):
        plan = plan_from(visit('doc_a'), visit('doc_b'))
        self.assertEqual(len(plan['instructions']), 1)
        self.assertEqual(len(plan['instructions'][0]['evidence_ids']), 2)

    def test_leading_bullet_does_not_make_instructions_different(self):
        plan = plan_from(visit('doc_a'), visit('doc_b', note='▶ 준비물: 예약 안내문을 가져오세요.'))
        self.assertEqual(len(plan['instructions']), 1)

    def test_same_contact_on_both_documents_is_kept_once(self):
        plan = plan_from(visit('doc_a'), visit('doc_b'))
        self.assertEqual(len(plan['contacts']), 1)
        self.assertEqual(len(plan['contacts'][0]['evidence_ids']), 2)

    def test_different_visits_on_the_same_day_stay_separate(self):
        plan = plan_from(visit('doc_a'), visit('doc_b', dept='안과', location='본관 3층 안과'))
        self.assertEqual(len(plan['events']), 2)
        clinic_and_exam = plan_from(visit('doc_a'), visit('doc_b', kind='exam', exam='위내시경'))
        self.assertEqual(len(clinic_and_exam['events']), 2)

    def test_same_exam_with_different_times_is_not_merged_and_needs_review(self):
        plan = plan_from(visit('doc_a', exam='위내시경', kind='exam'),
                         visit('doc_b', exam='위내시경', kind='exam', time_raw='오전 10시', start='10:00'))
        self.assertEqual(len(plan['events']), 2)
        for event, own in zip(plan['events'], ['09:30', '10:00']):
            time = event['times'][0]
            self.assertEqual(time['start'], own)
            self.assertEqual((time['status'], time['review_reason']), ('needs_review', 'conflict'))
            self.assertEqual({c['value'] for c in time['candidates']}, {'09:30', '10:00'})

    def test_same_slot_with_differently_written_exam_names_asks_the_user(self):
        plan = plan_from(visit('doc_a', kind='exam', exam='SONO Breast (Detailed)'),
                         visit('doc_b', kind='exam', exam='SONO Breast (Diagnostic)'))
        self.assertEqual(len(plan['events']), 2)
        for event, own in zip(plan['events'], ['SONO Breast (Detailed)', 'SONO Breast (Diagnostic)']):
            exam = event['fields']['exam_name']
            self.assertEqual(exam['value'], own)
            self.assertEqual(exam['review_reason'], 'conflict')
            self.assertEqual({c['value'] for c in exam['candidates']},
                             {'SONO Breast (Detailed)', 'SONO Breast (Diagnostic)'})

    def test_same_document_uploaded_twice_does_not_flag_exams_sharing_a_slot(self):
        def two_exams(doc_id):
            doc, out = visit(doc_id, kind='exam', exam='CT Chest')
            second = {**out['events'][0], 'event_id': 'a2', 'fields': {
                **out['events'][0]['fields'], 'exam_name': field('CT Abdomen', 'CT Abdomen', ['E9'])}}
            out['events'].append(second)
            doc.pages[0].ocr_input['evidence'].append({
                'id': f'{doc_id}:exam2', 'kind': 'line', 'page': 1, 'text': '검사명: CT Abdomen',
                'bbox': None, 'style_hints': []})
            return doc, out
        plan = plan_from(two_exams('doc_a'), two_exams('doc_b'))
        self.assertEqual(len(plan['events']), 2)
        self.assertFalse(any(e['fields']['exam_name']['needs_review'] for e in plan['events']))

    def test_time_missing_on_one_document_is_filled_from_the_other(self):
        plan = plan_from(visit('doc_a', start=None), visit('doc_b'))
        self.assertEqual(len(plan['events']), 1)
        self.assertEqual(plan['events'][0]['times'][0]['start'], '09:30')

    def test_different_location_for_same_reservation_is_left_for_the_user(self):
        plan = plan_from(visit('doc_a'), visit('doc_b', location='신관 1층 접수'))
        location = plan['events'][0]['fields']['location']
        self.assertIsNone(location['value'])
        self.assertEqual(location['review_reason'], 'conflict')
        self.assertEqual({c['value'] for c in location['candidates']}, {'본관 2층 내과 접수', '신관 1층 접수'})

    def test_documents_without_dates_are_not_merged(self):
        plan = plan_from(visit('doc_a', date=False), visit('doc_b', date=False))
        self.assertEqual(len(plan['events']), 2)

    def test_repeated_extraction_of_the_same_confirmed_source_is_deduplicated(self):
        doc, out = visit('doc_a')
        out['events'].append({**out['events'][0], 'event_id': 'a2'})
        self.assertEqual(len(plan_from((doc, out))['events']), 1)


if __name__ == '__main__':
    unittest.main()
