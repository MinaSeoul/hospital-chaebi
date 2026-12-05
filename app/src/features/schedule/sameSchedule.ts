import { linkCategory } from '../plan/scheduleCategory';

/** 새로 찾은 일정 중 비교에 쓰는 값 */
export interface NewSchedule {
  title: string;
  /** 일정 종류 코드나 화면용 이름(‘수술’, ‘검사’) */
  kind: string | null;
  dateKey: string | null;
  /** 화면용 시각 글자. 기존 일정의 timeText와 같은 형식 */
  timeText: string | null;
  hospital: string | null;
}

/** 저장해 둔 일정 중 비교에 쓰는 값 */
export interface SavedSchedule {
  key: string;
  planId: string | null;
  title: string;
  kindLabel: string;
  dateKey: string | null;
  timeText: string | null;
  hospital: string | null;
}

// 이름만으로는 어떤 일정인지 알 수 없는 낱말. 이것만 겹치면 같은 일정으로 보지 않는다.
const GENERIC = new Set(['수술', '시술', '검사', '진료', '외래', '예약', '일정', '병원', '방문', '입원', '퇴원',
  '안내', '재진', '초진', '상담', '전', '후', '다음']);

const compact = (text: string) => text.replace(/[\s·,()[\]/]+/g, '').toLowerCase();

function words(title: string) {
  return title.split(/[\s·,()[\]/]+/).map(w => w.toLowerCase()).filter(w => w.length >= 2 && !GENERIC.has(w));
}

/** ‘갑상선 수술’과 ‘갑상선 절제술’처럼 일정 이름에 같은 핵심 낱말이 들어 있는지 */
export function similarNames(a: string, b: string) {
  const [ca, cb] = [compact(a), compact(b)];
  return words(a).some(w => cb.includes(w)) || words(b).some(w => ca.includes(w));
}

const known = (value: string | null | undefined) => !!value && value.trim().length > 0;

/**
 * 새로 찾은 일정과 같은 예약으로 보이는 저장 일정을 하나 고른다. 자동으로 합치지 않고 사용자에게 묻는 데 쓴다.
 * 종류(진료·검사·수술·입원)가 다르거나, 날짜·시각·병원이 둘 다 있는데 다르면 후보가 아니다.
 * 이름은 글자가 완전히 같지 않아도 핵심 낱말이 겹치면 후보다. 날짜가 비어 있는 새 일정도 묻는다.
 */
export function sameScheduleCandidate<T extends SavedSchedule>(event: NewSchedule, saved: readonly T[], planId: string): T | null {
  const kind = linkCategory(event.title, event.kind);
  const scored = saved.flatMap(item => {
    if (item.planId === planId) return [];
    if (known(event.hospital) && known(item.hospital) && compact(event.hospital!) !== compact(item.hospital!)) return [];
    const other = linkCategory(item.title, item.kindLabel);
    if (kind !== 'unknown' && other !== 'unknown' && kind !== other) return [];
    if (event.dateKey && item.dateKey && event.dateKey !== item.dateKey) return [];
    if (event.timeText && item.timeText && event.timeText !== item.timeText) return [];
    if (!similarNames(event.title, item.title)) return [];
    const score = Number(!!event.dateKey && event.dateKey === item.dateKey) * 4 +
      Number(!!event.timeText && event.timeText === item.timeText) * 2 + Number(compact(event.title) === compact(item.title));
    return [{ item, score }];
  });
  scored.sort((a, b) => b.score - a.score || (a.item.dateKey ?? '9999').localeCompare(b.item.dateKey ?? '9999'));
  return scored[0]?.item ?? null;
}
