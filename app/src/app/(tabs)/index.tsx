import { router, useFocusEffect } from 'expo-router';
import * as Speech from 'expo-speech';
import { useCallback, useEffect, useState } from 'react';
import { Pressable, StyleSheet, View } from 'react-native';
import { AppText as Text } from '../../components/AppText';

import { API_MOCK_MODE } from '../../api/plans';
import { Badge } from '../../components/Badge';
import { IconRow, InfoBox, SectionHeader } from '../../components/Blocks';
import { Button } from '../../components/Button';
import { Card } from '../../components/Card';
import { Icon } from '../../components/Icon';
import { PageTitle } from '../../components/PageTitle';
import { Screen } from '../../components/Screen';
import { daysUntil, ddayText } from '../../features/plan/viewModel';
import { MustKeepBox } from '../../features/plan/MustKeepBox';
import { todayKey } from '../../features/schedule/dateUtils';
import { DEFAULT_MOCK_ID, DEMO_MOCK_ID, GUIDE_MOCK_ID } from '../../mocks';
import { addPlan, archivePlan } from '../../features/schedule/scheduleStore';
import { openSchedule } from '../../features/schedule/openSchedule';
import { ScheduleRow } from '../../features/schedule/ScheduleRow';
import { useSchedules, type ScheduleItem } from '../../features/schedule/useSchedules';
import { colors, radius, shadow, spacing, typo } from '../../theme';
import { listRecoveryRecords } from '../../api/recoveryStore';

const HELP_TEXT = '병원에서 받은 안내문을 찍으면, 날짜와 시간, 장소와 준비사항을 찾아서 일정으로 정리해 드려요. '
  + '아래의 안내문 촬영하기를 눌러 보세요. 안내문이 없으면 일정 직접 입력하기를 눌러 날짜와 병원을 적을 수 있어요.';

/**
 * 홈 (시안 UI-01): 다음 진료까지 남은 날 → 가장 가까운 일정 → 꼭 지켜 주세요 → 등록 버튼 → 그 다음 병원 일정
 */
