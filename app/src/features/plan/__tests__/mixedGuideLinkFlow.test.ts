import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import test from 'node:test';
import { runInNewContext } from 'node:vm';
import * as ts from 'typescript';
import * as preparationLinks from '../preparationLinks';
import * as eventDisplay from '../eventDisplay';
import * as dayGroups from '../dayGroups';
import * as viewModel from '../viewModel';
import * as dateUtils from '../../schedule/dateUtils';

type Element = { type: any; props: Record<string, any> };
function elements(value: any): Element[] {
  if (!value || typeof value !== 'object') return [];
  return [value.type ? [value] : [], ...Object.values(value.props ?? value).map(elements)].flat();
}

// Run the real screen branches and button handlers with local schedule/link state.
// Native rendering and the AI response are simulated; this is not an OCR accuracy test.
function harness() {
  const plan = JSON.parse(readFileSync(resolve('../schema/examples/EX_NORMAL_001_v1_final_evidence_review.json'), 'utf8'));
  const view = viewModel.toPlanView(plan);
  const template = view.events[0];
  const rows = [
    ['function', '갑상선 기능검사', '2026-12-21', '11:15', '검사'],
    ['followup', '갑상선글로불린 검사', '2026-12-23', '12:30', '검사'],
    ['calcium', '혈청 칼슘 및 부갑상선호르몬 검사', '2026-12-28', null, '검사'],
    ['clinic', '갑상선내분비외과 진료', '2027-01-07', '14:50', '다음 진료'],
  ];
  view.events = rows.map(([id, title, dateKey, startTime, kindLabel]) => ({ ...template,
    id: id!, title: title!, dateKey, startTime, kindLabel: kindLabel!, instructions: [],
    dateReview: { needsReview: false, kind: null, label: null, message: null },
  }));
  const guide = viewModel.toPlanView(JSON.parse(readFileSync(resolve('../schema/examples/EX_PREPARATION_GUIDE_001_v1.json'), 'utf8'))).linkableInstructions[0];
  view.linkableInstructions = ['수술 후 병실 도착 4시간 후에는 수면을 취하셔도 됩니다.',
    '수술 다음날부터 제공된 목운동 설명서대로 운동하시면 됩니다.',
    '오전 7–8시, 오후 4–5시에는 회진이 있을 수 있습니다. 자리에 계셔주시길 바랍니다. (회진시간은 상황에 따라 변동 가능성 있습니다.)'].map((text, index) => ({
    ...guide, id: `care-${index}`, text, category: 'care', originalTargetKeys: [],
  }));
  view.unlinkedInstructions = view.linkableInstructions;
  const surgery = preparationLinks.candidate({ key: 'd:preop:surgery', title: '갑상선 절제술', exam_name: '갑상선 절제술',
    hospital: view.hospital, category: 'surgery', date: '2026-12-04', time: '11:00', confirmed: true });
  const candidates = [surgery, ...preparationLinks.eventCandidates(view)];
  const links: Record<string, preparationLinks.InstructionLink> = {};
  const result: preparationLinks.LinkResult = { plan_id: view.planId, fingerprint: 'mixed-demo',
    decisions: view.linkableInstructions.map(i => ({ instruction_id: i.id, status: 'confirm',
      reason: 'confirm_other_schedule', event_category: 'surgery', ranked_keys: [surgery.key],
      source_ids: ['postop'], care_phase: 'after',
      candidate_keys: [surgery.key], target_key: null, target_revision: null, evidence_ids: [] })) };
  const comparison = { status: 'idle', candidates, links, result, canRetry: true, incomplete: false, retry: () => {} };
  const schedules = { hydrated: true, planIds: [] as string[], selections: {} as Record<string, string[]>,
    guideLinks: {}, mergedEvents: [] };
  const navigation: any[] = [];
  const router = { push: (path: unknown) => navigation.push(path), navigate: () => {}, dismissAll: () => {} };
  const jsx = (type: unknown, props: Element['props']) => ({ type, props });
  const mocks: Record<string, any> = {
    'react/jsx-runtime': { jsx, jsxs: jsx, Fragment: 'Fragment' },
    'react-native': { View: 'View', StyleSheet: { create: (x: unknown) => x } },
    'expo-router': { router, useRouter: () => router, useLocalSearchParams: () => ({ planId: view.planId }), Stack: { Screen: 'StackScreen' } },
    theme: { spacing: {}, colors: {}, radius: {}, typo: {} },
    usePlanView: { usePlanView: () => ({ status: 'ready', view, plan }) },
    checklistStore: { useChecklist: () => ({ isDone: () => false, toggleDone: () => {} }) },
    useSchedules: { useSchedules: () => ({ items: [] }) },
    sameSchedule: { sameScheduleCandidate: () => null },
    scheduleStore: { useScheduleStore: () => schedules, savePlanSelection: (id: string, ids: string[]) => {
      schedules.planIds.push(id); schedules.selections[id] = ids;
    } },
    useAutomaticPreparationLinks: { useAutomaticPreparationLinks: () => comparison },
    preparationLinkStore: { chooseInstructionGroup: async (_plan: string, ids: string[], targets: preparationLinks.LinkCandidate[]) => {
      for (const id of ids) links[id] = { mode: 'manual', targets: targets.map(c => ({ key: c.key, revision: c.revision })) };
    }, chooseInstructionTargets: async (_plan: string, id: string, targets: preparationLinks.LinkCandidate[]) => {
      links[id] = { mode: 'manual', targets: targets.map(c => ({ key: c.key, revision: c.revision })) };
    } },
    preparationLinks, eventDisplay, dayGroups, viewModel, dateUtils,
    scheduleCategory: { LINK_CATEGORY_LABEL: {} },
    tidyText: { stripListMarks: (text: string) => text },
    useGuideLayout: { useGuideGroups: (items: viewModel.InstructionView[]) => [{ key: 'care', title: '수술 후 안내',
      items: items.map(item => ({ item })) }] },
    conditionText: { instructionPresentation: (text: string, condition: string | null) => ({ text, condition }) },
  };
  function load(path: string, name = 'default') {
    const hooks: any[] = [];
    let cursor = 0;
    const react = { useEffect: () => {}, useState: (initial: any) => {
      const index = cursor++;
      if (!(index in hooks)) hooks[index] = initial;
      return [hooks[index], (next: any) => { hooks[index] = typeof next === 'function' ? next(hooks[index]) : next; }];
    } };
    const compiled = ts.transpileModule(readFileSync(resolve(path), 'utf8'), {
      compilerOptions: { module: ts.ModuleKind.CommonJS, jsx: ts.JsxEmit.ReactJSX, target: ts.ScriptTarget.ES2022 },
    }).outputText;
    const exports: Record<string, any> = {};
    runInNewContext(compiled, { exports, require: (id: string) => id === 'react' ? react :
      mocks[id] ?? mocks[id.split('/').pop()!] ?? new Proxy({}, { get: (_, key) => key }) });
    return (props = {}) => { cursor = 0; return elements(exports[name](props)); };
  }
  const screen = load('src/app/result/[planId]/index.tsx');
  const automatic = load('src/features/plan/AutomaticPreparationLinks.tsx', 'AutomaticPreparationLinks');
  const detail = load('src/features/plan/PendingEventGuides.tsx', 'PendingEventGuides');
  return { view, surgery, comparison, links, schedules, navigation, screen, automatic, detail };
}

