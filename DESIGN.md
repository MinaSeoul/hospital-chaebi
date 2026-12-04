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
  warning: "#A61B5B"
  warning-container: "#FDF0F5"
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

병원채비는 고령 환자가 병원 안내문을 촬영하고 날짜·시간·장소·준비사항을 확인하는 한국어 모바일 앱이다. 토스의 공개 제품 원칙을 참고해 화면마다 환자가 먼저 읽을 핵심을 하나 정한다. 제목으로 그 핵심을 전달하고, 필요한 정보와 다음 행동을 읽는 순서대로 배치한다. 병원채비의 시각적 특징은 밝은 민트 바탕, 흰 정보 영역, 딥그린 버튼, 확인과 주의에 쓰는 로즈, 큰 프리텐다드 글자다. [토스 제품 원칙](https://toss.tech/article/design-motivation)

### Stitch에서 기존 화면 다듬기

기존 병원채비 화면 캡처와 화면설계서를 기준으로 한 화면씩 수정한다. 화면에 있는 정보, 주요 버튼과 보조 버튼의 순서, 화면 이동을 유지한다. 제목과 핵심 값의 크기 차이, 텍스트 왼쪽 기준선, 섹션 사이 여백, 버튼 스타일로 위계를 만든다. 이미 확정한 홈을 다른 화면의 스타일 기준으로 쓴다.

## Colors

| 색상 | 용도 |
| --- | --- |
| `#F2FFF9` | 기본 화면 배경 |
| `#C9F2E2` | 보조 버튼, 선택한 날짜의 배경. 딥그린 글자와 함께 사용 |
| `#7ED9B7` | 완료 배지 배경. 딥그린 아이콘과 ‘완료’ 라벨을 함께 표시 |
| `#2E9C7C` | 밝은 배경에서 단계 표시나 아이콘에 쓰는 브랜드 초록 |
| `#1F4B3E` | 흰 글자가 올라가는 기본 버튼, 밝은 배경 위의 링크와 강조 텍스트 |

카드는 흰색, 본문은 `#182722`, 보조 설명은 `#455C53`을 쓴다. 입력란 경계에는 `#71877D`를 쓴다. 날짜·시간·장소의 ‘확인 필요’와 필수 준비사항의 ‘꼭 지켜 주세요’는 로즈 글자 `#A61B5B`와 옅은 로즈 배경 `#FDF0F5`를 함께 사용한다. 가림 후보는 로즈 점선과 `rgba(236, 72, 153, 0.18)` 채움으로 표시한다. 오류는 옅은 붉은 배경과 짙은 붉은 글자로 표시한다. 상태에는 아이콘과 한국어 라벨을 함께 둔다.

모든 텍스트는 실제 배경과 4.5:1 이상, 의미 있는 아이콘과 조작에 필요한 경계는 인접 색상과 3:1 이상을 유지한다. `#2E9C7C` 위의 흰 글자는 약 3.4:1이므로 기본 버튼에는 딥그린을 쓴다.

## Typography

제목, 본문, 날짜, 입력값과 버튼 라벨에는 프리텐다드(Pretendard)를 사용한다. 웹 시안은 [Pretendard 웹폰트 스타일시트](https://cdn.jsdelivr.net/gh/orioncactus/pretendard@v1.3.9/dist/web/static/pretendard-dynamic-subset.min.css)를 로드하고, 한글 텍스트에는 `Pretendard, "Noto Sans KR", sans-serif` 순서로 적용한다. 아이콘은 기존 아이콘 폰트를 유지한다. 화면 제목은 30, 섹션 제목은 24, 날짜·시간과 카드 제목은 22, 본문과 입력값은 18, 버튼은 20, 보조 라벨은 16을 기본으로 한다. 코드에서는 `app/src/theme/index.ts`의 `typo`(display 30·headline 24·title 22·heading 20·body 18·small 16)를 가져다 쓰고, 화면마다 글자 크기 숫자를 직접 쓰지 않는다. 화면 제목은 `PageTitle`(display), 섹션 제목은 `SectionTitle`(headline)을 사용한다. Stitch 토큰은 px로 표기하고 네이티브 앱에서는 시스템 글자 크기 설정에 따라 확대한다.

한국어 본문은 왼쪽으로 정렬한다. 날짜, 시간, 장소와 버튼 문구는 줄바꿈을 허용하고 텍스트에 맞춰 카드와 버튼의 높이를 늘린다. 좁은 화면에서는 날짜·시간·장소를 세로로 배치한다.

## Layout

- 휴대폰 세로 화면을 기준으로 한 열을 사용한다. 좌우 여백 24, 카드 내부 20, 카드 사이 16, 섹션 사이 32를 기본으로 한다. 좁은 화면에서는 좌우 여백을 16까지 줄인다.
- 기존 앱의 상단 바를 기준으로 화면 이름과 뒤로 가기를 배치한다. 본문 첫 블록에는 사용자가 가장 먼저 알아야 할 정보 하나를 큰 글자로 두고, 필요한 설명을 바로 아래에 한 문장 붙인다. 예를 들어 전송 전에는 ‘가린 사진만 보내요’를 먼저 보여준다. [TDS Top](https://tossmini-docs.toss.im/tds-mobile/components/top/)
- 제목, 핵심 값, 설명은 같은 왼쪽 기준선에 맞춘다. 한 묶음 안의 간격은 8~12, 다른 묶음 사이의 간격은 24~32로 둔다. 화면설계서에 지정된 촬영 장수처럼 기존 화면의 중앙 정렬에는 해당 화면의 구성을 따른다.
- 한 화면에서 딥그린으로 채운 기본 버튼은 하나로 강조한다. 기존 화면에서 하단에 두는 ‘보내기’, ‘일정 저장’ 같은 완료 행동은 안전 영역 위에 전체 너비로 배치한다. 보조 행동은 옅은 민트 버튼이나 딥그린 텍스트 버튼으로 표시하고 기존 순서와 12 이상의 간격을 유지한다. 하단 고정 영역만큼 스크롤 여백을 확보한다. [TDS BottomCTA](https://tossmini-docs.toss.im/tds-mobile/components/BottomCTA/check-first/)
- 기본·보조 버튼의 최소 높이는 56, 뒤로 가기·달력 날짜·체크 항목 등 모든 조작 영역은 최소 48×48이다. 좁은 화면이나 글자 확대에서 달력과 함께 날짜별 일정 목록을 제공해 날짜를 쉽게 선택할 수 있게 한다.

## Elevation & Depth

한 주제의 반복 항목은 하나의 흰 영역에서 행으로 묶고, 필요할 때 얇은 구분선을 쓴다. 사진 확인이나 개별 일정처럼 따로 확인해야 할 묶음에는 흰 카드를 사용한다. 경계와 여백을 기본으로 쓰고 그림자는 최소화한다. 하단 버튼 영역은 구분선으로 본문과 나누고, 선택 시에는 배경색과 함께 체크 표시 또는 ‘선택됨’ 라벨을 사용한다.

## Shapes

카드 모서리는 16, 버튼과 입력란은 12로 둥글게 한다. 상세로 이동하는 일정 행이나 카드는 전체를 누를 수 있게 하고 오른쪽 화살표로 이동을 표시한다. 화면 읽기 도구에는 일정 이름과 이동 목적을 전달한다.

## Motion & Micro-interaction

탭·선택·저장에는 색상과 문구로 즉시 반응한다. 분석 중에는 ‘안내문에서 날짜와 장소를 찾고 있어요’처럼 현재 상태를 보여준다. 재시도가 가능하면 해당 화면에 행동 버튼을 표시한다. 시스템의 동작 줄이기 설정을 따른다.

## Voice & Content Strategy

‘문서 업로드’는 ‘안내문 보내기’, ‘TTS’는 ‘읽어주기’처럼 익숙한 말로 쓴다. 버튼에는 ‘안내문 촬영하기’, ‘일정 저장하기’처럼 행동을 적는다. 날짜와 시간은 ‘12월 3일 목요일’, ‘오전 9시 30분’처럼 읽기 쉽게 표기한다. 추출한 정보가 불확실하면 해당 값 옆에 ‘확인 필요’를 붙이고 ‘안내문에서 확인하기’를 제공한다.

안내 문장은 존중하는 해요체로 짧게 쓴다. 안내와 버튼에 같은 문장을 반복하지 않는다. 버튼 이름만 읽어도 결과가 예상되도록 ‘확인’ 대신 ‘가린 사진 보내기’처럼 대상을 적는다. 경고는 해당 값이나 준비 항목 가까이에서 짧은 상태와 다음 행동을 함께 보여준다. 예를 들어 ‘확인 필요 · 안내문에서 확인해 주세요’로 쓴다. 금식 시간과 조건처럼 안전에 필요한 문구는 온전히 표시한다. [앱인토스 UI/UX 가이드](https://developers-apps-in-toss.toss.im/design/consumer-ux-guide.md) · [토스의 라이팅 원칙](https://toss.tech/article/8-writing-principles-of-toss)

## Components

- **일정 목록 행** — 본문 왼쪽에 굵은 일정 이름과 날짜·시간·장소를 두고, 상세로 이동할 때만 오른쪽에 화살표를 표시한다. 별도 상태가 없으면 오른쪽 영역은 비워 둔다. 공간이 좁거나 글자가 커지면 ‘확인 필요’는 관련 값 아래에 둔다. [TDS ListRow](https://tossmini-docs.toss.im/tds-mobile/components/ListRow/list-row-components/)

- **홈과 일정** — 가장 가까운 병원 일정을 위에 둔다. 카드에 진료·검사 이름, 날짜, 시간, 장소를 표시한다. ‘안내문 촬영하기’를 기본 버튼으로 두고 ‘일정 직접 입력하기’는 별도 줄에 배치한다. 일정이 없을 때는 ‘등록한 일정이 없어요’와 등록 행동을 보여준다.
- **촬영과 개인정보 가림** — 촬영 안내는 문서 전체를 담으라는 한 줄로 시작한다. 촬영을 마치고 돌아온 화면에서는 장수, 썸네일과 추가 타일, 기존의 ‘한 장 더 찍기’ → ‘다 찍었어요’ → ‘앨범에서 고르기’ 순서를 따른다. 가림 화면에서는 로즈 점선의 의미를 한 문장으로 알려준다. ‘보내기 전에’ 화면에서는 최종 가림 사진과 전송 버튼을 보여준다.
- **일정표와 상세 안내** — 여러 일정은 시간순 세로 목록으로 배치한다. 상세 화면 상단에는 날짜·시간·장소, 그 아래에는 준비사항과 안내문 근거를 둔다. 일정 상세에서 읽어주기를 바로 재생·중지한다. 재생 중에도 준비 체크리스트를 사용할 수 있다.
- **준비 체크리스트** — 항목 전체를 눌러 체크한다. 체크 표시와 ‘완료’로 상태를 나타내고 완료한 항목도 읽을 수 있게 유지한다. 금식 등 중요한 준비는 준비 목록 상단에 별도 제목과 함께 표시한다.
- **안내·주의 상자** — ‘꼭 지켜 주세요’, ‘확인이 필요한 내용이 N개 있어요’처럼 색 배경으로 알리는 상자는 모두 같은 양식을 쓴다. 첫 줄에 아이콘과 제목을 나란히 두고, 설명·목록·버튼은 그 아래에서 아이콘 왼쪽 끝과 같은 위치부터 시작한다. 설명을 제목 글자 위치에 맞춰 들여 쓰지 않는다. 제목이 없는 한 줄 안내만 아이콘 옆에 설명을 둔다. ‘꼭 지켜 주세요’ 문장은 안내문 원문 그대로 쓰고 ‘전날’, ‘4시간 전부터’ 같은 때와 ‘금식’, ‘중단’, ‘복용하지 마십시오’ 같은 금지·중단 표현만 굵게 한다.
- **일정 입력과 수정** — 입력란 위에 이름·날짜·시간·장소 같은 라벨을 계속 표시한다. 오류 문구는 해당 입력란 아래에서 수정 방법을 안내한다. 저장은 하단의 ‘일정 저장하기’로 표시한다.

## Do's and Don'ts

- 첫 화면에서 가장 가까운 일정과 다음 행동이 보이게 한다. 핵심 일정과 준비사항은 화면에 글자로 표시하고 음성으로도 접근할 수 있게 한다.
- 글자 크기 200%에서 날짜·장소·준비사항·버튼이 잘리지 않고 스크롤과 줄바꿈으로 접근되는지 확인한다. 화면 읽기 순서는 화면에 보이는 순서와 맞춘다.
- 아이콘만 있는 주요 행동, 연한 민트색 본문, 같은 강조도로 나란히 놓인 기본 버튼을 피한다.

확인 상태는 ‘내용 확인’(로즈, 원문 비교)과 ‘일정 선택’(초록, 준비할 대상 선택)으로 구분한다. 사유와 다음 행동을 함께 표시하며, 일정 연결로 판독 경고를 해제하지 않는다.
