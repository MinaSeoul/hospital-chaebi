---
name: 병원채비
colors:
  background: "#F2FFF9"
  primary-container: "#C9F2E2"
  accent: "#7ED9B7"
  brand-green: "#2E9C7C"
  primary: "#1F4B3E"
  on-primary: "#FFFFFF"
  surface: "#FFFFFF"
  on-surface: "#182722"
  muted: "#455C53"
  outline: "#71877D"
  warning: "#8A4B00"
  warning-container: "#FFF4E5"
  error: "#B3261E"
  error-container: "#FFF0EF"
typography:
  headline-lg:
    fontFamily: Pretendard
    fontSize: 30px
    fontWeight: 700
    lineHeight: 1.4
  headline-md:
    fontFamily: Pretendard
    fontSize: 24px
    fontWeight: 700
    lineHeight: 1.4
  title-md:
    fontFamily: Pretendard
    fontSize: 22px
    fontWeight: 700
    lineHeight: 1.45
  body-lg:
    fontFamily: Pretendard
    fontSize: 18px
    fontWeight: 500
    lineHeight: 1.6
  label-lg:
    fontFamily: Pretendard
    fontSize: 20px
    fontWeight: 700
    lineHeight: 1.4
  label-md:
    fontFamily: Pretendard
    fontSize: 16px
    fontWeight: 600
    lineHeight: 1.5
spacing:
  xs: 8px
  sm: 12px
  md: 16px
  lg: 24px
  xl: 32px
rounded:
  sm: 12px
  md: 16px
components:
  button-primary:
    backgroundColor: "{colors.primary}"
    textColor: "{colors.on-primary}"
    typography: "{typography.label-lg}"
    rounded: "{rounded.sm}"
    padding: 16px
  button-secondary:
    backgroundColor: "{colors.primary-container}"
    textColor: "{colors.primary}"
    typography: "{typography.label-lg}"
    rounded: "{rounded.sm}"
    padding: 16px
  schedule-card:
    backgroundColor: "{colors.surface}"
    textColor: "{colors.on-surface}"
    typography: "{typography.body-lg}"
    rounded: "{rounded.md}"
    padding: 20px
---

# 병원채비 디자인 시스템

## Overview

병원채비는 고령 환자가 병원 안내문을 촬영하고 날짜·시간·장소·준비사항을 확인하는 한국어 모바일 앱이다. 토스에서 참고할 원칙은 넉넉한 여백, 한눈에 들어오는 정보 순서, 화면에서 가장 중요한 행동이 바로 보이는 구성이다. 병원채비의 민트색과 날짜·장소 중심 일정 카드로 고유한 화면을 만든다.

## Colors

| 색상 | 용도 |
| --- | --- |
| `#F2FFF9` | 기본 화면 배경 |
| `#C9F2E2` | 보조 버튼, 선택한 날짜의 배경. 딥그린 글자와 함께 사용 |
| `#7ED9B7` | 완료 배지 배경. 딥그린 아이콘과 ‘완료’ 라벨을 함께 표시 |
| `#2E9C7C` | 밝은 배경에서 단계 표시나 아이콘에 쓰는 브랜드 초록 |
| `#1F4B3E` | 흰 글자가 올라가는 기본 버튼, 밝은 배경 위의 링크와 강조 텍스트 |

카드는 흰색, 본문은 `#182722`, 보조 설명은 `#455C53`을 쓴다. 입력란 경계에는 `#71877D`를 쓴다. ‘확인 필요’는 따뜻한 노란 배경과 갈색 글자, 오류는 옅은 붉은 배경과 짙은 붉은 글자로 표시한다. 상태에는 아이콘과 한국어 라벨을 함께 둔다.

모든 텍스트는 실제 배경과 4.5:1 이상, 의미 있는 아이콘과 조작에 필요한 경계는 인접 색상과 3:1 이상을 유지한다. `#2E9C7C` 위의 흰 글자는 약 3.4:1이므로 기본 버튼에는 딥그린을 쓴다.

## Typography

모든 화면에서 프리텐다드(Pretendard)를 사용한다. 화면 제목은 30, 섹션 제목은 24, 날짜·시간과 카드 제목은 22, 본문과 입력값은 18, 버튼은 20, 보조 라벨은 16을 기본으로 한다. Stitch 토큰은 px로 표기하고 네이티브 앱에서는 시스템 글자 크기 설정에 따라 확대한다.

한국어 본문은 왼쪽으로 정렬한다. 날짜, 시간, 장소와 버튼 문구는 줄바꿈을 허용하고 텍스트에 맞춰 카드와 버튼의 높이를 늘린다. 좁은 화면에서는 날짜·시간·장소를 세로로 배치한다.

## Layout

