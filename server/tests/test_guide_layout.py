import json
import re
import unittest
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from server.services import guide_layout
from server.services.guide_layout import LayoutItem, arrange, validate_layout

ITEMS = [
    LayoutItem('a1', 'arrival', '예약 시각 30분 전까지 도착하십시오.'),
    LayoutItem('a2', 'arrival', '본관 1층 원무과에서 접수하십시오.'),
    LayoutItem('f1', 'fasting', '수술 전날 밤 12시부터 금식하십시오.'),
    LayoutItem('c1', 'caution', '금식 시작 시간, 당일 약 복용 등은 환자별로 다를 수 있으므로 담당 의료진의 별도 안내를 확인해 주십시오.'),
    LayoutItem('c2', 'caution', '화장과 매니큐어는 지우고 오십시오.'),
    LayoutItem('d1', 'other', '2. 수술 당일 (12 월 4 일 금요일) 수술복으로 갈아입고 목걸이, 반지 등은 제거하여\n보호자에게 맡겨주세요. '
                              '화장과 매니큐어도 제거해 주세요. 수술실 이동 전 환자 확인을 진행합니다.'),
]


def seg(text, emoji='', prohibited=False, keywords=(), info=False, bring=False):
    return {'text': text, 'emoji': emoji, 'prohibited': prohibited, 'keywords': list(keywords), 'info': info, 'bring': bring}


def answer(**overrides):
    base = {
        'groups': [
            {'title': '접수·도착', 'emoji': '🏥', 'prohibited': False, 'item_ids': ['a2#0', 'a1#0']},
            {'title': '금식', 'emoji': '🍚', 'prohibited': True, 'item_ids': ['f1#0']},
            {'title': '수술 당일 준비', 'emoji': '🛏️', 'prohibited': False, 'item_ids': ['d1#0', 'd1#1']},
            {'title': '주의사항', 'emoji': '⚠️', 'prohibited': False, 'item_ids': ['c1#0', 'c2#0', 'd1#2']},
            {'title': '수술 진행', 'emoji': '🛏️', 'prohibited': False, 'item_ids': ['d1#3']},
        ],
        'items': [
            {'id': 'a1', 'segments': [seg(ITEMS[0].text, '⏰', keywords=['30분 전까지'])]},
            {'id': 'a2', 'segments': [seg(ITEMS[1].text, keywords=['원무과'])]},
            {'id': 'f1', 'segments': [seg(ITEMS[2].text, '🍚', True, ['수술 전날', '금식'])]},
            {'id': 'c1', 'segments': [seg(ITEMS[3].text, '👩‍⚕️', keywords=['담당 의료진'])]},
            {'id': 'c2', 'segments': [seg(ITEMS[4].text, '💄', True, ['지우고 오십시오'])]},
            {'id': 'd1', 'segments': [
                seg('2. 수술 당일 (12월 4일 금요일) 수술복으로 갈아입고', '👕', keywords=['수술 당일']),
                seg('목걸이, 반지 등은 제거하여 보호자에게 맡겨주세요.', '💍', True, ['제거']),
                seg('화장과 매니큐어도 제거해 주세요.', '💄', True, ['화장', '매니큐어']),
                seg('수술실 이동 전 환자 확인을 진행합니다.', '', info=True, keywords=['환자 확인']),
            ]},
        ],
    }
    base.update(overrides)
    return base


def fake_client(content: dict) -> MagicMock:
    client = MagicMock()
    client.chat.completions.create.return_value = SimpleNamespace(
        choices=[SimpleNamespace(message=SimpleNamespace(content=json.dumps(content, ensure_ascii=False)))])
    return client


