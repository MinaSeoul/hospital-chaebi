/**
 * 임시 공통 테마. 고령친화 UI(큰 글씨, 충분한 버튼 크기·간격, 높은 대비)를 전제로 한 자리표시 값이다.
 * 토스 스타일 UI 프로토타입(11/23)에서 값을 확정한다. 화면은 숫자를 직접 쓰지 말고 이 값을 참조한다.
 */
export const colors = {
  background: '#FFFFFF',
  text: '#191F28',
  textSub: '#4E5968',
  primary: '#3182F6',
  onPrimary: '#FFFFFF',
  border: '#E5E8EB',
  warning: '#F04452',
} as const;

export const fontSize = {
  body: 20,
  title: 28,
  caption: 16,
} as const;

export const spacing = {
  xs: 8,
  sm: 12,
  md: 16,
  lg: 24,
  xl: 32,
} as const;

/** 터치 영역 최소 높이 */
export const minTouchSize = 56;
