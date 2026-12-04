import type { ComponentProps } from 'react';
import { Pressable, StyleSheet, View } from 'react-native';

import { AppText as Text } from '../../components/AppText';
import { Icon } from '../../components/Icon';
import { colors, minTouchSize, spacing, typo } from '../../theme';
import { DayCard, DayHeader, dayStyles } from './DayGroup';
import { ReviewEventCard } from './ReviewEventCard';
import type { EventView } from './viewModel';

type CardProps = Omit<ComponentProps<typeof ReviewEventCard>, 'inGroup'>;

export function ReviewDayGroup({ events, cardProps, isSelected, onToggleAll }: {
  events: EventView[];
  cardProps: (event: EventView) => CardProps;
  isSelected: (eventId: string) => boolean;
  onToggleAll: (select: boolean) => void;
}) {
  // 날짜가 없는 일정은 저장할 수 없어 ‘모두 선택’에서 제외한다.
  const pickable = events.filter((e) => !!e.dateKey);
  const all = pickable.every((e) => isSelected(e.id));
  // 날짜가 없는 일정은 날짜별 목록과 같은 카드로 이어 두지 않고, 로즈색 상자로 따로 묶어 ‘할 일이 남은 일정’임을 알린다.
  if (!events[0].dateKey) {
    return (
      <View style={styles.undated}>
        <View style={styles.undatedHead}>
          <Icon name="event-busy" size={26} color={colors.caution} />
          <Text accessibilityRole="header" style={styles.undatedTitle}>날짜 확인 필요 · {events.length}개</Text>
        </View>
        <Text style={styles.undatedMessage}>날짜를 정해야 저장할 수 있어요. 아래 일정의 ‘고치기’에서 날짜를 골라 주세요.</Text>
        <DayCard>
          {events.map((event) => <ReviewEventCard key={event.id} inGroup {...cardProps(event)} />)}
        </DayCard>
      </View>
    );
  }
  return (
    <View style={dayStyles.wrap}>
      <DayHeader events={events} right={pickable.length > 1 ? (
        <Pressable accessibilityRole="button" onPress={() => onToggleAll(!all)} hitSlop={8} style={styles.all}>
          <Text style={styles.allText}>{all ? '모두 빼기' : '모두 선택'}</Text>
        </Pressable>
      ) : null} />
      <DayCard>
        {events.map((event) => <ReviewEventCard key={event.id} inGroup {...cardProps(event)} />)}
      </DayCard>
    </View>
  );
}

const styles = StyleSheet.create({
  all: { minHeight: minTouchSize, justifyContent: 'center', paddingLeft: 8 },
  undated: { gap: spacing.sm, padding: spacing.md, marginTop: spacing.sm, borderRadius: 20, borderWidth: 1.5, borderColor: colors.cautionBorder, backgroundColor: colors.cautionBg },
  undatedHead: { flexDirection: 'row', alignItems: 'center', gap: spacing.xs },
  undatedTitle: { flexShrink: 1, fontSize: typo.title.fontSize, lineHeight: typo.title.lineHeight, fontWeight: '800', color: colors.caution },
  undatedMessage: { fontSize: typo.body.fontSize, lineHeight: typo.body.lineHeight, color: colors.text },
  allText: { fontSize: typo.body.fontSize, fontWeight: '700', color: colors.primary },
});
