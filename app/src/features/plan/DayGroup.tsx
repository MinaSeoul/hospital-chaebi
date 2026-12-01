import type { ReactNode } from 'react';
import { StyleSheet, View } from 'react-native';

import { AppText as Text } from '../../components/AppText';
import { Badge } from '../../components/Badge';
import { colors, shadow, spacing, typo } from '../../theme';
import { EventCard } from './EventCard';
import { BloodTestCard } from './BloodTestCard';
import { displayGroups } from './eventDisplay';
import type { EventView } from './viewModel';

export function DayHeader({ events, right }: { events: EventView[]; right?: ReactNode }) {
  const dated = !!events[0].dateKey && !!events[0].dateText;
  return (
    <View style={dayStyles.head}>
      <Text accessibilityRole="header" style={[dayStyles.date, !dated && dayStyles.undated]}>
        {dated ? events[0].dateText : '날짜 확인 필요'}
      </Text>
      <View style={dayStyles.badge}><Badge label={`일정 ${events.length}개`} tone="neutral" /></View>
      {right ? <View style={dayStyles.right}>{right}</View> : null}
    </View>
  );
}

export function DayCard({ children }: { children: ReactNode[] }) {
  return (
    <View style={dayStyles.card}>
      {children.map((child, index) => (
        <View key={index} style={index > 0 ? dayStyles.line : null}>{child}</View>
      ))}
    </View>
  );
}

export function DayGroup({ planId, hospital, events, sourcesOf, onOpen, onReview, onOpenGroup }: {
  planId: string;
  hospital?: string | null;
  events: EventView[];
  sourcesOf: (eventId: string) => string[];
  onOpen: (eventId: string) => void;
  onReview: (eventId: string) => void;
  onOpenGroup: (eventId: string) => void;
}) {
  return (
    <View style={dayStyles.wrap}>
      <DayHeader events={events} />
      <DayCard>
        {displayGroups(events).map(group => group.length > 1
          ? <BloodTestCard key={group[0].id} events={group} inGroup onPress={() => onOpenGroup(group[0].id)} />
          : <EventCard key={group[0].id} inGroup planId={planId} event={group[0]} hospital={hospital}
              sources={sourcesOf(group[0].id)} onReview={() => onReview(group[0].id)} onPress={() => onOpen(group[0].id)} />)}
      </DayCard>
    </View>
  );
}

export const dayStyles = StyleSheet.create({
  wrap: { gap: spacing.sm },
  head: { flexDirection: 'row', alignItems: 'center', gap: spacing.xs, paddingHorizontal: 4, marginTop: spacing.sm },
  badge: { justifyContent: 'center' },
  right: { marginLeft: 'auto', justifyContent: 'center' },
  date: { flexShrink: 1, fontSize: typo.title.fontSize, lineHeight: typo.title.lineHeight, fontWeight: '800', color: colors.text, marginRight: 4 },
  undated: { color: colors.caution },
  card: { borderRadius: 20, backgroundColor: colors.card, ...shadow.card, overflow: 'hidden' },
  line: { borderTopWidth: StyleSheet.hairlineWidth, borderTopColor: colors.border },
});