test('confirming only the postoperative guide comes before saving four new visits and then disappears', async () => {
  const h = harness();
  const before = h.screen();
  const entry = before.find(e => e.type === 'AutomaticPreparationLinks');
  assert.ok(entry);
  assert.equal(before.some(e => e.type === 'ReviewDayGroup' || e.props.label === '일정 4개 저장하기'), false);
  const question = h.automatic(entry.props);
  assert.ok(question.some(e => typeof e.props.children === 'string' && e.props.children.includes('수술 후 안내를 기존') && e.props.children.includes('갑상선 절제술 일정에 연결할까요?')));
  assert.ok(question.some(e => typeof e.props.children === 'string' && e.props.children.includes('회진시간은 상황에 따라')));
  await question.find(e => e.type === 'Button' && e.props.label === '네, 맞아요')!.props.onPress();
  await new Promise<void>(resolve => setImmediate(resolve));
  assert.deepEqual(Object.keys(h.links).sort(), ['care-0', 'care-1', 'care-2']);
  assert.ok(Object.values(h.links).every(link => preparationLinks.linkTargets(link)[0].key === h.surgery.key));
  assert.equal(h.schedules.planIds.length, 0, 'confirming the guide must not save appointments');
  assert.equal(h.automatic(entry.props).length, 0, 'no completed question, count banner or change button remains');
  const review = h.screen();
  assert.equal(review.some(e => e.type === 'AutomaticPreparationLinks'), false);
  assert.equal(review.filter(e => e.type === 'ReviewDayGroup').length, 4);
  review.find(e => e.type === 'Button' && e.props.label === '일정 4개 저장하기')!.props.onPress();
  assert.equal(h.schedules.selections[h.view.planId].length, 4);
  assert.equal(h.view.events.length, 4);
  assert.equal(h.automatic(h.screen().find(e => e.type === 'AutomaticPreparationLinks')!.props).length, 0);
});

test('a different document is not included in the surgery confirmation even when it suggests the same target', async () => {
  const h = harness();
  h.comparison.result.decisions[2].source_ids = ['other-document'];
  const question = h.automatic({ view: h.view, questionOnly: true });
  await question.find(e => e.props.label === '네, 맞아요')!.props.onPress();
  await new Promise<void>(resolve => setImmediate(resolve));
  assert.deepEqual(Object.keys(h.links).sort(), ['care-0', 'care-1']);
  assert.ok(h.screen().some(e => e.type === 'AutomaticPreparationLinks'), 'remaining document gets its own question');
});

