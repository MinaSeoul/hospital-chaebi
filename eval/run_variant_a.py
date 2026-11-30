"""비교군 A 실행기: 가린 이미지를 상용 멀티모달 모델에 단독으로 보내 같은 출력 형식으로 받는다 (OCR·서버 검증 없음).

점검만(호출 없음):
  python eval/run_variant_a.py --usage 학습 --ids-file data/eval/dev_candidates_30_2026-11-28.txt
실제 호출(비용 발생, 모델 확정 후):
  python eval/run_variant_a.py --usage 학습 --ids-file ... --deployment <배포이름> --execute --max-cost-krw 1500
채점 (B0, B와 함께):
  python eval/score.py ... --variant A=data/eval/runs/A --variant B0=data/eval/runs/B0 --variant B=data/eval/runs/B
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from evalrun.cli_a import main  # noqa: E402

if __name__ == '__main__':
    sys.exit(main())
