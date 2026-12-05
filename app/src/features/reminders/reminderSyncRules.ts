import type { DraftResult, PhoneEventDraft } from '../calendar/phoneEventDraft';
import type { OffsetId } from './reminderPlan';

/**
 * 저장한 일정에 설정 탭에서 정한 시점으로 알림을 자동으로 맞춘다. 이 파일은 “맞출지, 이미 맞췄는지”만 정하는 순수 계산이다.
 */
export interface SyncTarget {
  /** 일정 키: 안내문 일정 "d:<결과 id>:<일정 id>", 직접 입력 일정 "m:<일정 id>" */
  key: string;
  result: DraftResult;
  /** 알림을 누르면 열 화면 경로 */
  route: string;
}

/**
 * 알림을 만들어야 하는 일정인지.
 * 날짜를 모르거나 날짜·시간이 확인 필요인 일정은 확인을 마칠 때까지 만들지 않고(틀린 시각으로 울리지 않게), 사용자가 끈 일정과 알림 시점을 하나도 고르지 않은 경우도 만들지 않는다.
 */
export function reminderWanted(result: DraftResult, muted: boolean, offsets: readonly OffsetId[]): result is Extract<DraftResult, { ok: true }> {
  return !muted && offsets.length > 0 && result.ok && !result.needsReview;
}

/** 알림 글과 시각에 쓰이는 값이 바뀌면 달라지는 표식. 같으면 이미 맞춘 것이라 다시 만들지 않는다. */
export function reminderSignature(draft: PhoneEventDraft, offsets: readonly OffsetId[]): string {
  return JSON.stringify([draft.dateKey, draft.startTime, draft.title, draft.location, [...offsets]]);
}
