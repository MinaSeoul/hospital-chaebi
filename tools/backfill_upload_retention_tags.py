"""Backfill the seven-day retention tag on existing upload payloads.

Dry-run is the default. This tool never moves or deletes blobs.
"""
import argparse
import os
import re
from uuid import UUID

from azure.core.exceptions import AzureError
from azure.storage.blob import BlobServiceClient

from server.services.blob import RETENTION_TAG_KEY, RETENTION_TAG_VALUE


UPLOADS_CONTAINER = 'uploads'
PAGE_NAME = re.compile(r'^p(?:0[1-9]|10)\.jpg$')
RESERVED_PREFIXES = (
    'operations/', 'analysis-history/', 'result-index/', 'requests/', 'staged-results/',
)


def is_upload_payload_name(name: str) -> bool:
    if not name or name.startswith(RESERVED_PREFIXES) or '\\' in name:
        return False
    parts = name.split('/')
    if len(parts) != 2 or any(part in {'', '.', '..'} for part in parts):
        return False
    try:
        document_id = str(UUID(parts[0]))
    except ValueError:
        return False
    return document_id == parts[0] and (parts[1] == 'ocr.json' or PAGE_NAME.fullmatch(parts[1]) is not None)


def merged_retention_tags(tags: dict[str, str]) -> dict[str, str]:
    return tags | {RETENTION_TAG_KEY: RETENTION_TAG_VALUE}


def backfill(container, *, apply: bool, emit=print) -> dict[str, int]:
    counts = {'candidates': 0, 'change': 0, 'unchanged': 0, 'failed': 0}
    for item in container.list_blobs():
        if not is_upload_payload_name(item.name):
            continue
        counts['candidates'] += 1
        blob = container.get_blob_client(item.name)
        try:
            current = dict(blob.get_blob_tags())
            if current.get(RETENTION_TAG_KEY) == RETENTION_TAG_VALUE:
                counts['unchanged'] += 1
                emit(f'UNCHANGED {item.name}')
                continue
            counts['change'] += 1
            emit(f'{"APPLY" if apply else "WOULD_TAG"} {item.name}')
            if apply:
                blob.set_blob_tags(merged_retention_tags(current))
        except AzureError as error:
            counts['failed'] += 1
            emit(f'FAILED {item.name}: {type(error).__name__}')
    return counts


def main() -> int:
    parser = argparse.ArgumentParser(description='Tag existing uploads/{UUID} payload blobs for seven-day retention.')
    parser.add_argument('--apply', action='store_true', help='Apply tags. Without this option the command is dry-run.')
    args = parser.parse_args()
    connection_string = os.environ.get('BLOB_CONNECTION_STRING', '')
    if not connection_string:
        parser.error('BLOB_CONNECTION_STRING is not configured')

    container = BlobServiceClient.from_connection_string(
        connection_string, connection_timeout=5, read_timeout=10, retry_total=0,
    ).get_container_client(UPLOADS_CONTAINER)
    mode = 'APPLY' if args.apply else 'DRY-RUN'
    print(f'Mode: {mode}')
    try:
        counts = backfill(container, apply=args.apply)
    except AzureError as error:
        print(f'LIST_FAILED: {type(error).__name__}')
        return 1

    print('Summary: ' + ' '.join(f'{key}={value}' for key, value in counts.items()))
    return 1 if counts['failed'] else 0


if __name__ == '__main__':
    raise SystemExit(main())
