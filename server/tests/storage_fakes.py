"""Thread-safe Blob boundary fake with Azure create/CAS semantics."""
import hashlib
import threading
from types import SimpleNamespace
from azure.core.exceptions import ResourceExistsError, ResourceModifiedError, ResourceNotFoundError


class MemoryContainer:
    def __init__(self):
        self.files = {}
        self.tags = {}
        self.lock = threading.Lock()

    def upload_blob(self, *, name, data, overwrite, content_settings, etag=None, match_condition=None, tags=None):
        with self.lock:
            current = self.files.get(name)
            if etag is not None and (current is None or hashlib.sha256(current).hexdigest() != etag):
                raise ResourceModifiedError('synthetic stale ETag')
            if not overwrite and current is not None:
                raise ResourceExistsError('synthetic duplicate')
            self.files[name] = data
            if tags is not None:
                self.tags[name] = dict(tags)

    def download_blob(self, name):
        with self.lock:
            if name not in self.files:
                raise ResourceNotFoundError('synthetic missing')
            data = self.files[name]
        return SimpleNamespace(readall=lambda: data,
                               properties=SimpleNamespace(etag=hashlib.sha256(data).hexdigest()))

    def get_blob_client(self, name):
        container = self
        class MemoryBlobClient:
            def get_blob_tags(self):
                with container.lock:
                    if name not in container.files:
                        raise ResourceNotFoundError('synthetic missing')
                    return dict(container.tags.get(name, {}))

            def set_blob_tags(self, tags):
                with container.lock:
                    if name not in container.files:
                        raise ResourceNotFoundError('synthetic missing')
                    container.tags[name] = dict(tags)
        return MemoryBlobClient()

    def list_blobs(self):
        with self.lock:
            return [SimpleNamespace(name=name) for name in self.files]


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
    def failed_attempts(self):
        return 0
    def release_for_retry(self, _code):
        pass
