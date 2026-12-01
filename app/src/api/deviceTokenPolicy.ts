// 전환 기간의 임시 정책. Notion 답변 후 이 파일에서 결정값을 바꾼다.
// 서버 REQUIRE_DEVICE_TOKEN은 별도 설정이며 앱이 켜거나 끄지 않는다.
export const DEVICE_TOKEN_POLICY = {
  allowLegacyRecovery: true,
  allowDevelopmentWebStorage: true,
} as const;