class ValidateLayoutTests(unittest.TestCase):
    def test_valid_layout_keeps_source_order_inside_group(self):
        layout = validate_layout(ITEMS, answer())
        self.assertIsNotNone(layout)
        self.assertEqual(layout.groups[0].item_ids, ('a1#0', 'a2#0'))
        self.assertEqual(layout.units['a1#0'].mark.emoji, '⏰')
        self.assertIsNone(layout.units['a2#0'].mark)
        self.assertEqual(layout.units['c1#0'].mark.emoji, '👩‍⚕️')
        self.assertTrue(layout.units['c2#0'].mark.prohibited)

    def test_item_emoji_same_as_group_emoji_is_not_repeated(self):
        layout = validate_layout(ITEMS, answer())
        # 금식 묶음(🍚) 안의 금식 안내에 다시 🍚를 붙이지 않는다.
        self.assertIsNone(layout.units['f1#0'].mark)

    def test_segments_are_sliced_verbatim_from_source(self):
        layout = validate_layout(ITEMS, answer())
        units = [layout.units[f'd1#{i}'] for i in range(4)]
        # 모델이 ‘12월 4일’로 띄어쓰기를 바꿔 보내도 화면에는 원문 글자(‘12 월 4 일’)를 쓴다.
        self.assertEqual(units[0].text, '2. 수술 당일 (12 월 4 일 금요일) 수술복으로 갈아입고')
        self.assertEqual(units[1].text, '목걸이, 반지 등은 제거하여\n보호자에게 맡겨주세요.')
        self.assertEqual(re.sub(r'\s+', '', ''.join(u.text for u in units)), re.sub(r'\s+', '', ITEMS[5].text))
        self.assertEqual([u.count for u in units], [4, 4, 4, 4])
        self.assertTrue(units[1].mark.prohibited)

    def test_info_segment_has_no_keywords_and_never_hides_a_prohibition(self):
        layout = validate_layout(ITEMS, answer())
        self.assertTrue(layout.units['d1#3'].info)
        self.assertEqual(layout.units['d1#3'].keywords, ())
        lying = answer()
        lying['items'][5]['segments'][2]['info'] = True
        self.assertFalse(validate_layout(ITEMS, lying).units['d1#2'].info)

    def test_only_things_to_bring_are_checkable(self):
        items = [LayoutItem('b1', 'bring', '신분증을 지참하세요. 수술 과정을 설명합니다.')]
        layout = validate_layout(items, {
            'groups': [{'title': '준비물', 'emoji': '🎒', 'prohibited': False, 'item_ids': ['b1#0', 'b1#1']}],
            'items': [{'id': 'b1', 'segments': [seg('신분증을 지참하세요.', '🪪', bring=True),
                                                seg('수술 과정을 설명합니다.', info=True, bring=True)]}],
        })
        self.assertTrue(layout.units['b1#0'].bring)
        # 설명 조각은 준비물로 체크하지 않는다.
        self.assertFalse(layout.units['b1#1'].bring)
        self.assertFalse(validate_layout(ITEMS, answer()).units['d1#0'].bring)

    def test_segments_that_change_text_are_not_split(self):
        bad = answer()
        bad['items'][5]['segments'][2]['text'] = '화장은 지워 주세요.'
        layout = validate_layout(ITEMS, bad)
        self.assertEqual(layout.units['d1#0'].text, ITEMS[5].text.strip())
        self.assertEqual(layout.units['d1#0'].count, 1)
        self.assertNotIn('d1#1', layout.units)
        # 통째로 둔 안내는 처음 나온 묶음에만 있다.
        self.assertEqual([g.title for g in layout.groups if 'd1#0' in g.item_ids], ['수술 당일 준비'])

    def test_keywords_must_appear_verbatim_in_source(self):
        bad = answer()
        bad['items'][2]['segments'][0]['keywords'] = ['수술 전날', '자정', '금식하십시오', ITEMS[2].text]
        layout = validate_layout(ITEMS, bad)
        self.assertEqual(layout.units['f1#0'].keywords, ('수술 전날', '금식하십시오'))

    def test_keywords_are_short_and_few(self):
        long = answer()
        long['items'][3]['segments'][0]['keywords'] = ['환자별로 다를 수 있으므로', '담당 의료진', '확인해', '금식', '시작']
        layout = validate_layout(ITEMS, long)
        # 12자를 넘는 구절은 버리고, 2개까지만 남긴다.
        self.assertEqual(layout.units['c1#0'].keywords, ('담당 의료진', '확인해'))

    def test_every_segment_must_appear_exactly_once(self):
        missing = answer()
        missing['groups'][4]['item_ids'] = []
        self.assertIsNone(validate_layout(ITEMS, missing))
        twice = answer()
        twice['groups'][1]['item_ids'] = ['f1#0', 'a1#0']
        self.assertIsNone(validate_layout(ITEMS, twice))
        unknown = answer()
        unknown['groups'][1]['item_ids'] = ['f1#0', 'zz#0']
        self.assertIsNone(validate_layout(ITEMS, unknown))

    def test_title_must_be_short_korean_without_numbers(self):
        for title in ('12월 3일 금식', '', '아주아주아주아주아주아주긴제목', 'Fasting'):
            with self.subTest(title=title):
                bad = answer()
                bad['groups'][1]['title'] = title
                self.assertIsNone(validate_layout(ITEMS, bad))

    def test_emoji_outside_allowed_list_is_rejected(self):
        bad = answer()
        bad['items'][0]['segments'][0]['emoji'] = '🎉'
        self.assertIsNone(validate_layout(ITEMS, bad))
        missing = answer()
        missing['items'] = missing['items'][:-1]
        self.assertIsNone(validate_layout(ITEMS, missing))

    def test_medicine_never_gets_red_x(self):
        text = '약은 임의로 중단하거나 복용하지 마세요.'
        items = [LayoutItem('m1', 'medication', text)]
        layout = validate_layout(items, {
            'groups': [{'title': '주의사항', 'emoji': '⚠️', 'prohibited': False, 'item_ids': ['m1#0']}],
            'items': [{'id': 'm1', 'segments': [seg(text, '💊', True)]}],
        })
        self.assertFalse(layout.units['m1#0'].mark.prohibited)
        layout = validate_layout(items, {
            'groups': [{'title': '복약', 'emoji': '💊', 'prohibited': True, 'item_ids': ['m1#0']}],
            'items': [{'id': 'm1', 'segments': [seg(text)]}],
        })
        self.assertFalse(layout.groups[0].prohibited)


@patch.dict('os.environ', {'AZURE_OPENAI_LAYOUT_DEPLOYMENT': 'layout-test'})
class ArrangeTests(unittest.TestCase):
    def setUp(self):
        guide_layout.cache.clear()

    def test_valid_answer_is_cached(self):
        client = fake_client(answer())
        first, cached = arrange(ITEMS, client)
        self.assertFalse(cached)
        second, cached = arrange(ITEMS, client)
        self.assertTrue(cached)
        self.assertEqual(first, second)
        self.assertEqual(client.chat.completions.create.call_count, 1)

    def test_invalid_answer_returns_none_and_is_not_cached(self):
        client = fake_client(answer(groups=[]))
        self.assertEqual(arrange(ITEMS, client), (None, False))
        arrange(ITEMS, client)
        self.assertEqual(client.chat.completions.create.call_count, 2)

    def test_model_never_receives_a_request_to_rewrite_text(self):
        client = fake_client(answer())
        arrange(ITEMS, client)
        schema = client.chat.completions.create.call_args.kwargs['response_format']['json_schema']['schema']
        # 조각 글자는 받지만 화면에는 원문에서 잘라 낸 글자를 쓴다(test_segments_are_sliced_verbatim_from_source).
        self.assertIn('segments', schema['properties']['items']['items']['properties'])


if __name__ == '__main__':
    unittest.main()
