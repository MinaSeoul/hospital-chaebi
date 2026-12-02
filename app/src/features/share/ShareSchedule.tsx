import { useRef, useState, type ReactNode } from 'react';
import { Modal, Pressable, ScrollView, Share, StyleSheet, Switch, View } from 'react-native';
import { useSafeAreaInsets } from 'react-native-safe-area-context';
import { AppText as Text } from '../../components/AppText';

import { Badge, ReviewBadge } from '../../components/Badge';
import { IconRow, InfoBox, StatusHero } from '../../components/Blocks';
import { Button } from '../../components/Button';
import { Icon } from '../../components/Icon';
import { Notice } from '../../components/Notice';
import { colors, contentMaxWidth, radius, shadow, spacing, typo } from '../../theme';
import { shareMessage, type ShareDraft } from './scheduleShareMessage';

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
 * 버튼을 누르면 전체 화면 미리보기가 열린다: 카카오톡/문자 탭 → 공유할 일정 카드 → 보낼 메시지 모양 → 공유.
 * 공유는 휴대폰 기본 공유 창으로 일반 텍스트를 보낸다. 사용자가 공유 창에서 카카오톡(또는 메시지)을 고른다.
 * 보내는 문구에는 일정 이름·날짜·시간·준비사항이 들어가고, ‘병원·장소 포함’을 켜야 장소가 들어간다.
 */
export function ShareSchedule({ draft, onEdit, preview, onRetry }: {
  draft: ShareDraft; onEdit: () => void; preview: SharePreview; onRetry?: () => void;
}) {
  const insets = useSafeAreaInsets();
  const [previewOpen, setPreviewOpen] = useState(false);
  const [channel, setChannel] = useState<'kakao' | 'sms'>('kakao');
  const [includePlace, setIncludePlace] = useState(false);
  const [busy, setBusy] = useState(false);
  const [failed, setFailed] = useState(false);
  const opening = useRef(false);

  function closePreview() {
    setChannel('kakao');
    setPreviewOpen(false);
    setIncludePlace(false);
    setFailed(false);
  }

  const message = draft.status === 'ready' ? shareMessage(draft, includePlace) : '';

  async function openShareSheet() {
    if (opening.current || !message) return;
    opening.current = true;
    setBusy(true);
    setFailed(false);
    try {
      await Share.share({ message });
    } catch {
      setFailed(true);
    } finally {
      opening.current = false;
      setBusy(false);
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
  if (draft.status === 'loading' || draft.status === 'unavailable') {
    body = <InfoBox tone="info" icon="description" message={draft.message} />;
    footer = <>
      {draft.status === 'unavailable' && onRetry ? <Button label="준비 안내 다시 불러오기" onPress={onRetry} /> : null}
      <Button label="닫기" variant="link" onPress={closePreview} />
    </>;
  } else if (draft.status === 'review') {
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
            disabled={busy} onPress={() => { setChannel(value); setFailed(false); }}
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
      <View style={channel === 'kakao' ? styles.kakao : styles.sms}>
        <View style={[styles.bubble, channel === 'sms' && styles.smsBubble]}>
          <Text selectable style={styles.message}>{message}</Text>
        </View>
      </View>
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
              setFailed(false);
            }}
          />
        </View>
      ) : null}
      {failed ? <Notice title="공유 창을 열지 못했어요" message="다시 시도하거나 위 문구를 길게 눌러 복사해 주세요." /> : null}
      <View style={styles.hint}>
        <Icon name="info-outline" size={20} color={colors.textSub} />
        <Text style={styles.hintText}>
          {channel === 'kakao'
            ? '공유 창에서 노란 카카오톡 아이콘을 누르고 보낼 가족을 골라 주세요'
            : '공유 창에서 ‘메시지’를 누르고 받는 사람을 골라 주세요'}
        </Text>
      </View>
    </>;
    footer = channel === 'kakao' ? (
      <Button label={busy ? '공유 창 여는 중' : '카카오톡으로 공유하기'} icon="chat-bubble" variant="kakao" size="large"
        disabled={busy} onPress={openShareSheet} />
    ) : (
      <Button label={busy ? '공유 창 여는 중' : '문자로 보내기'} icon="sms" size="large"
        disabled={busy} onPress={openShareSheet} />
    );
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
  sms: { gap: spacing.sm, padding: spacing.md, borderRadius: radius.card, backgroundColor: colors.surface },
  bubble: { padding: spacing.md, borderRadius: radius.button, backgroundColor: colors.card },
  smsBubble: { borderTopLeftRadius: 4 },
  message: { fontSize: typo.body.fontSize, lineHeight: typo.body.lineHeight, color: colors.text },
  option: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', gap: spacing.sm, padding: spacing.md, borderRadius: radius.card, backgroundColor: colors.card },
  hint: { flexDirection: 'row', alignItems: 'flex-start', gap: 6, paddingHorizontal: 4 },
  hintText: { flex: 1, fontSize: typo.small.fontSize, lineHeight: typo.small.lineHeight, color: colors.textSub },
});
