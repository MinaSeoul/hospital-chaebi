import copy
import json
import unittest
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch

from fastapi.testclient import TestClient
from pydantic import ValidationError

from server.schemas.preparation_links import LinkRequest, ScheduleCandidate
from server.schemas.visit_plan import VisitPlan
from server.services import preparation_matching as matching
from server.tests.test_instruction_linking import guide
from server.tests.test_plans import plan_from


def sample_plan():
    data = plan_from(guide())
    data['document']['hospital'] = '검증병원'
    data['evidence'].append(dict(id='heading', page=1, text='MRI 검사 준비 안내', bbox=[.1, .1, .6, .15], source='printed'))
    return VisitPlan.model_validate_json(json.dumps(data))


def candidate(key='saved', **changes):
    return ScheduleCandidate(**dict(dict(key=key, title='MRI', exam_name='MRI', hospital='검증병원',
        date='2026-12-10', time='10:00', confirmed=True, revision=key + '-v1'), **changes))


def request(*items):
    return LinkRequest(today='2026-11-30', candidates=list(items or [candidate()]))


def proposal(context, relations=None, quote='MRI 검사 준비 안내'):
    eid = next((key for key, item in context['evidence'].items() if quote in item['text']), None)
    return {'instructions': [dict(instruction_id=item['instruction_id'], target_quote=quote, evidence_id=eid,
        matches=[dict(key=c['key'], relation=(relations or {}).get(c['key'], 'supported'))
                 for c in context['candidates']]) for item in context['instructions']]}


