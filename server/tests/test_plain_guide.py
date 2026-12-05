import json
import os
import secrets
import unittest
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from fastapi.testclient import TestClient
from openai import APITimeoutError

from server.main import create_app
from server.services import plain_guide
from server.services.plain_guide import GuideItem, PlainGuideError, _medicines, simplify, validate

FASTING = GuideItem('i1', 'fasting', '검사 전날 오후 9시 이후 금식하십시오. 단, 소량의 물은 가능합니다.', None)
MEDICINE = GuideItem('i2', 'medication', '메트포민은 검사 당일과 검사 후 48시간 동안 복용을 중단하십시오.',
                     '당뇨약을 드시는 경우')


def fake_client(answers: dict) -> MagicMock:
    client = MagicMock()
    content = json.dumps({'items': [{'id': k, 'plain_text': v} for k, v in answers.items()]}, ensure_ascii=False)
    client.chat.completions.create.return_value = SimpleNamespace(
        choices=[SimpleNamespace(message=SimpleNamespace(content=content))])
    return client


class ValidatorTests(unittest.TestCase):
    def test_inquiry_rewrite_is_not_water_or_missing_contact_action(self):
        item = GuideItem('q', 'other', '예약 변경은 접수 창구에 문의하십시오.', None)
        for verb in ('물어보세요', '물어 보세요', '물어봐 주세요', '물어볼 수 있어요'):
            with self.subTest(verb=verb):
                self.assertIsNone(validate(item, f'예약 변경은 접수 창구에 {verb}.'))

    def test_actual_water_added_alongside_inquiry_is_rejected(self):
        item = GuideItem('q', 'other', '접수 창구에 문의하십시오.', None)
        self.assertEqual(validate(item, '접수 창구에 물어보세요. 물은 드셔도 됩니다.'), 'content_added')

    def test_inquiry_cannot_substitute_for_source_water(self):
        item = GuideItem('q', 'other', '물은 조금 드세요. 접수 창구에 문의하십시오.', None)
        self.assertEqual(validate(item, '접수 창구에 물어보세요.'), 'content_missing')

    def test_water_and_inquiry_can_both_be_preserved(self):
        item = GuideItem('q', 'other', '물은 조금 드세요. 접수 창구에 문의하십시오.', None)
        self.assertIsNone(validate(item, '물은 조금 드세요. 접수 창구에 물어보세요.'))

    def test_inquiry_does_not_hide_water_prohibition_change(self):
        item = GuideItem('q', 'other', '물은 드시지 마십시오. 접수 창구에 문의하십시오.', None)
        self.assertEqual(validate(item, '물은 드세요. 접수 창구에 물어보세요.'), 'negation_missing')

    def test_arrival_deadline_must_not_be_replaced_with_approximate_time(self):
        item = GuideItem('t', 'arrival', '예약 시각 30분 전까지 본관 2층 접수 창구에 도착하십시오.', None)
        self.assertEqual(validate(item, '예약 시간 30분 전에 본관 2층 접수 창구에 오세요.'), 'timing_changed')
        self.assertIsNone(validate(item, '예약 시간 30분 전까지 본관 2층 접수 창구에 도착해 주세요.'))

    def test_faithful_rewrite_passes(self):
        plain = '검사 전날 오후 9시 이후에는 아무것도 드시지 마세요. 단, 물은 조금 드셔도 돼요.'
        self.assertIsNone(validate(FASTING, plain))

    def test_changed_or_missing_numbers_are_rejected(self):
        self.assertEqual(validate(FASTING, '검사 전날 오후 8시 이후에는 드시지 마세요. 단, 물은 괜찮아요.'),
                         'numbers_changed')
        self.assertEqual(validate(FASTING, '검사 전날 저녁부터 드시지 마세요. 단, 물은 괜찮아요.'), 'numbers_changed')

    def test_lost_prohibition_is_rejected(self):
        self.assertEqual(validate(FASTING, '검사 전날 오후 9시 이후에는 물을 조금 드세요. 단, 적게요.'),
                         'negation_missing')

    def test_lost_exception_is_rejected(self):
        self.assertEqual(validate(FASTING, '검사 전날 오후 9시 이후에는 아무것도 드시지 마세요.'), 'exception_missing')

    def test_line_break_after_exception_word_is_still_checked(self):
        item = GuideItem('g', 'care', '거즈는 5시간 뒤 떼세요. (단\n테이프로 가려우면 빨리 떼세요.)', None)
        self.assertEqual(validate(item, '가려우면 먼저 테이프를 떼고, 거즈는 5시간 뒤 떼지 마세요.'), 'exception_missing')

    def test_added_permission_for_water_is_rejected(self):
        item = GuideItem('f', 'fasting', '검사 8시간 전부터 금식하십시오.', None)
        self.assertEqual(validate(item, '검사 8시간 전부터 드시지 마세요. 물은 드셔도 돼요.'), 'content_added')
        self.assertIsNone(validate(item, '검사 8시간 전부터는 아무것도 드시지 마세요.'))

    def test_water_ban_must_stay(self):
        item = GuideItem('f', 'fasting', '검사 8시간 전부터 금식하십시오. 물도 드시면 안 됩니다.', None)
        self.assertIsNone(validate(item, '검사 8시간 전부터는 물을 포함해 아무것도 드시지 마세요.'))
        self.assertEqual(validate(item, '검사 8시간 전부터는 음식을 드시지 마세요.'), 'content_missing')

    def test_english_medicine_and_exam_names_must_stay(self):
        item = GuideItem('m', 'medication', '메포민(Metformin) 성분 약은 CT 검사 후 48시간 동안 중단하십시오.', None)
        self.assertIsNone(validate(item, '메포민(Metformin) 성분 약은 CT 검사 후 48시간 동안 드시지 마세요.'))
        self.assertEqual(validate(item, '당뇨약은 CT 검사 후 48시간 동안 드시지 마세요.'), 'term_missing')
        self.assertEqual(validate(item, '메포민(Metformin) 성분 약은 MRI 검사 후 48시간 동안 드시지 마세요.'),
                         'term_missing')

    def test_new_english_term_is_rejected(self):
        item = GuideItem('c', 'caution', '검사 전에 의료진에게 알려 주십시오.', None)
        self.assertEqual(validate(item, 'MRI 검사 전에 의료진에게 알려 주세요.'), 'term_added')

    def test_protected_korean_terms_must_stay(self):
        item = GuideItem('k', 'medication', '메트포민은 검사 후 48시간 동안 복용을 중단하십시오.', None, ('메트포민',))
        self.assertEqual(validate(item, '아스피린은 검사 후 48시간 동안 드시지 마세요.'), 'term_missing')
        self.assertIsNone(validate(item, '메트포민은 검사 후 48시간 동안 드시지 마세요.'))

    def test_lost_timing_is_rejected(self):
        self.assertEqual(validate(FASTING, '검사 전날 9시 이후에는 드시지 마세요. 단, 물은 괜찮아요.'), 'timing_changed')

    def test_condition_must_be_kept_word_for_word(self):
        plain = '메트포민은 검사 당일과 검사 후 48시간 동안 드시지 마세요.'
        self.assertEqual(validate(MEDICINE, plain), 'condition_missing')
        self.assertIsNone(validate(MEDICINE, '당뇨약을 드시는 경우, ' + plain))

    def test_prohibition_moved_to_other_target_is_rejected(self):
        item = GuideItem('n', 'medication', '검사 전날 금식하십시오. 아스피린은 복용하지 마십시오.', None)
        self.assertEqual(validate(item, '검사 전날 음식을 드시지 마세요. 아스피린은 드세요.'), 'negation_changed')
        self.assertIsNone(validate(item, '검사 전날에는 음식을 드시지 마세요. 아스피린도 드시지 마세요.'))

    def test_prohibition_swapped_with_exception_is_rejected(self):
        item = GuideItem('s', 'medication', '아스피린은 드시지 마십시오. 단, 다른 약은 드셔도 됩니다.', None)
        self.assertEqual(validate(item, '아스피린은 드세요. 단, 다른 약은 드시지 마세요.'), 'negation_changed')
        self.assertIsNone(validate(item, '아스피린은 드시지 마세요. 단, 다른 약은 드셔도 돼요.'))

    def test_prohibition_between_two_medicines_must_not_swap(self):
        item = GuideItem('w', 'medication', '와파린은 드시지 마시고 아스피린은 드십시오.', None)
        self.assertEqual(validate(item, '와파린은 드시고 아스피린은 드시지 마세요.'), 'negation_changed')
        self.assertIsNone(validate(item, '와파린은 드시지 마시고 아스피린은 드세요.'))

    def test_prohibition_between_other_targets_must_not_swap(self):
        food = GuideItem('f', 'fasting', '검사 전날 음식은 드시고 물은 드시지 마십시오.', None)
        self.assertEqual(validate(food, '검사 전날 음식은 드시지 말고 물은 드세요.'), 'negation_changed')
        self.assertEqual(validate(food, '검사 전날 음식을 드시지 말고 물을 드세요.'), 'negation_changed')
        self.assertIsNone(validate(food, '검사 전날 음식은 드시고 물은 드시지 마세요.'))
        care = GuideItem('c', 'care', '검사 후 샤워는 하지 마시고 세수는 하셔도 됩니다.', None)
        self.assertEqual(validate(care, '검사 후 샤워는 하셔도 되고 세수는 하지 마세요.'), 'negation_changed')

    def test_rephrased_prohibition_on_same_target_passes(self):
        water = GuideItem('w', 'fasting', '탈수 방지를 위해 소량의 물은 드셔도 됩니다.', None)
        self.assertIsNone(validate(water, '몸에 물이 부족해지지 않도록 물은 조금 드셔도 됩니다.'))
        arm = GuideItem('a', 'care', '검사 당일 검사 한 쪽 팔을 되도록이면 심하게 사용하지 마십시오.', None)
        self.assertIsNone(validate(arm, '검사 당일 검사한 쪽 팔은 되도록 심하게 쓰지 마세요.'))

    def test_exception_meaning_must_not_flip(self):
        item = GuideItem('e', 'care', '검사 후 샤워를 피하십시오. 단, 다음날부터는 샤워해도 됩니다.', None)
        self.assertEqual(validate(item, '검사 후 샤워를 피하세요. 단, 다음날부터도 샤워하지 마세요.'), 'exception_changed')
        self.assertIsNone(validate(item, '검사 후에는 샤워를 피하세요. 단, 다음날부터는 샤워해도 돼요.'))

    def test_list_numbers_inside_text_may_be_dropped(self):
        item = GuideItem('l', 'arrival', '1) 뼈 스캔 촬영 직전에 소변을 보신 후 2) 이 종이를 함에 넣고 대기\n하십시오.', None)
        self.assertIsNone(validate(item, '뼈 스캔 촬영 직전에 소변을 보신 후 이 종이를 함에 넣고 기다리세요.'))
        lines = GuideItem('l', 'arrival', '소아 (수면)\n1)1시간 일찍 병원 도착\n2)재우지 말기 3)보호자 동반\n3)검사2시간전 물 가능',
                          '소아 (수면)')
        self.assertIsNone(validate(lines, '소아 (수면): 1시간 일찍 병원에 오세요. 아이를 재우지 말고 보호자와 함께 오세요. '
                                          '검사 2시간 전에는 물을 마셔도 됩니다.'))
        self.assertEqual(validate(lines, '소아 (수면): 2시간 일찍 병원에 오세요. 아이를 재우지 말고 보호자와 함께 오세요. '
                                         '검사 2시간 전에는 물을 마셔도 됩니다.'), 'numbers_changed')

    def test_numbers_in_parentheses_are_still_checked(self):
        item = GuideItem('p', 'arrival', '1월(30일)이내 키를 재십시오.', None)
        self.assertEqual(validate(item, '1월(20일) 이내에 키를 재세요.'), 'numbers_changed')

    def test_condition_taken_from_text_is_not_counted_twice(self):
        item = GuideItem('c', 'other', '1-16세 이하의 소아인 경우 1월(30일)이내 신장(키) 측정 필요', '1-16세 이하의 소아인 경우')
        self.assertIsNone(validate(item, '1-16세 이하의 소아인 경우 1월(30일) 이내에 키를 재야 합니다.'))
        self.assertEqual(validate(item, '1월(30일) 이내에 키를 재야 합니다.'), 'condition_missing')

    def test_each_condition_line_must_stay(self):
        item = GuideItem('c', 'other', '변경을 원하시는 고객께서는 전화 주시고, 미수납 고객께서는 수납 후 검사를 받으시기 바랍니다.',
                         '변경을 원하시는 고객께서는\n미수납 고객께서는')
        self.assertIsNone(validate(item, '변경을 원하시는 고객께서는 전화해 주세요. 미수납 고객께서는 수납 후 검사를 받으세요.'))
        self.assertEqual(validate(item, '변경을 원하시는 고객께서는 전화해 주세요. 수납 후 검사를 받으세요.'),
                         'condition_missing')

    def test_dan_inside_a_word_is_not_an_exception(self):
        item = GuideItem('d', 'medication', '√ 항응고제(아스피린계열)는 복용을 중단 하십시오', None)
        self.assertIsNone(validate(item, '항응고제(피가 굳는 것을 막는 약, 아스피린계열)는 복용을 중단하세요.'))

    def test_parentheses_around_time_do_not_change_unit(self):
        item = GuideItem('t', 'fasting', '당일 ( 11:30 )시 부터 음식을 드시지 마십시오.', None)
        self.assertIsNone(validate(item, '당일 11:30시 부터 음식을 드시지 마세요.'))
        self.assertEqual(validate(item, '당일 11:30분 부터 음식을 드시지 마세요.'), 'unit_changed')

    def test_comma_after_go_still_separates_clauses(self):
        item = GuideItem('m', 'medication', '금식 중에는 아스피린을 복용하지 마시고, 와파린은 검사 후 복용하십시오.', None)
        self.assertIsNone(validate(item, '금식 중에는 아스피린을 드시지 마세요. 와파린은 검사 후 드세요.'))
        self.assertEqual(validate(item, '금식 중에는 아스피린을 드세요. 와파린은 검사 후 드시지 마세요.'), 'negation_changed')

    def test_empty_or_runaway_text_is_rejected(self):
        self.assertEqual(validate(FASTING, '  '), 'empty')
        self.assertEqual(validate(FASTING, '단, 오후 9시 이후 전날 드시지 마세요. ' * 20), 'too_long')


