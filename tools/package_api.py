"""Build an explicit runtime ZIP and run offline checks against its extracted code."""
import argparse
from pathlib import Path
import subprocess
import sys
import tempfile
import shutil
from zipfile import ZipFile, ZIP_DEFLATED

ROOT = Path(__file__).resolve().parents[1]
RUNTIME_FILES = (
    'server/schemas/preparation_links.py', 'server/services/preparation_matching.py',
    'server/services/preparation_phase.py', 'server/services/preparation_care_context.py',
    'requirements.txt', 'server/requirements.txt', 'server/requirements-ocr.txt',
    'server/requirements-speech.txt', 'server/requirements-whisper.txt',
    'server/__init__.py', 'server/main.py',
    'server/routers/documents.py', 'server/routers/plans.py',
    'server/routers/operations.py', 'server/routers/speech.py', 'server/routers/plain.py',
    'server/routers/layout.py',
    'server/schemas/visit_plan.py', 'server/services/__init__.py',
    'server/services/blob.py', 'server/services/custom_fields.py',
    'server/services/document_analysis.py', 'server/services/document_intelligence.py',
    'server/services/document_images.py',
    'server/services/ocr_recheck.py', 'server/services/instruction_linking.py',
    'server/services/visual_reading.py',
    'server/services/reading_resolution.py', 'server/services/reading_materiality.py',
    'server/services/reading_selection.py',
    'server/services/citation_relocation.py',
    'server/services/reading_uncertainty.py',
    'server/services/text_presentation.py',
    'server/services/evidence_validation.py', 'server/services/evidence_text.py',
    'server/services/event_validation.py', 'server/services/event_merge.py',
    'server/services/event_kinds.py',
    'server/services/reservation_date.py', 'server/services/extraction_repair.py',
    'server/services/source_confirmation.py',
    'server/services/instruction_validation.py',
    'server/services/instruction_presentation.py',
    'server/services/table_instructions.py',
    'server/services/instruction_preparation.py',
    'server/services/instruction_citations.py',
    'server/services/instruction_marks.py',
    'server/services/selection_validation.py',
    'server/services/validation_result.py', 'server/services/reading_validation.py',
    'server/services/interpretation_validation.py', 'server/services/instruction_review.py',
    'server/services/layout_ocr.py',
    'server/services/ocr_support.py', 'server/services/plan_builder.py',
    'server/services/plan_inputs.py', 'server/services/plan_repository.py',
    'server/services/vision.py', 'server/services/vision_cache.py',
    'server/services/operations.py',
    'server/services/retention.py', 'server/services/retention_constants.py',
    'server/services/retention_cleanup.py', 'server/services/retention_blob_json.py',
    'server/services/plain_guide.py',
    'server/services/guide_layout.py',
    'server/data/medicine_terms.json',
    'server/services/device_access.py',
    'server/services/speech.py', 'server/services/speech_azure.py',
    'server/services/speech_tts.py', 'server/services/speech_whisper.py',
    'schema/examples/EX_NORMAL_001_v1_final_evidence_review.json',
)


def package(output: Path):
    output = output.resolve()
    output.parent.mkdir(parents=True, exist_ok=True)
    with ZipFile(output, 'w', ZIP_DEFLATED) as archive:
        for name in RUNTIME_FILES:
            source = ROOT / name
            if not source.is_file() or source.is_symlink():
                raise ValueError(f'Missing or linked runtime file: {name}')
            archive.write(source, name)
    with tempfile.TemporaryDirectory(prefix='chaebi-package-') as folder:
        destination = Path(folder)
        with ZipFile(output) as archive:
            assert set(archive.namelist()) == set(RUNTIME_FILES)
            for name in RUNTIME_FILES:
                assert archive.read(name) == (ROOT / name).read_bytes()
            archive.extractall(destination)
        # Every relative requirements include must exist inside the ZIP.
        for source in destination.rglob('*requirements*.txt'):
            for line in source.read_text(encoding='utf-8').splitlines():
                if line.startswith('-r '):
                    assert (source.parent / line[3:].strip()).is_file(), line
        # Test code is verification-only and is never included in the ZIP.
        shutil.copytree(ROOT/'server/tests', destination/'server/tests', ignore=shutil.ignore_patterns('__pycache__'))
        shutil.copytree(ROOT/'eval', destination/'eval', ignore=shutil.ignore_patterns('__pycache__'))
        shutil.copyfile(ROOT/'schema/examples/EX_PREPARATION_GUIDE_001_v1.json',
                        destination/'schema/examples/EX_PREPARATION_GUIDE_001_v1.json')
        shutil.copyfile(ROOT/'schema/examples/EX_CARE_GUIDE_001_v1.json',
                        destination/'schema/examples/EX_CARE_GUIDE_001_v1.json')
        (destination/'tools').mkdir()
        shutil.copyfile(ROOT/'tools/run_offline_checks.py', destination/'tools/run_offline_checks.py')
        shutil.copyfile(ROOT/'tools/backfill_upload_retention_tags.py', destination/'tools/backfill_upload_retention_tags.py')
        completed = subprocess.run(
            [sys.executable, '-B', '-X', 'utf8', str(destination/'tools/run_offline_checks.py')],
            cwd=destination, capture_output=True, text=True, encoding='utf-8', timeout=180,
        )
        if completed.returncode:
            print(completed.stdout)
            print(completed.stderr, file=sys.stderr)
            raise RuntimeError('Extracted deployment ZIP failed offline verification')
        print(completed.stdout.strip())
        print('\n'.join(completed.stderr.strip().splitlines()[-4:]))
    print(f'Validated deployment ZIP: {len(RUNTIME_FILES)} runtime files; extracted offline pipeline passed.')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    package(parser.parse_args().output)
