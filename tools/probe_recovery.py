"""배포 서버에 직접 요청을 보내 복구 응답(409, 504 calling → 상태 조회)을 확인한다.

서버 주소와 API 키는 app/.env.local 에서 읽는다. 키는 화면이나 기록에 남기지 않는다.
기기 토큰은 --device-token-file JSON에 생성·재사용한다 (기본 data/probe-device.json).
다른 기기/서버 기록의 resume는 거절한다. 구형 기록은 --legacy-no-device-token을 명시한다.
읽기 전용 A/B 접근 검증은 probe_device_access.py, 안내는 docs/device-probes.md 참고.
이미지는 합성 예시(eval/fixtures/appointment_sample.png)를 기본으로 쓴다.
Vision 호출 비용이 들고 운영 서버이므로 사용이 적은 시간에 실행한다.

  python tools/probe_recovery.py basic                # 1건 업로드 → 일정 생성
  python tools/probe_recovery.py in-progress          # 같은 묶음을 겹쳐 보내 409 확인
  python tools/probe_recovery.py timeout              # 문서 10건 × 4장 → 504 calling → 상태 조회 → 다시 보내기
  python tools/probe_recovery.py unreadable           # 문서 1건 × 10장 → 응답 잘림 → vision_unreadable + uncertain
  python tools/probe_recovery.py resume               # 502 retryable 뒤 같은 묶음 다시 보내기
"""
from __future__ import annotations

import argparse
import json
import secrets
import re
import sys
import threading
import time
import urllib.error
import urllib.request
import uuid
from datetime import datetime
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_IMAGE = ROOT / "eval/fixtures/appointment_sample.png"
LOG: list[dict] = []


def read_env(path: Path) -> dict[str, str]:
    values: dict[str, str] = {}
    if not path.exists():
        return values
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        values[key.strip()] = value.split(" #", 1)[0].strip().strip('"').strip("'")
    return values


def tag_png(data: bytes, tag: str) -> bytes:
    """서버는 받은 사진을 JPEG로 다시 저장한 결과로 같은 문서를 알아본다(메타데이터는 지워진다).
    그래서 왼쪽 위 모서리 4x4 픽셀 색만 장마다 조금 바꿔 새 문서로 만든다. 글자 영역은 건드리지 않는다."""
    try:
        from PIL import Image
    except ImportError:
        sys.exit("Pillow 가 필요해요. 서버 가상환경으로 실행해 주세요: .venv\\Scripts\\python tools/probe_recovery.py ...")
    import hashlib
    import io
    seed = hashlib.sha256(tag.encode()).digest()
    image = Image.open(io.BytesIO(data)).convert("RGB")
    for x in range(4):
        for y in range(4):
            image.putpixel((x, y), (seed[0], seed[1], seed[2]))
    out = io.BytesIO()
    image.save(out, format="PNG")
    return out.getvalue()


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def device_identity(path: Path) -> dict[str, str]:
    """Persist a probe identity separately from logs; never read the app's SecureStore."""
    try:
        with path.open('x', encoding='utf-8') as stream:
            identity = {'token': secrets.token_hex(32), 'scope_id': str(uuid.uuid4())}
            json.dump(identity, stream)
    except FileExistsError:
        try:
            identity = json.loads(path.read_text(encoding='utf-8'))
        except (ValueError, OSError):
            raise ValueError('기기 식별 파일을 읽을 수 없습니다. 기존 파일을 임의 교체하지 마세요.') from None
    if (not isinstance(identity, dict)
            or not isinstance(identity.get('token'), str)
            or not re.fullmatch(r'[A-Za-z0-9_-]{32,128}', identity['token'])
            or not isinstance(identity.get('scope_id'), str)):
        raise ValueError('기기 식별 파일 형식이 올바르지 않습니다.')
    try:
        uuid.UUID(identity['scope_id'])
    except ValueError:
        raise ValueError('기기 식별 파일 형식이 올바르지 않습니다.') from None
    return identity


