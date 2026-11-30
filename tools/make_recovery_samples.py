"""Make unambiguous synthetic hospital notices locally; never calls Azure.

Run from the repository root:
    python -m tools.make_recovery_samples

The old appointment_sample.png and its recorded OCR fixtures are preserved.
"""
import argparse
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont


ROOT = Path(__file__).resolve().parents[1]
SAMPLES = (
    ('recovery-clinic-01.png', '2026년 12월 7일', '내과', '본관 2층 내과 접수'),
    ('recovery-clinic-02.png', '2026년 12월 8일', '정형외과', '본관 3층 정형외과 접수'),
)


def font_path(requested: Path | None) -> Path:
    candidates = [requested] if requested else [
        Path('C:/Windows/Fonts/malgun.ttf'),
        Path('/mnt/c/Windows/Fonts/malgun.ttf'),
        Path('/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc'),
    ]
    for candidate in candidates:
        if candidate and candidate.is_file():
            return candidate
    raise FileNotFoundError('한국어 글꼴을 찾지 못했습니다. --font로 TTF/TTC 경로를 지정해 주세요.')


def generate(output_dir: Path, font: Path) -> list[Path]:
    output_dir.mkdir(parents=True, exist_ok=True)
    title_font = ImageFont.truetype(str(font), 52)
    note_font = ImageFont.truetype(str(font), 27)
    body_font = ImageFont.truetype(str(font), 36)
    outputs = []
    for filename, date, department, location in SAMPLES:
        image = Image.new('RGB', (1200, 1600), 'white')
        draw = ImageDraw.Draw(image)
        lines = [
            (64, '병원명: 가상병원', title_font),
            (145, '개발용 가상 문서 / 실제 예약·의료 지침이 아닙니다', note_font),
            (260, f'진료일: {date}', body_font),
            (346, '진료 시각: 오전 9시 30분', body_font),
            (432, '도착 시각: 오전 9시', body_font),
            (518, f'진료과: {department}', body_font),
            (604, f'장소: {location}', body_font),
            (690, '준비물: 예약 안내문을 가져오세요.', body_font),
        ]
        for y, text, face in lines:
            box = draw.textbbox((60, y), text, font=face)
            if box[0] < 0 or box[2] > 1140 or box[3] > 1540:
                raise ValueError('글자가 이미지 여백을 벗어납니다. 한국어 글꼴을 확인해 주세요.')
            draw.text((60, y), text, fill='black', font=face)
        output = output_dir / filename
        image.save(output, 'PNG')
        outputs.append(output)
    return outputs


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output-dir', type=Path, default=ROOT / 'data/recovery-samples')
    parser.add_argument('--font', type=Path)
    args = parser.parse_args()
    for path in generate(args.output_dir, font_path(args.font)):
        print(path.resolve())
    print('로컬 이미지 생성만 완료했습니다. Azure OCR·Vision 검증은 실행하지 않았습니다.')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
