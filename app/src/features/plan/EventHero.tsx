import { useState, type ReactNode } from 'react';
import { Pressable, StyleSheet, View } from 'react-native';
import { AppText as Text } from '../../components/AppText';

import { Badge } from '../../components/Badge';
import { IconRow } from '../../components/Blocks';
import { Icon } from '../../components/Icon';
import { colors, radius, shadow, spacing, typo } from '../../theme';
import { ddayText, type EvidenceView, type EventView } from './viewModel';

/**
 * 상세 화면 맨 위의 일정 카드 (시안 ui_06_2).
 * 🏥 병원 칩 · D-day 칩 → 일정 이름(가장 크게) → 📅 날짜·시간 → 📍 장소 → 🩺 진료과 → (children: 읽어주기 막대)
 * 확인이 필요한 값은 로즈색과 ‘확인 필요’ 글자로 함께 알린다. 확인 필요 개수는 카드 아래 ‘확인이 필요한 내용’ 상자에서 따로 보여 준다.
 */
export function EventHero({
  event,
  hospital,
  children,
}: {
  event: EventView;
  hospital: string | null;
  children?: ReactNode;
}) {
  const dday = ddayText(event.dateKey, new Date());
  const first = event.times[0];
  const date = event.dateText ? `${event.yearText ? `${event.yearText} ` : ''}${event.dateText}` : '날짜 확인 필요';
  const when = [date, first?.text ?? (event.times.length ? '시간 확인 필요' : null)].filter(Boolean).join(' ');
  const whenReview = !event.dateText || event.dateReview.needsReview || !!first?.review.needsReview || (event.times.length > 0 && !first?.text);

  return (
    <View style={styles.card}>
      <View style={styles.chips}>
        <Badge label={hospital ?? event.kindLabel} icon="local-hospital" tone="neutral" />
        {dday ? <Badge label={dday === 'D-DAY' ? '오늘' : `${dday}일 전`} tone="success" /> : null}
      </View>

      <Text accessibilityRole="header" style={styles.title}>{event.title}</Text>

      <View style={styles.rows}>
        <IconRow icon="calendar-today" size="heading" strong tone={whenReview ? 'caution' : 'default'}>
          {when}{whenReview && event.dateText ? ' · 확인 필요' : ''}
        </IconRow>
        {event.times.slice(1).map((t, idx) => (
          <IconRow key={`${t.label}-${idx}`} icon="schedule" tone={t.review.needsReview || !t.text ? 'caution' : 'default'}>
            {t.label} {t.text ?? '확인 필요'}{t.review.needsReview && t.text ? ' · 확인 필요' : ''}
          </IconRow>
        ))}
        {event.details.map((d) => (
          <IconRow key={d.label} icon={d.label === '장소' ? 'place' : 'medical-services'}
            tone={d.review.needsReview || !d.text ? 'caution' : d.label === '장소' ? 'default' : 'sub'}>
            {d.label === '장소' ? '' : `${d.label}: `}{d.text ?? '확인이 필요해요'}{d.review.needsReview && d.text ? ' · 확인 필요' : ''}
          </IconRow>
        ))}
      </View>
      {children}
    </View>
  );
}

/** 시안의 ‘안내문 원문 확인’ 카드: 자동으로 읽어낸 원문 문장을 인용 상자로 보여 준다. */
export function SourceTextCard({ evidence }: { evidence: EvidenceView[] }) {
  const items = dedupe(evidence);
  const [open, setOpen] = useState(false);
  if (!items.length) return null;
  return (
    <View style={styles.card}>
      <Pressable accessibilityRole="button" accessibilityState={{ expanded: open }}
        accessibilityLabel={`안내문 원문 확인, 문장 ${items.length}개. ${open ? '접기' : '펼치기'}`}
        onPress={() => setOpen((v) => !v)} style={({ pressed }) => [styles.sourceHead, pressed && styles.pressed]}>
        <Icon name="description" size={26} color={colors.text} />
        <Text style={styles.sourceTitle}>안내문 원문 확인</Text>
        <Icon name={open ? 'expand-less' : 'expand-more'} size={28} color={colors.textSub} />
      </Pressable>
      {open ? <>
      <Text style={styles.sourceSub}>병원에서 받은 안내문에서 자동으로 읽어낸 문장이에요. 값이 맞는지 함께 확인해 주세요.</Text>
      <View style={styles.quote}>
        <Text style={styles.quoteLabel}>자동 추출된 원문</Text>
        {items.map((e) => (
          <Text key={e.id} selectable style={styles.quoteText}>
            “{e.text}”{e.sourceLabel ? <Text style={styles.quoteSource}>  {e.sourceLabel}</Text> : null}
          </Text>
        ))}
      </View>
      </> : null}
    </View>
  );
}

export function eventEvidence(event: EventView): EvidenceView[] {
  return dedupe([
    ...event.dateEvidence,
    ...event.times.flatMap((t) => t.evidence),
    ...event.details.flatMap((d) => d.evidence),
    ...event.instructions.flatMap((i) => i.evidence),
  ]);
}

function dedupe(items: EvidenceView[]): EvidenceView[] {
  const seen = new Set<string>();
  return items.filter((e) => (seen.has(e.id) ? false : (seen.add(e.id), true)));
}

const styles = StyleSheet.create({
  card: { gap: spacing.sm, padding: 20, borderRadius: 20, backgroundColor: colors.card, ...shadow.card },
  chips: { flexDirection: 'row', flexWrap: 'wrap', justifyContent: 'space-between', gap: spacing.xs },
  title: { fontSize: 28, lineHeight: 38, fontWeight: '700', color: colors.text },
  rows: { gap: spacing.xs },
  sourceHead: { flexDirection: 'row', alignItems: 'center', gap: spacing.xs, minHeight: 48 },
  pressed: { opacity: 0.8 },
  sourceTitle: { flex: 1, fontSize: typo.title.fontSize, lineHeight: typo.title.lineHeight, fontWeight: '700', color: colors.text },
  sourceSub: { fontSize: typo.body.fontSize, lineHeight: typo.body.lineHeight, color: colors.textSub },
  quote: { gap: spacing.xs, padding: spacing.md, borderRadius: radius.button, borderLeftWidth: 4, borderLeftColor: colors.primary, backgroundColor: colors.surface },
  quoteLabel: { fontSize: typo.small.fontSize, fontWeight: '700', color: colors.success },
  quoteText: { fontSize: typo.body.fontSize, lineHeight: typo.body.lineHeight, fontWeight: '600', color: colors.text },
  quoteSource: { fontSize: typo.small.fontSize, fontWeight: '400', color: colors.textSub },
});
