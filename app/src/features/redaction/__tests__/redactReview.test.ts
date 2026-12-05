import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { beforeEach, test } from 'node:test';
import { runInNewContext } from 'node:vm';
import * as ts from 'typescript';
import * as session from '../sessionStore';

type Element = { type: any; props: Record<string, any> };
function elements(value: any): Element[] {
  if (!value || typeof value !== 'object') return [];
  return [value.type ? [value] : [], ...Object.values(value.props ?? value).map(elements)].flat();
}

// Exercise the actual screen buttons with the real session store; native image
// loading is simulated, and no camera, filesystem capture or upload is performed.
function screenHarness() {
  const hooks: any[] = [];
  let cursor = 0;
  const jsx = (type: unknown, props: Element['props']) => ({ type, props });
  const mocks: Record<string, unknown> = {
    'react': {
      useEffect: () => {}, useLayoutEffect: () => {}, useCallback: (fn: unknown) => fn,
      useRef: (current: unknown) => hooks[cursor++] ??= { current },
      useState: (initial: unknown) => {
        const index = cursor++;
        if (!(index in hooks)) hooks[index] = initial;
        return [hooks[index], (next: any) => { hooks[index] = typeof next === 'function' ? next(hooks[index]) : next; }];
      },
    },
    'react/jsx-runtime': { jsx, jsxs: jsx, Fragment: 'Fragment' },
    'react-native': { View: 'View', StyleSheet: { create: (styles: unknown) => styles }, useWindowDimensions: () => ({ width: 390 }) },
    'expo-router': { Stack: { Screen: 'StackScreen' }, useFocusEffect: () => {} },
    '../features/redaction/imageSession': { ...session, useImageSession: session.getImageSession },
    '../components/Screen': { Screen: 'Screen' },
    '../components/Button': { Button: 'Button' },
    '../theme': { colors: {}, fontSize: {}, radius: {}, spacing: { md: 16, sm: 12 }, contentMaxWidth: 600, typo: {} },
  };
  const compiled = ts.transpileModule(readFileSync(resolve('src/app/redact.tsx'), 'utf8'), {
    compilerOptions: { module: ts.ModuleKind.CommonJS, jsx: ts.JsxEmit.ReactJSX, target: ts.ScriptTarget.ES2022 },
  }).outputText;
  const exports: { default?: () => Element } = {};
  runInNewContext(compiled, { exports, require: (name: string) => mocks[name] ?? {} });
  const render = () => { cursor = 0; return elements(exports.default!()); };
  return {
    buttons: (label: string) => render().filter(item => item.type === 'Button' && item.props.label === label),
    loadImages: () => render().filter(item => item.type?.name === 'CaptureSourceImage').forEach(item => {
      item.props.onReadyChange(item.props.pageId, item.props.uri, true);
    }),
  };
}

beforeEach(session.clearImageSession);
function preparePage(ocrStatus: 'succeeded' | 'empty' | 'failed', barcodeFailed = false) {
  session.addImages([{ uri: `file:///source-${session.getImageSession().pages.length}.jpg`, width: 600, height: 800 }]);
  const [page] = session.claimPendingOcr();
  session.finishPageOcr(page.id, ocrStatus === 'succeeded'
    ? { status: 'succeeded', lines: [] }
    : ocrStatus === 'failed' ? { status: 'failed', error: 'recognition' } : { status: 'empty' });
  session.claimPendingBarcodes();
  session.finishPageBarcodes(page.id, barcodeFailed ? { status: 'failed', error: 'module' } : { status: 'succeeded', masks: [] });
  return page.id;
}

test('an instruction page with no masks can proceed after successful detection', () => {
  preparePage('succeeded');
  const screen = screenHarness();
  screen.loadImages();
  assert.equal(screen.buttons('다음')[0].props.disabled, false);
  assert.equal(screen.buttons('가릴 개인정보가 없어요').length, 0);
});

for (const scenario of ['empty', 'failed', 'barcode'] as const) {
  test(`${scenario}: a page without private information can be confirmed without drawing a mask`, () => {
    const id = preparePage(scenario === 'barcode' ? 'succeeded' : scenario, scenario === 'barcode');
    const screen = screenHarness();
    assert.equal(screen.buttons('가릴 개인정보가 없어요')[0].props.disabled, true);
    screen.loadImages();
    assert.equal(screen.buttons('다음')[0].props.disabled, true);
    const confirm = screen.buttons('가릴 개인정보가 없어요')[0];
    assert.equal(confirm.props.disabled, false);
    confirm.props.onPress();
    assert.equal(screen.buttons('다음')[0].props.disabled, false);
    assert.equal(screen.buttons('가릴 개인정보가 없어요').length, 0);
    assert.deepEqual(session.getImageSession().pages[0].masks, []);
    assert.throws(() => session.getRedactedFiles(session.getImageSession().pages));
    assert.equal(session.setPagePreview(id, 'file:///preview.jpg', 0), true);
    assert.deepEqual(session.getRedactedFiles(session.getImageSession().pages), ['file:///preview.jpg']);
    session.setPageMasks(id, []);
    assert.equal(screen.buttons('다음')[0].props.disabled, true);
    assert.throws(() => session.getRedactedFiles(session.getImageSession().pages));
  });
}

test('mixed pages preserve masks and require confirmation for each unreadable instruction page', () => {
  const maskedId = preparePage('succeeded');
  const masks = [{ id: 'name', x: .1, y: .1, width: .2, height: .1, source: 'automatic' as const }];
  session.setPageMasks(maskedId, masks);
  preparePage('empty'); preparePage('failed');
  const screen = screenHarness();
  screen.loadImages();
  assert.equal(screen.buttons('가릴 개인정보가 없어요').length, 2);
  screen.buttons('가릴 개인정보가 없어요')[0].props.onPress();
  assert.equal(screen.buttons('다음')[0].props.disabled, true);
  screen.buttons('가릴 개인정보가 없어요')[0].props.onPress();
  assert.equal(screen.buttons('다음')[0].props.disabled, false);
  assert.deepEqual(session.getImageSession().pages[0].masks, masks);
});
