"""Run the development-only document pipeline on an attached Android device."""
from __future__ import annotations

import argparse
import base64
import hashlib
import json
import shutil
import subprocess
import sys
import time
import uuid
import urllib.request
from contextlib import contextmanager
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PACKAGE = "kr.ac.smu.team4.hospitalchaebi"
EXTENSIONS = {".jpg", ".jpeg", ".png", ".heic", ".heif", ".webp"}


def collect_images(source: Path) -> list[Path]:
    return sorted((p for p in source.rglob("*") if p.is_file() and not p.is_symlink()
                   and p.suffix.lower() in EXTENSIONS and p.resolve().is_relative_to(source.resolve())),
                  key=lambda p: p.relative_to(source).as_posix())


def sample_images(files: list[Path], source: Path, limit: int) -> list[Path]:
    groups: dict[str, list[Path]] = {}
    for file in files:
        groups.setdefault(file.relative_to(source).parent.as_posix(), []).append(file)
    result: list[Path] = []
    while groups and len(result) < limit:
        for key in list(groups):
            result.append(groups[key].pop(0))
            if not groups[key]:
                del groups[key]
            if len(result) == limit:
                break
    return result


class Device:
    def __init__(self, adb: str, serial: str | None):
        result = subprocess.run([adb, "devices"], check=True, capture_output=True, text=True)
        connected = [line.split()[0] for line in result.stdout.splitlines()[1:] if line.endswith("\tdevice")]
        if serial is None and len(connected) != 1:
            raise RuntimeError("Connect one authorized Android device, or pass --serial.")
        if serial is not None and serial not in connected:
            raise RuntimeError("The selected device is not authorized or connected.")
        self.command = [adb, "-s", serial or connected[0]]

    def run(self, *args: str, data: bytes | None = None, check: bool = True) -> bytes:
        result = subprocess.run([*self.command, *args], input=data, capture_output=True, timeout=60)
        if check and result.returncode:
            raise RuntimeError(result.stderr.decode("utf-8", errors="replace").strip() or "ADB command failed")
        return result.stdout

    def put(self, path: str, data: bytes) -> None:
        # Remote paths contain only generated ASCII IDs, never source filenames.
        # Windows adb stdin uses text mode. Encode transfers and verify the device hash.
        self.run("shell", "-T", "run-as", PACKAGE, "sh", "-c", f"'base64 -d > {path}'", data=base64.b64encode(data))
        digest = self.run("shell", "run-as", PACKAGE, "sha256sum", path).decode().split()[0]
        if digest != hashlib.sha256(data).hexdigest():
            raise RuntimeError("Device file transfer was incomplete")

    def get(self, path: str) -> bytes:
        self.run("shell", "run-as", PACKAGE, "test", "-f", path)
        return self.run("exec-out", "run-as", PACKAGE, "cat", path)

    def json(self, path: str) -> dict | None:
        try:
            return json.loads(self.get(path))
        except (RuntimeError, json.JSONDecodeError, UnicodeDecodeError):
            return None


