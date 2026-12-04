export const colors = {
  /** 화면 배경 */
  background: '#F2FFF9',
  /** 카드 배경 */
  card: '#FFFFFF',
  text: '#182722',
  textSub: '#455C53',
  /** 구분선 */
  border: '#C4D7CE',

  /** 강조색 (버튼, 링크, 선택 상태) */
  primary: '#1F4B3E',
  primarySoft: '#C9F2E2',
  onPrimary: '#FFFFFF',

  /** 확인이 필요한 항목 (AI가 불확실하게 추출한 값) */
  caution: '#A61B5B',
  cautionBg: '#FDF0F5',
  cautionBorder: '#DCB5C7',

  /** 꼭 지켜야 하는 준비사항·주의사항 */
  danger: '#B3261E',
  dangerBg: '#FFF0EF',

  /** 완료 */
  success: '#0B6B43',
  successBg: '#7ED9B7',

  /** 카드 안쪽의 옅은 민트 상자 (날짜·장소 묶음, 보조 정보) */
  surface: '#E6F4EE',
  /** 브랜드 초록 (밝은 배경 위 아이콘·단계 표시. 흰 글자 배경으로 쓰지 않는다) */
  brand: '#2E9C7C',
  /** 카카오톡 공유 버튼 */
  kakao: '#FEE500',
  onKakao: '#191919',

  /** 이전 코드 호환 (upload 화면 등) */
  warning: '#B3261E',
} as const;

/**
 * 앱 전체 글자 크기 체계. 화면마다 숫자를 직접 쓰지 말고 이 이름을 가져다 쓴다(DESIGN.md의 Typography와 같다).
 * 고령층도 편하게 읽도록 본문은 18을 기본으로 하고, 16보다 작은 글자는 쓰지 않는다.
 * 사용법: `{ ...typo.headline, color: colors.text }`
 */
export const typo = {
  /** 화면 제목(PageTitle). 화면마다 하나 */
  display: { fontSize: 30, lineHeight: 40, fontWeight: '700' },
  /** 섹션 제목, 화면 안의 큰 안내 문장, 핵심 값 */
  headline: { fontSize: 24, lineHeight: 34, fontWeight: '700' },
  /** 날짜·시간, 카드 제목 */
  title: { fontSize: 22, lineHeight: 31 },
  /** 카드 안 소제목, 버튼 라벨 */
  heading: { fontSize: 20, lineHeight: 29 },
  /** 본문, 입력값 */
  body: { fontSize: 18, lineHeight: 29 },
  /** 라벨·배지·보조 설명 (이보다 작게 쓰지 않는다) */
  small: { fontSize: 16, lineHeight: 24 },
} as const;

/** 옛 이름(fontSize·lineHeight). 값은 typo에서 가져오며, 새 코드는 typo를 쓴다. */
export const fontSize = {
  caption: typo.small.fontSize,
  body: typo.body.fontSize,
  bodyLarge: typo.body.fontSize,
  heading: typo.heading.fontSize,
  title: typo.title.fontSize,
} as const;

export const lineHeight = {
  caption: 22,
  body: 26,
  bodyLarge: 28,
  heading: 29,
  title: 30,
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
