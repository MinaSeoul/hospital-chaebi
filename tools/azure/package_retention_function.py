"""Build a source-only deployment ZIP, without credentials or patient files."""
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED

ROOT = Path(__file__).resolve().parents[2]
OUTPUT = ROOT / 'data/build/retention-function.zip'


def main():
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    files = {
        'server/services/retention_cleanup.py': 'chaebi_retention/cleanup.py',
        'server/services/retention_blob_json.py': 'chaebi_retention/retention_blob_json.py',
        'server/services/retention_constants.py': 'chaebi_retention/retention_constants.py',
    }
    with ZipFile(OUTPUT, 'w', ZIP_DEFLATED) as archive:
        archive.writestr('chaebi_retention/__init__.py', '')
        for source, name in files.items():
            archive.write(ROOT / source, name)
        for name in ['function_app.py', 'host.json', 'requirements.txt']:
            archive.write(ROOT / 'tools/azure/retention-function' / name, name)
    print(OUTPUT)


if __name__ == '__main__':
    main()