@contextmanager
def keep_awake(device: Device):
    previous = device.run("shell", "settings", "get", "global", "stay_on_while_plugged_in").decode().strip()
    if previous != "null" and not previous.isdigit():
        raise RuntimeError("Cannot read device screen-awake setting")
    try:
        device.run("shell", "svc", "power", "stayon", "usb")
        yield
    finally:
        if previous == "null":
            device.run("shell", "settings", "delete", "global", "stay_on_while_plugged_in")
        else:
            device.run("shell", "settings", "put", "global", "stay_on_while_plugged_in", previous)


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, required=True, help="Downloaded Drive folder; traversed recursively")
    parser.add_argument("--output", type=Path, default=ROOT / "data/device-batch/runs")
    selection = parser.add_mutually_exclusive_group()
    selection.add_argument("--limit", type=int, default=3)
    selection.add_argument("--all", action="store_true", help="Process all images instead of the default three")
    parser.add_argument("--adb", default=str(ROOT / "app/build/android-sdk/platform-tools/adb.exe"))
    parser.add_argument("--serial")
    parser.add_argument("--metro-port", type=int, default=8081)
    parser.add_argument("--timeout", type=int, default=300, help="Maximum seconds without a completed image")
    args = parser.parse_args()
    source = args.input.resolve(strict=True)
    destination = args.output.resolve()
    if not source.is_dir() or destination.is_relative_to(source) or source.is_relative_to(destination):
        parser.error("Input and output directories must be separate, non-overlapping trees.")
    if args.limit <= 0 or args.timeout < 30:
        parser.error("--limit must be positive and --timeout must be at least 30.")
    if not 1024 <= args.metro_port <= 65535:
        parser.error("--metro-port must be between 1024 and 65535.")
    all_files = collect_images(source)
    files = all_files if args.all else sample_images(all_files, source, args.limit)
    if not files or len(files) > 2000:
        parser.error("Select between 1 and 2000 supported images.")
    if any(file.stat().st_size > 50 * 1024 * 1024 for file in files):
        parser.error("An input exceeds 50 MB.")
    adb = args.adb if Path(args.adb).exists() else shutil.which("adb")
    if not adb:
        parser.error("adb was not found. Pass --adb.")
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{args.metro_port}/status", timeout=15) as response:
            if response.read() != b"packager-status:running":
                raise ValueError("Unexpected Metro response")
    except Exception:
        parser.error(f"Start Metro on port {args.metro_port} before running the batch.")
    device = Device(adb, args.serial)
    device.run("shell", "run-as", PACKAGE, "pwd")
    run = time.strftime("%Y%m%d-%H%M%S") + "-" + uuid.uuid4().hex[:8]
    remote = "cache/dev-document-batch/" + run
    local = destination / run
    local.mkdir(parents=True, exist_ok=False)
    device.run("shell", "run-as", PACKAGE, "mkdir", "-p", remote + "/in", remote + "/out")
    metadata: list[dict] = []
    items = []
    for file in files:
        content = file.read_bytes()
        digest = hashlib.sha256(content).hexdigest()
        relative = file.relative_to(source).as_posix()
        identifier = "d-" + hashlib.sha256((relative + digest).encode()).hexdigest()[:20]
        name = identifier + file.suffix.lower()
        device.put(remote + "/in/" + name, content)
        items.append({"id": identifier, "file": name})
        metadata.append({"id": identifier, "source": relative, "source_sha256": digest})
    manifest = {"version": 1, "items": items}
    device.put(remote + "/manifest.json", json.dumps(manifest).encode())
    try:
        revision = subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True, check=True).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        revision = None
    fingerprint = hashlib.sha256()
    for folder in ["app/src/features/redaction", "app/src/features/documentCapture", "app/modules/document-scanner", "app/modules/document-barcodes"]:
        for path in sorted((ROOT / folder).rglob("*")):
            if path.is_file() and path.suffix in {".ts", ".tsx", ".kt", ".swift"} and "build" not in path.parts:
                fingerprint.update(path.relative_to(ROOT).as_posix().encode())
                fingerprint.update(path.read_bytes())
    fingerprint.update((ROOT / "app/src/app/dev-document-batch.tsx").read_bytes())
    record = {"run": run, "source_root": str(source), "head": revision, "pipeline_sha256": fingerprint.hexdigest(), "review_status": "unreviewed",
              "device_model": device.run("shell", "getprop", "ro.product.model").decode().strip(), "files": metadata}
    (local / "sources.json").write_text(json.dumps(record, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Selected {len(files)} of {len(all_files)} images. Results: {local}", flush=True)
    with keep_awake(device):
        device.run("reverse", f"tcp:{args.metro_port}", f"tcp:{args.metro_port}")
        device.run("shell", "am", "start", "-a", "android.intent.action.VIEW", "-d",
                   f"hospital-chaebi://dev-document-batch?run={run}", "-p", PACKAGE)
        received: set[str] = set()
        progress = time.monotonic()
        while len(received) < len(items):
            for entry in metadata:
                identifier = entry["id"]
                if identifier in received:
                    continue
                result = device.json(remote + "/out/" + identifier + ".json")
                if result is None:
                    continue
                if result.get("id") != identifier or result.get("status") not in {"needs_review", "failed"}:
                    raise RuntimeError("Unexpected device result")
                output = Path(entry["source"]).with_suffix("")
                target = local / "unreviewed" / output.parent / (output.name + "--" + identifier)
                target.parent.mkdir(parents=True, exist_ok=True)
                if result["status"] == "needs_review":
                    image = device.get(remote + "/out/" + identifier + ".jpg")
                    if not image.startswith(b"\xff\xd8") or not image.endswith(b"\xff\xd9"):
                        raise RuntimeError("Incomplete output JPEG; device files retained")
                    device_digest = device.run("shell", "run-as", PACKAGE, "sha256sum", remote + "/out/" + identifier + ".jpg").decode().split()[0]
                    if device_digest != hashlib.sha256(image).hexdigest():
                        raise RuntimeError("Output transfer checksum mismatch; device files retained")
                    Path(str(target) + ".jpg").write_bytes(image)
                    result["output_sha256"] = hashlib.sha256(image).hexdigest()
                Path(str(target) + ".json").write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
                entry["result"] = result
                received.add(identifier)
                progress = time.monotonic()
                detail = result.get('crop', result.get('stage', 'unknown'))
                print(f"{len(received)}/{len(items)} {result['status']} [{detail}]: {entry['source']}", flush=True)
            aborted = device.json(remote + "/aborted.json")
            if aborted:
                (local / "aborted.json").write_text(json.dumps(aborted, ensure_ascii=False), encoding="utf-8")
                raise RuntimeError(f"Device batch aborted; details and completed outputs are in {local}")
            if time.monotonic() - progress > args.timeout:
                raise RuntimeError(f"No progress. Keep the phone unlocked and Metro running. Device run: {run}")
            if len(received) < len(items):
                time.sleep(2)
        (local / "results.json").write_text(json.dumps(record, ensure_ascii=False, indent=2), encoding="utf-8")
        for _ in range(10):
            if device.json(remote + "/complete.json"):
                break
            time.sleep(1)
        else:
            raise RuntimeError("Outputs copied; device completion not confirmed, temporary files retained.")
        # Remove only the generated run files after all results have been copied successfully.
        for item in items:
            for file in ["in/" + item["file"], "out/" + item["id"] + ".jpg", "out/" + item["id"] + ".json"]:
                device.run("shell", "run-as", PACKAGE, "rm", "-f", remote + "/" + file)
        for file in ["manifest.json", "complete.json", "aborted.json"]:
            device.run("shell", "run-as", PACKAGE, "rm", "-f", remote + "/" + file)
        device.run("shell", "run-as", PACKAGE, "rmdir", remote + "/in", remote + "/out", remote, check=False)
        failed = sum(entry["result"]["status"] == "failed" for entry in metadata)
        corrected = sum(entry["result"].get("crop") == "corrected" for entry in metadata)
        unchanged = len(metadata) - corrected - failed
        print(f"Finished. Scan corrected: {corrected}, original geometry: {unchanged}, failed: {failed}.", flush=True)
        print("Outputs require visual review; no cloud upload performed.", flush=True)
        return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
