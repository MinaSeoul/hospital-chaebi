import { useRef, useState, type ReactNode } from 'react';
import { Modal, Pressable, ScrollView, StyleSheet, Switch, View } from 'react-native';
import { useSafeAreaInsets } from 'react-native-safe-area-context';
import { AppText as Text } from '../../components/AppText';

import { getKakaoShareModule } from '../../../modules/kakao-share';
import { Badge, ReviewBadge } from '../../components/Badge';
import { IconRow, InfoBox, StatusHero } from '../../components/Blocks';
import { Button } from '../../components/Button';
import { Icon } from '../../components/Icon';
import { Notice } from '../../components/Notice';
import { colors, contentMaxWidth, radius, shadow, spacing, typo } from '../../theme';
import { shareMessage, type ShareDraft } from './scheduleShareMessage';

const appKey = process.env.EXPO_PUBLIC_KAKAO_NATIVE_APP_KEY?.trim();
const introductionUrl = process.env.EXPO_PUBLIC_KAKAO_SHARE_INTRO_URL?.trim();

/** 미리보기 위쪽 ‘공유할 일정’ 카드에 보여 줄 값 (보내는 문구와는 별개) */
export interface SharePreview {
  title: string;
  hospital: string | null;
  when: string | null;
  dday: string | null;
  caution: string | null;
}

/**
 * 일정 공유 (시안 ui_09_1~09_3, sms_ui_09).
 * 버튼을 누르면 전체 화면 미리보기가 열린다: 카카오톡/문자 탭 → 공유할 일정 카드 → 보낼 메시지 모양 → 공유·복사.
 * 보내는 문구는 기본으로 날짜·시간만 넣고, ‘병원·장소 포함’을 켜야 장소가 들어간다.
 */