def item(text, category='other', condition=None):
    return GuideItem('x', category, text, condition)


class SafetyRuleTests(unittest.TestCase):
    def test_unit_must_stay_with_its_number(self):
        source = item('검사 4시간 전부터 금식하십시오.')
        self.assertEqual(validate(source, '검사 4분 전부터 드시지 마세요.'), 'unit_changed')
        self.assertIsNone(validate(source, '검사 4시간 전부터 드시지 마세요.'))

    def test_number_rewritten_as_words_is_rejected(self):
        source = item('검사 후 48시간 동안 복용을 중단하십시오.')
        self.assertEqual(validate(source, '검사 후 이틀 동안 드시지 마세요.'), 'numbers_changed')

    def test_ranges_and_unit_spelling(self):
        source = item('검사부위(2~3mm 절개)에 물이 닿지 않게 하십시오. 물은 500mL까지 드십시오.')
        self.assertIsNone(validate(source, '검사한 곳(2-3mm 절개)에 물이 닿지 않게 하세요. 물은 500ml까지 드세요.'))
        self.assertIsNotNone(validate(source, '검사한 곳(2~3cm 절개)에 물이 닿지 않게 하세요. 물은 500ml까지 드세요.'))
        days = item('검사 후 2~3일 동안 물이 닿지 않게 하십시오.')
        self.assertEqual(validate(days, '검사 후 2~3주 동안 물이 닿지 않게 하세요.'), 'unit_changed')
        self.assertIsNone(validate(days, '검사 후 2-3일 동안 물이 닿지 않게 하세요.'))

    def test_reference_point_must_stay(self):
        source = item('검사 예정시간 기준 4시간 전부터 금식하십시오.')
        self.assertEqual(validate(source, '검사 4시간 전부터 드시지 마세요.'), 'timing_changed')
        self.assertIsNone(validate(source, '검사 예정시간 기준 4시간 전부터 드시지 마세요.'))

    def test_scope_words_cannot_be_added(self):
        source = item('검사 8시간 전부터 금식하십시오.')
        self.assertEqual(validate(source, '검사 8시간 전부터 절대 드시지 마세요.'), 'scope_added')
        self.assertIsNone(validate(item('검사 8시간 전부터 절대 금식하십시오.'), '검사 8시간 전부터 절대 드시지 마세요.'))

    def test_action_words_must_stay(self):
        source = item('통증이 계속되면 병원에 연락하십시오.')
        self.assertEqual(validate(source, '통증이 계속되면 병원에 오세요.'), 'action_missing')
        self.assertIsNone(validate(source, '아픈 게 계속되면 병원에 연락하세요.'))
        imaging = item('영상의 흔들림을 막기 위해 검사 중에는 움직이지 마십시오.')
        self.assertIsNone(validate(imaging, '사진이 흔들리지 않도록 검사 중에는 움직이지 마세요.'))
        doctor = item('복용 중인 약은 주치의와 상의하십시오.')
        self.assertEqual(validate(doctor, '드시는 약은 주치의에게 말씀하세요.'), 'action_missing')

    def test_reassurance_cannot_be_added(self):
        source = item('검사부위에 멍이 들 수 있습니다. 시간이 지나면 사라집니다.')
        self.assertEqual(validate(source, '멍이 들 수 있어요. 시간이 지나면 없어지니 걱정하지 마세요.'),
                         'reassurance_added')
        self.assertIsNone(validate(source, '검사한 곳에 멍이 들 수 있어요. 시간이 지나면 없어져요.'))

    def test_medicine_must_not_disappear_or_change(self):
        source = item('메트폴민은 검사 후 48시간 동안 복용을 중단하십시오.', 'medication')
        self.assertEqual(validate(source, '그 약은 검사 후 48시간 동안 드시지 마세요.'), 'medicine_missing')
        self.assertEqual(validate(source, '아스피린은 검사 후 48시간 동안 드시지 마세요.'), 'medicine_missing')
        self.assertIsNone(validate(source, '메포민은 검사 후 48시간 동안 드시지 마세요.'))

    def test_new_medicine_cannot_be_added(self):
        source = item('통증이 심하면 진통제를 드십시오.', 'medication')
        self.assertEqual(validate(source, '아프면 아스피린 같은 진통제를 드세요.'), 'medicine_added')
        self.assertIsNone(validate(source, '아프면 진통제를 드세요.'))

    def test_medicine_names_are_not_found_inside_other_words(self):
        self.assertEqual(_medicines('해열진통제를 드세요.'), set())
        self.assertEqual(len(_medicines('고혈압약과 혈압약')), 1)
        self.assertEqual(_medicines('혈당 강하제'), _medicines('혈당강하제'))
        self.assertEqual(_medicines('METFORMIN'), _medicines('메트포민'))


