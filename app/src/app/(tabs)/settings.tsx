import { useFocusEffect } from 'expo-router';
import { useCallback, useEffect, useState } from 'react';
import { Alert, AppState, Linking, Platform, StyleSheet, View } from 'react-native';

import { SERVER_TTS_ENABLED } from '../../api/speech';
import { AppText as Text } from '../../components/AppText';
import { BottomSheet, InfoBox } from '../../components/Blocks';
import { Button } from '../../components/Button';
import { Card } from '../../components/Card';
import { Icon, type IconName } from '../../components/Icon';
import { Screen } from '../../components/Screen';
import { SectionTitle } from '../../components/SectionTitle';
import { notificationPermission } from '../../features/reminders/notifications';
import { REMINDER_OFFSETS } from '../../features/reminders/reminderPlan';
import { clearAllLocalData } from '../../features/schedule/scheduleStore';
import { FAQ, FAQ_VISIBLE_COUNT } from '../../features/settings/faq';
import { FaqList } from '../../features/settings/FaqList';
import { ChoiceChips } from '../../features/settings/ChoiceChips';
import { describeOffsets, toggleOffset, type ReadSpeed, type ReadVoice } from '../../features/settings/settingsModel';
import { updateSettings, useSettings } from '../../features/settings/settingsStore';
import { colors, spacing, typo } from '../../theme';

const SPEEDS: { id: ReadSpeed; label: string }[] = [
  { id: 'slow', label: '천천히' },
  { id: 'normal', label: '보통' },
  { id: 'fast', label: '빠르게' },
];
const VOICES: { id: ReadVoice; label: string }[] = [
  { id: 'female', label: '여성' },
  { id: 'male', label: '남성' },
];

function CardHead({ icon, title }: { icon: IconName; title: string }) {
  return <View style={styles.head}>
    <Icon name={icon} size={26} color={colors.text} />
    <Text accessibilityRole="header" style={styles.title}>{title}</Text>
  </View>;
}

/**
 * 글자 크기를 바꾸러 간다.
 * 안드로이드는 화면(디스플레이) 설정을 바로 연다. iOS는 글자 크기 화면으로 바로 가는 공개된 방법이 없어 가는 길을 안내창으로 알려 준다.
 */
function openTextSizeSettings() {
  if (Platform.OS === 'android') {
    Linking.sendIntent('android.settings.DISPLAY_SETTINGS').catch(() => {
      Alert.alert('설정을 열지 못했어요', '휴대폰 설정에서 ‘디스플레이’를 찾아 글자 크기를 바꿔 주세요.');
    });
    return;
  }
  Alert.alert('글자 크기 바꾸는 방법', '휴대폰의 ‘설정’ 앱을 열고\n‘디스플레이 및 밝기’ → ‘텍스트 크기’에서 글자 크기를 바꿔 주세요.\n\n바꾸면 이 앱의 글자도 함께 커져요.');
}

/** 휴대폰 알림 권한 상태. 꺼져 있으면 휴대폰 설정으로 안내한다. */
function PermissionStatus() {
  const [permission, setPermission] = useState<Awaited<ReturnType<typeof notificationPermission>> | null>(null);
  const refresh = useCallback(() => { void notificationPermission().then(setPermission).catch(() => setPermission(null)); }, []);
  useFocusEffect(refresh);
  // 휴대폰 설정에서 돌아왔을 때 바로 다시 확인한다.
  useEffect(() => {
    const subscription = AppState.addEventListener('change', state => { if (state === 'active') refresh(); });
    return () => subscription.remove();
  }, [refresh]);

  if (permission === 'denied') {
    return <InfoBox tone="caution" icon="notifications-off" title="휴대폰에서 알림이 꺼져 있어요"
      message="알림을 받으려면 휴대폰 설정에서 이 앱의 알림을 켜 주세요.">
      <Button label="휴대폰 설정 열기" icon="settings" variant="outline" onPress={() => void Linking.openSettings()} />
    </InfoBox>;
  }
  if (permission === 'granted') return <Text style={styles.ok}>✓  휴대폰 알림이 켜져 있어요</Text>;
  if (permission === 'undetermined') return <Text style={styles.help}>처음 알림을 받을 때 휴대폰이 허용 여부를 한 번 물어봐요.</Text>;
  return null;
}

