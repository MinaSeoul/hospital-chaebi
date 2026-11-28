import { test } from 'node:test';
import assert from 'node:assert/strict';
import { addImages, clearImageSession, documentPageGroups, getImageSession, removePage, setContinuation } from '../sessionStore';

test('removing a document cover keeps its remaining pages separate from the previous document', () => {
  clearImageSession();
  addImages([1, 2, 3, 4, 5].map(n => ({ uri: String(n), width: 1, height: 1 })));
  const { pages } = getImageSession();
  for (const i of [1, 3, 4]) setContinuation(pages[i].id, true);
  assert.deepEqual(documentPageGroups(getImageSession().pages), [[0, 1], [2, 3, 4]]);
  removePage(pages[2].id);
  assert.deepEqual(documentPageGroups(getImageSession().pages), [[0, 1], [2, 3]]);
  removePage(pages[0].id);
  assert.deepEqual(documentPageGroups(getImageSession().pages), [[0], [1, 2]]);
  clearImageSession();
});