- 휴대폰 세로 화면을 기준으로 한 열을 사용한다. 좌우 여백 24, 카드 내부 20, 카드 사이 16, 섹션 사이 32를 기본으로 한다. 좁은 화면에서는 좌우 여백을 16까지 줄인다.
- 화면 상단에는 뒤로 가기와 제목을 둔다. 화면의 핵심 정보인 날짜·시간·장소 또는 현재 단계는 제목 바로 아래에 배치한다.
- 등록·검토 흐름의 기본 버튼은 하단 안전 영역 위에 전체 너비로 하나 배치한다. 보조 행동은 별도 줄에 두고 버튼 사이에는 12 이상을 확보한다. 하단 고정 영역만큼 스크롤 여백을 확보하고 키보드나 글자 확대 시에도 마지막 항목까지 접근할 수 있게 한다.
- 기본·보조 버튼의 최소 높이는 56, 뒤로 가기·달력 날짜·체크 항목 등 모든 조작 영역은 최소 48×48이다. 좁은 화면이나 글자 확대에서 달력과 함께 날짜별 일정 목록을 제공해 날짜를 쉽게 선택할 수 있게 한다.

## Elevation & Depth

민트 배경과 흰 카드, 카드 간 여백으로 정보 묶음을 구분한다. 하단 버튼 영역은 구분선으로 본문과 나누고, 선택 시에는 배경색과 함께 체크 표시 또는 ‘선택됨’ 라벨을 사용한다.

## Shapes

카드 모서리는 16, 버튼과 입력란은 12로 둥글게 한다. 일정 카드는 전체를 누를 수 있게 하고 ‘일정 자세히 보기’처럼 행동을 설명하는 문구를 넣는다.

## Motion & Micro-interaction

탭·선택·저장에는 색상과 문구로 즉시 반응한다. 분석 중에는 ‘안내문에서 날짜와 장소를 찾고 있어요’처럼 현재 상태를 보여준다. 재시도가 가능하면 해당 화면에 행동 버튼을 표시한다. 시스템의 동작 줄이기 설정을 따른다.

## Voice & Content Strategy

‘문서 업로드’는 ‘안내문 보내기’, ‘TTS’는 ‘읽어주기’처럼 익숙한 말로 쓴다. 버튼에는 ‘안내문 촬영하기’, ‘일정 저장하기’처럼 행동을 적는다. 날짜와 시간은 ‘12월 3일 목요일’, ‘오전 9시 30분’처럼 읽기 쉽게 표기한다. 추출한 정보가 불확실하면 해당 값 옆에 ‘확인 필요’를 붙이고 ‘안내문에서 확인하기’를 제공한다.

## Components

- **홈과 일정** — 가장 가까운 병원 일정을 위에 둔다. 카드에 진료·검사 이름, 날짜, 시간, 장소를 표시한다. ‘안내문 촬영하기’를 기본 버튼으로 두고 ‘일정 직접 입력하기’는 별도 줄에 배치한다. 일정이 없을 때는 ‘등록한 일정이 없어요’와 등록 행동을 보여준다.
- **촬영과 개인정보 가림** — 촬영 또는 앨범 선택 후 ‘보내기 전에’ 화면에서 가린 사진을 보여준다. 가림 영역과 편집 조작을 쉽게 찾을 수 있게 하고 ‘가린 사진 보내기’를 하단에 둔다.
- **일정표와 상세 안내** — 여러 일정은 시간순 세로 목록으로 배치한다. 상세 화면 상단에는 날짜·시간·장소, 그 아래에는 준비사항과 안내문 근거를 둔다. ‘읽어주기’는 상세 요약 가까이에 두고 재생 중에는 ‘읽기 중지’로 표시한다.
- **준비 체크리스트** — 항목 전체를 눌러 체크한다. 체크 표시와 ‘완료’로 상태를 나타내고 완료한 항목도 읽을 수 있게 유지한다. 금식 등 중요한 준비는 준비 목록 상단에 별도 제목과 함께 표시한다.
- **일정 입력과 수정** — 입력란 위에 이름·날짜·시간·장소 같은 라벨을 계속 표시한다. 오류 문구는 해당 입력란 아래에서 수정 방법을 안내한다. 저장은 하단의 ‘일정 저장하기’로 표시한다.

## Do's and Don'ts

- 첫 화면에서 가장 가까운 일정과 다음 행동이 보이게 한다. 핵심 일정과 준비사항은 화면에 글자로 표시하고 음성으로도 접근할 수 있게 한다.
- 글자 크기 200%에서 날짜·장소·준비사항·버튼이 잘리지 않고 스크롤과 줄바꿈으로 접근되는지 확인한다. 화면 읽기 순서는 화면에 보이는 순서와 맞춘다.
- 아이콘만 있는 주요 행동, 연한 민트색 본문, 같은 강조도로 나란히 놓인 기본 버튼을 피한다.
