import { useRef, useState } from 'react';
import { Platform, StyleSheet, Switch, Text, View } from 'react-native';

import { getKakaoShareModule } from '../../../modules/kakao-share';
import { Button } from '../../components/Button';
import { Card } from '../../components/Card';
import { Notice } from '../../components/Notice';
import { spacing, typo } from '../../theme';
import { shareMessage, type ShareDraft } from './scheduleShareMessage';

const appKey = process.env.EXPO_PUBLIC_KAKAO_NATIVE_APP_KEY?.trim();
const introductionUrl = process.env.EXPO_PUBLIC_KAKAO_SHARE_INTRO_URL?.trim();

export function ShareSchedule({ draft, onEdit }: { draft: ShareDraft; onEdit: () => void }) {
  const [previewOpen, setPreviewOpen] = useState(false);
  const [includePlace, setIncludePlace] = useState(false);
  const [busy, setBusy] = useState(false);
  const [feedback, setFeedback] = useState<'unavailable' | 'failed' | 'copied' | 'copyFailed' | null>(null);
  const opening = useRef(false);

  if (Platform.OS !== 'ios' && Platform.OS !== 'android') return null;

  if (!previewOpen) {
    return <Button label="카카오톡으로 일정 공유" variant="outline" size="large" onPress={() => setPreviewOpen(true)} />;
  }

  function closePreview() {
    setPreviewOpen(false);
    setIncludePlace(false);
    setFeedback(null);
  }

  if (draft.status === 'review') {
    return (
      <Card style={styles.card}>
        <Notice title="일정 확인이 필요해요" message={draft.message} />
        <Button label="일정 확인하기" onPress={() => { closePreview(); onEdit(); }} />
        <Button label="닫기" variant="outline" onPress={closePreview} />
      </Card>
    );
  }

  const message = shareMessage(draft, includePlace);
  const native = getKakaoShareModule();
  const configured = Boolean(native && appKey && introductionUrl?.startsWith('https://'));

  async function openChatPicker() {
    if (opening.current || !native || !appKey || !introductionUrl || !configured) return;
    opening.current = true;
    setBusy(true);
    setFeedback(null);
    try {
      const result = await native.openChatPicker(appKey, message, introductionUrl);
      if (result !== 'opened') setFeedback(result);
    } catch {
      setFeedback('failed');
    } finally {
      opening.current = false;
      setBusy(false);
    }
  }

  async function copyMessage() {
    if (!native) return;
    try {
      await native.copyMessage(message);
      setFeedback('copied');
    } catch {
      setFeedback('copyFailed');
    }
  }

  return (
    <Card style={styles.card}>
      <Text accessibilityRole="header" style={typo.heading}>공유할 일정</Text>
      <Text selectable style={typo.body}>{message}</Text>
      {draft.place ? (
        <View style={styles.option}>
          <Text style={typo.body}>병원·장소 포함</Text>
          <Switch
            accessibilityLabel="병원·장소 포함"
            value={includePlace}
            disabled={busy}
            onValueChange={value => {
              setIncludePlace(value);
              setFeedback(null);
            }}
          />
        </View>
      ) : null}
      {!configured ? <Notice title="이 빌드에서 카카오톡을 열 수 없어요" message={native ? null : '공유할 문구를 길게 눌러 복사해 주세요.'} /> : null}
      {feedback === 'unavailable' ? <Notice title="카카오톡 앱을 찾을 수 없어요" /> : null}
      {feedback === 'failed' ? <Notice title="카카오톡을 열지 못했어요" message="다시 시도하거나 메시지를 복사해 주세요." /> : null}
      {feedback === 'copied' ? <Text accessibilityLiveRegion="polite" style={typo.body}>메시지를 복사했어요.</Text> : null}
      {feedback === 'copyFailed' ? <Notice title="복사하지 못했어요" message="공유할 문구를 길게 눌러 복사해 주세요." /> : null}
      <Button label={busy ? '카카오톡 여는 중' : '카카오톡 열기'} size="large" disabled={busy || !configured} onPress={openChatPicker} />
      {native && (!configured || feedback) ? (
        <Button label="메시지 복사" variant="outline" disabled={busy} onPress={copyMessage} />
      ) : null}
      <Button label="닫기" variant="outline" disabled={busy} onPress={closePreview} />
    </Card>
  );
}

const styles = StyleSheet.create({
  card: { gap: spacing.md },
  option: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', gap: spacing.sm },
});
