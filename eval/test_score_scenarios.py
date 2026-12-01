import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import score_testkit  # noqa: E402,F401  (경로 설정)
from evalscore.scenarios import collect, markdown

DOCS = (
    '문서ID,범위,문서 형태,손글씨,촬영 조건,완전성,가림 원인,용도,확인 상태,금식·식사 안내,복약 안내\n'
    'D1,진료예약,알림톡,N,정상,완전,없음,학습,확인,-,-\n'
    'D2,검사예약,검사 전 안내문,Y,기울어짐,완전,없음,학습,미확인,당일 6시부터 금식,메트폴민 중단\n'
    'D3,검사예약,기타,N,정상,완전,없음,학습,검사 안내가 여러 항목,-,-\n'
    ',,,,,,,,,,\n')
EVENTS = (
    '문서ID,일정ID,구분,일정명,날짜,예약 시각,접수 시각,도착 시각\n'
    'D1,1,이번 예약,내과,2026-03-11,11:00,-,-\n'
    'D2,1,이번 예약,CT,2026-05-12,15:45,-,-\n'
    'D2,2,다음 예약,내과,2026-05-20,-,-,08:00\n'
    ',,,,,,,\n'
    'D9,1,이번 예약,채혈,2026-05-12,08:30,-,-\n')


class ScenarioTests(unittest.TestCase):
    def collect(self):
        with tempfile.TemporaryDirectory() as tmp:
            events, docs = Path(tmp) / 'e.csv', Path(tmp) / 'd.csv'
            events.write_text(EVENTS, encoding='utf-8-sig')
            docs.write_text(DOCS, encoding='utf-8-sig')
            return collect(events, docs)

    def test_counts_documents_events_and_blank_rows_are_ignored(self):
        data = self.collect()
        self.assertEqual((data['documents'], data['events']), (3, 4))
        self.assertEqual(data['documents_without_events'], ['D3'])
        self.assertEqual(data['events_without_document'], ['D9'])
        self.assertEqual(dict(data['events_per_document']), {1: 1, 2: 1, 0: 1})

    def test_status_values_are_grouped(self):
        status = self.collect()['single']['status']
        self.assertEqual((status['확인됨'], status['미확인'], status['기타 문구']), (1, 1, 1))

    def test_time_field_states_and_focus_counts(self):
        data = self.collect()
        self.assertEqual(data['time_kinds']['예약 시각']['값 있음'], 3)
        self.assertEqual(data['time_kinds']['예약 시각']['원래 없음(-)'], 1)
        self.assertEqual(data['time_kinds']['도착 시각']['값 있음'], 1)
        self.assertEqual(data['focus_documents']['금식·식사 안내가 있는 문서'], 1)
        self.assertEqual(data['focus_documents']['복약 안내가 있는 문서'], 1)

    def test_markdown_reports_tables_without_long_text(self):
        text = markdown(self.collect())
        self.assertIn('### 문서: 문서 형태 × 손글씨', text)
        self.assertIn('검사 전 안내문 × Y', text)
        self.assertIn('D3', text)


if __name__ == '__main__':
    unittest.main()
