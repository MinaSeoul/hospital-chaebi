"""Minimal JSON/CAS boundary for the standalone retention worker."""
import json

from azure.core import MatchConditions
from azure.core.exceptions import ResourceNotFoundError
from azure.storage.blob import ContentSettings


def _read(container, name):
    try:
        download = container.download_blob(name)
        return json.loads(download.readall()), download.properties.etag
    except ResourceNotFoundError:
        return None, None


def _write(container, name, value, etag=None):
    options = {'overwrite': etag is not None}
    if etag is not None:
        options.update(etag=etag, match_condition=MatchConditions.IfNotModified)
    container.upload_blob(name=name,
                          data=json.dumps(value, ensure_ascii=False, allow_nan=False).encode(),
                          content_settings=ContentSettings(content_type='application/json'), **options)
