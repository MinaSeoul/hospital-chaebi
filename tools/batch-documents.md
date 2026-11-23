# Android 문서 일괄 처리

USB로 연결한 개발 앱에서 앨범 보정, 기기 내 OCR, QR·바코드 탐지, 개인정보 가림을 실행한다. 서버와 Azure는 사용하지 않는다. 일반 앱 화면에는 메뉴를 추가하지 않는다.

## 실행

스캔·OCR·바코드 모듈이 포함된 Android 개발 앱이 필요하다. Metro를 8081 포트로 실행하고 휴대폰 잠금을 해제한 뒤 개발 앱을 Metro에 연결한다.

```powershell
cd app
npm run start:dev -- --localhost --port 8081
```

Drive에서 받은 원본 폴더를 프로젝트의 `data/` 아래에 두고, 프로젝트 루트의 다른 터미널에서 실행한다. 하위 폴더를 재귀 탐색한다. JPG, PNG, HEIC, HEIF, WebP를 받으며 실제 디코딩 지원 여부는 기기에서 확인한다.

```powershell
python tools/batch_documents.py --input data/device-batch/sources --limit 3
# 표본 검수 후 전체 실행
python tools/batch_documents.py --input data/device-batch/sources --all
```

`--limit` 기본값은 3이다. 여러 폴더에서 번갈아 표본을 선택한다. `--adb`, `--serial`, `--output`으로 ADB 위치, 기기, 결과 경로를 지정할 수 있다. Metro가 다른 포트를 사용하면 `--metro-port 8082`처럼 지정한다.

## 결과

- `data/device-batch/runs/<실행 ID>/unreviewed/`: 원본 폴더 구조를 유지한 가림 JPEG와 처리 기록.
- `sources.json`: 원본 경로·해시·기기 정보.
- `results.json`: 처리 상태, 보정 좌표, 가림 개수·위치, 실패 단계, 결과 해시.
- 글자 원문과 QR·바코드 내용은 기록하지 않는다. Drive 업로드는 하지 않는다.

사진은 한 장씩 독립적으로 처리한다. 다른 파일의 환자 정보는 탐지에 사용하지 않는다. 보정 경계를 찾지 못하면 자르지 않고 `boundary_not_found`로 표시한다. 감지한 영역이 이미지 면적의 65% 미만이면 내부 표 오인 가능성이 있어 자르지 않고 `boundary_too_small`로 표시한다. 이 기준은 일괄 처리의 보수적인 선택 규칙이며 정확도를 보장하는 점수가 아니다. 인식·코드 탐지가 실패하면 해당 장은 실패로 남기며 가림 결과를 내보내지 않는다.

`crop=corrected`인 결과에만 자르기·원근 보정이 적용된다. `original_*`은 사진 전체 범위를 유지한다는 뜻이다. 두 경우 모두 앱과 같은 컬러 화이트닝과 글자 방향 판독 후 OCR·가림을 실행한다. `enhancement=color_whitening`, `orientation={degrees,status}`를 기록한다. 이미 밝은 사진은 밝기를 유지한다. 방향이 불확실하면 회전하지 않고 `orientation_uncertain` 경고를 남긴다. 가로·세로 비율로 방향을 결정하지 않는다. 실행 종료 시 원근 보정·전체 범위 유지·실패 건수를 따로 집계한다. Android는 인쇄된 선만 잡혔을 때 대비가 낮은 종이 외곽을 추가 탐색한다.

모든 결과는 **검수 전**이다. 보정 범위, 개인정보 누락, 예약일·장소의 과도한 가림을 확인한 뒤 평가 데이터로 사용한다. 수동 모서리 조정과 수동 가림은 일괄 처리에 포함하지 않는다.

완료된 결과를 PC로 복사한 뒤 해당 실행의 기기 입력·출력 파일을 삭제한다. 중단하면 완료된 PC 결과와 기기 내 실행 파일이 남는다. 재실행은 새 실행 ID로 시작한다. 처리 중에는 USB 연결 시 화면 유지 설정을 적용하고 종료 시 기존 값으로 복원한다. 앱을 닫거나 직접 잠그지 않는다.
