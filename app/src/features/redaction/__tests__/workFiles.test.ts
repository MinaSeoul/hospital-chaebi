import assert from 'node:assert/strict';
import { test } from 'node:test';
import { cleanupFiles, isExpiredWorkFile, isOwnedWorkFile, newWorkFileName } from '../workFiles';
const root = 'file:///app/cache/redaction-work/';
test('cleanup ownership excludes unrelated files, traversal and remote URLs', () => {
  assert.equal(isOwnedWorkFile(root + 'source-123-1.jpg', root), true);
  for (const name of ['../source-123-1.jpg', '%2e%2e/source-123-1.jpg', 'sub/source-123-1.jpg', 'other.jpg', 'source-123-1.jpg?x=1', 'source-123-1.jpg#x']) {
    assert.equal(isOwnedWorkFile(root + name, root), false, name);
  }
  assert.equal(isOwnedWorkFile('https://host/source-123-1.jpg', root), false);
});
test('only owned expired files are eligible for a sweep', () => {
  const now = 2 * 86400000;
  assert.equal(isExpiredWorkFile('source-123-1.jpg', 1, now), true);
  assert.equal(isExpiredWorkFile('redacted-123-1.jpg', now - 1000, now), false);
  assert.equal(isExpiredWorkFile('other.jpg', 1, now), false);
  assert.equal(isExpiredWorkFile('source-123-1.jpg', NaN, now), false);
});
test('cleanup deduplicates files and attempts all deletions despite failure', async () => {
  const attempts: string[] = [];
  const failures = await cleanupFiles(['one', 'one', null, 'two', 'three'], async uri => {
    attempts.push(uri); if (uri === 'two') throw new Error('locked');
  });
  assert.deepEqual(attempts, ['one', 'two', 'three']); assert.equal(failures, 1);
});
test('working file names are unique and recognized as owned', () => {
  const names = new Set(Array.from({ length: 50 }, () => newWorkFileName('source')));
  assert.equal(names.size, 50);
  assert.ok([...names].every(name => isOwnedWorkFile(root + name, root)));
});