class Api:
    def __init__(self, base: str, key: str, device_token: str | None = None):
        parsed = urlsplit(base)
        if (parsed.scheme not in ('http', 'https') or not parsed.hostname
                or parsed.username or parsed.password or parsed.query or parsed.fragment
                or parsed.path not in ('', '/')
                or (parsed.scheme == 'http' and parsed.hostname not in ('localhost', '127.0.0.1', '::1'))):
            raise ValueError('서버 주소는 HTTPS 기본 주소 또는 localhost HTTP여야 합니다.')
        if device_token is not None and not re.fullmatch(r'[A-Za-z0-9_-]{32,128}', device_token):
            raise ValueError('기기 확인 정보 형식이 올바르지 않습니다.')
        self.base = base.rstrip("/")
        self.key = key
        self.device_token = device_token
        self.opener = urllib.request.build_opener(NoRedirect)

    def call(self, method: str, path: str, body: bytes | None = None,
             content_type: str | None = None, timeout: float = 120) -> tuple[int, dict | str, float]:
        headers = {"X-API-Key": self.key, "Accept": "application/json"}
        if self.device_token is not None:
            headers['X-Device-Token'] = self.device_token
        if content_type:
            headers["Content-Type"] = content_type
        req = urllib.request.Request(self.base + path, data=body, method=method, headers=headers)
        started = time.perf_counter()
        try:
            with self.opener.open(req, timeout=timeout) as res:
                status, raw = res.status, res.read()
        except urllib.error.HTTPError as err:
            status, raw = err.code, err.read()
        except (urllib.error.URLError, TimeoutError) as err:
            elapsed = time.perf_counter() - started
            failure = {'client_error': type(err).__name__}
            record(method, path, 0, failure, elapsed)
            return 0, failure, elapsed
        elapsed = time.perf_counter() - started
        try:
            parsed: dict | str = json.loads(raw.decode("utf-8")) if raw else {}
        except ValueError:
            parsed = {'body_bytes': len(raw), 'jpeg': raw.startswith(b'\xff\xd8')}
        record(method, path, status, parsed, elapsed)
        return status, parsed, elapsed

    def upload(self, image: Path, tags: list[str]) -> str | None:
        """tags 하나당 한 장. 여러 장이면 한 문서(document)로 올라가 Vision 호출 한 번에 함께 들어간다."""
        boundary = uuid.uuid4().hex
        body = b""
        for number, tag in enumerate(tags, 1):
            body += (f"--{boundary}\r\nContent-Disposition: form-data; name=\"files\"; filename=\"page-{number}.png\"\r\n"
                     f"Content-Type: image/png\r\n\r\n").encode() + tag_png(image.read_bytes(), tag) + b"\r\n"
        body += f"--{boundary}--\r\n".encode()
        status, data, _ = self.call("POST", "/api/documents", body, f"multipart/form-data; boundary={boundary}")
        return data.get("document_id") if status == 200 and isinstance(data, dict) else None

    def plan(self, ids: list[str]):
        return self.call("POST", "/api/plans", json.dumps({"document_ids": ids}).encode(), "application/json")

    def operation(self, operation_id: str):
        return self.call("GET", f"/api/operations/{operation_id}", timeout=30)


def summarize(data: dict | str) -> dict:
    """화면에 보일 핵심만 남긴다. 일정 내용(events 등)은 개수만 센다."""
    if not isinstance(data, dict):
        return {"body_type": type(data).__name__}
    out = {k: data[k] for k in ("client_error", "error_code", "message", "document_id", "processing_status",
                                "state", "retryable", "result_id", "requires_reconciliation") if k in data}
    if isinstance(data.get("detail"), dict):
        detail = data["detail"]
        out["detail"] = {k: detail[k] for k in ("operation_id", "state", "retryable", "failed_documents") if k in detail}
    if "events" in data:
        out["events"] = len(data.get("events") or [])
        out["instructions"] = len(data.get("instructions") or [])
    for name in ('body_bytes', 'jpeg'):
        if name in data:
            out[name] = data[name]
    return out


def record(method: str, path: str, status: int, data, elapsed: float) -> None:
    entry = {"at": datetime.now().isoformat(timespec="seconds"), "request": f"{method} {path}",
             "status": status, "seconds": round(elapsed, 1), **summarize(data)}
    LOG.append(entry)
    print(json.dumps(entry, ensure_ascii=False))


RUN_ID = datetime.now().strftime("%Y%m%d%H%M%S")  # --run-id 로 바꿀 수 있다