class SimplifyTests(unittest.TestCase):
    def setUp(self):
        plain_guide.cache.clear()
        self.addCleanup(plain_guide.cache.clear)
        self.enterContext(patch.dict(os.environ, {'AZURE_OPENAI_PLAIN_DEPLOYMENT': 'test-only'}))

    def test_valid_rewrite_is_returned_and_cached(self):
        plain = '검사 전날 오후 9시 이후에는 아무것도 드시지 마세요. 단, 물은 조금 드셔도 돼요.'
        client = fake_client({'i1': plain})
        results, cached = simplify([FASTING], client)
        self.assertEqual((results[0].plain_text, results[0].reason, cached), (plain, None, 0))
        results, cached = simplify([FASTING], client)
        self.assertEqual((results[0].plain_text, cached), (plain, 1))
        self.assertEqual(client.chat.completions.create.call_count, 1)

    def test_reasoning_effort_is_sent_only_when_configured(self):
        plain = '검사 전날 오후 9시 이후에는 아무것도 드시지 마세요. 단, 물은 조금 드셔도 돼요.'
        client = fake_client({'i1': plain})
        simplify([FASTING], client)
        self.assertNotIn('reasoning_effort', client.chat.completions.create.call_args.kwargs)
        plain_guide.cache.clear()
        with patch.dict(os.environ, {'PLAIN_REASONING_EFFORT': 'minimal'}):
            simplify([FASTING], client)
        self.assertEqual(client.chat.completions.create.call_args.kwargs['reasoning_effort'], 'minimal')

    def test_rejected_or_declined_rewrite_falls_back_to_original(self):
        client = fake_client({'i1': '검사 전날 저녁부터 굶으세요.', 'i2': None})
        results, _ = simplify([FASTING, MEDICINE], client)
        self.assertEqual([(r.plain_text, r.reason) for r in results],
                         [(None, 'numbers_changed'), (None, 'model_declined')])

    def test_missing_answer_is_declined(self):
        results, _ = simplify([FASTING], fake_client({}))
        self.assertEqual((results[0].plain_text, results[0].reason), (None, 'model_declined'))

    def test_request_limits(self):
        for items in ([], [FASTING, FASTING], [GuideItem('x', 'other', '가' * 700, None)],
                      [GuideItem(str(i), 'other', '물을 드세요.', None) for i in range(31)]):
            with self.subTest(n=len(items)), self.assertRaises(PlainGuideError) as error:
                simplify(items, fake_client({}))
            self.assertEqual(error.exception.status_code, 400)

    def test_timeout_is_reported(self):
        client = MagicMock()
        client.chat.completions.create.side_effect = APITimeoutError(request=MagicMock())
        with self.assertRaises(PlainGuideError) as error:
            simplify([FASTING], client)
        self.assertEqual((error.exception.status_code, error.exception.code), (504, 'plain_timeout'))


