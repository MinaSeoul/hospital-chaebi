import { useCallback, useEffect, useMemo, useSyncExternalStore } from 'react';
import { AppState, Platform } from 'react-native';
import { RetryCache } from '../../utils/retryCache';

import type { VisitPlan } from '../../types/visitPlan';
import { loadPlan, useDateEdits } from '../plan/planStore';
import { formatDate, formatTime, toPlanView } from '../plan/viewModel';
import { dateLabel } from './dateUtils';
import { scheduleCategory } from '../plan/scheduleCategory';
import { useScheduleStore } from './scheduleStore';
import { candidate, pendingPreparationInstructions, manualCandidate, visibleEventCandidates, withPreparationLinkReviews, type LinkCandidate } from '../plan/preparationLinks';
import { usePreparationLinks } from '../plan/preparationLinkStore';
import { candidateReadiness } from '../plan/candidateReadiness';
import { eventReviewKeys, eventTimeLabel } from '../plan/eventDisplay';
import { groupSchedules } from './groupSchedules';
import { draftFromEvent, draftFromManual, type DraftResult } from '../calendar/phoneEventDraft';

/** 홈·캘린더에 보여 주는 일정 한 건. 안내문에서 온 일정과 직접 입력한 일정을 같은 모양으로 다룬다. */
export interface ScheduleItem {
  key: string;
  displayGroupKey?: string | null;
  groupMembers?: ScheduleItem[];
  missingTimeLabel?: string;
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
  examName?: string | null;
  dateNeedsReview?: boolean;
  linkCandidate?: LinkCandidate;
  sourceLabel: '안내문' | '직접 입력';
  /** 달력 칸에 쓰는 두 글자 종류 (진료·검사·입원·퇴원·수술·치료·일정) */
  kindLabel: string;
  /** 꼭 지켜야 하는 준비사항 한 가지 (홈 카드에 강조). 없으면 null */
  important: string | null;
  /** 안내문에서 확인이 필요한 항목 수 */
  reviewCount: number;
  reviewKeys?: string[];
  /** 알림을 만들 때 쓰는 일정 초안과, 알림을 누르면 열 화면 경로 */
  reminder?: { result: DraftResult; route: string };
  sortKey: string;
}

const cache = new RetryCache<VisitPlan>(loadPlan);
const planCache = cache.values;

export function useSchedules() {
  const store = useScheduleStore();
  const preparationLinks = usePreparationLinks();
  const cacheVersion = useSyncExternalStore(cache.subscribe, cache.snapshot, cache.snapshot);
  const edits = useDateEdits();

  const idsKey = [...new Set([...store.archiveIds, ...store.planIds])].sort().join('\n');
  const retry = useCallback(async (manual = true) => {
    const ids = idsKey ? idsKey.split('\n') : [];
    await Promise.all(ids.map(id => cache.ensure(id, manual)));
  }, [idsKey]);
  useEffect(() => {
    void retry(false);
    const resume = () => { if (AppState.currentState === 'active') void retry(false); };
    const subscription = AppState.addEventListener('change', resume);
    const timer = setInterval(resume, 30_000);
    if (Platform.OS === 'web' && typeof window !== 'undefined') window.addEventListener('online', resume);
    return () => {
      subscription.remove(); clearInterval(timer);
      if (Platform.OS === 'web' && typeof window !== 'undefined') window.removeEventListener('online', resume);
    };
  }, [retry]);

  const items = useMemo<ScheduleItem[]>(() => {
    const out: ScheduleItem[] = [];
    const views = new Map(store.planIds.flatMap(id => {
      const raw = planCache.get(id);
      return raw && raw !== 'error' ? [[id, toPlanView(raw, edits)] as const] : [];
    }));
    const candidates = [...store.manual.map(manualCandidate), ...[...views.values()].flatMap(view =>
      visibleEventCandidates(view, store.selections[view.planId], store.mergedEvents))];
    for (const planId of store.planIds) {
      const original = views.get(planId);
      if (!original) continue;
      const view = withPreparationLinkReviews(original, preparationLinks.links[planId] ?? {}, candidates);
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
          examName: e.examName && !e.examName.review.needsReview ? e.examName.text : null,
          dateNeedsReview: e.dateReview.needsReview,
          linkCandidate: candidate({ key: `d:${planId}:${e.id}`, title: e.title, hospital: view.hospital,
            exam_name: e.examName?.text ?? null,
            department: e.details.find(d => d.label === '진료과')?.text ?? null,
            identity_confirmed: e.examName?.text ? !e.examName.review.needsReview
              : e.details.some(d => d.label === '진료과' && d.text && !d.review.needsReview),
            date: e.dateReview.needsReview ? null : e.dateKey,
            time: e.times.some(time => time.review.needsReview) ? null : e.startTime,
            confirmed: !!e.dateKey && !e.dateReview.needsReview && !!e.examName?.text &&
              !e.examName.review.needsReview }),
          sourceLabel: '안내문',
          kindLabel: scheduleCategory(e.title, e.kindLabel),
          displayGroupKey: e.displayGroupKey ? `${planId}:${e.displayGroupKey}` : null,
          missingTimeLabel: eventTimeLabel(e),
          important: e.instructions.find((i) => i.important)?.text ?? null,
          reviewCount: e.reviewCount + e.sharedReviewCount,
          reviewKeys: eventReviewKeys(e).map(key => `${planId}:${key}`),
          reminder: { result: draftFromEvent(e, view.hospital, view.contacts), route: `/result/${planId}/event/${e.id}` },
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
        hospital: m.hospital ?? null,
        linkCandidate: manualCandidate(m),
        sourceLabel: '직접 입력',
        kindLabel: scheduleCategory(m.title),
        important: null,
        reviewCount: 0,
        reminder: { result: draftFromManual(m), route: `/schedule/${m.id}` },
        sortKey: `${m.dateKey} ${m.time ?? '99:99'}`,
      });
    }

    return out.sort((a, b) => a.sortKey.localeCompare(b.sortKey));
    // cacheVersion: 안내문 결과를 새로 불러오면 목록을 다시 만든다.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [store.planIds, store.mergedEvents, store.selections, store.manual, preparationLinks.links, cacheVersion, edits]);

  const linkCandidates = items.flatMap(item => item.linkCandidate ? [item.linkCandidate] : []);
  const readiness = candidateReadiness(store.planIds, planCache);
  const linksReady = store.hydrated && preparationLinks.hydrated && !readiness.loading && !readiness.incomplete;
  const pendingGuides = linksReady ? store.archiveIds.filter(id => {
    const plan = planCache.get(id);
    return plan && plan !== 'error' && pendingPreparationInstructions(toPlanView(plan, edits),
      preparationLinks.links[id] ?? {}, linkCandidates, store.guideLinks[id]).length > 0;
  }) : [];
  return { items, displayItems: groupSchedules(items), pendingGuides, linksReady, hydrated: store.hydrated,
    retry, recoverable: store.planIds.some(id => cache.failures.get(id)?.retryable),
    loading: readiness.loading || store.planIds.some(id => cache.inflight.has(id)), incomplete: readiness.incomplete };
}