export default function Home() {
  const [hasRecovery, setHasRecovery] = useState(false);
  const { displayItems: items, guides, hydrated, loading, incomplete, recoverable, retry } = useSchedules();
  const today = todayKey();

  const upcoming = items.filter((i) => i.dateKey && i.dateKey >= today);
  const past = items.filter((i) => i.dateKey && i.dateKey < today).reverse();
  const undated = items.filter((i) => !i.dateKey);
  const next = upcoming[0];
  const more = upcoming.slice(1, 5);
  const showDev = __DEV__ && API_MOCK_MODE;
  useFocusEffect(useCallback(() => {
    let active = true;
    void listRecoveryRecords().then(records => { if (active) setHasRecovery(records.length > 0); });
    return () => { active = false; };
  }, []));

  const days = next ? daysUntil(next.dateKey, new Date()) : null;
  const title = incomplete ? '병원 일정을 확인해 주세요' : next && days !== null
    ? days === 0
      ? <>오늘 <Text style={styles.highlight}>병원 가는 날</Text>이에요</>
      : <>다음 진료까지{'\n'}<Text style={styles.highlight}>{days}일</Text> 남았어요</>
    : '안녕하세요!';

  return (
    <Screen>
      <PageTitle title={title} />

      {incomplete ? <InfoBox tone="info" icon="sync-problem" message="일부 일정을 불러오지 못했어요. 불러온 일정은 아래에서 볼 수 있어요.">
        {recoverable ? <Button label={loading ? '불러오고 있어요' : '일정 다시 불러오기'} variant="outline" disabled={loading} onPress={() => void retry()} />
          : <Button label="안내문 보관함 보기" variant="outline" onPress={() => router.push('/archive')} />}
      </InfoBox> : null}
      {next ? (
        <>
          <NextCard item={next} />
          {next.important ? <MustKeepBox items={[{ key: 'important', text: next.important }]} /> : null}
        </>
      ) : hydrated && !loading && !incomplete ? (
        <Card style={styles.empty}>
          <View style={styles.emptyIcon}><Icon name="calendar-today" size={44} /></View>
          <Text style={styles.emptyTitle}>{items.length ? '다가오는 진료 일정이 없어요' : '등록한 일정이 없어요'}</Text>
          <Text style={styles.emptyBody}>안내문을 촬영하면{'\n'}일정을 바로 등록해 드려요</Text>
        </Card>
      ) : null}

      <View style={styles.actions}>
        <Button label="안내문 촬영하기" icon="photo-camera" size="large" onPress={() => router.push('/upload')} />
        <Button label="일정 직접 입력하기" icon="edit-calendar" size="large" variant="secondary" onPress={() => router.push('/add')} />
      </View>

      {hasRecovery ? (
        <InfoBox tone="caution" icon="sync-problem" title="처리가 끝나지 않은 안내문이 있어요"
          message="자동으로 다시 보내지 않아요. 현재 상태를 먼저 확인해 주세요.">
          <Button label="처리 상태 확인" variant="outline" onPress={() => router.push('/redact-complete')} />
        </InfoBox>
      ) : null}

      {guides.length > 0 ? <>
        <SectionHeader title="챙겨 볼 안내" sub="일정이 없어도 여기서 다시 볼 수 있어요." />
        {guides.slice(0, 3).map(guide => <Card key={guide.planId}>
          <Text style={styles.nextTitle}>{guide.title}</Text>
          <Text style={styles.emptyBody}>{guide.hospital ?? '병원 안내문'} · 안내 {guide.count}가지</Text>
          <Button label="안내 보기" variant="outline" onPress={() => router.push(`/result/${guide.planId}`)} />
        </Card>)}
        <Button label="보관한 안내문 모두 보기" variant="link" onPress={() => router.push('/archive')} />
      </> : null}

      {!next && !guides.length && hydrated ? <VoiceHelpCard /> : null}

      {more.length > 0 ? (
        <>
          <SectionHeader title="다가오는 병원 일정" right={`목록 ${more.length}개`} />
          {more.map((item) => (
            <ScheduleRow key={item.key} item={item} onPress={() => openSchedule(item)} />
          ))}
        </>
      ) : null}

      {upcoming.length === 0 && past.length > 0 ? (
        <>
          <SectionHeader title="지난 일정" right={`목록 ${Math.min(past.length, 3)}개`} />
          {past.slice(0, 3).map((item) => (
            <ScheduleRow key={item.key} item={item} onPress={() => openSchedule(item)} />
          ))}
        </>
      ) : null}

      {undated.length > 0 ? (
        <>
          <SectionHeader title="날짜를 확인해 주세요" right={`총 ${undated.length}건`} />
          {undated.map((item) => (
            <ScheduleRow key={item.key} item={item} onPress={() => openSchedule(item)} />
          ))}
        </>
      ) : null}

      {showDev ? (
        <View style={styles.dev}>
          <Text style={styles.devTitle}>개발용 (목 데이터 모드에서만 보여요)</Text>
          <Button label="예시 준비 안내문 연결하기" variant="outline" onPress={() => {
            archivePlan(GUIDE_MOCK_ID);
            router.push({ pathname: '/guide-link', params: { planId: GUIDE_MOCK_ID } });
          }} />
          <Button label="예시 등록 전 확인" variant="secondary" onPress={() => router.push(`/result/${DEFAULT_MOCK_ID}`)} />
          <Button label="11월 28일 시연 일정 불러오기" variant="secondary" onPress={() => addPlan(DEMO_MOCK_ID)} />
          <Button label="예시 일정(2023년) 불러오기" variant="outline" onPress={() => addPlan(DEFAULT_MOCK_ID)} />
        </View>
      ) : null}
    </Screen>
  );
}

/** 시안의 ‘가장 가까운 일정’ 카드: 칩 → 병원 → 일정 이름 → 민트 상자(날짜·시간, 장소) */
function NextCard({ item }: { item: ScheduleItem }) {
  const dday = ddayText(item.dateKey, new Date());
  return (
    <Pressable
      accessibilityRole="button"
      accessibilityLabel={`가장 가까운 일정, ${item.hospital ?? ''} ${item.title}, ${item.dateText ?? ''} ${item.timeText ?? item.missingTimeLabel ?? '시각 미기재'}${item.place ? `, ${item.place}` : ''}. 눌러서 자세히 보기`}
      onPress={() => openSchedule(item)}
      style={({ pressed }) => [styles.next, pressed && styles.pressed]}
    >
      <View style={styles.nextTop}>
        <View style={styles.nextChips}>
          <Badge label="가장 가까운 일정" tone="primary" />
          {dday ? <Badge label={dday} tone="neutral" /> : null}
        </View>
        <Icon name="chevron-right" size={28} color={colors.textSub} />
      </View>
      {item.hospital ? <Text style={styles.nextHospital}>{item.hospital}</Text> : null}
      <Text style={styles.nextTitle}>{item.title}</Text>
      <View style={styles.nextBox}>
        <IconRow icon="event" size="heading" tone="primary" strong>
          {[item.dateText, item.timeText ?? item.missingTimeLabel ?? '시각 미기재'].filter(Boolean).join(' ')}
        </IconRow>
        {item.place ? <IconRow icon="place">{item.place}</IconRow> : null}
      </View>
    </Pressable>
  );
}

