export const colors = {
  /** 화면 배경 */
  background: '#F6F8F7',
  /** 카드 배경 */
  card: '#FFFFFF',
  text: '#111C17',
  textSub: '#5A6A63',
  /** 구분선 */
  border: '#E4EAE6',

  /** 강조색 (버튼, 링크, 선택 상태) */
  primary: '#1F4B3E',
  primarySoft: '#E2F4EB',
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
  surface: '#EFF4F1',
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
 * 본문은 16을 기본으로 하고, 14보다 작은 글자는 쓰지 않는다. 글자 확대는 휴대폰의 글자 크기 설정을 따른다.
 * 사용법: `{ ...typo.headline, color: colors.text }`
 */
export const typo = {
  /** 화면 제목(PageTitle). 화면마다 하나 */
  display: { fontSize: 28, lineHeight: 37, fontWeight: '700' },
  /** 섹션 제목, 화면 안의 큰 안내 문장, 핵심 값 */
  headline: { fontSize: 22, lineHeight: 31, fontWeight: '700' },
  /** 날짜·시간, 카드 제목 */
  title: { fontSize: 19, lineHeight: 28 },
  /** 카드 안 소제목, 버튼 라벨 */
  heading: { fontSize: 17, lineHeight: 25 },
  /** 본문, 입력값 */
  body: { fontSize: 16, lineHeight: 25 },
  /** 라벨·배지·보조 설명 (이보다 작게 쓰지 않는다) */
  small: { fontSize: 14, lineHeight: 21 },
} as const;

/**
 * 휴대폰 글자 크기 설정을 따르되, 레이아웃이 무너지지 않도록 이 배율까지만 키운다.
 * 갤럭시 ‘가장 크게’(1.3배)와 iOS 텍스트 크기 큰 쪽(약 1.35배)까지는 그대로 따라가고, 그보다 큰 접근성 크기에서는 이 배율에서 멈춘다.
 * 탭 이름처럼 칸이 좁은 글자는 TAB_LABEL_MAX_FONT_SCALE을 쓴다.
 */
export const MAX_FONT_SCALE = 1.5;
export const TAB_LABEL_MAX_FONT_SCALE = 1.2;

/** 옛 이름(fontSize·lineHeight). 값은 typo에서 가져오며, 새 코드는 typo를 쓴다. */
export const fontSize = {
  caption: typo.small.fontSize,
  body: typo.body.fontSize,
  bodyLarge: typo.body.fontSize,
  heading: typo.heading.fontSize,
  title: typo.title.fontSize,
} as const;

export const lineHeight = {
  caption: 21,
  body: 25,
  bodyLarge: 25,
  heading: 25,
  title: 28,
} as const;

/** 큰 버튼 높이 */
export const buttonHeight = 54;

export const spacing = {
  xs: 8,
  sm: 12,
  md: 16,
  lg: 24,
  xl: 32,
} as const;

/** 카드 안쪽 여백 */
export const cardPadding = 18;
export const contentMaxWidth = 720;

export const radius = {
  card: 20,
  button: 14,
  chip: 999,
} as const;

/** 터치 영역 최소 높이 */
export const minTouchSize = 48;

/** 은은한 그림자로 카드를 바탕에서 살짝 띄운다. */
export const shadow = {
  card: {
    shadowColor: '#0F2A20',
    shadowOpacity: 0.06,
    shadowRadius: 14,
    shadowOffset: { width: 0, height: 4 },
    elevation: 2,
  },
} as const;
