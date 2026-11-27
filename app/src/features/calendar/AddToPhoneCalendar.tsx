import { useState } from 'react';
import { StyleSheet, View } from 'react-native';
import { AppText as Text } from '../../components/AppText';

import { Button } from '../../components/Button';
import { colors, radius, spacing, typo } from '../../theme';
import { addToPhoneCalendar, type PhoneCalendarOutcome } from './phoneCalendar';
import type { DraftResult } from './phoneEventDraft';

type Message = { tone: 'good' | 'info' | 'bad'; text: string };

const MESSAGE: Record<PhoneCalendarOutcome, Message> = {
  saved: { tone: 'good', text: '휴대폰 달력에 넣었어요.' },
  canceled: { tone: 'info', text: '달력에 넣지 않았어요.' },
  opened: { tone: 'info', text: '달력 앱에서 ‘저장’을 누르셨다면 넣어진 거예요. 달력에서 확인해 주세요.' },
  unsupported: { tone: 'bad', text: '휴대폰 앱에서만 달력에 넣을 수 있어요.' },
  error: { tone: 'bad', text: '달력을 열지 못했어요. 휴대폰에 달력 앱이 있는지 확인하고 다시 눌러 주세요.' },
};

/**
 * "휴대폰 달력에 넣기" 버튼 (안드로이드·iOS).
 * 누르면 휴대폰의 일정 추가 화면이 열리고, 사용자가 내용을 확인한 뒤 직접 저장한다.
 * - 날짜를 알 수 없는 일정은 넣을 수 없다고 알려 주고 버튼을 막는다.
 * - 날짜·시간이 "확인 필요"인 일정은 한 번 더 확인을 받은 뒤에 연다.
 */
export function AddToPhoneCalendar({ result }: { result: DraftResult }) {
  const [busy, setBusy] = useState(false);
  const [confirming, setConfirming] = useState(false);
  const [message, setMessage] = useState<Message | null>(null);

  if (!result.ok) {
    return (
      <>
        <Button label="일정 달력에 저장하기" icon="event-available" variant="secondary" size="large" disabled onPress={() => undefined} />
        <Text style={styles.reason}>{result.reason}</Text>
      </>
    );
  }

  const { draft, needsReview } = result;

  const run = async () => {
    setConfirming(false);
    setBusy(true);
    setMessage(null);
    const outcome = await addToPhoneCalendar(draft);
    setBusy(false);
    setMessage(MESSAGE[outcome]);
  };

  const onPress = () => {
    if (needsReview && !confirming) {
      setMessage(null);
      setConfirming(true);
      return;
    }
    void run();
  };

  return (
    <>
      {message ? (
        <View
          style={[styles.box, message.tone === 'good' && styles.good, message.tone === 'bad' && styles.bad]}
          accessible
          accessibilityRole="alert"
          accessibilityLiveRegion="polite"
        >
          <Text style={[styles.boxText, message.tone === 'good' && styles.goodText, message.tone === 'bad' && styles.badText]}>
            {message.text}
          </Text>
        </View>
      ) : null}

      {confirming ? (
        <View style={styles.confirm} accessibilityLiveRegion="polite">
          <Text style={styles.confirmTitle}>확인이 필요한 일정이에요</Text>
          <Text style={styles.confirmText}>
            날짜나 시간을 앱이 확실하게 읽지 못했어요. 원문과 맞는지 확인한 뒤에 달력에 넣어 주세요.
          </Text>
          <Button label="확인했어요, 달력에 넣기" size="large" onPress={() => void run()} />
          <Button label="취소" variant="link" onPress={() => setConfirming(false)} />
        </View>
      ) : (
        <Button
          label={busy ? '달력을 여는 중이에요…' : '일정 달력에 저장하기'}
          icon="event-available"
          variant="secondary"
          size="large"
          disabled={busy}
          onPress={onPress}
          hint="휴대폰의 일정 추가 화면이 열려요. 내용을 확인하고 직접 저장해요."
        />
      )}
    </>
  );
}

const styles = StyleSheet.create({
  reason: { textAlign: 'center', fontSize: typo.small.fontSize, lineHeight: typo.small.lineHeight, color: colors.caution, fontWeight: '700' },
  box: { padding: 14, borderRadius: radius.button, backgroundColor: colors.primarySoft },
  good: { backgroundColor: colors.successBg },
  bad: { backgroundColor: colors.dangerBg },
  boxText: { fontSize: typo.body.fontSize, lineHeight: typo.body.lineHeight, fontWeight: '700', color: colors.primary },
  goodText: { color: colors.success },
  badText: { color: colors.danger },
  confirm: { gap: spacing.sm, padding: spacing.md, borderRadius: radius.card, backgroundColor: colors.cautionBg },
  confirmTitle: { fontSize: typo.heading.fontSize, lineHeight: typo.heading.lineHeight, fontWeight: '700', color: colors.caution },
  confirmText: { fontSize: typo.body.fontSize, lineHeight: typo.body.lineHeight, color: colors.text },
});
