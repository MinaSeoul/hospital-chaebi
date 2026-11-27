import { useEffect, useMemo, useSyncExternalStore } from 'react';

import type { VisitPlan } from '../../types/visitPlan';
import { applyDateEdits } from '../plan/planEdits';
import { loadPlan, useDateEdits } from '../plan/planStore';
import { formatDate, formatTime, toPlanView } from '../plan/viewModel';
import { dateLabel } from './dateUtils';
import { scheduleCategory } from '../plan/scheduleCategory';
import { useScheduleStore } from './scheduleStore';

/** 홈·캘린더에 보여 주는 일정 한 건. 안내문에서 온 일정과 직접 입력한 일정을 같은 모양으로 다룬다. */
export interface ScheduleItem {
  key: string;
  kind: 'document' | 'manual';
  planId: string | null;
  eventId: string | null;
  manualId: string | null;
  /** "YYYY-MM-DD". 날짜를 알 수 없으면 null */
  dateKey: string | null;
  dateText: string | null;
  timeText: string | null;
  title: string;
  place: string | null;
  hospital: string | null;
  sourceLabel: '안내문' | '직접 입력';
  /** 달력 칸에 쓰는 두 글자 종류 (진료·검사·입원·퇴원·수술·치료·일정) */
  kindLabel: string;
  /** 꼭 지켜야 하는 준비사항 한 가지 (홈 카드에 강조). 없으면 null */
  important: string | null;
  /** 안내문에서 확인이 필요한 항목 수 */
  reviewCount: number;
  sortKey: string;
}

/* 안내문 결과는 한 번만 불러와 두고 재사용한다. 불러오지 못한 결과는 'error'로 표시해 목록에서 뺀다.
   (기기에 보관된 결과는 서버 없이 바로 읽는다. 날짜 확인은 화면을 만들 때 덧씌운다.) */
const planCache = new Map<string, VisitPlan | 'error'>();
const inflight = new Set<string>();
let version = 0;
const listeners = new Set<() => void>();

function subscribe(listener: () => void) {
  listeners.add(listener);
  return () => listeners.delete(listener);
}

function ensurePlan(planId: string) {
  if (planCache.has(planId) || inflight.has(planId)) return;
  inflight.add(planId);
  loadPlan(planId)
    .then((plan) => planCache.set(planId, plan))
    .catch(() => planCache.set(planId, 'error'))
    .finally(() => {
      inflight.delete(planId);
      version += 1;
      listeners.forEach((l) => l());
    });
}

export function useSchedules() {
  const store = useScheduleStore();
  const cacheVersion = useSyncExternalStore(subscribe, () => version, () => version);
  const edits = useDateEdits();

  useEffect(() => {
    store.archiveIds.forEach(ensurePlan);
  }, [store.archiveIds]);

  const items = useMemo<ScheduleItem[]>(() => {
    const out: ScheduleItem[] = [];

    for (const planId of store.planIds) {
      const raw = planCache.get(planId);
      if (!raw || raw === 'error') continue;
      const view = toPlanView(applyDateEdits(raw, edits));
      for (const e of view.events) {
        if (store.selections[planId] && !store.selections[planId].includes(e.id)) continue;
        if (store.mergedEvents.some(m => m.planId === planId && m.eventId === e.id)) continue;
        out.push({
          key: `d:${planId}:${e.id}`,
          kind: 'document',
          planId,
          eventId: e.id,
          manualId: null,
          dateKey: e.dateKey,
          dateText: e.dateText,
          timeText: formatTime(e.startTime) ?? e.times.find((t) => t.text)?.text ?? null,
          title: e.title,
          place: e.details.find((d) => d.label === '장소')?.text ?? null,
          hospital: view.hospital,
          sourceLabel: '안내문',
          kindLabel: scheduleCategory(e.title, e.kindLabel),
          important: e.instructions.find((i) => i.important)?.text ?? null,
          reviewCount: e.reviewCount,
          sortKey: `${e.dateKey ?? '9999-99-99'} ${e.startTime ?? '99:99'}`,
        });
      }
    }

    for (const m of store.manual) {
      out.push({
        key: `m:${m.id}`,
        kind: 'manual',
        planId: null,
        eventId: null,
        manualId: m.id,
        dateKey: m.dateKey,
        dateText: formatDate(m.dateKey)?.dateText ?? dateLabel(m.dateKey),
        timeText: formatTime(m.time),
        title: m.title,
        place: m.place,
        hospital: null,
        sourceLabel: '직접 입력',
        kindLabel: scheduleCategory(m.title),
        important: null,
        reviewCount: 0,
        sortKey: `${m.dateKey} ${m.time ?? '99:99'}`,
      });
    }

    return out.sort((a, b) => a.sortKey.localeCompare(b.sortKey));
    // cacheVersion: 안내문 결과를 새로 불러오면 목록을 다시 만든다.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [store.planIds, store.mergedEvents, store.selections, store.manual, cacheVersion, edits]);

  const pendingGuides = store.archiveIds.filter(id => {
    const plan = planCache.get(id);
    return plan && plan !== 'error' && !store.guideLinks[id] && toPlanView(plan).unlinkedInstructions.length > 0;
  });
  return { items, pendingGuides, hydrated: store.hydrated, loading: inflight.size > 0 };
}
