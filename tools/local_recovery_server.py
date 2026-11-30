"""복구 흐름 확인용 로컬 서버. 실제 FastAPI 앱을 띄우고 바깥 연결만 가짜로 바꾼다.

- 저장소(Blob): 메모리 (서버를 끄면 사라짐, 운영 Blob에 쓰지 않음)
- OCR(Document Intelligence): eval/fixtures/appointment_sample.layout.json 고정 응답
- Vision(Azure OpenAI): SDK 호출만 바꿈. interpret_document·메시지 구성·판정은 실제 코드
  * ok        : 바로 정상 응답
  * slow      : --vision-seconds 만큼 늦게 정상 응답 → 시간 예산(--budget)을 넘기면 504 calling
  * truncated : finish_reason=length (응답 잘림) → vision_unreadable → uncertain
  모드는 data/local-recovery/mode.txt 에 적으면 서버를 다시 켜지 않고 바뀐다.

API 키는 app/.env.local 의 EXPO_PUBLIC_API_KEY 를 그대로 받아(없으면 local-test), 앱·probe 스크립트를
그대로 붙일 수 있다. 키는 출력하지 않는다.

  python tools/local_recovery_server.py --mode slow
  python tools/probe_recovery.py timeout --base-url http://127.0.0.1:8000 --count 2 --pages 1 --retry-wait 3
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import threading
import time
from pathlib import Path
from unittest.mock import AsyncMock, patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
MODE_FILE = ROOT / "data/local-recovery/mode.txt"
MODES = ("ok", "slow", "truncated")


def app_key() -> str:
    env = ROOT / "app/.env.local"
    if env.exists():
        for line in env.read_text(encoding="utf-8").splitlines():
            if line.strip().startswith("EXPO_PUBLIC_API_KEY="):
                return line.split("=", 1)[1].split(" #", 1)[0].strip().strip('"').strip("'")
    return "local-test"


def main() -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--mode", choices=MODES, default="ok")
    parser.add_argument("--vision-seconds", type=float, default=15, help="slow 모드에서 Vision 응답까지 걸리는 초")
    parser.add_argument("--budget", type=float, default=10, help="일정 생성 시간 예산(초). 운영은 75")
    parser.add_argument("--host", default="127.0.0.1", help="휴대폰에서 붙이려면 0.0.0.0")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--cors", default="http://localhost:8081,http://localhost:19006")
    args = parser.parse_args()

    os.environ.update({
        "API_KEY": app_key(), "CORS_ORIGINS": args.cors,
        "DI_KEY": "local-fake", "DI_ENDPOINT": "https://example.invalid/",
        "AZURE_OPENAI_ENDPOINT": "https://example.invalid/", "AZURE_OPENAI_KEY": "local-fake",
        "AZURE_OPENAI_DEPLOYMENT": "local-fake",
    })
    from openai.types.chat import ChatCompletion
    from server.main import create_app
    from server.tests.storage_fakes import MemoryContainer
    import server.routers.plans as plans

    MODE_FILE.parent.mkdir(parents=True, exist_ok=True)
    MODE_FILE.write_text(args.mode, encoding="utf-8")
    layout = json.loads((ROOT / "eval/fixtures/appointment_sample.layout.json").read_text(encoding="utf-8"))
    response = json.loads((ROOT / "server/tests/fixtures/vision_chat_completion.synthetic.json")
                          .read_text(encoding="utf-8"))["response"]
    calls = {"n": 0}
    lock = threading.Lock()

    def current_mode() -> str:
        try:
            mode = MODE_FILE.read_text(encoding="utf-8").strip()
        except OSError:
            mode = args.mode
        return mode if mode in MODES else args.mode

    def fake_create(*_args, **_kwargs):
        mode = current_mode()
        with lock:
            calls["n"] += 1
            number = calls["n"]
        print(f"[vision] 호출 {number} 시작 mode={mode}", flush=True)
        body = json.loads(json.dumps(response))
        if mode == "slow":
            time.sleep(args.vision_seconds)
        elif mode == "truncated":
            body["choices"][0]["finish_reason"] = "length"
        print(f"[vision] 호출 {number} 끝 finish_reason={body['choices'][0]['finish_reason']}", flush=True)
        return ChatCompletion.model_validate(body)

    uploads, results = MemoryContainer(), MemoryContainer()
    patches = [
        patch("server.services.blob._uploads_container", return_value=uploads),
        patch("server.services.plan_repository._results_container", return_value=results),
        patch("server.services.document_analysis.analyze_layout", new_callable=AsyncMock, return_value=layout),
        patch("openai.resources.chat.completions.Completions.create", new=fake_create),
        patch.object(plans, "REQUEST_BUDGET_SECONDS", args.budget),
    ]
    for item in patches:
        item.start()

    import uvicorn
    print(f"로컬 복구 확인 서버: http://{args.host}:{args.port}  mode={args.mode} "
          f"budget={args.budget:g}s vision_seconds={args.vision_seconds:g}s")
    print(f"모드 바꾸기: {MODE_FILE.relative_to(ROOT)} 에 ok / slow / truncated 중 하나를 적기")
    uvicorn.run(create_app(), host=args.host, port=args.port, log_level="warning")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
