/**
 * 달력 칸에 붙이는 두 글자 종류.
 * 안내문 결과의 일정 종류(kind)는 검사·진료·입원 정도만 구분하므로, 일정 이름의 낱말로 먼저 고른다.
 * 앞의 규칙이 우선한다. ‘수술 전 검사’는 검사, ‘수술 후 외래 진료’는 진료로 본다.
 */
export type ScheduleCategory = '검사' | '진료' | '퇴원' | '입원' | '수술' | '치료' | '일정';

const RULES: readonly [ScheduleCategory, RegExp][] = [
  ['검사', /검사|내시경|초음파|채혈|혈액|소변|엑스레이|X-?ray|CT|MRI|PET|촬영|조영|심전도|골밀도|검진/i],
  ['진료', /진료|외래|상담|면담|진찰|재진|초진|결과 ?확인/],
  ['퇴원', /퇴원/],
  ['입원', /입원/],
  ['수술', /수술|시술|(?:절제|치환|성형|이식|교정|봉합|적출|고정|재건|우회|확장|제거|박리|절개|유합|접합)술/],
  ['치료', /치료|주사|항암|투석|재활|방사선|물리|처치|투약/],
];

/** 일정 종류 코드(`exam`)나 화면용 종류 이름(‘검사’, ‘다음 진료’) */
const KIND_CATEGORY: Readonly<Record<string, ScheduleCategory>> = {
  exam: '검사',
  surgery: '수술',
  clinic: '진료',
  next_visit: '진료',
  admission: '입원',
  검사: '검사',
  진료: '진료',
  '다음 진료': '진료',
  입원: '입원',
  수술: '수술',
};

export function scheduleCategory(title: string, kind?: string | null): ScheduleCategory {
  for (const [category, pattern] of RULES) {
    if (pattern.test(title)) return category;
  }
  if (kind && KIND_CATEGORY[kind]) return KIND_CATEGORY[kind];
  // ‘소화기내과’, ‘정형외과’처럼 진료과 이름만 있으면 진료로 본다.
  if (/(과|클리닉)(\s|$)/.test(title)) return '진료';
  return '일정';
}

/** 준비 안내를 일정과 맞춰 볼 때 쓰는 종류. 서버 `event_kinds.schedule_category`와 같은 기준이다. */
export type LinkCategory = 'clinic' | 'exam' | 'surgery' | 'admission' | 'unknown';

const LINK_CATEGORY: Partial<Record<ScheduleCategory, LinkCategory>> = {
  검사: 'exam', 진료: 'clinic', 수술: 'surgery', 입원: 'admission', 퇴원: 'admission',
};

export function linkCategory(title: string, kind?: string | null): LinkCategory {
  return LINK_CATEGORY[scheduleCategory(title, kind)] ?? 'unknown';
}

/** ‘수술 일정’처럼 종류를 말할 때 쓰는 이름 */
export const LINK_CATEGORY_LABEL: Readonly<Record<LinkCategory, string>> = {
  clinic: '진료', exam: '검사', surgery: '수술', admission: '입원', unknown: '',
};