def upload_many(api: Api, image: Path, count: int, pages: int = 1) -> list[str]:
    """장마다 다른 그림이 되도록 실행 ID·문서·장 번호를 넣어 올린다. 연결 오류는 한 번 더 시도한다."""
    ids = []
    for index in range(count):
        print(f"-- 업로드 {index + 1}/{count} ({pages}장)")
        tags = [f"{RUN_ID}-{index + 1}-{page + 1}" for page in range(pages)]
        document_id = None
        ocr_retries = connection_retries = 0
        while True:
            document_id = api.upload(image, tags)
            last = LOG[-1]
            if document_id:
                break
            if last["status"] == 0 and connection_retries < 4:
                connection_retries += 1
                print(f"-- PC 쪽 연결 오류, 5초 뒤 다시 시도 ({connection_retries}/4)")
                time.sleep(5)
            elif (last.get("detail") or {}).get("retryable") and ocr_retries < 2:
                ocr_retries += 1
                print("-- OCR 이어서 읽기: 같은 파일을 5초 뒤 다시 보냄 (읽지 못한 장만 다시 읽어야 해요)")
                time.sleep(5)
            else:
                break
        if not document_id:
            save_log()
            sys.exit("업로드 실패: 위 응답을 확인하세요.")
        if document_id in ids:
            sys.exit("같은 document_id 가 다시 나왔어요. 서버가 중복으로 처리했어요.")
        ids.append(document_id)
    return ids


def poll(api: Api, operation_id: str, interval: float, limit: float) -> dict | None:
    """앱과 같이 preparing·calling 이 아닌 상태가 나올 때까지 조회한다."""
    print(f"-- 상태 조회 시작 operation={operation_id}")
    deadline = time.time() + limit
    while time.time() < deadline:
        status, data, _ = api.operation(operation_id)
        if status == 200 and isinstance(data, dict) and data.get("state") not in ("preparing", "calling"):
            return data
        if status not in (200, 0):
            return None
        time.sleep(interval)
    print("-- 상태 조회 시간 초과")
    return None


def run_until_settled(api: Api, ids: list[str], args, attempts: int = 3) -> None:
    """앱처럼 보내고, 504 calling 이면 상태 조회, retryable 이면 같은 묶음을 다시 보낸다(서버 한도 3번)."""
    for attempt in range(1, attempts + 1):
        print(f"-- 일정 생성 시도 {attempt}/{attempts} ({len(ids)}건)")
        status, data, seconds = api.plan(ids)
        if status == 200:
            print(f"== 시도 {attempt}: 200 완료 ({seconds:.1f}초)")
            return
        detail = data.get("detail") if isinstance(data, dict) and isinstance(data.get("detail"), dict) else {}
        state, operation_id = detail.get("state"), detail.get("operation_id")
        codes = sorted({d.get("code") for d in detail.get("failed_documents") or []})
        print(f"== 시도 {attempt}: HTTP {status} state={state} 실패코드={codes}")
        if state in ("preparing", "calling") and operation_id:
            final = poll(api, operation_id, args.interval, args.poll_limit)
            state = final.get("state") if final else None
            print(f"== 상태 조회 결과: {state}")
            if state == "completed" and final.get("result_id"):
                finish(api, final)
                return
        if state not in ("retryable", "persisting"):
            print(f"== 끝: 다시 보낼 수 없는 상태 ({state})")
            return
        print(f"-- {args.retry_wait:g}초 뒤 같은 묶음 다시 보냄 (앱의 이어서 처리와 같은 동작)")
        time.sleep(args.retry_wait)
    print("== 시도 한도 도달")


def finish(api: Api, final: dict | None) -> None:
    if final and final.get("state") == "completed" and final.get("result_id"):
        print("-- 완료된 결과 열기")
        api.call("GET", f"/api/plans/{final['result_id']}")


def first_operation_id(data) -> str | None:
    if isinstance(data, dict) and isinstance(data.get("detail"), dict):
        return data["detail"].get("operation_id")
    return None


def cmd_basic(api: Api, args) -> None:
    ids = upload_many(api, args.image, args.count)
    print("-- 일정 생성")
    status, data, _ = api.plan(ids)
    operation_id = first_operation_id(data)
    if status != 200 and operation_id:
        finish(api, poll(api, operation_id, args.interval, args.poll_limit))


