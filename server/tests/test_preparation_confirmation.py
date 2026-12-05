"""Guides are linked to another saved schedule only after the user confirms it."""
import unittest
from datetime import date
from unittest.mock import patch

from server.services import preparation_matching as matching
from server.services.event_kinds import schedule_category
from server.services.event_merge import same_event
from server.tests.test_aftercare_matching import past_surgery, postop_output, postop_plan, postop_request
from server.tests.test_instruction_linking import appointment, guide
from server.tests.test_plans import plan_from
from server.tests.test_preparation_matching import candidate, proposal, request, sample_plan


def decide(plan, req, edit=None):
    context = matching.build_context(plan, req)
    output = proposal(context)
    if edit:
        edit(output, context)
    decisions = matching.validate_matches(plan, context, output)
    return context, matching.confirm_other_schedules(decisions, context, output)


def exam_guide(relations=None, category='exam', quote='MRI 검사 준비 안내'):
    def edit(output, _):
        for row in output['instructions']:
            row.update(event_category=category, category_quote=quote, category_evidence_id='heading' if quote else None)
            for match in row['matches']:
                match['relation'] = (relations or {}).get(match['key'], match['relation'])
    return edit


class ScheduleCategoryTests(unittest.TestCase):
    def test_name_first_then_kind(self):
        for title, kind, expected in [
            ('백내장 수술', None, 'surgery'), ('인공관절 치환술', None, 'surgery'), ('수술 전 검사', None, 'exam'),
            ('수술 후 외래 진료', None, 'clinic'), ('정형외과', None, 'clinic'), ('입원 수속', None, 'admission'),
            ('병원 방문', 'surgery', 'surgery'), ('병원 방문', 'next_visit', 'clinic'), ('항암 주사', None, 'unknown'),
            ('기술', None, 'unknown'), (None, None, 'unknown')]:
            with self.subTest(title=title, kind=kind):
                self.assertEqual(schedule_category(title, kind), expected)

    def test_surgery_and_exam_on_the_same_day_are_not_merged(self):
        meta = dict(needs_review=False)
        def event(kind):
            return {'kind': kind, 'times': [], 'fields': {'date': dict(value='2026-12-10', **meta),
                                                          'exam_name': dict(value='백내장', **meta)}}
        self.assertEqual(same_event(event('surgery'), event('exam')), 'different')
        self.assertEqual(same_event(event('surgery'), event('surgery')), 'same')

    def test_guide_in_the_same_upload_still_links_to_a_surgery(self):
        doc, out = appointment('백내장 수술')
        out['events'][0]['kind'] = 'surgery'
        plan = plan_from((doc, out), guide('백내장 수술'))
        self.assertEqual(plan['events'][0]['kind'], 'surgery')
        self.assertEqual(plan['instructions'][0]['applies_to'], ['a1'])


