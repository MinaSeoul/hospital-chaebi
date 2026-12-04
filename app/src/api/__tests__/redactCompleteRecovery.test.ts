import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { test } from 'node:test';
import { runInNewContext } from 'node:vm';
import * as ts from 'typescript';
import * as recovery from '../requestRecovery';

// Run the screen's real send handler with in-memory hooks and fake API responses.
// Native modules and Azure are not loaded by this regression test.
type Element = { type: unknown; props: Record<string, any> };
function findElement(value: any, type: string): Element | undefined {
  if (!value || typeof value !== 'object') return;
  if (value.type === type) return value;
  const children = Array.isArray(value) ? value : Object.values(value.props ?? {});
  for (const child of children) {
    const found = findElement(child, type);
    if (found) return found;
  }
}

test('504 calling followed by GET 410 shows expiry once and removes recovery', { timeout: 5_000 }, async () => {
  class PlanApiError extends Error {
    constructor(public code: string, message: string, public detail: unknown, public status: number) {
      super(message);
    }
  }
  const initial = new PlanApiError('analysis_in_progress', '처리 중이에요. 잠시만 기다려 주세요.',
    { operation_id: 'plan_one', state: 'calling', retryable: false }, 504);
  const expiredMessage = recovery.recoveryMessage('analysis_expired', 'expired')!;
  const expired = new PlanApiError('analysis_expired', expiredMessage,
    { operation_id: 'plan_one', state: 'expired', retryable: false }, 410);
  const states: any[] = [];
  const messages: string[] = [];
  const removed: string[] = [];
  let hook = 0;
  let postCalls = 0;
  let getCalls = 0;
  const deviceAuth = { mode: 'device', credentialId: 'a'.repeat(32) } as const;
  const requestAuth: unknown[] = [];
  let finish!: () => void;
  const finished = new Promise<void>(resolve => { finish = resolve; });
  const page = { id: 'page_one', previewUri: 'file:///redacted.jpg' };
  const jsx = (type: unknown, props: Element['props']): Element => ({ type, props });
  const mocks: Record<string, unknown> = {
    'react': {
      useEffect: () => {},
      useRef: (current: unknown) => ({ current }),
      useState: (initialValue: unknown) => {
        const index = hook++;
        if (!(index in states)) states[index] = initialValue;
        return [states[index], (value: any) => {
          states[index] = value;
          if (value?.message) messages.push(value.message);
          if (index === 0 && value === false) finish();
        }];
      },
    },
    'react/jsx-runtime': { jsx, jsxs: jsx, Fragment: 'Fragment' },
    'react-native': { StyleSheet: { create: (styles: unknown) => styles } },
    'expo-router': { router: {}, Stack: { Screen: 'StackScreen' } },
    '../api/plans': {
      PlanApiError, API_MOCK_MODE: false,
      prepareDeviceRequestContext: async () => deviceAuth,
      sendDocumentResult: async (_files: unknown, _type: unknown, auth: unknown) => {
        requestAuth.push(auth);
        return { document_id: 'doc_one', processing_status: 'completed' };
      },
      createPlanFromDocuments: async (_ids: unknown, auth: unknown) => {
        requestAuth.push(auth); postCalls++; throw initial;
      },
      getOperation: async (_id: unknown, auth: unknown) => {
        requestAuth.push(auth); getCalls++; throw expired;
      },
    },
    '../api/requestRecovery': {
      ...recovery,
      pollOperation: (startedAt: number, load: () => Promise<recovery.OperationStatus>, options: any) =>
        recovery.pollOperation(startedAt, load, { ...options, wait: async () => {} }),
    },
    '../api/deviceTokenCore': { isCredentialRecoveryError: () => false },
    '../api/recoveryStore': {
      saveRecoveryRecord: async () => {},
      removeRecoveryRecord: async (id: string) => { removed.push(id); },
    },
    '../features/redaction/imageSession': {
      useImageSession: () => ({ pages: [page] }), getImageSession: () => ({ pages: [page] }),
      getRedactedFiles: () => [page.previewUri], documentPageGroups: () => [[0]],
    },
    '../components/Screen': { Screen: 'Screen' },
    '../components/Button': { Button: 'Button' },
    '../components/Blocks': { StatusHero: 'StatusHero' },
    '../theme': { colors: {}, fontSize: {}, radius: {}, spacing: {}, typo: { small: {} } },
  };
  const source = readFileSync(resolve('src/app/redact-complete.tsx'), 'utf8');
  const compiled = ts.transpileModule(source, {
    compilerOptions: { module: ts.ModuleKind.CommonJS, jsx: ts.JsxEmit.ReactJSX, target: ts.ScriptTarget.ES2022 },
  }).outputText;
  const exports: { default?: () => Element } = {};
  runInNewContext(compiled, {
    exports, require: (name: string) => mocks[name] ?? {}, __DEV__: false, process,
  });
  const screen = exports.default!;
  const button = findElement(screen(), 'Button');
  assert.equal(button?.props.label, '일정 분석하기');
  button!.props.onPress();
  await finished;
  hook = 0;
  const failure = findElement(screen(), 'StatusHero');
  assert.equal(failure?.props.message, expiredMessage);
  assert.deepEqual(messages, [expiredMessage]);
  assert.equal(removed.length, 1);
  assert.equal(postCalls, 1);
  assert.equal(getCalls, 1);
  assert.deepEqual(requestAuth, [deviceAuth, deviceAuth, deviceAuth]);
});
