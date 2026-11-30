import type { ReactNode } from 'react';
import { Pressable, StyleSheet, View } from 'react-native';
import { AppText as Text } from '../../components/AppText';

import { Icon } from '../../components/Icon';
import { Badge } from '../../components/Badge';
import { IconRow } from '../../components/Blocks';
import { colors, shadow, spacing } from '../../theme';
import { ddayText, type EventView } from './viewModel';
import { eventTimeLabel } from './eventDisplay';

/**
 * 상세 화면 맨 위의 일정 카드 (시안 ui_06_2).
 * 🏥 병원 칩 · D-day 칩 → 일정 이름(가장 크게) → 📅 날짜·시간 → 📍 장소 → 🩺 진료과 → (children: 읽어주기 막대)
 * 확인이 필요한 값은 로즈색과 ‘확인 필요’ 글자로 함께 알린다. 확인 필요 개수는 카드 아래 ‘확인이 필요한 내용’ 상자에서 따로 보여 준다.
 */
export function EventHero({
  event,
  hospital,
  onEditTitle,
  children,
}: {
  event: EventView;
  hospital: string | null;
  onEditTitle: () => void;
  children?: ReactNode;
}) {
  const dday = ddayText(event.dateKey, new Date());
  const first = event.times[0];
  const date = event.dateText ? `${event.yearText ? `${event.yearText} ` : ''}${event.dateText}` : '날짜 확인 필요';
  const when = [date, first?.text ?? eventTimeLabel(event)].join(' ');
  const whenReview = !event.dateText || event.dateReview.needsReview || !!first?.review.needsReview || (event.times.length > 0 && !first?.text);

  return (
    <View style={styles.card}>
      <View style={styles.chips}>
        <Badge label={hospital ?? event.kindLabel} icon="local-hospital" tone="neutral" />
        {dday ? <Badge label={dday === 'D-DAY' ? '오늘' : `${dday}일 전`} tone="success" /> : null}
      </View>

      <View style={styles.titleRow}>
        <Text accessibilityRole="header" style={styles.title}>{event.title}</Text>
        <Pressable accessibilityRole="button" accessibilityLabel="일정 이름 수정" onPress={onEditTitle} style={styles.editTitle}>
          <Icon name="edit" size={20} />
        </Pressable>
      </View>

      <View style={styles.rows}>
        <IconRow icon="calendar-today" size="heading" strong tone={whenReview ? 'caution' : 'default'}>
          {when}{whenReview && event.dateText ? ' · 내용 확인' : ''}
        </IconRow>
        {event.times.slice(1).map((t, idx) => (
          <IconRow key={`${t.label}-${idx}`} icon="schedule" tone={t.review.needsReview || !t.text ? 'caution' : 'default'}>
            {t.label} {t.text ?? '확인 필요'}{t.review.needsReview && t.text ? ' · 내용 확인' : ''}
          </IconRow>
        ))}
        {event.details.map((d) => (
          <IconRow key={d.label} icon={d.label === '장소' ? 'place' : 'medical-services'}
            tone={d.review.needsReview || !d.text ? 'caution' : d.label === '장소' ? 'default' : 'sub'}>
            {d.label === '장소' ? '' : `${d.label}: `}{d.text ?? '확인이 필요해요'}{d.review.needsReview && d.text ? ' · 내용 확인' : ''}
          </IconRow>
        ))}
      </View>
      {children}
    </View>
  );
}

const styles = StyleSheet.create({
  card: { gap: spacing.sm, padding: 20, borderRadius: 20, backgroundColor: colors.card, ...shadow.card },
  chips: { flexDirection: 'row', flexWrap: 'wrap', justifyContent: 'space-between', gap: spacing.xs },
  titleRow: { flexDirection: 'row', alignItems: 'center', gap: 4 },
  editTitle: { minWidth: 48, minHeight: 48, alignItems: 'center', justifyContent: 'center' },
  title: { flexShrink: 1, fontSize: 28, lineHeight: 38, fontWeight: '700', color: colors.text },
  rows: { gap: spacing.xs },
});
