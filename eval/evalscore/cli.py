"""명령줄 실행: 정답 시트와 비교군별 예측 폴더를 채점해 결과표를 쓴다."""
import argparse
import csv
import datetime
import hashlib
import json
import platform
import sys
from pathlib import Path

from .aggregate import summarize
from .evaluate import evaluate_doc
from .exclusions import ExclusionError, apply_exclusions, load_exclusions
from .plans import load_plans
from .report import summary_markdown, write_outputs
from .truth import build_truth

# 평가시트의 확인 상태 값: 현재 시트는 '확인'/'미확인'을 쓰고, 설계서에는 '확정'이 있다.
CONFIRMED_STATUSES = ('확정', '확인')


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _dir_fingerprint(directory: Path) -> dict:
    files = sorted(Path(directory).glob('*.json'))
    digest = hashlib.sha256()
    for path in files:
        digest.update(path.name.encode('utf-8'))
        digest.update(_sha256(path).encode('ascii'))
    return {'files': len(files), 'sha256': digest.hexdigest()}


def _parse_variant(text: str) -> tuple[str, Path]:
    if '=' not in text:
        raise argparse.ArgumentTypeError('--variant는 이름=폴더 형식이어야 합니다. 예: C=data/runs/C')
    name, folder = text.split('=', 1)
    return name.strip(), Path(folder.strip())


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description='A/B/C 비교 평가 채점 (정답: 평가시트 CSV, 예측: VisitPlan JSON 폴더)')
    parser.add_argument('--events', required=True, type=Path, help='② 일정별 시트 CSV')
    parser.add_argument('--docs', type=Path, help='① 문서별 시트 CSV (범위·용도·확인 상태)')
    parser.add_argument('--variant', action='append', required=True, type=_parse_variant,
                        help='비교군 이름=예측 폴더 ({문서ID}.plan.json). 여러 번 지정')
    parser.add_argument('--out', required=True, type=Path, help='결과 폴더')
    parser.add_argument('--usage', action='append', help='채점할 용도(dev, test 등). 여러 번 지정. 기본은 전체')
    parser.add_argument('--include-unconfirmed', action='store_true', help='확인 상태가 확정이 아닌 문서도 채점')
    parser.add_argument('--confirmed-status', action='append', metavar='값',
                        help='확정으로 보는 확인 상태 값. 여러 번 지정. 기본: 확정, 확인')
    parser.add_argument('--exclude-cases', type=Path, metavar='CSV',
                        help='정답이 불확실해 채점에서 뺄 칸 목록 (문서ID, 일정ID, 필드, 사유). 모든 비교군에 같이 적용')
    parser.add_argument('--planned-variants', nargs='+', metavar='이름',
                        help='보고하기로 한 비교군 전체(예: A B0 B C). 이 중 --variant로 채점하지 않은 것을 결과표 머리에 '
                             '"실행하지 않은 비교군"으로 표시한다')
    parser.add_argument('--allow-problems', action='store_true', help='정답 시트에 문제가 있어도 그 문서만 빼고 채점')
    return parser


