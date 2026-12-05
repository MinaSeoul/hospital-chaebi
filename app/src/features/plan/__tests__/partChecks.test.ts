import assert from 'node:assert/strict';
import { test } from 'node:test';
import { partDone, partToggles } from '../partChecks';

/** onToggle을 흉내 낸다: 목록의 id를 차례로 뒤집는다. */
function press(done: Set<string>, ids: string[]): Set<string> {
  const next = new Set(done);
  ids.forEach((id) => (next.has(id) ? next.delete(id) : next.add(id)));
  return next;
}
const has = (done: Set<string>) => (id: string) => done.has(id);

test('조각을 하나씩 체크하고, 마지막 조각을 체크하면 안내 id 하나로 저장한다', () => {
  let done = new Set<string>();
  done = press(done, partToggles(has(done), 'd1', 0, 3));
  assert.deepEqual([...done], ['d1#0']);
  done = press(done, partToggles(has(done), 'd1', 2, 3));
  assert.deepEqual([...done].sort(), ['d1#0', 'd1#2']);
  done = press(done, partToggles(has(done), 'd1', 1, 3));
  assert.deepEqual([...done], ['d1']);
  assert.ok([0, 1, 2].every((i) => partDone(has(done), 'd1', i)));
});

test('예전에 안내 전체를 체크해 둔 기록에서 한 조각을 풀면 나머지 조각은 체크된 채로 남는다', () => {
  let done = new Set(['d1']);
  done = press(done, partToggles(has(done), 'd1', 1, 3));
  assert.deepEqual([...done].sort(), ['d1#0', 'd1#2']);
  assert.equal(partDone(has(done), 'd1', 1), false);
});

test('체크한 조각을 다시 누르면 그 조각만 풀린다', () => {
  let done = new Set(['d1#0', 'd1#1']);
  done = press(done, partToggles(has(done), 'd1', 0, 3));
  assert.deepEqual([...done], ['d1#1']);
});
