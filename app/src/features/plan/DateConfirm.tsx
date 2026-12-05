import { router } from 'expo-router';
import { StyleSheet, View } from 'react-native';
import { AppText as Text } from '../../components/AppText';

import { InfoBox } from '../../components/Blocks';
import { Button } from '../../components/Button';
import { Card } from '../../components/Card';
import { Icon } from '../../components/Icon';
import { colors, fontSize, lineHeight } from '../../theme';

/**
 * 날짜를 알 수 없거나 확인이 필요한 일정의 안내 카드. 날짜는 ‘날짜 고르기’ 화면에서 따로 고른다.
 * (내용 확인처럼 별도 화면으로 넘어가서 안내문 내용을 보며 깔끔하게 고른다)
 */
export function DateConfirm({
  planId,
  eventId,
  needsDate,
  confirmed = false,
}: {
  planId: string;
  eventId: string;
  /** true: 날짜가 비어 있음 / false: 날짜는 있지만 확인이 필요함 */
  needsDate: boolean;
  /** 이미 사용자가 날짜를 확인한 경우: 다시 바꿀 수 있게만 한다 */
  confirmed?: boolean;
}) {
  const open = () => router.push(`/result/${planId}/event/${eventId}/date`);

  // 날짜를 정해야 할 때는 ‘내용을 확인할 항목’ 박스와 같은 분홍 박스로 눈에 띄게 보여 준다.
  if (!confirmed) {
    return (
      <InfoBox tone="caution" icon="priority-high" title={needsDate ? '날짜를 알 수 없어요' : '날짜를 확인해 주세요'}
        message={'원문을 보고 날짜를 직접 골라 주세요.\n고른 날짜는 이 휴대폰에만 저장돼요.'}>
        <Button label={needsDate ? '날짜 고르기' : '날짜 바꾸기'} icon="calendar-month" variant="outline" onPress={open} />
      </InfoBox>
    );
  }

  return (
    <Card style={styles.card}>
      <View style={styles.head}>
        <Icon name="event-available" size={26} color={colors.primary} />
        <Text style={styles.title}>직접 확인한 날짜예요</Text>
      </View>
      <Text style={styles.body}>날짜가 틀렸다면 다시 고를 수 있어요. 설정한 알림도 새 날짜에 맞춰 바뀌어요.</Text>
      <Button label="날짜 바꾸기" icon="calendar-month" variant="secondary" onPress={open} />
    </Card>
  );
}

const styles = StyleSheet.create({
  card: { gap: 12 },
  head: { flexDirection: 'row', alignItems: 'center', gap: 8 },
  title: { flex: 1, fontSize: fontSize.heading, lineHeight: lineHeight.heading, fontWeight: '700', color: colors.text },
  body: { fontSize: fontSize.body, lineHeight: lineHeight.body, color: colors.text },
});
