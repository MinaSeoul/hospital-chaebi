import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { test } from 'node:test';
import { runInNewContext } from 'node:vm';
import * as ts from 'typescript';
import * as rules from '../guidePhotoRules';

const DAY = 86400000;
const start = Date.UTC(2026, 11, 5);
const expiry = start + 100 * DAY;
const retention = { policy: 'event_date_30d_v1', basis: 'event_date', anchor_date: '2027-02-13', expires_at: new Date(expiry).toISOString() };

function photos(initial: string | null = null, now = start) {
  let saved = initial;
  const deleted: string[] = [];
  const mocks: Record<string, unknown> = {
    'expo-file-system/legacy': { documentDirectory: 'file:///app/',
      deleteAsync: async (path: string) => { deleted.push(path); },
      makeDirectoryAsync: async () => {}, copyAsync: async () => {},
    },
    react: { useEffect: () => {}, useSyncExternalStore: (_subscribe: unknown, snapshot: () => unknown) => snapshot() },
    'react-native': { Platform: { OS: 'android' } },
    '../schedule/storage': { readStored: async () => saved, writeStored: async (value: string) => { saved = value; } },
    './guidePhotoRules': rules,
  };
  const exports: Record<string, (...args: any[]) => any> = {};
  const compiled = ts.transpileModule(readFileSync(resolve('src/features/archive/guidePhotos.ts'), 'utf8'), {
    compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2022 },
  }).outputText;
  runInNewContext(compiled, { exports, Date: { now: () => now, parse: Date.parse },
    require: (name: string) => { assert.ok(name in mocks, name); return mocks[name]; } });
  return { api: exports, saved: () => saved, deleted };
}

test('POST expiry survives photo save and restart beyond registration + 30 days', async () => {
  const store = photos();
  await store.api.keepGuidePhotos('plan', ['file:///input'], [{ id: 'doc', pages: [0] }], retention);
  assert.equal(JSON.parse(store.saved()!).plan.expiresAt, expiry);
  const restarted = photos(store.saved(), start + 40 * DAY);
  await restarted.api.loadGuidePhotos();
  assert.equal(restarted.api.useGuidePhotos().plan.expiresAt, expiry);
  assert.equal(restarted.deleted.length, 0);
  const expired = photos(store.saved(), expiry);
  await expired.api.loadGuidePhotos();
  assert.equal(expired.api.useGuidePhotos().plan, undefined);
  assert.equal(expired.deleted.length, 1);
});

test('GET result updates the saved photo expiry and keeps document mapping', async () => {
  const store = photos();
  await store.api.keepGuidePhotos('plan', ['file:///input'], [{ id: 'doc', pages: [0] }]);
  await store.api.syncGuidePhotoRetention({ document_id: 'plan', retention });
  const entry = JSON.parse(store.saved()!).plan;
  assert.equal(entry.expiresAt, expiry);
  assert.equal(entry.savedAt, start);
  assert.deepEqual(entry.documents, [{ id: 'doc', pages: [0] }]);
});

test('recovered operation expiry is stored without needing a result GET', async () => {
  const store = photos();
  await store.api.keepGuidePhotos('plan', ['file:///input'], undefined, retention.expires_at);
  assert.equal(JSON.parse(store.saved()!).plan.expiresAt, expiry);
});