def cmd_in_progress(api: Api, args) -> None:
    ids = upload_many(api, args.image, args.count)
    results: dict[str, tuple] = {}

    def send(name: str) -> None:
        results[name] = api.plan(ids)

    print("-- 첫 요청 보냄")
    first = threading.Thread(target=send, args=("first",))
    first.start()
    time.sleep(args.gap)
    print(f"-- {args.gap}초 뒤 같은 묶음 다시 보냄 (409 analysis_in_progress 기대)")
    send("second")
    first.join()
    second_status, second_data, _ = results["second"]
    ok = second_status == 409 and isinstance(second_data, dict) and second_data.get("error_code") == "analysis_in_progress"
    print(f"== 두 번째 요청 409 analysis_in_progress: {'예' if ok else '아니오'}")
    first_status, first_data, _ = results["first"]
    operation_id = first_operation_id(first_data) or first_operation_id(second_data)
    if first_status != 200 and operation_id:
        finish(api, poll(api, operation_id, args.interval, args.poll_limit))


def cmd_timeout(api: Api, args) -> None:
    ids = upload_many(api, args.image, args.count, args.pages)
    print(f"-- 문서 {len(ids)}건 × {args.pages}장: 서버 제한 75초를 넘기면 504 calling 기대")
    run_until_settled(api, ids, args)


def cmd_unreadable(api: Api, args) -> None:
    ids = upload_many(api, args.image, 1, args.pages)
    print(f"-- 문서 1건 × {args.pages}장: 응답이 8000토큰을 넘어 잘리면 502 vision_unreadable + uncertain 기대")
    status, data, seconds = api.plan(ids)
    detail = data.get("detail") if isinstance(data, dict) and isinstance(data.get("detail"), dict) else {}
    codes = sorted({d.get("code") for d in detail.get("failed_documents") or []})
    state = detail.get("state")
    hit = "vision_unreadable" in codes and state == "uncertain"
    result = "예" if hit else f"아니오 (HTTP {status}, state={state}, 코드={codes})"
    print(f"== vision_unreadable + uncertain: {result}")
    if detail.get("operation_id"):
        api.operation(detail["operation_id"])
    if not hit and status == 504 and detail.get("state") == "calling":
        print("-- 대신 504 calling 이 나왔어요. 상태 조회로 이어 갈게요.")
        run_until_settled(api, ids, args, attempts=2)


def cmd_resume(api: Api, args) -> None:
    """가장 최근(또는 --from) 기록의 문서 묶음을 그대로 다시 보낸다. 502 retryable 뒤 실패한 문서만 다시 해석되는지 본다."""
    logs = [args.source] if args.source else sorted(args.log_dir.glob("*.json"), reverse=True)
    for path in logs:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        if data.get('device_scope') != SAVE.get('device_scope') or data.get('base_url') != api.base:
            if args.source:
                sys.exit('기기 식별 또는 서버가 다른 기록은 재개할 수 없습니다. 구형 무토큰 기록은 --legacy-no-device-token으로만 확인하세요.')
            continue
        ids = [e["document_id"] for e in data.get("log", [])
               if e.get("request") == "POST /api/documents" and e.get("status") == 200 and e.get("document_id")]
        failed = [e for e in data.get("log", []) if e.get("request") == "POST /api/plans"
                  and (e.get("detail") or {}).get("state") == "retryable"]
        if ids and failed:
            break
    else:
        sys.exit("다시 보낼 기록이 없어요. (502 retryable 이 남은 기록이 필요해요)")
    previous = failed[-1]["detail"]
    print(f"-- 기록: {Path(path).name}\n-- 이전 실패 문서: {[d['position'] for d in previous.get('failed_documents', [])]}")
    print(f"-- 같은 묶음 {len(ids)}건 다시 보냄 (실패한 문서만 해석되면 첫 시도보다 빨라야 해요)")
    status, result, seconds = api.plan(ids)
    if status == 200:
        print(f"== 이어서 처리 성공: 예 ({seconds:.1f}초, 첫 시도 {failed[-1]['seconds']}초)")
    else:
        print(f"== 이어서 처리 성공: 아니오 (HTTP {status})")
        operation_id = first_operation_id(result)
        if operation_id:
            api.operation(operation_id)


