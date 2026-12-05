import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { test } from 'node:test';
import { runInNewContext } from 'node:vm';
import * as ts from 'typescript';
import * as credentials from '../deviceTokenCore';
import * as images from '../documentImages';
import * as errors from '../planErrors';
import * as recovery from '../requestRecovery';
import * as timeout from '../../utils/withTimeout';
import * as evidenceImage from '../../features/plan/evidenceImage';
import { loadEvidencePhoto, localEvidencePhoto } from '../../features/plan/evidencePhotos';

const doc = '11111111-1111-4111-8111-111111111111';
const token = 'a'.repeat(64);
const context: credentials.DeviceRequestContext = { mode: 'device', credentialId: 'b'.repeat(32) };
const credential: credentials.DeviceCredential = { version: 1, token, id: context.credentialId };
const jpeg = new Uint8Array([255, 216, 255, 224, 0, 1]);

function client(fetcher: typeof fetch, get = async () => credential) {
  const mocks: Record<string, unknown> = {
    'expo-file-system': { File: class extends Blob { constructor(_: string) { super([jpeg]); } } },
    'expo/fetch': { fetch: fetcher }, 'react-native': { Platform: { OS: 'android' } },
    '../utils/withTimeout': timeout, '../mocks': {}, './planErrors': errors, './requestRecovery': recovery,
    '../features/plan/evidenceImage': evidenceImage, './documentImages': images,
    './deviceTokenCore': credentials,
    './deviceToken': {
      deviceRequestHeaders: (auth?: credentials.DeviceRequestContext) => credentials.credentialHeaders(auth, get, true),
      newDeviceRequestContext: async () => context,
    },
  };
  const compiled = ts.transpileModule(readFileSync(resolve('src/api/plans.ts'), 'utf8'), {
    compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2022 },
  }).outputText;
  const exports: Record<string, (...args: any[]) => any> = {};
  runInNewContext(compiled, { exports, require: (name: string) => {
    assert.ok(name in mocks, `Unexpected dependency: ${name}`); return mocks[name];
  }, process: { env: { EXPO_PUBLIC_API_BASE_URL: 'https://example.invalid', EXPO_PUBLIC_API_KEY: 'synthetic-api-key' } },
  AbortController, FormData, Blob, setTimeout, clearTimeout });
  return exports;
}

test('image requests use the same device headers as OCR, recovery and linking', async () => {
  const paths: string[] = [];
  const api = client(async (url, options) => {
    const headers = new Headers(options?.headers);
    assert.equal(headers.get('X-API-Key'), 'synthetic-api-key');
    assert.equal(headers.get('X-Device-Token'), token);
    const path = new URL(String(url)).pathname;
    paths.push(path);
    return path.endsWith('/image')
      ? new Response(jpeg, { headers: { 'Content-Type': 'image/jpeg' } })
      : Response.json({ document_id: doc });
  });
  await api.sendDocumentResult([{ uri: 'file:///redacted.jpg', name: 'one.jpg', type: 'image/jpeg' }], undefined, context);
  await api.getOperation('operation', context);
  await api.getDocumentOcr(doc, context);
  await api.createPlanFromDocuments([doc], context);
  await api.getPlan(doc, context);
  await api.comparePreparationLinks(doc, [], '2026-12-01');
  assert.equal(await api.getDocumentImage(doc, 2, undefined, context), `data:image/jpeg;base64,${Buffer.from(jpeg).toString('base64')}`);
  assert.equal(paths.length, 7);
  assert.equal(paths.at(-1), `/api/documents/${doc}/pages/2/image`);
});

test('legacy recovery stays tokenless and missing credentials never fall back to anonymous', async () => {
  let calls = 0;
  const api = client(async (_, options) => {
    calls++;
    assert.equal(new Headers(options?.headers).has('X-Device-Token'), false);
    return Response.json({ document_id: doc });
  });
  await api.getOperation('legacy-operation', { mode: 'legacy' });
  await api.getDocumentOcr(doc, { mode: 'legacy' });
  assert.equal(calls, 2);
  const unavailable = client(async () => { throw new Error('Unexpected fetch'); }, async () => {
    throw new credentials.DeviceTokenError('device_token_unavailable');
  });
  await assert.rejects(unavailable.getDocumentImage(doc, 1), { code: 'device_token_unavailable' });
  await assert.rejects(unavailable.getDocumentOcr(doc, context), { code: 'device_token_unavailable' });
  const other = client(async () => { throw new Error('Unexpected fetch'); }, async () => ({ ...credential, id: 'c'.repeat(32) }));
  await assert.rejects(other.getDocumentImage(doc, 1, undefined, context), { code: 'device_token_lost' });
  assert.equal(images.documentImageMessage(new credentials.DeviceTokenError('device_token_lost')).retryable, false);
});

test('plan creation passes server retention to photo storage without another request', async () => {
  const retention = { policy: 'event_date_30d_v1', basis: 'event_date', anchor_date: '2027-01-10', expires_at: '2027-02-09T15:00:00+00:00' };
  let calls = 0;
  const api = client(async () => { calls++; return Response.json({ document_id: doc, retention }); });
  let received: unknown;
  assert.equal(await api.createPlanFromDocuments([doc], context, (value: unknown) => { received = value; }), doc);
  assert.deepEqual(received, retention);
  assert.equal(calls, 1);
});

test('local photos need no credential or network; missing files use the matching authenticated page', async () => {
  let credentialReads = 0;
  const paths: string[] = [];
  const api = client(async url => {
    paths.push(String(url));
    return new Response(jpeg, { headers: { 'Content-Type': 'image/jpeg' } });
  }, async () => { credentialReads++; return credential; });
  const image = { sourceDocumentId: doc, sourcePage: 2, planPage: 3, maskedImageId: `${doc}_p02`, bbox: null };
  const entry = { savedAt: Date.now(), files: ['file:///one.jpg', 'file:///two.jpg'], documents: [{ id: doc, pages: [0, 1] }] };
  const localUri = localEvidencePhoto(image, entry);
  const deps = { exists: async () => true, remote: api.getDocumentImage };
  assert.equal((await loadEvidencePhoto(image, localUri, deps, new AbortController().signal)).source, 'local');
  assert.equal(credentialReads, 0);
  assert.equal(paths.length, 0);
  assert.equal((await loadEvidencePhoto(image, localUri, { ...deps, exists: async () => false }, new AbortController().signal)).source, 'server');
  assert.equal(credentialReads, 1);
  assert.ok(paths[0].endsWith(`/api/documents/${doc}/pages/2/image`));
});

test('closing the photo while credentials load prevents the network request', async () => {
  const controller = new AbortController();
  const api = client(async () => { throw new Error('Unexpected fetch'); }, async () => {
    controller.abort(); return credential;
  });
  await assert.rejects(api.getDocumentImage(doc, 1, controller.signal), { code: 'cancelled' });
});
