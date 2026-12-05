import assert from 'node:assert/strict';
import test from 'node:test';
import { applyAutomaticLinks, candidate, documentSuggestion, linkReason, linkSuggestions, manualCandidate,
  type LinkDecision, type LinkResult } from '../preparationLinks';
import { linkCategory, scheduleCategory } from '../scheduleCategory';

const surgery = candidate({ key: 'm:op', title: '백내장 수술', hospital: '검증병원', exam_name: '백내장 수술',
  category: 'surgery', date: '2026-12-10', time: null, confirmed: true });
const second = candidate({ ...surgery, key: 'm:op2', date: '2026-12-24' });
const third = candidate({ ...surgery, key: 'm:op3', date: '2026-12-28' });
const fourth = candidate({ ...surgery, key: 'm:op4', date: '2027-01-04' });
const clinic = candidate({ key: 'm:eye', title: '안과 진료', hospital: '검증병원', exam_name: '안과 진료',
  category: 'clinic', date: '2026-12-03', time: null, confirmed: true });
const own = candidate({ key: 'd:guide:a1', title: '백내장 수술', hospital: '검증병원', exam_name: '백내장 수술',
  category: 'surgery', date: '2026-12-10', time: null, confirmed: true });

function decision(id: string, changes: Partial<LinkDecision> = {}): LinkDecision {
  return { instruction_id: id, status: 'confirm', target_key: null, target_revision: null, candidate_keys: [],
    evidence_ids: [], reason: 'confirm_other_schedule', event_category: 'surgery', ranked_keys: [], ...changes };
}

test('a saved schedule is never linked without asking, even if the server says automatic', () => {
  const automatic = (target: typeof surgery): LinkResult => ({ plan_id: 'guide', fingerprint: 'f', decisions: [decision('i1', {
    status: 'automatic', reason: 'supported_target', target_key: target.key, target_revision: target.revision })] });
  assert.deepEqual(applyAutomaticLinks({}, automatic(surgery), [surgery]), {});
  const other = candidate({ ...own, key: 'd:another:a1' });
  assert.deepEqual(applyAutomaticLinks({}, automatic(other), [other]), {});
  assert.equal(applyAutomaticLinks({}, automatic(own), [own]).i1.mode, 'automatic');
});

test('only up to three schedules of the same kind are suggested first, best first', () => {
  const ranked = linkSuggestions(decision('i1', { ranked_keys: ['m:op2', 'm:op', 'm:op3', 'm:op4'] }),
    [clinic, surgery, second, third, fourth]);
  assert.equal(ranked.best?.key, 'm:op2');
  assert.deepEqual(ranked.recommended.map(c => c.key), ['m:op2', 'm:op', 'm:op3']);
  assert.deepEqual(ranked.others.map(c => c.key), ['m:eye', 'm:op4']);
  assert.equal(ranked.category, 'surgery');
});

test('with nothing of the same kind, nothing is suggested and the rest waits behind a button', () => {
  const empty = linkSuggestions(decision('i1'), [clinic, surgery]);
  assert.equal(empty.best, null);
  assert.deepEqual(empty.recommended, []);
  assert.deepEqual(empty.others.map(c => c.key), ['m:eye', 'm:op']);
  const unknown = linkSuggestions(undefined, [clinic]);
  assert.equal(unknown.category, 'unknown');
  assert.deepEqual(linkSuggestions(decision('i1', { ranked_keys: ['m:deleted'] }), [clinic]).recommended, []);
});

test('the document is asked about once, for the schedule most guides point to', () => {
  const decisions = [decision('i1', { ranked_keys: ['m:op', 'm:op2'] }), decision('i2', { ranked_keys: ['m:op'] }),
    decision('i3', { ranked_keys: ['m:op2'] }), decision('i4', { status: 'automatic', ranked_keys: ['m:op2'] }),
    decision('i5', { ranked_keys: ['m:op2'] })];
  const asked = documentSuggestion(decisions, ['i1', 'i2', 'i3', 'i4'], [surgery, second]);
  assert.equal(asked?.target.key, 'm:op');
  assert.deepEqual(asked?.instructionIds, ['i1', 'i2']);
  assert.equal(documentSuggestion(decisions, [], [surgery, second]), null);
  assert.equal(documentSuggestion([decision('i1')], ['i1'], [surgery]), null);
});

test('schedules carry their kind, including surgery', () => {
  assert.equal(scheduleCategory('인공관절 치환술'), '수술');
  assert.equal(scheduleCategory('병원 방문', 'surgery'), '수술');
  assert.equal(scheduleCategory('병원 방문', '수술'), '수술');
  assert.equal(scheduleCategory('기술 상담'), '진료');
  assert.equal(linkCategory('백내장 수술'), 'surgery');
  assert.equal(linkCategory('수술 전 검사'), 'exam');
  assert.equal(linkCategory('퇴원'), 'admission');
  assert.equal(linkCategory('항암 주사'), 'unknown');
  const manual = manualCandidate({ id: 'x', dateKey: '2026-12-10', time: null, title: '백내장 수술', place: null, memo: null });
  assert.equal(manual.category, 'surgery');
  assert.notEqual(manual.revision, candidate({ ...manual, category: 'exam' }).revision);
});

test('new reasons have plain messages', () => {
  assert.match(linkReason('confirm_other_schedule'), /확인해 주세요/);
  assert.match(linkReason('category_mismatch'), /골라 주세요/);
});