def main() -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("scenario", choices=["health", "basic", "in-progress", "timeout", "unreadable", "resume"])
    parser.add_argument("--env", type=Path, default=ROOT / "app/.env.local")
    parser.add_argument("--base-url", help="기본값: .env.local 의 EXPO_PUBLIC_API_BASE_URL")
    parser.add_argument("--api-key", help="기본값: .env.local 의 EXPO_PUBLIC_API_KEY (로컬 서버는 키 파일이 없으면 local-test)")
    identity_group = parser.add_mutually_exclusive_group()
    identity_group.add_argument('--device-token-file', type=Path, default=ROOT / 'data/probe-device.json',
                                help='검증 기기 식별 JSON. 없으면 생성, 이후 같은 파일 재사용 (기본 data/probe-device.json)')
    identity_group.add_argument('--legacy-no-device-token', action='store_true',
                                help='구형 무토큰 요청만 명시적으로 검증. 필수 설정 서버에서는 401 예상')
    parser.add_argument("--image", type=Path, default=DEFAULT_IMAGE)
    parser.add_argument("--count", type=int, help="업로드할 문서 수 (basic 1, in-progress 2, timeout 10)")
    parser.add_argument("--pages", type=int, help="문서 하나에 넣을 장 수 (timeout 4, unreadable 10, 나머지 1)")
    parser.add_argument("--gap", type=float, default=3, help="in-progress: 두 번째 요청까지 기다릴 초")
    parser.add_argument("--run-id", help="지난 실행과 같은 그림을 다시 올릴 때 그 기록의 run_id (끝난 업로드는 바로 돌아와요)")
    parser.add_argument("--retry-wait", type=float, default=30, help="일정 생성을 다시 보내기 전에 기다릴 초")
    parser.add_argument("--interval", type=float, default=3, help="상태 조회 간격(초)")
    parser.add_argument("--poll-limit", type=float, default=300, help="상태 조회를 계속할 최대 초")
    parser.add_argument("--from", dest="source", type=Path, help="resume: 다시 보낼 기록 파일 (기본: 가장 최근 것)")
    parser.add_argument("--log-dir", type=Path, default=ROOT / "data/probe-runs")
    args = parser.parse_args()
    global RUN_ID
    if args.run_id:
        RUN_ID = args.run_id
    if args.count is None:
        args.count = 10 if args.scenario == "timeout" else (1 if args.scenario == "basic" else 2)
    if args.pages is None:
        args.pages = {"timeout": 4, "unreadable": 10}.get(args.scenario, 1)
    if not 1 <= args.pages <= 10:
        parser.error("--pages 는 1~10")
    if not 1 <= args.count <= 10:
        parser.error("--count 는 1~10")

    env = read_env(args.env)
    base = args.base_url or env.get("EXPO_PUBLIC_API_BASE_URL", "")
    key = args.api_key or env.get("EXPO_PUBLIC_API_KEY", "")
    if not base or not key:
        parser.error(f"{args.env} 에서 서버 주소나 API 키를 찾지 못했어요.")
    if args.scenario not in ("health", "resume") and not args.image.exists():
        parser.error(f"이미지가 없어요: {args.image}")
    identity = None
    if args.scenario != 'health' and not args.legacy_no_device_token:
        args.device_token_file.parent.mkdir(parents=True, exist_ok=True)
        try:
            identity = device_identity(args.device_token_file)
        except (ValueError, OSError):
            parser.error('기기 식별 파일을 사용할 수 없습니다. 파일 형식·권한을 확인하세요.')
    try:
        api = Api(base, key, identity['token'] if identity else None)
    except ValueError as error:
        parser.error(str(error))
    SAVE.update(args=args, base=api.base, device_scope=identity['scope_id'] if identity else None)
    print(f"서버: {base}\n시나리오: {args.scenario}")
    if args.scenario == "health":
        api.call("GET", "/health")
    else:
        {"basic": cmd_basic, "in-progress": cmd_in_progress, "timeout": cmd_timeout,
         "unreadable": cmd_unreadable, "resume": cmd_resume}[args.scenario](api, args)

    save_log()
    return 0


SAVE: dict = {}


def save_log() -> None:
    args = SAVE["args"]
    args.log_dir.mkdir(parents=True, exist_ok=True)
    out = args.log_dir / f"{datetime.now():%Y%m%d-%H%M%S}-{args.scenario}.json"
    out.write_text(json.dumps({"base_url": SAVE["base"], "device_scope": SAVE.get('device_scope'), "scenario": args.scenario, "run_id": RUN_ID, "log": LOG},
                              ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"기록 저장: {out.relative_to(ROOT) if out.is_relative_to(ROOT) else out}")


if __name__ == "__main__":
    raise SystemExit(main())
