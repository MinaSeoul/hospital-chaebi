"""A/B/C 비교 평가 실행기 (B0 검증 전 / B 현재 검증 / C 검증·최적화 레이어).

점검만(호출 없음):
  python eval/run_variants.py --usage 학습 --max-docs 3
실제 호출(비용 발생):
  python eval/run_variants.py --usage 학습 --max-docs 3 --execute
결과를 채점:
  python eval/score.py --events data/eval/events.csv --docs data/eval/docs.csv \
    --variant B0=data/eval/runs/B0 --variant B=data/eval/runs/B --out data/eval/results/dev
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from evalrun.cli import main  # noqa: E402

if __name__ == '__main__':
    sys.exit(main())
