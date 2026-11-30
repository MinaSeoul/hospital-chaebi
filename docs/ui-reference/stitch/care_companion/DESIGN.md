---
name: Care Companion
colors:
  surface: '#ecfdf5'
  surface-dim: '#cdded6'
  surface-bright: '#ecfdf5'
  surface-container-lowest: '#ffffff'
  surface-container-low: '#e6f8ef'
  surface-container: '#e0f2ea'
  surface-container-high: '#dbece4'
  surface-container-highest: '#d5e7de'
  on-surface: '#0f1e1a'
  on-surface-variant: '#414845'
  inverse-surface: '#24332e'
  inverse-on-surface: '#e3f5ed'
  outline: '#717975'
  outline-variant: '#c0c8c3'
  surface-tint: '#3b6758'
  primary: '#033428'
  on-primary: '#ffffff'
  primary-container: '#1f4b3e'
  on-primary-container: '#8dbaa9'
  inverse-primary: '#a2d0bf'
  secondary: '#006c52'
  on-secondary: '#ffffff'
  secondary-container: '#8cf3ce'
  on-secondary-container: '#007056'
  tertiary: '#0c3329'
  on-tertiary: '#ffffff'
  tertiary-container: '#254a3f'
  on-tertiary-container: '#91b9aa'
  error: '#ba1a1a'
  on-error: '#ffffff'
  error-container: '#FFF0EF'
  on-error-container: '#93000a'
  primary-fixed: '#beedda'
  primary-fixed-dim: '#a2d0bf'
  on-primary-fixed: '#002118'
  on-primary-fixed-variant: '#234e41'
  secondary-fixed: '#8ff6d1'
  secondary-fixed-dim: '#72d9b6'
  on-secondary-fixed: '#002117'
  on-secondary-fixed-variant: '#00513d'
  tertiary-fixed: '#c3ebdc'
  tertiary-fixed-dim: '#a7cfc0'
  on-tertiary-fixed: '#002018'
  on-tertiary-fixed-variant: '#294e42'
  background: '#ecfdf5'
  on-background: '#0f1e1a'
  surface-variant: '#d5e7de'
  background-mint: '#F2FFF9'
  surface-card: '#FFFFFF'
  accent-mint: '#7ED9B7'
  text-muted: '#455C53'
  outline-border: '#71877D'
  warning-text: '#8A4B00'
  warning-container: '#FFF4E5'
  error-text: '#B3261E'
typography:
  headline-lg:
    fontFamily: Pretendard
    fontSize: 30px
    fontWeight: '700'
    lineHeight: 42px
  headline-md:
    fontFamily: Pretendard
    fontSize: 24px
    fontWeight: '700'
    lineHeight: 34px
  title-md:
    fontFamily: Pretendard
    fontSize: 22px
    fontWeight: '700'
    lineHeight: 32px
  body-lg:
    fontFamily: Pretendard
    fontSize: 18px
    fontWeight: '500'
    lineHeight: 29px
  label-lg:
    fontFamily: Pretendard
    fontSize: 20px
    fontWeight: '700'
    lineHeight: 28px
  label-md:
    fontFamily: Pretendard
    fontSize: 16px
    fontWeight: '600'
    lineHeight: 24px
rounded:
  sm: 0.125rem
  DEFAULT: 0.25rem
  md: 0.375rem
  lg: 0.5rem
  xl: 0.75rem
  full: 9999px
spacing:
  gutter: 1rem
  margin: 1.5rem
  margin-sm: 1rem
  space-xs: 0.5rem
  space-sm: 0.75rem
  space-md: 1rem
  space-lg: 1.5rem
  space-xl: 2rem
---

## Brand & Style

This design system is tailored for elderly and low-vision Korean patients navigating complex hospital visits, appointments, and care preparations. Drawing from accessible modernism and empathetic health-tech patterns, the interface balances clarity, tranquility, and extreme legibility.

### Core Principles
- **Clarity Over Cleverness:** Interface elements prioritize immediate cognitive processing. Terminology replaces clinical jargon with natural, spoken Korean phrasing (e.g., "문서 업로드" becomes "안내문 보내기").
- **Uncompromised Accessibility:** Meets strict WCAG AAA guidelines for text sizing and AA/AAA contrast ratios. Every primary interactive touchpoint guarantees generous target hitboxes and clear visual feedback.
- **Calm Reassurance:** The soothing pale mint background paired with structured deep-green anchors relieves anxiety, creating an inviting, supportive environment for medical scheduling and checklist compliance.

## Colors

The palette establishes high chromatic stability, visual warmth, and strict contrast compliance across varied ambient light conditions.

- **Primary (`#1F4B3E`):** A grounded deep pine green designated for primary call-to-actions, prominent anchor headings, and critical focal elements. Yields exceptional contrast (>7:1) with white text.
- **Secondary (`#2E9C7C`):** Mid-tone brand green used for active step indicators, non-text iconography, and secondary supportive highlights. Never used as a background for white text to preserve readability.
- **Tertiary (`#C9F2E2`):** Soft mint container tone reserved for secondary buttons, current calendar selections, and contextual card headers. Pairs exclusively with primary deep-green typography.
- **Neutral (`#182722`):** Near-black deep charcoal green providing maximum legibility for body reading without the harsh glare of pure black.
- **Status & Feedback:**
  - *Accent (`#7ED9B7`):* Indicator tone for completion badges and verification tags, paired with dark icons and legible text.
  - *Warning (`#8A4B00` on `#FFF4E5`):* Muted ochre pair signifying unverified data ("확인 필요") without triggering panic.
  - *Error (`#B3261E` on `#FFF0EF`):* High-contrast crimson pairing for validation failures and alerts.

## Typography

