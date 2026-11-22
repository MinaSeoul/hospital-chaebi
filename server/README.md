# 병원채비 조회 API

저장소 루트에서 실행합니다. Azure 대상 환경은 Linux / Python 3.11이며, 로컬 검증 환경은 Python 3.12입니다.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m pip install -r server/requirements-dev.txt
$env:API_KEY = '<로컬에서 정한 키>'
$env:CORS_ORIGINS = 'http://localhost:8081'
.\.venv\Scripts\python.exe -m uvicorn server.main:app --host 0.0.0.0 --port 8000 --reload
```

macOS·Linux에서는 Git에서 제외되는 `server/.env`에 로컬 값을 넣고 실행할 수 있습니다.
실제 Blob 연결 문자열은 저장소나 채팅에 공유하지 않습니다.

```dotenv
API_KEY=local-documents-upload-test
CORS_ORIGINS=http://localhost:8081
BLOB_CONNECTION_STRING="Azure Portal에서 복사한 실제 연결 문자열"
```

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt -r server/requirements-dev.txt
.venv/bin/python -m pip install python-dotenv
.venv/bin/python -m uvicorn server.main:app --host 127.0.0.1 --port 8000 --reload --env-file server/.env
```

`/health`는 인증 없이 `{"status":"ok"}`를 반환합니다.
`/api/plans/EX_NORMAL_001`은 `X-API-Key` 헤더가 필요합니다.
키가 없거나 틀리면 401, 결과 ID가 없으면 404, 서버 키 미설정·예시 파일 로드/검증 실패는 500입니다.
오류 본문은 `error_code`, `message`, `detail`로 구성됩니다.

환경변수는 프로세스 환경에서 읽습니다. `.env` 파일은 애플리케이션이 자동으로 읽지 않으며, 로컬에서는 Uvicorn의 `--env-file` 옵션으로 불러옵니다.
`API_KEY`와 `CORS_ORIGINS` 변경 후 서버를 재시작해야 합니다.
`CORS_ORIGINS`는 허용할 웹 origin의 쉼표 구분 목록이며 기본값은 비어 있습니다.

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s server/tests -v
```

## Expo 연결

앱 환경변수에 서버 기본 주소, 동일한 키, 목 사용 해제를 설정합니다.
기본 주소 끝에 `/api`를 붙이지 않습니다. 실기기에서는 PC에 접근 가능한 주소를 사용합니다.

```dotenv
EXPO_PUBLIC_API_BASE_URL=https://hospitalchaebi-api.azurewebsites.net
EXPO_PUBLIC_API_KEY=<API_KEY와 동일한 값>
EXPO_PUBLIC_USE_MOCK=false
```

## Azure 배포 패키지

배포 루트는 저장소 루트 `hospital-chaebi/`입니다. ZIP으로 전달할 때는 이 폴더의 내용이 ZIP 루트에 오도록 구성하며, 바깥에 `hospital-chaebi/` 폴더를 한 겹 더 넣지 않습니다.
루트 `requirements.txt`가 `server/requirements.txt`를 참조하므로 의존성 목록을 복제하거나 파일을 옮길 필요가 없습니다.

```text
<배포 루트>/
  requirements.txt       # -r server/requirements.txt
  server/                # main.py, requirements.txt, routers/, schemas/, services/
  schema/examples/EX_NORMAL_001_v1_final_evidence_review.json
```

웹앱 `hospitalchaebi-api`의 런타임은 Linux / Python 3.11로 유지하고, 시작 명령은 다음으로 설정합니다.

```bash
python -m uvicorn server.main:app --host 0.0.0.0 --port 8000
```

App Service 환경변수:

| 이름 | 설정 |
| --- | --- |
| `SCM_DO_BUILD_DURING_DEPLOYMENT` | 소스 원격 빌드 시 `true` |
| `API_KEY` | 필수. 앱이 보내는 `X-API-Key`와 동일한 값 |
| `BLOB_CONNECTION_STRING` | 필수. `/api/documents`가 비공개 `uploads` 컨테이너에 접근하는 연결 문자열 |
| `CORS_ORIGINS` | 선택. Expo 웹을 사용할 때 실제 origin을 쉼표로 구분 |
| `PLAN_EXAMPLE_PATH` | 기본 배포 구조에서는 미설정. 파일 위치를 바꾼 경우에만 절대 경로 지정 |

기본 경로는 Python 파일 위치 기준이므로 실행 디렉터리에 의존하지 않습니다.
예시 JSON은 기존 `schema/examples/` 파일을 그대로 포함합니다. 실행 경로를 `/home/site/wwwroot`로 고정하지 않습니다.
`server/`만 단독 배포하면 예시 JSON이 누락되므로 위 구조를 유지해야 합니다.
배포 패키지에 `.venv/`, `.git/`, 실제 키를 담은 `.env` 파일은 포함하지 않습니다.
현재 구현에서는 Azure OpenAI, Document Intelligence, Speech 환경변수가 필요하지 않습니다.

## GitHub Actions 배포

`.github/workflows/deploy-api.yml`은 `main`에 서버·예시 JSON·의존성·워크플로 변경이 push되거나 `main`에서 수동 실행되면 기존 웹앱에 배포합니다.
워크플로를 반영한 push부터 자동 실행될 수 있으므로 반영 전에 검토합니다.

Ubuntu / Python 3.11에서 의존성을 설치하고 API 테스트를 실행한 후, 실행에 필요한 파일 9개만 ZIP으로 만듭니다.
ZIP을 별도 폴더에 풀어 모듈 import와 예시 조회를 검증하며, 실패하면 Azure 로그인·배포로 진행하지 않습니다.
모바일 `app/`, 환경변수 파일, 가상환경, 캐시, 테스트, 문서는 ZIP에 포함하지 않습니다.
새 런타임 모듈이 생기면 워크플로의 파일 목록도 갱신해야 합니다.

인증은 `azure/login`의 OIDC를 사용하며 Repository variables `AZURE_CLIENT_ID`, `AZURE_TENANT_ID`, `AZURE_SUBSCRIPTION_ID`를 참조합니다.
사용자 할당 관리 ID에 `main` 브랜치용 페더레이션 자격 증명과 웹앱 권한이 필요합니다.
GitHub Environment는 지정하지 않으므로 OIDC subject가 Environment 기준으로 바뀌지 않습니다.
클라이언트 비밀키나 publish profile은 사용하지 않으며 SCM 기본 인증을 활성화하지 않습니다.

`azure/webapps-deploy`로 소스 ZIP을 전달하고 Azure Oryx가 런타임 의존성을 설치합니다.
기존 `SCM_DO_BUILD_DURING_DEPLOYMENT=true`, `API_KEY`, Linux / Python 3.11 설정을 유지해야 합니다.
`API_KEY`는 Azure에만 보관하고 워크플로에 전달하지 않습니다. 패키지 검증에는 실행 중 생성한 임시 키를 사용합니다.

현재 저장소는 가린 이미지를 Blob `uploads`에 저장하고 기존 예시 1건을 조회합니다. OCR·계획 생성·`results` 저장은 포함하지 않습니다.