/** 시안의 ‘사용이 어려우신가요? 음성 설명 듣기’ 카드 */
function VoiceHelpCard() {
  const [speaking, setSpeaking] = useState(false);
  useEffect(() => () => { void Speech.stop(); }, []);
  const toggle = () => {
    if (speaking) {
      void Speech.stop();
      setSpeaking(false);
      return;
    }
    setSpeaking(true);
    Speech.speak(HELP_TEXT, { language: 'ko-KR', rate: 0.9, onDone: () => setSpeaking(false), onStopped: () => setSpeaking(false), onError: () => setSpeaking(false) });
  };
  return (
    <Card style={styles.help}>
      <View style={styles.helpIcon}><Icon name="volume-up" size={28} /></View>
      <View style={styles.pendingBody}>
        <Text style={styles.helpTitle}>사용이 어려우신가요?</Text>
        <Text style={styles.pendingSub}>음성 설명 듣기</Text>
      </View>
      <Pressable
        accessibilityRole="button"
        accessibilityLabel={speaking ? '음성 설명 멈추기' : '음성 설명 듣기'}
        onPress={toggle}
        style={({ pressed }) => [styles.helpButton, pressed && styles.pressed]}
      >
        <Text style={styles.pendingActionText}>{speaking ? '멈추기' : '듣기'}</Text>
        <Icon name={speaking ? 'stop' : 'chevron-right'} size={22} />
      </Pressable>
    </Card>
  );
}

const styles = StyleSheet.create({
  highlight: { fontWeight: '800', color: colors.brand },
  actions: { gap: spacing.sm },
  pressed: { opacity: 0.9 },
  empty: { gap: spacing.sm, alignItems: 'center', paddingVertical: spacing.xl },
  emptyIcon: { width: 88, height: 88, borderRadius: 20, backgroundColor: colors.surface, alignItems: 'center', justifyContent: 'center', marginBottom: spacing.xs },
  emptyTitle: { textAlign: 'center', fontSize: typo.title.fontSize, lineHeight: typo.title.lineHeight, fontWeight: '700', color: colors.text },
  emptyBody: { textAlign: 'center', fontSize: typo.body.fontSize, lineHeight: typo.body.lineHeight, color: colors.textSub },

  next: { gap: 6, padding: spacing.lg, borderRadius: 20, backgroundColor: colors.card, ...shadow.card },
  nextTop: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', marginBottom: 4 },
  nextChips: { flexDirection: 'row', flexWrap: 'wrap', gap: 6, flexShrink: 1 },
  nextHospital: { fontSize: typo.body.fontSize, lineHeight: typo.body.lineHeight, color: colors.textSub },
  nextTitle: { fontSize: 26, lineHeight: 36, fontWeight: '700', color: colors.text },
  nextBox: { gap: spacing.sm, marginTop: spacing.sm, padding: spacing.md, borderRadius: radius.card, backgroundColor: colors.surface },

  pending: { flexDirection: 'row', alignItems: 'center', gap: spacing.sm, padding: spacing.md, borderRadius: 20, backgroundColor: colors.surface },
  pendingIcon: { width: 56, height: 56, borderRadius: 28, backgroundColor: colors.card, alignItems: 'center', justifyContent: 'center' },
  pendingBody: { flex: 1, gap: 2 },
  pendingTitle: { fontSize: typo.heading.fontSize, lineHeight: typo.heading.lineHeight, fontWeight: '700', color: colors.text },
  pendingSub: { fontSize: typo.body.fontSize, lineHeight: typo.body.lineHeight, color: colors.textSub },
  pendingAction: { flexDirection: 'row', alignItems: 'center', minHeight: 48, paddingLeft: 14, paddingRight: 8, borderRadius: radius.button, backgroundColor: colors.card },
  pendingActionText: { fontSize: typo.body.fontSize, fontWeight: '700', color: colors.primary },

  help: { flexDirection: 'row', alignItems: 'center', gap: spacing.sm, padding: spacing.md },
  helpIcon: { width: 56, height: 56, borderRadius: 16, backgroundColor: colors.surface, alignItems: 'center', justifyContent: 'center' },
  helpTitle: { fontSize: typo.body.fontSize, lineHeight: typo.body.lineHeight, fontWeight: '700', color: colors.text },
  helpButton: { flexDirection: 'row', alignItems: 'center', minHeight: 52, paddingLeft: 16, paddingRight: 8, borderRadius: radius.card, backgroundColor: colors.surface },

  dev: { gap: spacing.sm, marginTop: spacing.md },
  devTitle: { paddingHorizontal: 4, fontSize: typo.small.fontSize, fontWeight: '700', color: colors.textSub },
});
