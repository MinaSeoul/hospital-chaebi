# 기기 토큰을 사용하는 서버 검증

현재 앱은 SecureStore에 기기 토큰을 보관한다. 아래 CLI는 **앱과 별도의 검증 기기**를 만든다. 앱 토큰을 꺼내 복사할 필요가 없으며, CLI 결과만으로 네이티브 SecureStore·앱 화면 수용 통과를 주장하지 않는다.

## 1. 복구 요청 도구

저장소 루트에서 Python으로 실행한다. 서버 주소·API 키는 `app/.env.local`에서 읽고 출력 기록에는 키를 남기지 않는다. 현재 앱에 설정된 서버 주소를 사용하며 README의 예시 주소와 다를 수 있다.

```powershell
python tools/probe_recovery.py health
python tools/probe_recovery.py basic --device-token-file data/probe-device-a.json
python tools/probe_recovery.py resume --device-token-file data/probe-device-a.json --from data/probe-runs/기존기록.json
```

- `health`는 상태 조회만 한다. 나머지 업로드·분석 시나리오는 실제 OCR/Vision 비용이 발생할 수 있다. 실제 실행 범위와 결과는 [검증 기록](releases/2026-12-01-integration-candidate.md)을 따른다.
- 기기 식별 파일이 없으면 token과 무관한 scope ID를 생성해 JSON으로 저장한다. 같은 파일을 재사용해야 같은 소유권으로 조회·복구한다. 기본 경로는 `data/probe-device.json`이다.
- 파일은 Git 제외 `data/`에 두고 공유하지 않는다. 공개 경로나 커밋 대상 경로를 지정하지 않는다. 파일 권한은 로컬 OS 정책을 따른다.
- 손상된 파일은 자동으로 교체하지 않는다. 파일을 잃으면 기존 소유 결과에 접근할 수 없다.
- 로그에는 token·token 해시 대신 별도 난수 scope ID만 남긴다. resume는 scope ID와 서버 기본 주소가 같은 기록만 선택한다.
- 구형 무토큰 기록은 `--legacy-no-device-token`으로 명시해 재개한다. 토큰 필수 서버에서 401이면 정상적인 정책 거절일 수 있다.
- 토큰·키 유출을 막기 위해 리디렉션을 따라가지 않고 원격 서버는 HTTPS만 허용한다(localhost HTTP 예외).
- 로그의 HTTP 오류·재시도 결과를 확인해야 한다. 복구 도구의 종료 코드 0 자체는 해당 시나리오 수용 통과를 뜻하지 않는다.

## 2. A/B 접근 분리 조회

1. 검증 기기 A 파일로 등록한 **가상 문서**의 문서 UUID를 준비한다. 계획 UUID·작업 ID·같은 A 소유 만료 문서가 있으면 함께 준비한다.
2. 아래 ID 자리에 실제 테스트 ID를 넣는다. owner-file은 등록 때 사용한 파일이어야 한다. B 파일은 없으면 새로 만든다.
3. `REQUIRE_DEVICE_TOKEN=true` 서버에만 `--require-device-token`을 붙인다.

```powershell
python tools/probe_device_access.py --owner-file data/probe-device-a.json --other-file data/probe-device-b.json --document-id 문서UUID --plan-id 계획UUID --operation-id 작업ID --expired-document-id 만료문서UUID --require-device-token
```

| 요청 주체 | 정상 소유 결과 | 소유 만료 이미지 |
| --- | --- | --- |
| A | 문서·계획·작업 200, 이미지 200 + JPEG 확인 | 410 |
| B | 404 (정보 비노출) | 404 |
| 무토큰 | 필수 설정 true면 401, false면 소유 결과 404 | 같은 정책 |

- **GET만 수행**한다. 업로드·계획 생성·OCR/Vision 호출은 하지 않는다.
- 잘못된 응답·통신 실패는 실패로 집계하며 종료 코드 1을 반환한다.
- 선택하지 않은 plan/operation/expired-image는 `not_checked`에 남긴다. 일부만 확인하고 전체 통과로 보고하지 않는다.
- 출력 기본값은 `data/probe-access-results.json`이다. 응답 본문·사진·토큰·키는 저장하지 않고 주체·종류·예상/실제 상태·판정만 기록한다.
- 외부 문서로 계획 생성 거절, 이미지 no-store 헤더, Azure 삭제 동작은 이 GET 도구가 검증하지 않는다. 서버 자동 테스트와 배포 수용 확인을 별도로 진행한다.

## 3. 자동 검증

```powershell
python -B -m unittest tools.test_probe_devices -v
```

토큰 유지·다른 기기 분리·손상 파일 보존·로그 비밀값 비노출·리디렉션 차단·다른 기기/서버 기록 재개 차단·GET 전용 A/B/무토큰 판정·만료 접근을 네트워크 없는 가짜 응답으로 검사한다. 실제 Azure·앱 수용 결과와 구분한다.

