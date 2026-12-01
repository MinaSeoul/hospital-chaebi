"""Read-only A/B device ownership checks. Never uploads or invokes OCR/Vision.

Run with existing synthetic result IDs; see docs/device-probes.md.
"""
import argparse
import contextlib
import io
import json
from pathlib import Path
import re
import sys
import uuid

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tools.probe_recovery import Api, device_identity, read_env


def check_access(owner, foreign, legacy, resources, *, required=False):
    """Only status/shape summaries leave the authenticated clients."""
    results = []
    for label, path, owner_status in resources:
        for actor, client, expected in (
            ('A', owner, owner_status), ('B', foreign, 404),
            ('no-token', legacy, 401 if required else 404),
        ):
            with contextlib.redirect_stdout(io.StringIO()):
                status, payload, _ = client.call('GET', path, timeout=30)
            passed = status == expected
            if label == 'image' and actor == 'A' and expected == 200:
                passed = passed and isinstance(payload, dict) and payload.get('jpeg') is True
            results.append({'resource': label, 'actor': actor, 'expected': expected,
                            'actual': status, 'passed': passed})
    return results


def main():
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, 'reconfigure'):
            stream.reconfigure(encoding='utf-8')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--env', type=Path, default=ROOT / 'app/.env.local')
    parser.add_argument('--base-url')
    parser.add_argument('--owner-file', type=Path, required=True,
                        help='등록 시 probe_recovery.py에서 사용한 기기 식별 JSON')
    parser.add_argument('--other-file', type=Path, default=ROOT / 'data/probe-device-b.json')
    parser.add_argument('--document-id', required=True)
    parser.add_argument('--plan-id')
    parser.add_argument('--operation-id')
    parser.add_argument('--expired-document-id')
    parser.add_argument('--require-device-token', action='store_true',
                        help='서버 REQUIRE_DEVICE_TOKEN=true일 때 지정 (무토큰 401 기대)')
    parser.add_argument('--output', type=Path, default=ROOT / 'data/probe-access-results.json')
    args = parser.parse_args()
    for value in (args.document_id, args.plan_id, args.expired_document_id):
        if value:
            try:
                if str(uuid.UUID(value)) != value:
                    raise ValueError()
            except ValueError:
                parser.error('document/plan ID는 소문자 UUID 형식이어야 합니다.')
    if args.operation_id and not re.fullmatch(r'(ocr|plan)_[0-9a-f]{64}', args.operation_id):
        parser.error('operation ID 형식이 올바르지 않습니다.')
    if not args.owner_file.is_file():
        parser.error('기존 등록에 사용한 owner-file이 필요합니다. 새로 만들면 기존 소유권을 확인할 수 없습니다.')
    try:
        owner_id = device_identity(args.owner_file)
        args.other_file.parent.mkdir(parents=True, exist_ok=True)
        other_id = device_identity(args.other_file)
        if owner_id['token'] == other_id['token']:
            parser.error('A/B는 서로 다른 기기 식별 파일을 사용해야 합니다.')
        env = read_env(args.env)
        base = args.base_url or env.get('EXPO_PUBLIC_API_BASE_URL', '')
        key = env.get('EXPO_PUBLIC_API_KEY', '')
        if not key:
            parser.error('API 키 설정이 필요합니다.')
        owner = Api(base, key, owner_id['token'])
        foreign = Api(base, key, other_id['token'])
        legacy = Api(base, key)
    except (OSError, ValueError):
        parser.error('주소·기기 식별 파일·환경 설정을 확인하세요.')
    resources = [
        ('document', f'/api/documents/{args.document_id}', 200),
        ('image', f'/api/documents/{args.document_id}/pages/1/image', 200),
    ]
    if args.plan_id:
        resources.append(('plan', f'/api/plans/{args.plan_id}', 200))
    if args.operation_id:
        resources.append(('operation', f'/api/operations/{args.operation_id}', 200))
    if args.expired_document_id:
        resources.append(('expired-image', f'/api/documents/{args.expired_document_id}/pages/1/image', 410))
    results = check_access(owner, foreign, legacy, resources, required=args.require_device_token)
    omitted = [label for label, value in (
        ('plan', args.plan_id), ('operation', args.operation_id),
        ('expired-image', args.expired_document_id),
    ) if not value]
    report = {'results': results, 'not_checked': omitted,
              'scope': 'GET only; no upload, plan creation, or AI call'}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if all(row['passed'] for row in results) else 1


if __name__ == '__main__':
    raise SystemExit(main())

