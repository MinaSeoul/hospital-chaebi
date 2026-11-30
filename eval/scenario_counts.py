"""평가시트(① 문서별, ② 일정별 CSV)에서 시나리오별 건수를 센다.

사용: python eval/scenario_counts.py --events data/eval/events.csv --docs data/eval/docs.csv [--out data/eval/scenario_counts.md]
"""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from evalscore.scenarios import collect, markdown  # noqa: E402


def main(argv=None) -> int:
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8')
    parser = argparse.ArgumentParser(description='평가시트 시나리오별 건수 집계')
    parser.add_argument('--events', required=True, type=Path)
    parser.add_argument('--docs', required=True, type=Path)
    parser.add_argument('--out', type=Path, help='마크다운 저장 경로 (없으면 화면에만 출력)')
    args = parser.parse_args(argv)
    text = markdown(collect(args.events, args.docs))
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(text, encoding='utf-8')
    print(text)
    return 0


if __name__ == '__main__':
    sys.exit(main())