export function ShareSchedule({ draft, onEdit, preview }: { draft: ShareDraft; onEdit: () => void; preview: SharePreview }) {
  const insets = useSafeAreaInsets();
  const [previewOpen, setPreviewOpen] = useState(false);
  const [channel, setChannel] = useState<'kakao' | 'sms'>('kakao');
  const [includePlace, setIncludePlace] = useState(false);
  const [busy, setBusy] = useState(false);
  const [feedback, setFeedback] = useState<'unavailable' | 'failed' | 'copied' | 'copyFailed' | null>(null);
  const opening = useRef(false);

  function closePreview() {
    setChannel('kakao');
    setPreviewOpen(false);
    setIncludePlace(false);
    setFeedback(null);
  }

  const native = getKakaoShareModule();
  const configured = Boolean(native && appKey && introductionUrl?.startsWith('https://'));
  const message = draft.status === 'ready' ? shareMessage(draft, includePlace) : '';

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

  const summary = (
    <View style={styles.summary}>
      <View style={styles.summaryTop}>
        <Badge label="공유할 일정" icon="event-available" tone="success" />
        {preview.dday ? <Text style={styles.dday}>{preview.dday}</Text> : null}
      </View>
      <Text style={styles.summaryTitle}>{preview.title}</Text>
      {preview.hospital ? <Text style={styles.summarySub}>{preview.hospital}</Text> : null}
      <IconRow icon="schedule" strong tone={draft.status === 'review' ? 'caution' : 'default'}>
        {preview.when ?? '날짜 확인 필요'}{draft.status === 'review' ? '?' : ''}
      </IconRow>
      {draft.status === 'review' ? <ReviewBadge /> : null}
      {preview.caution && draft.status === 'ready' ? (
        <InfoBox tone="caution" icon="warning" message={preview.caution} />
      ) : null}
    </View>
  );

  let body: ReactNode;
  let footer: ReactNode;
  if (draft.status === 'review') {
    body = <>
      <StatusHero icon="error-outline" tone="danger" title="날짜·시간을 먼저 확인해 주세요"
        message="확인하지 않은 일정을 보내면 가족이 잘못 알 수 있어요." />
      <Text style={styles.label}>공유하려던 일정</Text>
      {summary}
      <InfoBox tone="info" icon="groups" title="정확한 정보를 보내 드릴게요"
        message="안내문을 다시 확인하거나 직접 일정을 고쳐서 공유할 수 있어요." />
    </>;
    footer = <>
      <Button label="일정 확인하기" size="large" onPress={() => { closePreview(); onEdit(); }} />
      <Button label="닫기" variant="link" onPress={closePreview} />
    </>;
  } else {
    body = <>
      <View accessibilityRole="tablist" style={styles.tabs}>
        {(['kakao', 'sms'] as const).map(value => (
          <Pressable key={value} accessibilityRole="tab" accessibilityState={{ selected: channel === value }}
            disabled={busy} onPress={() => { setChannel(value); setFeedback(null); }}
            style={[styles.tab, channel === value && styles.tabOn]}>
            <Text style={[styles.tabText, channel === value && styles.tabTextOn]}>{value === 'sms' ? '문자(SMS)' : '카카오톡'}</Text>
          </Pressable>
        ))}
      </View>
      {summary}
      <View style={styles.previewHead}>
        <Icon name="visibility" size={24} color={colors.text} />
        <Text accessibilityRole="header" style={styles.previewTitle}>가족에게 전송될 메시지 모양</Text>
        <Text style={styles.previewTag}>미리보기</Text>
      </View>
      {channel === 'kakao' ? (
        <View style={styles.kakao}>
          <View style={styles.kakaoHead}>
            <View style={styles.kakaoIcon}><Icon name="calendar-month" size={18} color={colors.kakao} /></View>
            <Text style={styles.kakaoTitle}>병원채비 일정 안내</Text>
          </View>
          <View style={styles.bubble}><Text selectable style={styles.message}>{message}</Text></View>
        </View>
      ) : (
        <View style={styles.sms}>
          <View style={styles.kakaoHead}>
            <Icon name="chat" size={20} color={colors.textSub} />
            <Text style={styles.smsTitle}>문자 메시지</Text>
          </View>
          <View style={[styles.bubble, styles.smsBubble]}><Text selectable style={styles.message}>{message}</Text></View>
        </View>
      )}
      {draft.place ? (
        <View style={styles.option}>
          <Text style={typo.body}>병원·장소 포함</Text>
          <Switch
            accessibilityLabel="병원·장소 포함"
            value={includePlace}
            disabled={busy}
            trackColor={{ true: colors.primary, false: colors.border }}
            onValueChange={value => {
              setIncludePlace(value);
              setFeedback(null);
            }}
          />
        </View>
      ) : null}
      {channel === 'sms' ? <Notice title="문자 보내기는 준비 중이에요" message="지금은 메시지를 복사해서 문자 앱에 붙여 넣어 주세요." /> : <>
        {!configured ? <Notice title="이 빌드에서 카카오톡을 열 수 없어요" message={native ? '메시지를 복사해서 보내 주세요.' : '공유할 문구를 길게 눌러 복사해 주세요.'} /> : null}
        {feedback === 'unavailable' ? <Notice title="카카오톡 앱을 찾을 수 없어요" message="메시지를 복사하거나 문자 탭에서 문구를 확인해 주세요." /> : null}
        {feedback === 'failed' ? <Notice title="카카오톡을 열지 못했어요" message="다시 시도하거나 메시지를 복사해 주세요." /> : null}
      </>}
      {feedback === 'copied' ? <InfoBox tone="success" icon="check-circle" role="alert" message="메시지를 복사했어요." /> : null}
      {feedback === 'copyFailed' ? <Notice title="복사하지 못했어요" message="공유할 문구를 길게 눌러 복사해 주세요." /> : null}
      {channel === 'kakao' && configured ? (
        <View style={styles.hint}>
          <Icon name="info-outline" size={20} color={colors.textSub} />
          <Text style={styles.hintText}>버튼을 누르면 보낼 가족을 선택할 수 있어요</Text>
        </View>
      ) : null}
    </>;
    footer = <>
      {channel === 'kakao' ? (
        <Button label={busy ? '카카오톡 여는 중' : '카카오톡으로 공유하기'} icon="chat-bubble" variant="kakao" size="large"
          disabled={busy || !configured} onPress={openChatPicker} />
      ) : null}
      {native ? <Button label="메시지 문구 복사" icon="content-copy" variant="secondary" size="large" disabled={busy} onPress={copyMessage} /> : null}
    </>;
  }

  return (
    <>
      <Button label="가족에게 카카오톡 공유하기" icon="share" size="large" onPress={() => setPreviewOpen(true)} />
      <Modal visible={previewOpen} animationType="slide" presentationStyle="fullScreen" onRequestClose={closePreview}>
        <View style={[styles.root, { paddingTop: insets.top }]}>
          <View style={styles.header}>
            <Text accessibilityRole="header" style={styles.headerTitle}>일정 공유</Text>
            <Pressable accessibilityRole="button" accessibilityLabel="닫기" hitSlop={10} disabled={busy} onPress={closePreview} style={styles.close}>
              <Icon name="close" size={28} color={colors.text} />
            </Pressable>
          </View>
          <ScrollView contentContainerStyle={styles.content}>{body}</ScrollView>
          <View style={[styles.footer, { paddingBottom: spacing.md + insets.bottom }]}>{footer}</View>
        </View>
      </Modal>
    </>
  );
}

