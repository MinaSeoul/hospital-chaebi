import assert from 'node:assert/strict';
import test from 'node:test';
import { LocalStorageGuard } from '../localStorageGuard';

test('잘린 저장 JSON도 빈 파일로 덮어쓰지 않는다', async () => {
  const writes: string[] = [];
  const guard = new LocalStorageGuard({ read: async () => '{"plans":', write: async (_, text) => { writes.push(text); } },
    text => { JSON.parse(text); });
  assert.equal(await guard.read('plans'), null);
  await guard.write('plans', '{}');
  assert.equal(guard.snapshot().readFailed, true);
  assert.deepEqual(writes, []);
});

test('읽기 실패를 빈 저장소로 취급해 기존 내용을 덮어쓰지 않는다', async () => {
  const writes: string[] = [];
  const guard = new LocalStorageGuard({ read: async () => { throw new Error('locked'); }, write: async (_, text) => { writes.push(text); } });
  assert.equal(await guard.read('plans'), null);
  await guard.write('plans', '{}');
  await guard.retry();
  assert.deepEqual(writes, []);
  assert.equal(guard.snapshot().readFailed, true);
  await guard.write('checklist', '[]');
  assert.deepEqual(writes, ['[]']);
});

test('쓰기 실패를 알리고 재시도에서는 가장 최근 변경을 저장한다', async () => {
  let fail = true;
  const writes: string[] = [];
  const guard = new LocalStorageGuard({ read: async () => null, write: async (_, text) => {
    if (fail) throw new Error('full'); writes.push(text);
  } });
  await guard.write('plans', 'first');
  assert.equal(guard.snapshot().writeFailed, true);
  await guard.write('plans', 'latest');
  fail = false;
  await guard.retry();
  assert.deepEqual(writes, ['latest']);
  assert.equal(guard.snapshot().writeFailed, false);
});

test('저장 중인 새 수정이나 체크 해제를 오래된 재시도가 덮어쓰지 않는다', async () => {
  const writes: string[] = [];
  let release!: () => void;
  const guard = new LocalStorageGuard({ read: async () => null, write: async (_, text) => {
    if (text === 'checked') await new Promise<void>(resolve => { release = resolve; });
    writes.push(text);
  } });
  const first = guard.write('checklist', 'checked');
  await Promise.resolve();
  const second = guard.write('checklist', 'unchecked');
  const retry = guard.retry();
  release();
  await Promise.all([first, second, retry]);
  assert.equal(writes.at(-1), 'unchecked');
  assert.equal(guard.snapshot().writeFailed, false);
});

test('파일이 실제로 없는 첫 실행과 정상 저장 중에는 오류를 표시하지 않는다', async () => {
  let release!: () => void;
  const guard = new LocalStorageGuard({ read: async () => null, write: () => new Promise(resolve => { release = resolve; }) });
  assert.equal(await guard.read('plans'), null);
  const saved = guard.write('plans', 'new');
  await Promise.resolve();
  assert.deepEqual(guard.snapshot(), { readFailed: false, writeFailed: false });
  release(); await saved;
  assert.deepEqual(guard.snapshot(), { readFailed: false, writeFailed: false });
});
