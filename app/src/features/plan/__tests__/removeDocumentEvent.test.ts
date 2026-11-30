import assert from 'node:assert/strict';
import { test } from 'node:test';
import { withoutDocumentEvent } from '../../schedule/removeDocumentEvent';
import type { ScheduleState } from '../../schedule/scheduleStore';

const original: ScheduleState = {
  hydrated: true, archiveIds: ['p', 'other'], planIds: ['p', 'other'], manual: [],
  selections: { other: ['x'] },
  guideLinks: { first: 'd:p:a', second: 'd:p:b' },
  mergedEvents: [{ planId: 'other', eventId: 'x', targetKey: 'd:p:a' }],
};

test('removing one legacy all-selected event preserves its sibling and archived guides after reload', () => {
  const saved = JSON.parse(JSON.stringify(withoutDocumentEvent(original, 'p', 'a', ['a', 'b'])));
  assert.deepEqual(saved.selections, { p: ['b'], other: ['x'] });
  assert.deepEqual(saved.archiveIds, original.archiveIds);
  assert.deepEqual(saved.planIds, original.planIds);
  assert.deepEqual(saved.guideLinks, { second: 'd:p:b' });
  assert.deepEqual(saved.mergedEvents, []);
  assert.deepEqual(original.guideLinks, { first: 'd:p:a', second: 'd:p:b' });
});

test('removing the last selected event keeps the plan archived and never registers excluded events', () => {
  const selected = { ...original, selections: { ...original.selections, p: ['a'] } };
  const next = withoutDocumentEvent(selected, 'p', 'a', ['a', 'b']);
  assert.deepEqual(next.planIds, ['other']);
  assert.deepEqual(next.archiveIds, original.archiveIds);
  assert.equal(withoutDocumentEvent(next, 'p', 'a', ['a', 'b']), next);
});
