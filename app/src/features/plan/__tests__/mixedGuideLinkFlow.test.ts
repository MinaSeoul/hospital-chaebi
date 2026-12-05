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
    '수술 다음날부터 제공된 목운동 설명서대로 운동하시면 됩니다.'].map((text, index) => ({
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
    preparationLinkStore: { chooseInstructionTargets: async (_plan: string, id: string, targets: preparationLinks.LinkCandidate[]) => {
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

test('saving the four new visits exposes the existing surgery question without opening each visit', async () => {
  const h = harness();
  assert.equal(h.screen().some(e => e.type === 'AutomaticPreparationLinks'), false);
  h.screen().find(e => e.type === 'Button' && e.props.label === '일정 4개 저장하기')!.props.onPress();
  const saved = h.screen();
  const entry = saved.find(e => e.type === 'AutomaticPreparationLinks');
  assert.ok(entry, 'mixed results must expose the guide confirmation after saving');
  assert.ok(saved.indexOf(entry) < saved.findIndex(e => e.type === 'DayGroup'));
  const question = h.automatic(entry.props);
  assert.ok(question.some(e => typeof e.props.children === 'string' && e.props.children.includes('갑상선 절제술’ 안내인가요?')));
  await question.find(e => e.type === 'Button' && e.props.label === '네, 맞아요')!.props.onPress();
  await new Promise<void>(resolve => setImmediate(resolve));
  assert.deepEqual(Object.keys(h.links).sort(), ['care-0', 'care-1']);
  assert.ok(Object.values(h.links).every(link => preparationLinks.linkTargets(link)[0].key === h.surgery.key));
  assert.equal(h.schedules.selections[h.view.planId].length, 4);
  assert.equal(h.view.events.length, 4);
  assert.ok(h.automatic(entry.props).some(e => e.type === 'Button' && e.props.label.includes('갑상선 절제술 보기')));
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
  assert.equal(buttons.length, 2);
  await buttons[0].props.onPress();
  // The native handler starts an async store action; allow it to settle before the next render.
  await Promise.resolve();
  assert.equal(h.detail({ view: h.view, eventId: 'clinic' }).filter(e => e.props.label === '이 일정에 연결하기').length, 1);
});