class PreparationMatchingTests(unittest.TestCase):
    def decide(self, req=None, modify=None):
        plan = sample_plan()
        context = matching.build_context(plan, req or request())
        output = proposal(context)
        if modify:
            modify(output, context)
        return matching.validate_matches(plan, context, output)

    def test_supported_target_automatic_without_modifying_text_or_condition(self):
        plan = sample_plan()
        before = plan.model_dump()
        context = matching.build_context(plan, request())
        decisions = matching.validate_matches(plan, context, proposal(context))
        self.assertEqual(decisions[0].status, 'automatic')
        self.assertEqual(decisions[0].target_revision, 'saved-v1')
        self.assertEqual(plan.model_dump(), before)

    def test_duplicate_reservation_never_picks_nearest_even_if_model_does(self):
        def modify(out, _):
            for row in out['instructions']:
                row['matches'][1]['relation'] = 'unrelated'
        decision = self.decide(request(candidate(), candidate('second', date='2026-12-20')), modify)[0]
        self.assertEqual((decision.status, decision.reason), ('confirm', 'multiple_candidates'))

    def test_unknown_date_competitor_is_not_hidden(self):
        req = request(candidate(), candidate('unknown', date=None, confirmed=False))
        context = matching.build_context(sample_plan(), req)
        self.assertEqual(len(context['candidates']), 2)
        out = proposal(context, {'unknown': 'unrelated'})
        self.assertEqual(matching.validate_matches(sample_plan(), context, out)[0].reason, 'multiple_candidates')

    def test_unknown_id_missing_candidate_duplicate_row_and_fabricated_quote(self):
        mutations = [lambda out, _: out['instructions'][0]['matches'].append({'key': 'invented', 'relation': 'supported'}),
                     lambda out, _: out['instructions'][0].update(matches=[]),
                     lambda out, _: out['instructions'].append(copy.deepcopy(out['instructions'][0])),
                     lambda out, _: out['instructions'][0].update(target_quote='뇌 MRI 검사 안내')]
        for mutate in mutations:
            with self.subTest(mutate=mutate):
                self.assertNotEqual(self.decide(modify=mutate)[0].status, 'automatic')

    def test_variants_unknown_hospital_unconfirmed_and_no_candidate(self):
        for changes in [dict(hospital=None), dict(confirmed=False)]:
            self.assertNotEqual(self.decide(request(candidate(**changes)))[0].status, 'automatic')
        for name in ['조영 MRI', '뇌 MRI']:
            self.assertEqual(self.decide(request(candidate(exam_name=name)))[0].status, 'automatic')
        for changes in [dict(hospital='다른병원'), dict(date='2026-01-01')]:
            context = matching.build_context(sample_plan(), request(candidate(**changes)))
            self.assertEqual(context['candidates'], [])

    def test_conditions_dates_and_negative_target_are_not_overridden(self):
        for text, condition, reason in [
            ('예약일: 2026년 12월 11일 검사 4시간 전부터 금식하세요.', None, 'date_conflict'),
            ('검사 4시간 전부터 금식하세요.', '오후 검사 대상', 'time_condition'),
            ('MRI 검사 대상이 아닌 경우에만 적용합니다.', None, 'excluded_target')]:
            plan = sample_plan()
            plan.instructions[0].text, plan.instructions[0].condition = text, condition
            context = matching.build_context(plan, request())
            result = matching.validate_matches(plan, context, proposal(context))[0]
            self.assertEqual((result.status, result.reason), ('confirm', reason))

    def test_condition_patient_status_is_preserved_not_assumed(self):
        plan = sample_plan()
        plan.instructions[0].condition = '당뇨가 있는 경우'
        plan.instructions[0].needs_review = True
        plan.instructions[0].review_reason = 'low_confidence'
        context = matching.build_context(plan, request())
        self.assertEqual(matching.validate_matches(plan, context, proposal(context))[0].status, 'automatic')
        self.assertTrue(plan.instructions[0].needs_review)
        self.assertEqual(plan.instructions[0].condition, '당뇨가 있는 경우')

    def test_no_top_k_truncation_hides_competitors(self):
        req = request(*[candidate(f'c{i}') for i in range(41)])
        with patch.object(matching, 'call_model') as paid:
            result = matching.match_preparations(sample_plan(), req)
        self.assertEqual(result.decisions[0].reason, 'comparison_limit')
        paid.assert_not_called()

    def test_duplicate_keys_invalid_times_rejected(self):
        with self.assertRaises(ValidationError): request(candidate(), candidate())
        with self.assertRaises(ValidationError): candidate(time='25:90')

    def test_negative_contrast_and_body_part_aliases(self):
        self.assertEqual(matching._variant('Brain MRI (비조영)'), matching._variant('뇌 MRI NON-CONTRAST'))
        self.assertNotEqual(matching._variant('흉부 CT 비조영'), matching._variant('흉부 CT 조영'))
        self.assertEqual(matching._variant('Lumbar MRI 비조영'), matching._variant('요추 MRI 비조영'))

    def test_cache_identity_includes_source_plan(self):
        first = sample_plan()
        second = first.model_copy(deep=True)
        second.document_id = 'another-plan'
        self.assertNotEqual(matching.fingerprint(matching.build_context(first, request())),
                            matching.fingerprint(matching.build_context(second, request())))

    def test_explicit_dated_appointment_disambiguates_repeat(self):
        plan = sample_plan()
        plan.instructions[0].text = '예약일: 2026년 12월 10일. 검사 4시간 전부터 금식하세요.'
        context = matching.build_context(plan, request(candidate(), candidate('repeat', date='2026-12-20')))
        output = proposal(context, {'repeat': 'conflict'})
        self.assertEqual(matching.validate_matches(plan, context, output)[0].status, 'automatic')

    def test_deleted_or_excluded_schedule_not_sent(self):
        req = request()
        req.excluded_keys = ['saved']
        self.assertEqual(matching.build_context(sample_plan(), req)['candidates'], [])

    def test_request_coalescing_and_failure_cooldown(self):
        plan, req = sample_plan(), request()
        matching._cache.clear()
        with patch.object(matching, 'match_preparations', side_effect=RuntimeError('network')) as paid:
            with ThreadPoolExecutor(2) as pool:
                futures = [pool.submit(matching.cached_match, plan, req) for _ in range(2)]
                for future in futures:
                    with self.assertRaises(RuntimeError): future.result()
            self.assertEqual(paid.call_count, 1)
        matching._cache.clear()

    def test_failure_cache_expires_after_completion_without_repeating_success(self):
        plan, req = sample_plan(), request()
        matching._cache.clear()
        now = [0.0]
        def fail():
            now[0] = 35.0
            raise RuntimeError('temporary')
        with patch.object(matching.time, 'monotonic', side_effect=lambda: now[0]), \
             patch.object(matching, 'match_preparations', side_effect=lambda *_: fail()) as paid:
            with self.assertRaises(RuntimeError): matching.cached_match(plan, req)
            now[0] = 64.0
            with self.assertRaises(RuntimeError): matching.cached_match(plan, req)
            self.assertEqual(paid.call_count, 1)
            now[0] = 66.0
            paid.side_effect = None
            paid.return_value = 'recovered'
            self.assertEqual(matching.cached_match(plan, req), 'recovered')
            now[0] = 100.0
            self.assertEqual(matching.cached_match(plan, req), 'recovered')
            self.assertEqual(paid.call_count, 2)
        matching._cache.clear()

    def test_route_uses_existing_auth_and_expiry(self):
        from server.main import create_app
        from server.services.operations import OperationError
        with patch.dict('os.environ', {'API_KEY': 'local-test-only'}):
            client = TestClient(create_app())
        payload = request().model_dump(mode='json')
        self.assertEqual(client.post('/api/plans/demo/links', json=payload).status_code, 401)
        with patch('server.routers.plans.get_plan', side_effect=OperationError(410, 'analysis_expired', 'op', 'expired')):
            response = client.post('/api/plans/demo/links', json=payload, headers={'X-API-Key': 'local-test-only'})
        self.assertEqual(response.status_code, 410)

    def test_route_returns_link_overlay_without_saving_or_changing_plan(self):
        from server.main import create_app
        from server.schemas.preparation_links import LinkResponse
        plan = sample_plan()
        before = plan.model_dump()
        context = matching.build_context(plan, request())
        result = LinkResponse(plan_id=plan.document_id, fingerprint='verified',
                              decisions=matching.validate_matches(plan, context, proposal(context)))
        with patch.dict('os.environ', {'API_KEY': 'local-test-only'}):
            client = TestClient(create_app())
        with patch('server.routers.plans.get_plan', return_value=plan), \
             patch('server.routers.plans.cached_match', return_value=result), \
             patch('server.routers.plans.save_plan') as save:
            response = client.post('/api/plans/demo/links', json=request().model_dump(mode='json'),
                                   headers={'X-API-Key':'local-test-only'})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()['decisions'][0]['target_key'], 'saved')
        self.assertEqual(plan.model_dump(), before)
        save.assert_not_called()


if __name__ == '__main__':
    unittest.main()