def main(argv=None) -> int:
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8')
    args = build_parser().parse_args(argv)
    docs, problems = build_truth(args.events, args.docs)
    confirmed_values = tuple(args.confirmed_status or CONFIRMED_STATUSES)

    problem_docs = {p.doc_id for p in problems}
    if problems:
        print(f'정답 시트에 고칠 곳이 {len(problems)}건 있습니다. (잘못된 정답은 채점 전에 먼저 고쳐야 합니다)')
        for p in problems:
            print(f'  - 문서 {p.doc_id} 일정 {p.event_id} · {p.column} = "{p.value}": {p.message}')
        if not args.allow_problems:
            return 2

    excluded = {'정답 시트 문제': len(problem_docs)}
    selected = {}
    for doc_id, doc in docs.items():
        if doc_id in problem_docs:
            continue
        if args.docs and not args.include_unconfirmed and doc.confirm_status not in confirmed_values:
            excluded['확인 상태가 확정이 아님'] = excluded.get('확인 상태가 확정이 아님', 0) + 1
            continue
        if args.usage and doc.usage not in args.usage:
            excluded['용도가 대상이 아님'] = excluded.get('용도가 대상이 아님', 0) + 1
            continue
        selected[doc_id] = doc
    if not selected:
        print('채점할 문서가 없습니다. 확인 상태·용도 조건을 확인하세요.')
        return 2

    exclusions = []
    if args.exclude_cases:
        try:
            exclusions = load_exclusions(args.exclude_cases)
        except ExclusionError as error:
            print(f'제외 목록에 고칠 곳이 있습니다:\n{error}')
            return 2

    results, variant_info = {}, {}
    for name, folder in args.variant:
        plans = load_plans(folder)
        results[name] = [evaluate_doc(name, doc, plans.get(doc_id)) for doc_id, doc in sorted(selected.items())]
        variant_info[name] = {'folder': str(folder), **_dir_fingerprint(folder),
                              'extra_plans_not_in_truth': len([d for d in plans if d not in selected])}
    removed, unused = apply_exclusions(results, exclusions)
    summaries = [summarize(name, results[name]) for name, _ in args.variant]

    meta = {
        '채점 문서': len(selected),
        '제외': ', '.join(f'{k} {v}' for k, v in excluded.items() if v) or '없음',
        '비교군': ', '.join(n for n, _ in args.variant),
        '용도': ', '.join(args.usage) if args.usage else '전체',
    }
    scored = [name for name, _ in args.variant]
    not_run = [name for name in dict.fromkeys(args.planned_variants or []) if name not in scored]
    if not_run:
        meta['실행하지 않은 비교군'] = ', '.join(not_run) + ' (이 결과표에는 실행한 비교군만 있다)'
    if exclusions:
        first = args.variant[0][0]
        meta['제외한 칸'] = f"{sum(1 for r in removed if r['variant'] == first)}칸 (사유와 목록: excluded_cases.csv)"
    written = write_outputs(args.out, summaries, results, meta, removed)
    if exclusions:
        columns = ['variant', 'doc_id', 'truth_event_id', 'field', 'outcome_before', 'reason']
        with open(args.out / 'excluded_cases.csv', 'w', encoding='utf-8-sig', newline='') as handle:
            writer = csv.DictWriter(handle, fieldnames=columns)
            writer.writeheader()
            writer.writerows(removed)
        written = {**written, 'excluded_cases': str(args.out / 'excluded_cases.csv')}
        if unused:
            print(f'적용되지 않은 제외 항목 {len(unused)}건: ' + ', '.join(f'{e.doc_id}/{e.event_id or "*"}/{e.field or "*"}' for e in unused))
    manifest = {
        'created_at': datetime.datetime.now(datetime.timezone.utc).isoformat(timespec='seconds'),
        'python': platform.python_version(),
        'events_csv': {'path': str(args.events), 'sha256': _sha256(args.events)},
        'docs_csv': {'path': str(args.docs), 'sha256': _sha256(args.docs)} if args.docs else None,
        'exclude_cases': ({'path': str(args.exclude_cases), 'sha256': _sha256(args.exclude_cases),
                           'entries': len(exclusions), 'unused': len(unused)} if exclusions else None),
        'usage': args.usage, 'include_unconfirmed': args.include_unconfirmed, 'confirmed_statuses': list(confirmed_values),
        'documents': len(selected), 'excluded': excluded, 'variants': variant_info, 'not_run_variants': not_run,
        'written': written,
    }
    (args.out / 'run.json').write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding='utf-8')
    print(summary_markdown(summaries, meta, results, removed))
    print(f'결과 파일: {args.out} (summary.md, cases.csv, errors.csv, docs.csv, run.json)')
    return 0
