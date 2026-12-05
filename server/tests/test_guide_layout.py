import json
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
]


def answer(**overrides):
    base = {
        'groups': [
            {'title': '접수·도착', 'emoji': '🏥', 'prohibited': False, 'item_ids': ['a2', 'a1']},
            {'title': '금식', 'emoji': '🍚', 'prohibited': True, 'item_ids': ['f1']},
            {'title': '주의사항', 'emoji': '⚠️', 'prohibited': False, 'item_ids': ['c1', 'c2']},
        ],
        'items': [
            {'id': 'a1', 'emoji': '⏰', 'prohibited': False},
            {'id': 'a2', 'emoji': '🏥', 'prohibited': False},
            {'id': 'f1', 'emoji': '🍚', 'prohibited': True},
            {'id': 'c1', 'emoji': '👩‍⚕️', 'prohibited': False},
            {'id': 'c2', 'emoji': '💄', 'prohibited': True},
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
        self.assertEqual(layout.groups[0].item_ids, ('a1', 'a2'))
        self.assertEqual(layout.items['c1'].emoji, '👩‍⚕️')
        self.assertTrue(layout.items['c2'].prohibited)

    def test_every_item_must_appear_exactly_once(self):
        missing = answer(groups=[{'title': '접수·도착', 'emoji': '🏥', 'prohibited': False, 'item_ids': ['a1', 'a2']}])
        self.assertIsNone(validate_layout(ITEMS, missing))
        twice = answer()
        twice['groups'][1]['item_ids'] = ['f1', 'a1']
        self.assertIsNone(validate_layout(ITEMS, twice))
        unknown = answer()
        unknown['groups'][1]['item_ids'] = ['f1', 'zz']
        self.assertIsNone(validate_layout(ITEMS, unknown))

    def test_title_must_be_short_korean_without_numbers(self):
        for title in ('12월 3일 금식', '', '아주아주아주아주아주아주긴제목', 'Fasting'):
            with self.subTest(title=title):
                bad = answer()
                bad['groups'][1]['title'] = title
                self.assertIsNone(validate_layout(ITEMS, bad))

    def test_emoji_outside_allowed_list_is_rejected(self):
        bad = answer()
        bad['items'][0]['emoji'] = '🎉'
        self.assertIsNone(validate_layout(ITEMS, bad))

    def test_medicine_never_gets_red_x(self):
        items = [LayoutItem('m1', 'medication', '약은 임의로 중단하거나 복용하지 마세요.')]
        layout = validate_layout(items, {
            'groups': [{'title': '복약', 'emoji': '💊', 'prohibited': True, 'item_ids': ['m1']}],
            'items': [{'id': 'm1', 'emoji': '💊', 'prohibited': True}],
        })
        self.assertFalse(layout.groups[0].prohibited)
        self.assertFalse(layout.items['m1'].prohibited)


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
        self.assertNotIn('text', json.dumps(schema['properties']['items']))


if __name__ == '__main__':
    unittest.main()
