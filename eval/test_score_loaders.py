import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import score_testkit  # noqa: E402,F401  (경로 설정)
from evalscore.model import PredState
from evalscore.normalize import TruthKind
from evalscore.plans import load_plans, plan_from_dict
from evalscore.truth import build_truth
from score_testkit import jevent, jfield, jplan, jtime


class PlanLoaderTests(unittest.TestCase):
    def doc(self, events, doc_type='exam_appointment'):
        return plan_from_dict('D1', jplan(events, doc_type))

    def test_confirmed_flagged_held_and_missing_states(self):
        event = jevent(
            fields={
                'date': jfield('2026-12-03'),
                'exam_name': jfield('복부 초음파', needs_review=True),
                'location': jfield(None, status='absent'),
            },
            times=[jtime('appointment', None, needs_review=True, candidates=['09:30', '10:30'])])
        pred = self.doc([event]).events[0]
        self.assertEqual((pred.date.state, pred.date.norm), (PredState.CONFIRMED, '2026-12-03'))
        self.assertEqual(pred.name.state, PredState.FLAGGED)
        self.assertEqual(pred.appt.state, PredState.HELD)
        self.assertEqual(pred.appt.candidates, ('09:30', '10:30'))
        self.assertEqual(pred.check_in.state, PredState.MISSING)

    def test_exam_name_is_preferred_over_department_for_the_event_name(self):
        event = jevent(fields={'department': jfield('내분비내과'), 'exam_name': jfield('채혈')})
        self.assertEqual(self.doc([event]).events[0].name.raw, '채혈')
        only_department = jevent(fields={'department': jfield('내분비내과')})
        self.assertEqual(self.doc([only_department]).events[0].name.raw, '내분비내과')

    def test_time_kinds_map_to_their_own_fields_and_end_time(self):
        event = jevent(times=[
            jtime('check_in', '08:10'), jtime('arrive_by', '08:50'), jtime('appointment', '09:00', end='09:30')])
        pred = self.doc([event]).events[0]
        self.assertEqual((pred.appt.norm, pred.appt_end.norm), ('09:00', '09:30'))
        self.assertEqual(pred.check_in.norm, '08:10')
        self.assertEqual(pred.arrive_by.norm, '08:50')

    def test_unknown_time_kind_is_ignored(self):
        pred = self.doc([jevent(times=[jtime('unknown', '09:00')])]).events[0]
        self.assertEqual(pred.appt.state, PredState.MISSING)

    def test_output_without_review_flags_counts_as_confirmed(self):
        field = {'value': '2026-12-03'}  # 확인 표시를 내지 않는 출력(A)
        pred = self.doc([jevent(fields={'date': field})]).events[0]
        self.assertEqual(pred.date.state, PredState.CONFIRMED)

    def test_invalid_format_never_equals_a_truth_value(self):
        pred = self.doc([jevent(fields={'date': jfield('2026-13-40')})]).events[0]
        self.assertEqual(pred.date.state, PredState.CONFIRMED)
        self.assertNotEqual(pred.date.norm, '2026-12-03')

    def test_doc_type_is_read(self):
        self.assertEqual(self.doc([], doc_type='out_of_scope').doc_type, 'out_of_scope')

    def test_load_plans_reads_plan_json_files_by_document_id(self):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / 'DUM_0001.plan.json').write_text(json.dumps(jplan()), encoding='utf-8')
            (Path(tmp) / 'DUM_0002.json').write_text(json.dumps(jplan()), encoding='utf-8')
            self.assertEqual(sorted(load_plans(Path(tmp))), ['DUM_0001', 'DUM_0002'])


class TruthLoaderTests(unittest.TestCase):
    def write(self, tmp, name, text):
        path = Path(tmp) / name
        path.write_text(text, encoding='utf-8-sig')
        return path

    def test_events_and_docs_are_read_and_merged(self):
        with tempfile.TemporaryDirectory() as tmp:
            events = self.write(tmp, 'events.csv',
                '문서ID,일정ID,구분,일정명,날짜,예약 시각,접수 시각,도착 시각,상대 시간 안내\n'
                'D1,1,이번 예약,채혈,2026-12-03,08:30~09:00,08:10,-,\n'
                'D1,2,이번 예약,MRI,2026-12-03,10:00,,-,검사 30분 전 도착\n')
            docs = self.write(tmp, 'docs.csv',
                '문서ID,범위,용도,확인 상태\nD1,검사예약,dev,확정\nD2,범위밖,test,확정\n')
            built, problems = build_truth(events, docs)
        self.assertEqual(problems, [])
        self.assertEqual(sorted(built), ['D1', 'D2'])
        first, second = built['D1'].events
        self.assertEqual((first.appt.norm, first.appt_end.norm), ('08:30', '09:00'))
        self.assertEqual(first.arrive_by.kind, TruthKind.ABSENT)
        self.assertEqual(second.check_in.kind, TruthKind.BLANK)
        self.assertEqual(second.relative_note, '검사 30분 전 도착')
        self.assertEqual((built['D1'].scope, built['D1'].usage, built['D1'].confirm_status), ('검사예약', 'dev', '확정'))
        self.assertEqual(built['D2'].events, [])  # 일정이 없는 문서(범위밖)도 남는다

    def test_bad_cells_are_reported_not_scored(self):
        with tempfile.TemporaryDirectory() as tmp:
            events = self.write(tmp, 'events.csv',
                '문서ID,일정ID,일정명,날짜,예약 시각,접수 시각,도착 시각\n'
                'D1,1,채혈,12월 3일,오전 9시,25:00,-\n'
                'D1,2,MRI,2026-12-03,10:00~09:00,,-\n')
            _, problems = build_truth(events)
        columns = {(p.event_id, p.column) for p in problems}
        self.assertEqual(columns, {('1', '날짜'), ('1', '예약 시각'), ('1', '접수 시각'), ('2', '예약 시각')})

    def test_hidden_and_cropped_markers_are_kept_as_kinds(self):
        with tempfile.TemporaryDirectory() as tmp:
            events = self.write(tmp, 'events.csv',
                '문서ID,일정ID,일정명,날짜,예약 시각\nD1,1,가림,2026-12-03,잘림\n')
            built, problems = build_truth(events)
        event = built['D1'].events[0]
        self.assertEqual((event.name.kind, event.appt.kind), (TruthKind.HIDDEN, TruthKind.CROPPED))
        self.assertEqual(problems, [])


if __name__ == '__main__':
    unittest.main()
