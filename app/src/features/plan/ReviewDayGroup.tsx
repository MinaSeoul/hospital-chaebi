import type { ComponentProps } from 'react';
import { Pressable, StyleSheet, View } from 'react-native';

import { AppText as Text } from '../../components/AppText';
import { colors, minTouchSize, typo } from '../../theme';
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
  const all = events.every((e) => isSelected(e.id));
  return (
    <View style={dayStyles.wrap}>
      <DayHeader events={events} right={events.length > 1 ? (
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
  allText: { fontSize: typo.body.fontSize, fontWeight: '700', color: colors.primary },
});
