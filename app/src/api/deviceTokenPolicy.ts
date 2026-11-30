// 구형 복구 기록은 전환 기간 동안 무토큰 요청을 유지한다.
// 서버의 REQUIRE_DEVICE_TOKEN 설정과 별도로 적용한다.
export const DEVICE_TOKEN_POLICY = {
  allowLegacyRecovery: true,
  allowDevelopmentWebStorage: true,
} as const;