class ConfirmOtherScheduleTests(unittest.TestCase):
    def test_thyroid_aftercare_with_four_new_visits_suggests_the_saved_operation(self):
        # Dates and visit names follow the demo documents; no patient data or live AI call.
        plan = postop_plan()
        plan.document.hospital = '검증병원'
        next_visit = plan.events[0]
        next_visit.fields.exam_name.value = '갑상선내분비외과 진료'
        next_visit.fields.department.value = '갑상선내분비외과'
        next_visit.fields.date.value = '2027-01-07'
        next_visit.times[0].start = '14:50'
        exams = []
        for event_id, name, day, at in [
            ('function', '갑상선 기능검사', '2026-12-21', '11:15'),
            ('tg', '갑상선글로불린 검사', '2026-12-23', '12:30'),
            ('calcium', '혈청 칼슘 및 부갑상선호르몬 검사', '2026-12-28', None),
        ]:
            event = next_visit.model_copy(deep=True)
            event.event_id, event.kind = event_id, 'exam'
            event.fields.exam_name.value, event.fields.date.value = name, day
            if at:
                event.times[0].start = at
            else:
                event.times = []
            exams.append(event)
        plan.events = exams + [next_visit]
        for evidence in plan.evidence:
            if evidence.id == 'operation':
                evidence.text = '갑상선 수술 후 꼭 읽어주세요. 수술 날짜 12월 4일 오전 11:00'
            elif evidence.id == 'followup':
                evidence.text = '다음 갑상선내분비외과 진료 예약: 2027년 1월 7일 14:50'
        surgery = past_surgery('d:preop:surgery', title='갑상선 절제술', exam_name='갑상선 절제술',
                               date='2026-12-04', time='11:00', category='surgery')
        admission = candidate('d:admission:a1', title='입원', exam_name='입원',
                              date='2026-12-02', category='admission')
        before = plan.model_dump()
        req = postop_request(surgery, admission).model_copy(update={'today': date(2026, 12, 6)})
        context = matching.build_context(plan, req)
        self.assertEqual(len(context['candidates']), 6)
        output = postop_output(context, surgery.key)
        for row in output['instructions']:
            after = row['instruction_id'] != 'bring'
            row.update(event_category='surgery' if after else 'clinic',
                       category_quote=row['target_quote'], category_evidence_id=row['evidence_id'])
        decisions = matching.confirm_other_schedules(matching.validate_matches(plan, context, output), context, output)
        for decision in decisions[:2]:
            self.assertEqual(decision.status, 'confirm')
            self.assertEqual(decision.ranked_keys, [surgery.key])
            self.assertEqual(decision.targets, [])
        self.assertEqual(decisions[2].target_key, f'd:{plan.document_id}:followup')
        self.assertEqual(plan.model_dump(), before)

    def test_saved_schedule_is_suggested_not_linked(self):
        _, [decision] = decide(sample_plan(), request())
        self.assertEqual((decision.status, decision.reason), ('confirm', 'confirm_other_schedule'))
        self.assertEqual((decision.targets, decision.target_key), ([], None))
        self.assertEqual(decision.ranked_keys, ['saved'])
        self.assertEqual(decision.candidate_keys[0], 'saved')

    def test_same_upload_links_automatically_and_saved_surgery_is_asked(self):
        plan = postop_plan()
        context = matching.build_context(plan, postop_request())
        output = postop_output(context)
        decisions = matching.validate_matches(plan, context, output)
        results = {d.instruction_id: d for d in matching.confirm_other_schedules(decisions, context, output)}
        followup = f'd:{plan.document_id}:followup'
        self.assertEqual((results['bring'].status, results['bring'].target_key), ('automatic', followup))
        for key in ['care', 'care2']:
            self.assertEqual((results[key].status, results[key].reason), ('confirm', 'confirm_other_schedule'))
            self.assertEqual(results[key].ranked_keys, ['past'])

    def test_different_kind_is_never_linked_or_suggested(self):
        clinic = candidate('clinic', title='영상의학과 진료', exam_name=None, department='영상의학과')
        relations = {'saved': 'unrelated', 'clinic': 'supported'}
        _, [decision] = decide(sample_plan(), request(candidate(), clinic), exam_guide(relations))
        self.assertEqual((decision.status, decision.reason), ('confirm', 'category_mismatch'))
        self.assertEqual(decision.event_category, 'exam')
        self.assertEqual(decision.ranked_keys, [])

    def test_only_the_same_kind_is_suggested_best_name_first(self):
        clinic = candidate('clinic', title='영상의학과 진료', exam_name=None, department='영상의학과')
        ct = candidate('ct', title='복부 CT', exam_name='복부 CT', date='2026-12-05')
        relations = {'saved': 'possible', 'clinic': 'possible', 'ct': 'possible'}
        _, [decision] = decide(sample_plan(), request(candidate(), clinic, ct), exam_guide(relations))
        self.assertEqual(decision.status, 'confirm')
        self.assertEqual(decision.ranked_keys, ['saved', 'ct'])

    def test_unquoted_kind_is_unknown_and_only_orders(self):
        clinic = candidate('clinic', title='영상의학과 진료', exam_name=None, department='영상의학과')
        relations = {'saved': 'possible', 'clinic': 'supported'}
        _, [decision] = decide(sample_plan(), request(candidate(), clinic), exam_guide(relations, quote='수술 전 안내'))
        self.assertEqual(decision.event_category, 'unknown')
        self.assertEqual(decision.ranked_keys, ['clinic', 'saved'])

    def test_differently_dated_and_unrelated_schedules_are_not_suggested(self):
        plan = sample_plan()
        plan.instructions[0].text = '예약일: 2026년 12월 20일. 검사 4시간 전부터 금식하세요.'
        relations = {'saved': 'possible', 'later': 'possible', 'other': 'unrelated'}
        req = request(candidate(), candidate('later', date='2026-12-20'), candidate('other', date='2026-12-20'))
        _, [decision] = decide(plan, req, exam_guide(relations))
        self.assertEqual(decision.ranked_keys, ['later'])

    def test_old_clients_without_category_get_one_from_the_name(self):
        context = matching.build_context(sample_plan(), request(candidate(), candidate('op', title='백내장 수술', exam_name='백내장 수술')))
        self.assertEqual({c['key']: c['category'] for c in context['candidates']}, {'saved': 'exam', 'op': 'surgery'})
        context = matching.build_context(sample_plan(), request(candidate(category='surgery')))
        self.assertEqual(context['candidates'][0]['category'], 'surgery')

    def test_service_returns_confirmation_and_ranking(self):
        plan = sample_plan()
        def model(context, client=None):
            output = proposal(context)
            exam_guide()(output, context)
            return output, {}
        with patch.object(matching, 'call_model', side_effect=model):
            result = matching.match_preparations(plan, request())
        [decision] = result.decisions
        self.assertEqual((decision.status, decision.ranked_keys, decision.event_category), ('confirm', ['saved'], 'exam'))
        self.assertIn('event_category', matching.OUTPUT_SCHEMA['properties']['instructions']['items']['required'])


if __name__ == '__main__':
    unittest.main()