Typography relies on Pretendard, delivering uniform vertical metric alignment and optimal Korean glyph legibility. The scale begins higher than typical consumer applications to prevent squinting and ensure effortless scanability for elderly users.

### Formatting & Line Clamping Rules
- **Line Heights:** Generous line heights (140% to 160%) prevent overlapping lines when native devices apply system font scaling up to 200%.
- **Text Wrapping:** Avoid text clipping, truncation, or ellipsis (`...`) on critical clinical data. Card layouts, date chips, and button labels must flex and expand vertically when text exceeds horizontal boundaries.
- **Hierarchy:**
  - `headline-lg` (30px): Main screen titles.
  - `headline-md` (24px): Major section boundaries and screen step headings.
  - `title-md` (22px): Hospital schedule card titles, appointments, and primary dates.
  - `body-lg` (18px): Body explanations, input values, and checklist notes.
  - `label-lg` (20px): Main action buttons and prominent badge values.
  - `label-md` (16px): Secondary metadata, timestamp labels, and assistive annotations.

## Layout & Spacing

A disciplined single-column vertical layout guides the eye down the natural path of action without visual noise.

### Grid & Margins
- **Base Canvas:** 1-column responsive vertical stack optimized for mobile viewports.
- **Screen Margins:** Standard canvas margin is 24px (`1.5rem`). For small devices (<360px width), margins scale down to 16px (`1rem`).
- **Card Padding:** Schedule and informational cards maintain 20px of internal padding to create breathing room between typography and containment edges.
- **Component Separation:** Maintain 16px (`space-md`) vertical separation between stacked cards and 32px (`space-xl`) between distinct functional sections.

### Touch Boundaries & Fixed Zones
- Primary bottom actions sit pinned above the mobile home-indicator safe area with at least 12px separation from secondary actions.
- Scrollable viewports must include persistent bottom padding equivalent to the height of the sticky action bar plus 24px to guarantee the last card remains fully visible when scrolled to the end.

## Elevation & Depth

Visual hierarchy is achieved through distinct tonal layering rather than heavy ambient drop shadows, preventing visual blurriness that causes cognitive fatigue in elderly eyes.

- **Layer 0 (Canvas):** The base pale mint backdrop (`#F2FFF9`) acts as the restful substrate.
- **Layer 1 (Cards & Inputs):** Crisp, solid white (`#FFFFFF`) cards float on the mint background, separated by clean structural borders (`1px solid #71877D` at low opacity or tinted surfaces) or spatial contrast.
- **Layer 2 (Floating Action Sheets & Sticky Footers):** Surface containers at the screen bottom utilize a structural 1px top border (`#71877D` at 20% opacity) coupled with a subtle tonal barrier (`rgba(24, 39, 34, 0.04) 0px -4px 16px`) to distinctly separate fixed interactive zones from the moving document flow.

## Shapes

The design uses soft, friendly curvature to communicate warmth while maintaining structural discipline.

- **Cards & Modals:** 16px corner radius (`rounded-md`), presenting an approachable, modern medical card aesthetic.
- **Buttons, Form Inputs & Selectable Chips:** 12px corner radius (`rounded-sm`), establishing clear affordances without turning into overly compact circular pills that reduce click area clarity.
- **Touch Target Floor:** All interactive controls (date pickers, close buttons, checklist toggles) strictly enforce a minimum hitbox of 48×48px, regardless of the visual glyph size.

## Components

### Buttons
- **Primary Action (`button-primary`):**
  - Minimum height: 56px.
  - Background: `#1F4B3E` (Deep Pine).
  - Label: `#FFFFFF` using `label-lg` (20px bold).
  - Radius: 12px. Padding: 16px.
  - Usage: Reserved for the single most critical task per screen (e.g., "안내문 촬영하기", "일정 저장하기").
- **Secondary Action (`button-secondary`):**
  - Minimum height: 56px.
  - Background: `#C9F2E2` (Pale Mint Container).
  - Label: `#1F4B3E` using `label-lg` (20px bold).
  - Radius: 12px. Padding: 16px.
  - Usage: Supplementary actions (e.g., "일정 직접 입력하기", "안내문 다시 찍기"). Stacked below the primary action with a 12px gap.

### Schedule Cards (`schedule-card`)
- Background: `#FFFFFF`. Radius: 16px. Padding: 20px.
- Structure:
  - Header: Department/doctor name in `title-md` (`#182722`) with an accompanying status badge.
  - Body: Date, time, and hospital location clearly separated with vertical alignment.
  - Footer Action: Distinct tap target labelled "일정 자세히 보기" with an explicit chevron icon.

### Form Inputs & Text Areas
- Minimum height: 56px.
- Background: `#FFFFFF`. Border: `1.5px solid #71877D`. Radius: 12px.
- Text: `body-lg` (18px, `#182722`).
- Labels: Persistent top labels using `label-md` (16px, `#455C53`). Labels never hide inside placeholder text.
- Validation Feedback: Error states show an icon, red border (`#B3261E`), and descriptive corrective copy directly beneath the field.

### Checklists & Preparation Items
- Full row tap target (minimum height: 56px).
- Toggle glyph: 28×28px checkbox container embedded inside a 48×48px tap area.
- Checked State: `#7ED9B7` filled icon with deep-green tick, accompanied by a readable "완료" text badge.
- Typography: Checked items retain normal readability (no aggressive strikethroughs that impede optical verification).

### Status Badges & Chips
- Padding: 6px 12px. Radius: 8px.
- Types:
  - **Complete:** `#7ED9B7` background with `#1F4B3E` text and icon.
  - **Attention Required ("확인 필요"):** `#FFF4E5` background with `#8A4B00` text and exclamation icon.