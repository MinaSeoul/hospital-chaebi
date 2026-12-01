"""Content Understanding GA client for isolated evaluation runs."""
import base64
import hashlib
import json
import time
from pathlib import Path
from urllib.parse import urlsplit

import httpx


def digest(value) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def write_json(path: Path, value) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + '.tmp')
    temporary.write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    temporary.replace(path)


def record_submission(path: Path, identity: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('x', encoding='utf-8') as handle:
        json.dump({'identity': identity, 'state': 'submitting'}, handle, ensure_ascii=False)


class ContentUnderstanding:
    def __init__(self, config: dict, transport=None):
        self.endpoint = (config.get('CU_ENDPOINT') or '').rstrip('/')
        if urlsplit(self.endpoint).scheme != 'https' or not config.get('CU_KEY'):
            raise ValueError('CU_ENDPOINT와 CU_KEY가 필요합니다.')
        self.version = config.get('CU_API_VERSION') or '2025-11-01'
        self.client = httpx.Client(
            headers={'Ocp-Apim-Subscription-Key': config['CU_KEY']},
            timeout=60, trust_env=False, follow_redirects=False, transport=transport)

    def close(self):
        self.client.close()

    def _url(self, path):
        return f'{self.endpoint}/contentunderstanding/{path}?api-version={self.version}'

    @staticmethod
    def _check(response):
        if response.is_error:
            try:
                error = response.json().get('error', {})
                code = error.get('code', 'unknown')
            except ValueError:
                code = 'non_json_response'
            raise RuntimeError(f'Content Understanding HTTP {response.status_code}: {code}')

    def poll(self, location: str, timeout: int = 600):
        origin = urlsplit(self.endpoint)
        target = urlsplit(location)
        if (target.scheme, target.netloc) != (origin.scheme, origin.netloc):
            raise ValueError('Operation-Location이 설정한 리소스와 다릅니다.')
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            response = self.client.get(location, headers={'x-ms-diagnostics': 'true'})
            self._check(response)
            data = response.json()
            status = data.get('status', '').lower()
            if status == 'succeeded':
                return data
            if status in {'failed', 'canceled', 'cancelled'}:
                raise RuntimeError(f'Content Understanding operation {status}')
            time.sleep(2)
        raise TimeoutError('분석이 아직 진행 중입니다. 같은 요청을 다시 보내지 말고 저장된 작업을 조회하세요.')

    def ensure_analyzer(self, definition: dict) -> str:
        analyzer_id = 'hospital_notice_eval_' + digest(definition)[:16]
        url = self._url(f'analyzers/{analyzer_id}')
        found = self.client.get(url)
        if found.status_code == 404:
            created = self.client.put(url, json=definition)
            self._check(created)
            if created.headers.get('Operation-Location'):
                self.poll(created.headers['Operation-Location'])
        else:
            self._check(found)
        ready = self.client.get(url)
        self._check(ready)
        if ready.json().get('status') != 'ready':
            raise RuntimeError('Analyzer가 아직 ready 상태가 아닙니다.')
        return analyzer_id

    def analyze(self, analyzer_id: str, image: bytes, operation_file: Path, identity: dict):
        started = time.monotonic()
        if operation_file.exists():
            operation = json.loads(operation_file.read_text(encoding='utf-8'))
            if operation['identity'] != identity:
                raise ValueError('저장된 작업의 입력·설정이 다릅니다. 새 결과 폴더를 사용하세요.')
        else:
            # Record intent before sending: an interrupted POST must not be billed twice.
            record_submission(operation_file, identity)
            response = self.client.post(
                self._url(f'analyzers/{analyzer_id}:analyze') + '&stringEncoding=codePoint',
                json={'inputs': [{'data': base64.b64encode(image).decode()}]},
                headers={'x-ms-diagnostics': 'true'})
            self._check(response)
            location = response.headers.get('Operation-Location')
            if not location:
                raise RuntimeError('Operation-Location이 없습니다. 자동 재전송하지 않습니다.')
            operation = {'identity': identity, 'state': 'accepted', 'location': location}
            write_json(operation_file, operation)
        if not operation.get('location'):
            raise RuntimeError('이전 요청의 접수 여부를 확인할 수 없어 자동 재전송을 막았습니다.')
        result = self.poll(operation['location'])
        return result, time.monotonic() - started
