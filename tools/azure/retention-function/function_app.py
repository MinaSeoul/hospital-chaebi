"""Timer deployment wrapper. No patient text, blob names or secrets in logs."""
import json
import logging
import os

import azure.functions as func

app = func.FunctionApp()
logging.getLogger('azure').setLevel(logging.WARNING)


@app.timer_trigger(schedule='%RETENTION_SCHEDULE%', arg_name='timer',
                   run_on_startup=False, use_monitor=True)
def cleanup_expired_payloads(timer: func.TimerRequest):
    apply = os.environ.get('RETENTION_CLEANUP_APPLY', 'false').lower() == 'true'
    try:
        from azure.storage.blob import BlobServiceClient
        from chaebi_retention.cleanup import sweep
        with BlobServiceClient.from_connection_string(os.environ['BLOB_CONNECTION_STRING'],
                                                      connection_timeout=5, read_timeout=10,
                                                      retry_total=2, logging_enable=False) as client:
            result = sweep(client.get_container_client('uploads'), client.get_container_client('results'),
                           apply=apply, limit=int(os.environ.get('RETENTION_CLEANUP_LIMIT', '1000')))
        logging.info('Retention cleanup apply=%s counts=%s', apply, json.dumps(result, sort_keys=True))
    except Exception as error:
        logging.error('Retention cleanup failed error_type=%s', type(error).__name__)
        # Do not let the host log raw SDK exceptions with URLs/credentials.
        raise RuntimeError('Retention cleanup failed; review configuration and protected records') from None