const styles = StyleSheet.create({
  root: { flex: 1, backgroundColor: colors.background },
  header: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', minHeight: 56, paddingHorizontal: spacing.md },
  headerTitle: { fontSize: typo.title.fontSize, fontWeight: '700', color: colors.text },
  close: { width: 48, height: 48, alignItems: 'center', justifyContent: 'center' },
  content: { gap: spacing.md, padding: spacing.md, width: '100%', maxWidth: contentMaxWidth, alignSelf: 'center' },
  footer: { gap: spacing.sm, paddingTop: spacing.sm, paddingHorizontal: spacing.md, borderTopWidth: 1, borderTopColor: colors.border, backgroundColor: colors.background },
  label: { fontSize: typo.body.fontSize, fontWeight: '700', color: colors.textSub, paddingHorizontal: 4 },

  tabs: { flexDirection: 'row', gap: 4, padding: 4, borderRadius: radius.card, backgroundColor: colors.surface },
  tab: { flex: 1, minHeight: 52, alignItems: 'center', justifyContent: 'center', borderRadius: radius.button },
  tabOn: { backgroundColor: colors.card, ...shadow.card },
  tabText: { fontSize: typo.body.fontSize, fontWeight: '600', color: colors.textSub },
  tabTextOn: { fontWeight: '700', color: colors.text },

  summary: { gap: spacing.xs, padding: 20, borderRadius: 20, backgroundColor: colors.card, ...shadow.card },
  summaryTop: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between' },
  dday: { fontSize: typo.body.fontSize, fontWeight: '700', color: colors.textSub },
  summaryTitle: { fontSize: 24, lineHeight: 34, fontWeight: '700', color: colors.text },
  summarySub: { fontSize: typo.body.fontSize, lineHeight: typo.body.lineHeight, color: colors.textSub },

  previewHead: { flexDirection: 'row', alignItems: 'center', gap: spacing.xs, paddingHorizontal: 4, marginTop: spacing.xs },
  previewTitle: { flex: 1, fontSize: typo.heading.fontSize, lineHeight: typo.heading.lineHeight, fontWeight: '700', color: colors.text },
  previewTag: { fontSize: typo.small.fontSize, color: colors.textSub },
  kakao: { gap: spacing.sm, padding: spacing.md, borderRadius: radius.card, backgroundColor: colors.kakao },
  kakaoHead: { flexDirection: 'row', alignItems: 'center', gap: spacing.xs },
  kakaoIcon: { width: 28, height: 28, borderRadius: 8, backgroundColor: colors.onKakao, alignItems: 'center', justifyContent: 'center' },
  kakaoTitle: { fontSize: typo.body.fontSize, fontWeight: '700', color: colors.onKakao },
  sms: { gap: spacing.sm, padding: spacing.md, borderRadius: radius.card, backgroundColor: colors.surface },
  smsTitle: { fontSize: typo.body.fontSize, fontWeight: '700', color: colors.textSub },
  bubble: { padding: spacing.md, borderRadius: radius.button, backgroundColor: colors.card },
  smsBubble: { borderTopLeftRadius: 4 },
  message: { fontSize: typo.body.fontSize, lineHeight: typo.body.lineHeight, color: colors.text },
  option: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', gap: spacing.sm, padding: spacing.md, borderRadius: radius.card, backgroundColor: colors.card },
  hint: { flexDirection: 'row', alignItems: 'center', justifyContent: 'center', gap: 6 },
  hintText: { fontSize: typo.small.fontSize, color: colors.textSub },
});