class PlainApiTests(unittest.TestCase):
    def setUp(self):
        self.key = secrets.token_urlsafe(24)
        self.enterContext(patch.dict(os.environ, {'API_KEY': self.key, 'AZURE_OPENAI_PLAIN_DEPLOYMENT': 'test-only'}))
        plain_guide.cache.clear()
        self.addCleanup(plain_guide.cache.clear)
        self.client = self.enterContext(TestClient(create_app(), raise_server_exceptions=False))

    def post(self, body, headers=None):
        return self.client.post('/api/plain-guides', json=body,
                                headers={'X-API-Key': self.key} if headers is None else headers)

    def test_returns_plain_text_per_item(self):
        plain = '검사 전날 오후 9시 이후에는 아무것도 드시지 마세요. 단, 물은 조금 드셔도 돼요.'
        with patch.object(plain_guide, 'create_client', return_value=fake_client({'i1': plain})):
            response = self.post({'items': [{'id': 'i1', 'category': 'fasting', 'text': FASTING.text}]})
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json(), {'items': [{'id': 'i1', 'plain_text': plain, 'reason': None}], 'cached': 0})

    def test_protected_terms_are_passed_to_validation(self):
        bad = '아스피린은 검사 후 48시간 동안 드시지 마세요.'
        with patch.object(plain_guide, 'create_client', return_value=fake_client({'k': bad})):
            response = self.post({'items': [{'id': 'k', 'category': 'medication', 'protected_terms': ['메트포민'],
                                             'text': '메트포민은 검사 후 48시간 동안 복용을 중단하십시오.'}]})
        self.assertEqual(response.json()['items'][0], {'id': 'k', 'plain_text': None, 'reason': 'term_missing'})

    def test_requires_api_key_and_items(self):
        self.assertEqual(self.post({'items': []}, headers={}).status_code, 401)
        response = self.post({'items': []})
        self.assertEqual((response.status_code, response.json()['error_code']), (400, 'plain_items_required'))

    def test_missing_configuration_is_503(self):
        with patch.dict(os.environ, {'AZURE_OPENAI_ENDPOINT': '', 'AZURE_OPENAI_KEY': ''}):
            response = self.post({'items': [{'id': 'i1', 'text': FASTING.text}]})
        self.assertEqual((response.status_code, response.json()['error_code']), (503, 'plain_not_configured'))

    def test_vision_deployment_is_not_used_for_plain_guides(self):
        client = fake_client({'i1': '검사 전날 오후 9시 이후에는 드시지 마세요. 단, 물은 조금 드셔도 돼요.'})
        env = {'AZURE_OPENAI_PLAIN_DEPLOYMENT': '', 'AZURE_OPENAI_DEPLOYMENT': 'vision-only'}
        with patch.dict(os.environ, env), patch.object(plain_guide, 'create_client', return_value=client):
            response = self.post({'items': [{'id': 'i1', 'text': FASTING.text}]})
        self.assertEqual((response.status_code, response.json()['error_code']), (503, 'plain_not_configured'))
        client.chat.completions.create.assert_not_called()


if __name__ == '__main__':
    unittest.main()
