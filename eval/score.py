"""A/B/C 비교 평가 채점 실행 파일.

사용 예 (저장소 루트에서):
  python eval/score.py --events data/eval/events.csv --docs data/eval/docs.csv \
      --variant B0=data/eval/runs/B0 --variant B=data/eval/runs/B --variant C=data/eval/runs/C \
      --usage dev --out data/eval/results/dev

정답은 평가시트 ②일정별 시트(--events)와 ①문서별 시트(--docs)를 CSV로 내보낸 파일이고,
예측은 비교군마다 `{문서ID}.plan.json`(VisitPlan)을 모은 폴더다. 설명은 eval/evalscore/README.md.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from evalscore.cli import main  # noqa: E402

if __name__ == '__main__':
    sys.exit(main())
