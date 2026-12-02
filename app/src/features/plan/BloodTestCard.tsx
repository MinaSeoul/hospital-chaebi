import { Pressable, StyleSheet, View } from 'react-native';
import { AppText as Text } from '../../components/AppText';
import { Icon } from '../../components/Icon';
import { colors, radius, shadow, spacing, typo } from '../../theme';
import { eventTimeLabel } from './eventDisplay';
import type { EventView } from './viewModel';

export function BloodTestCard({ events, onPress, inGroup = false }: { events: EventView[]; onPress: () => void; inGroup?: boolean }) {
  const first = events[0];
  const place = first.details.find(field => field.key === 'location')?.text;
  const review = events.some(event => event.reviewCount > 0);
  return <Pressable accessibilityRole="button" onPress={onPress}
    accessibilityLabel={`채혈 검사 ${events.length}개, ${first.dateText}, 검사별 준비사항 보기`}
    style={({ pressed }) => [styles.card, inGroup && styles.inGroup, pressed && styles.pressed]}>
    <View style={styles.heading}>
      <Text style={styles.title}>채혈 검사 {events.length}개</Text>
      <Icon name="chevron-right" size={28} />
    </View>
    <Text style={styles.text}>{inGroup ? '' : `${first.dateText} · `}{first.times[0]?.text ?? eventTimeLabel(first)}</Text>
    {place ? <Text style={styles.text}>{place}</Text> : null}
    {events.slice(0, 3).map(event => <Text key={event.id} style={styles.name}>· {event.title}</Text>)}
    {events.length > 3 ? <Text style={styles.name}>외 {events.length - 3}개</Text> : null}
    <Text style={styles.hint}>{review ? '확인이 필요한 내용이 있어요. ' : ''}검사별 준비사항 보기</Text>
  </Pressable>;
}

const styles = StyleSheet.create({
  card: { gap: spacing.xs, padding: spacing.md, borderRadius: radius.card, backgroundColor: colors.card, ...shadow.card },
  inGroup: { borderRadius: 0, shadowOpacity: 0, elevation: 0, backgroundColor: 'transparent' },
  pressed: { opacity: .85 },
  heading: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between' },
  title: { ...typo.title, fontWeight: '700', color: colors.primary },
  text: { ...typo.body, color: colors.text },
  name: { ...typo.body, color: colors.textSub },
  hint: { ...typo.body, fontWeight: '700', color: colors.primary },
});
