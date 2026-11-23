"""Thread-safe Blob boundary fake with Azure create/CAS semantics."""
import hashlib
import threading
from types import SimpleNamespace
from azure.core.exceptions import ResourceExistsError, ResourceModifiedError, ResourceNotFoundError


class MemoryContainer:
    def __init__(self):
        self.files = {}
        self.lock = threading.Lock()

    def upload_blob(self, *, name, data, overwrite, content_settings, etag=None, match_condition=None):
        with self.lock:
            current = self.files.get(name)
            if etag is not None and (current is None or hashlib.sha256(current).hexdigest() != etag):
                raise ResourceModifiedError('synthetic stale ETag')
            if not overwrite and current is not None:
                raise ResourceExistsError('synthetic duplicate')
            self.files[name] = data

    def download_blob(self, name):
        with self.lock:
            if name not in self.files:
                raise ResourceNotFoundError('synthetic missing')
            data = self.files[name]
        return SimpleNamespace(readall=lambda: data,
                               properties=SimpleNamespace(etag=hashlib.sha256(data).hexdigest()))


class UnitClaim:
    """Journal boundary stub for existing router-only unit tests."""
    def __init__(self, result_id):
        self.result_id = result_id
        self.operation_id = 'synthetic-unit-operation'
    def __iter__(self):
        return iter((self.result_id, None))
    def start(self):
        pass
    def stage(self, _payload, **_metadata):
        pass
    def reject(self, _code):
        pass
    def complete(self):
        pass
    def failed(self):
        pass
