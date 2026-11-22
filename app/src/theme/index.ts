/**
 * 공통 디자인 토큰.
 *
 * 방향: 밝고 차분한 톤, 흰 카드 + 연한 회색 배경, 하나의 강조색.
 * 누구나 편하게 읽는 일반적인 모바일 앱 수준의 글자 크기를 쓰고(본문 16),
 * 대비는 WCAG AA(일반 텍스트 4.5:1) 이상을 유지한다.
 *   text/bg 15.0 · textSub/card 7.1 · onPrimary/primary 5.4 · caution/cautionBg 6.3
 *   danger/dangerBg 5.9 · success/successBg 5.9
 * 화면과 컴포넌트는 숫자·색을 직접 쓰지 말고 이 값을 참조한다.
 */
export const colors = {
  /** 화면 배경 */
  background: '#F2F4F6',
  /** 카드 배경 */
  card: '#FFFFFF',
  text: '#191F28',
  textSub: '#3F4B5C',
  /** 구분선 */
  border: '#E5E8EB',

  /** 강조색 (버튼, 링크, 선택 상태) */
  primary: '#1B64DA',
  primarySoft: '#E8F1FE',
  onPrimary: '#FFFFFF',

  /** 확인이 필요한 항목 (AI가 불확실하게 추출한 값) */
  caution: '#8A4B00',
  cautionBg: '#FFF4E5',
  cautionBorder: '#FFD8A8',

  /** 꼭 지켜야 하는 준비사항·주의사항 */
  danger: '#B3261E',
  dangerBg: '#FFF0EF',

  /** 완료 */
  success: '#0B6B43',
  successBg: '#E6F6EE',

  /** 이전 코드 호환 (upload 화면 등) */
  warning: '#B3261E',
} as const;

export const fontSize = {
  /** 라벨·보조 설명 */
  caption: 15,
  /** 본문 */
  body: 17,
  /** 핵심 값(장소, 항목 제목) */
  bodyLarge: 18,
  /** 섹션 제목 */
  heading: 20,
  /** 화면·카드 제목 */
  title: 22,
} as const;

export const lineHeight = {
  caption: 22,
  body: 26,
  bodyLarge: 28,
  heading: 29,
  title: 30,
} as const;

/**
 * 안내·일정 흐름(홈 → 캘린더 → 일정표 → 상세 안내, 일정 입력)의 글자 크기.
 * 고령층도 편하게 읽도록 본문은 18px을 기본으로 한다.
 * 위의 fontSize/lineHeight(촬영·가림 화면도 사용)도 읽기 편하도록 한 단계씩 키우고, 보조 글자색을 진하게 했다.
 */
export const typo = {
  /** 화면 맨 위 결론 문장 */
  display: { fontSize: 28, lineHeight: 38 },
  /** 날짜·시간 같은 핵심 값 */
  title: { fontSize: 22, lineHeight: 31 },
  /** 카드 제목, 버튼 */
  heading: { fontSize: 20, lineHeight: 29 },
  /** 본문 */
  body: { fontSize: 18, lineHeight: 29 },
  /** 라벨·배지·보조 설명 (이보다 작게 쓰지 않는다) */
  small: { fontSize: 16, lineHeight: 24 },
} as const;

/** 큰 버튼 높이 */
export const buttonHeight = 56;

export const spacing = {
  xs: 8,
  sm: 12,
  md: 16,
  lg: 24,
  xl: 32,
} as const;

/** 카드 안쪽 여백 */
export const cardPadding = 20;
export const contentMaxWidth = 720;

export const radius = {
  card: 16,
  button: 12,
  chip: 999,
} as const;

/** 터치 영역 최소 높이 */
export const minTouchSize = 52;

/** 절제된 그림자 */
export const shadow = {
  card: {
    shadowColor: '#000000',
    shadowOpacity: 0.04,
    shadowRadius: 10,
    shadowOffset: { width: 0, height: 2 },
    elevation: 1,
  },
} as const;