test('comparison failure or deferring a question never prevents saving new visits', () => {
  const h = harness();
  h.comparison.status = 'error';
  const entry = h.screen().find(e => e.type === 'AutomaticPreparationLinks')!;
  assert.ok(h.automatic(entry.props).some(e => e.props.label === '자동 연결 다시 시도'));
  h.screen().find(e => e.props.label === '나중에 연결하고 일정 확인')!.props.onPress();
  assert.ok(h.screen().some(e => e.props.label === '일정 4개 저장하기'));
  assert.equal(Object.keys(h.links).length, 0);
});

test('a guide-only upload still opens the existing confirmation without saving a new visit', () => {
  const h = harness(); h.view.events = [];
  assert.ok(h.screen().some(e => e.type === 'AutomaticPreparationLinks'));
});

test('already connected mixed results stay quiet; comparison loading and errors remain visible', () => {
  const h = harness();
  for (const item of h.view.linkableInstructions) h.links[item.id] = { mode: 'manual', targets: [{ key: h.surgery.key, revision: h.surgery.revision }] };
  assert.equal(h.automatic({ view: h.view, pendingOnly: true }).length, 0);
  delete h.links['care-0'];
  h.comparison.status = 'loading';
  assert.ok(h.automatic({ view: h.view, pendingOnly: true }).some(e => e.props.message?.includes('비교하고 있어요')));
  h.comparison.status = 'error';
  assert.ok(h.automatic({ view: h.view, pendingOnly: true }).some(e => e.props.label === '자동 연결 다시 시도'));
});

test('postoperative guides suggested for surgery do not offer a direct link to the new clinic', () => {
  const h = harness();
  const detail = h.detail({ view: h.view, eventId: 'clinic' });
  assert.equal(detail.filter(e => e.props.label === '이 일정에 연결하기').length, 0);
  const open = detail.find(e => e.props.label === '준비 안내 연결하기');
  assert.ok(open);
  open.props.onPress();
  assert.equal(h.navigation[0].pathname, '/guide-link');
  assert.equal(h.navigation[0].params.planId, h.view.planId);
});

test('unresolved guides retain manual linking and hide after the user connects them', async () => {
  const h = harness();
  h.comparison.result.decisions.forEach(d => { d.ranked_keys = []; });
  const detail = h.detail({ view: h.view, eventId: 'clinic' });
  const buttons = detail.filter(e => e.props.label === '이 일정에 연결하기');
  assert.equal(buttons.length, 3);
  await buttons[0].props.onPress();
  // The native handler starts an async store action; allow it to settle before the next render.
  await Promise.resolve();
  assert.equal(h.detail({ view: h.view, eventId: 'clinic' }).filter(e => e.props.label === '이 일정에 연결하기').length, 2);
});

test('the real link store applies a confirmed group in one update and preserves other choices', async () => {
  const h = harness();
  const previous = { hydrated: true, results: {}, links: {
    [h.view.planId]: { unrelated: { mode: 'manual', targets: [{ key: 'm:other', revision: null }] } },
    anotherPlan: { old: { mode: 'manual', targets: [] } },
  } };
  const writes: any[] = [], updates: any[] = [];
  let snapshot = () => previous;
  const exports: Record<string, any> = {};
  const compiled = ts.transpileModule(readFileSync(resolve('src/features/plan/preparationLinkStore.ts'), 'utf8'), {
    compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2022 },
  }).outputText;
  runInNewContext(compiled, { exports, require: (id: string) => {
    if (id === 'react') return { useSyncExternalStore: (subscribe: any, get: any) => {
      snapshot = get; subscribe(() => updates.push(get())); return get();
    } };
    if (id.endsWith('/storage')) return { readStored: async () => JSON.stringify(previous),
      writeStored: async (value: string) => { writes.push(JSON.parse(value)); } };
    return preparationLinks;
  } });
  await new Promise<void>(resolve => setImmediate(resolve));
  exports.usePreparationLinks();
  await exports.chooseInstructionGroup(h.view.planId, ['care-0', 'care-1', 'care-2'], [h.surgery]);
  assert.equal(updates.length, 1, 'observers must not see a half-connected guide');
  assert.equal(Object.keys(snapshot().links[h.view.planId]).length, 4);
  assert.deepEqual(JSON.parse(JSON.stringify(snapshot().links.anotherPlan)), previous.links.anotherPlan);
  assert.deepEqual(JSON.parse(JSON.stringify(snapshot().links[h.view.planId].unrelated)), previous.links[h.view.planId].unrelated);
  await exports.acceptLinkResult('later-comparison', h.comparison.result, h.comparison.candidates);
  await new Promise<void>(resolve => setImmediate(resolve));
  const stored = writes.at(-1).links[h.view.planId];
  for (const id of ['care-0', 'care-1', 'care-2']) {
    assert.equal(stored[id].mode, 'manual');
    assert.equal(stored[id].targets[0].key, h.surgery.key);
  }
});