/** 이 휴대폰의 일정·안내문·체크·알림을 모두 지운다. 실수로 누르지 않도록 확인을 한 번 더 받는다. */
function ClearData() {
  const [open, setOpen] = useState(false);
  const [busy, setBusy] = useState(false);
  const close = () => { if (!busy) setOpen(false); };
  const confirm = async () => {
    if (busy) return;
    setBusy(true);
    try {
      if (await clearAllLocalData()) Alert.alert('모두 지웠어요', '이 휴대폰에 저장된 일정과 안내문을 지웠어요.');
      else Alert.alert('모두 지우지 못했어요', '알림을 해제하지 못했어요. 다시 시도해 주세요.');
    } catch {
      Alert.alert('모두 지우지 못했어요', '다시 시도해 주세요.');
    } finally {
      setBusy(false);
      setOpen(false);
    }
  };
  return <>
    <Button label="내 정보 모두 지우기" icon="delete-outline" variant="danger" size="large" onPress={() => setOpen(true)} />
    <BottomSheet visible={open} onClose={close} icon="delete-outline" tone="danger" title="내 정보를 모두 지울까요?"
      message={'이 휴대폰에 저장된 일정, 안내문 결과와 사진, 준비사항 체크, 알림을 모두 지워요. 되돌릴 수 없어요.\n\n서버에 올라간 안내문 결과와 휴대폰 달력에 넣은 일정은 여기서 지우지 못해요.'}>
      <Button label={busy ? '지우고 있어요' : '모두 지우기'} size="large" variant="danger" disabled={busy} onPress={() => void confirm()} />
      <Button label="그대로 두기" size="large" variant="secondary" disabled={busy} onPress={close} />
    </BottomSheet>
  </>;
}

export default function Settings() {
  const settings = useSettings();
  return <Screen>
    <Card style={styles.card}>
      <CardHead icon="volume-up" title="음성 안내" />
      <Text style={styles.help}>일정을 읽어 주는 ‘듣기’ 화면에 적용돼요.</Text>
      <Text style={styles.label}>읽는 속도</Text>
      <ChoiceChips single label="읽는 속도" options={SPEEDS} selected={[settings.speed]}
        onToggle={speed => updateSettings({ speed })} />
      {SERVER_TTS_ENABLED ? <>
        <Text style={styles.label}>목소리</Text>
        <ChoiceChips single label="목소리" options={VOICES} selected={[settings.voice]}
          onToggle={voice => updateSettings({ voice })} />
      </> : <Text style={styles.help}>목소리는 휴대폰 기본 음성으로 읽어요.</Text>}
    </Card>

    <Card style={styles.card}>
      <CardHead icon="notifications" title="일정 알림" />
      <Text style={styles.help}>일정 상세에서 ‘기본 알림 받기’를 누르면 여기서 고른 때에 알려 드려요. 지금은 {describeOffsets(settings.reminderOffsets)}.</Text>
      <ChoiceChips label="기본 알림" options={REMINDER_OFFSETS} selected={settings.reminderOffsets}
        onToggle={id => updateSettings({ reminderOffsets: toggleOffset(settings.reminderOffsets, id) })} />
      <PermissionStatus />
    </Card>

    <Card style={styles.card}>
      <CardHead icon="text-fields" title="글자 크기" />
      <Text style={styles.help}>이 앱은 휴대폰의 글자 크기 설정을 따라요. 휴대폰에서 글자 크기를 키우면 이 앱의 글자도 커져요.</Text>
      <Button label="글자 크기 바꾸기" icon="settings" variant="outline" onPress={openTextSizeSettings} />
    </Card>

    <Card style={styles.card}>
      <CardHead icon="lock-outline" title="내 정보" />
      <Text style={styles.help}>일정과 체크한 준비사항은 이 휴대폰에만 저장돼요. 앱을 지우거나 휴대폰을 바꾸면 자동으로 옮겨지지 않아요.</Text>
      <ClearData />
    </Card>

    <SectionTitle>자주 묻는 질문</SectionTitle>
    <FaqList items={FAQ} visibleCount={FAQ_VISIBLE_COUNT} />

    <SectionTitle>앱 사용 문의</SectionTitle>
    <Text style={typo.body}>문의 채널을 준비하고 있어요.</Text>
  </Screen>;
}

const styles = StyleSheet.create({
  card: { gap: spacing.sm },
  head: { flexDirection: 'row', alignItems: 'center', gap: spacing.xs },
  title: { flexShrink: 1, fontSize: typo.heading.fontSize, lineHeight: typo.heading.lineHeight, fontWeight: '700', color: colors.text },
  help: { fontSize: typo.body.fontSize, lineHeight: typo.body.lineHeight, color: colors.textSub },
  label: { fontSize: typo.body.fontSize, lineHeight: typo.body.lineHeight, fontWeight: '700', color: colors.text },
  ok: { fontSize: typo.body.fontSize, lineHeight: typo.body.lineHeight, fontWeight: '700', color: colors.success },
});
