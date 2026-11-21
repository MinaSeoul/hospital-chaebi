from __future__ import annotations

import json
import os
import re
import socket
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SAVE_DIR = ROOT / "data" / "redacted"
PORT = int(os.environ.get("RECEIVER_PORT", "8787"))
TOKEN = os.environ.get("RECEIVER_TOKEN", "")
MAX_BYTES = 20 * 1024 * 1024
RE_BATCH = re.compile(r"^(\d{8})-(\d{6})-[a-z0-9]{4}$")
JPEG_SIGNATURE = b"\xff\xd8\xff"
SAFE_EXIF_TAGS = {0x0112, 0x011A, 0x011B, 0x0128, 0x0213, 0x8769, 0xA001, 0xA002, 0xA003}
SAFE_8BIM_IDS = {0x0425}


def _exif_extra_tags(tiff: bytes) -> list[int]:
    order = "big" if tiff[:2] == b"MM" else "little"
    num = lambda off, size: int.from_bytes(tiff[off:off + size], order)
    extra, todo, seen = [], [num(4, 4)], set()
    while todo:
        off = todo.pop()
        if off in seen or off + 2 > len(tiff):
            continue
        seen.add(off)
        for k in range(num(off, 2)):
            entry = off + 2 + 12 * k
            tag = num(entry, 2)
            if tag == 0x8769:
                todo.append(num(entry + 8, 4))
            if tag not in SAFE_EXIF_TAGS:
                extra.append(tag)
    return extra


def _photoshop_extra(seg: bytes) -> bool:
    i = seg.find(b"8BIM")
    while 0 <= i and i + 12 <= len(seg):
        rid = int.from_bytes(seg[i + 4:i + 6], "big")
        name_len = seg[i + 6]
        j = i + 6 + ((name_len + 2) & ~1)
        size = int.from_bytes(seg[j:j + 4], "big")
        if not (rid in SAFE_8BIM_IDS or (rid == 0x0404 and size == 0)):
            return True
        i = j + 4 + size + (size & 1)
        if seg[i:i + 4] != b"8BIM":
            break
    return False


def jpeg_metadata(body: bytes) -> list[str]:
    found, i = [], 2
    while i + 4 <= len(body) and body[i] == 0xFF:
        marker, size = body[i + 1], int.from_bytes(body[i + 2:i + 4], "big")
        if marker == 0xDA:
            break
        seg = body[i + 4:i + 2 + size]
        if marker == 0xE1 and seg.startswith(b"Exif\x00\x00"):
            extra = _exif_extra_tags(seg[6:])
            if extra:
                found.append("EXIF " + ",".join(f"{t:#06x}" for t in extra))
        elif marker == 0xE1:
            found.append("XMP")
        elif marker == 0xED and _photoshop_extra(seg):
            found.append("IPTC")
        i += 2 + size
    return found


def clean_uploader(value: str) -> str:
    cleaned = re.sub(r"[^a-z0-9-]", "", value.lower())[:20]
    return cleaned or "unknown"


class Handler(BaseHTTPRequestHandler):
    server_version = "RedactedReceiver/1.0"

    def _reply(self, status: int, body: dict) -> None:
        mark = "OK " if status < 400 else "거절"
        print(f"[{datetime.now():%H:%M:%S}] {mark} {self.command} {self.path} {status} {body} (from {self.client_address[0]})", flush=True)
        data = json.dumps(body, ensure_ascii=False).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()
        self.wfile.write(data)

    def do_OPTIONS(self) -> None:
        self.send_response(204)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "POST, GET, OPTIONS")
        self.send_header(
            "Access-Control-Allow-Headers",
            "Content-Type, X-Receiver-Token, X-Batch-Id, X-Uploader, X-Page, X-Total",
        )
        self.end_headers()

    def do_GET(self) -> None:
        if self.path == "/health":
            self._reply(200, {"ok": True, "save_dir": str(SAVE_DIR.relative_to(ROOT))})
        else:
            self._reply(404, {"error": "not_found"})

    def do_POST(self) -> None:
        if TOKEN and self.headers.get("X-Receiver-Token") != TOKEN:
            self._reply(401, {"error": "bad_token"})
            return

        batch = self.headers.get("X-Batch-Id", "")
        match = RE_BATCH.match(batch)
        if not match:
            self._reply(400, {"error": "bad_batch_id"})
            return
        uploader = clean_uploader(self.headers.get("X-Uploader", ""))

        body = self._read_body()
        if body is None:

            self._reply(413, {
                "error": "bad_size",
                "content_length": self.headers.get("Content-Length"),
                "transfer_encoding": self.headers.get("Transfer-Encoding"),
                "max_bytes": MAX_BYTES,
            })
            return

        day = datetime.strptime(match.group(1), "%Y%m%d").strftime("%Y-%m-%d")
        folder = SAVE_DIR / day
        folder.mkdir(parents=True, exist_ok=True)
        prefix = f"{batch}_{uploader}"

        if self.path == "/redacted/page":
            try:
                page, total = int(self.headers["X-Page"]), int(self.headers["X-Total"])
            except (KeyError, ValueError):
                self._reply(400, {"error": "bad_page"})
                return
            if not (1 <= page <= total <= 20) or not body.startswith(JPEG_SIGNATURE):
                self._reply(400, {"error": "bad_page_or_not_jpeg"})
                return
            meta = jpeg_metadata(body)
            if meta:
                self._reply(400, {"error": "has_metadata", "found": meta})
                return
            target = folder / f"{prefix}_p{page}of{total}.jpg"
        elif self.path == "/redacted/masks":
            try:
                json.loads(body)
            except ValueError:
                self._reply(400, {"error": "bad_json"})
                return
            target = folder / f"{prefix}_masks.json"
        else:
            self._reply(404, {"error": "not_found"})
            return

        target.write_bytes(body)
        self._reply(200, {"saved": str(target.relative_to(ROOT))})

    def _read_body(self) -> bytes | None:
        if "chunked" in self.headers.get("Transfer-Encoding", "").lower():
            chunks, total = [], 0
            while True:
                size = int(self.rfile.readline().split(b";")[0].strip() or b"0", 16)
                if size == 0:
                    self.rfile.readline()
                    break
                total += size
                if total > MAX_BYTES:
                    return None
                chunks.append(self.rfile.read(size))
                self.rfile.readline()
            body = b"".join(chunks)
        else:
            length = int(self.headers.get("Content-Length") or 0)
            if not 0 < length <= MAX_BYTES:
                return None
            body = self.rfile.read(length)
        return body or None

    def log_message(self, format: str, *args) -> None:
        pass


def lan_address() -> str:
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        try:
            s.connect(("10.255.255.255", 1))
            return s.getsockname()[0]
        except OSError:
            return "127.0.0.1"


if __name__ == "__main__":
    SAVE_DIR.mkdir(parents=True, exist_ok=True)
    print(f"가린 이미지 수신기: http://{lan_address()}:{PORT}")
    print(f"저장 폴더: {SAVE_DIR.relative_to(ROOT)}/ (깃에 올라가지 않음)")
    print("app/.env.local 에 EXPO_PUBLIC_REDACTED_SAVE_URL 로 위 주소를 넣으세요. 끄려면 Ctrl+C")
    ThreadingHTTPServer(("0.0.0.0", PORT), Handler).serve_forever()
