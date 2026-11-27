import { StyleSheet, View } from 'react-native';
import { AppText as Text } from '../../components/AppText';

import { Badge } from '../../components/Badge';
import { Card } from '../../components/Card';
import { EvidenceToggle } from '../../components/EvidenceToggle';
import { KeyValueRow } from '../../components/KeyValueRow';
import { colors, fontSize, lineHeight, spacing } from '../../theme';
import type { EvidenceView, EventView } from './viewModel';

/**
 * 상세 화면 맨 위의 일정 정보 카드.
 * 제목 아래에 "날짜 / 예약 시간 / 진료과 / 장소"를 한 줄씩 보여 준다.
 * 근거가 된 원문은 카드 아래의 "원문 보기" 하나로 모아 보여 준다.
 */
export function EventHero({ event, hospital }: { event: EventView; hospital: string | null }) {
  const dateValue = event.dateText
    ? `${event.yearText ? `${event.yearText} ` : ''}${event.dateText}`
    : null;

  const evidence = dedupe([
    ...event.dateEvidence,
    ...event.times.flatMap((t) => t.evidence),
    ...event.details.flatMap((d) => d.evidence),
  ]);

  return (
    <Card>
      <View style={styles.top}>
        <Text style={styles.kind}>{event.kindLabel}</Text>
        {event.reviewCount > 0 ? <Badge label={`확인 필요 ${event.reviewCount}`} tone="caution" /> : null}
      </View>

      <Text style={styles.title}>{event.title}</Text>
      {hospital ? <Text style={styles.hospital}>{hospital}</Text> : null}

      <View style={styles.rows}>
        <KeyValueRow label="날짜" value={dateValue} needsReview={event.dateReview.needsReview} />
        {event.times.length > 0 ? (
          event.times.map((t, idx) => (
            <KeyValueRow
              key={`${t.label}-${idx}`}
              label={t.label}
              value={t.text}
              needsReview={t.review.needsReview}
            />
          ))
        ) : (
          <KeyValueRow label="시간" value={null} />
        )}
        {event.details.map((d) => (
          <KeyValueRow key={d.label} label={d.label} value={d.text} needsReview={d.review.needsReview} />
        ))}
      </View>

      <EvidenceToggle evidence={evidence} />
    </Card>
  );
}

function dedupe(items: EvidenceView[]): EvidenceView[] {
  const seen = new Set<string>();
  return items.filter((e) => (seen.has(e.id) ? false : (seen.add(e.id), true)));
}

const styles = StyleSheet.create({
  top: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    gap: spacing.xs,
  },
  kind: { fontSize: fontSize.caption, lineHeight: lineHeight.caption, fontWeight: '700', color: colors.primary },
  title: {
    marginTop: spacing.xs,
    fontSize: fontSize.title,
    lineHeight: lineHeight.title,
    fontWeight: '700',
    color: colors.text,
  },
  hospital: { marginTop: 2, fontSize: fontSize.body, lineHeight: lineHeight.body, color: colors.textSub },
  rows: { marginTop: spacing.md, gap: spacing.sm },
});
