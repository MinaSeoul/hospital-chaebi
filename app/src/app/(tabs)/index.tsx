import { router, useFocusEffect } from 'expo-router';
import { useCallback, useState } from 'react';
import { Pressable, StyleSheet, View } from 'react-native';
import { AppText as Text } from '../../components/AppText';

import { API_MOCK_MODE } from '../../api/plans';
import { Button } from '../../components/Button';
import { Card } from '../../components/Card';
import { PageTitle } from '../../components/PageTitle';
import { Screen } from '../../components/Screen';
import { SectionTitle } from '../../components/SectionTitle';
import { distanceText } from '../../features/plan/viewModel';
import { todayKey } from '../../features/schedule/dateUtils';
import { DEFAULT_MOCK_ID, DEMO_MOCK_ID, GUIDE_MOCK_ID } from '../../mocks';
import { addPlan, archivePlan } from '../../features/schedule/scheduleStore';
import { openSchedule } from '../../features/schedule/openSchedule';
import { ScheduleRow } from '../../features/schedule/ScheduleRow';
import { useSchedules, type ScheduleItem } from '../../features/schedule/useSchedules';
import { colors, radius, spacing, typo } from '../../theme';
import { listRecoveryRecords } from '../../api/recoveryStore';

/**
 * 홈: 다음 병원 가는 날을 크게 보여 주고, 새 일정(안내문 찍기·직접 입력)을 바로 추가할 수 있다.
 * 위에서 아래로: 인사 → 다음 일정 → 새 일정 추가 → 다가오는 일정 → (일정이 없으면) 지난 일정
 */
export default function Home() {
  const [hasRecovery, setHasRecovery] = useState(false);
  const { items, pendingGuides, hydrated } = useSchedules();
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

  return (
    <Screen>
      <PageTitle
        title="안녕하세요"
        subtitle={next ? '다음 병원 일정을 알려 드릴게요.' : '병원 일정을 한곳에 모아 드려요.'}
      />

      {next ? (
        <NextCard item={next} />
      ) : hydrated ? (
        <Card style={styles.empty}>
          <Text style={styles.emptyTitle}>{items.length ? '다가오는 병원 일정이 없어요' : '등록한 일정이 없어요'}</Text>
          <Text style={styles.emptyBody}>안내문을 찍거나 직접 입력해서{'\n'}병원 일정을 등록해 보세요.</Text>
        </Card>
      ) : null}

      <Button label="안내문 촬영하기" size="large" onPress={() => router.push('/upload')} />
      <Button label="일정 직접 입력하기" size="large" variant="secondary" onPress={() => router.push('/add')} />

      {pendingGuides.length > 0 && <Card style={styles.recovery}>
        <Text style={styles.recoveryTitle}>연결할 일정을 골라 주세요</Text>
        <Text style={styles.emptyBody}>어느 일정에 챙길지 정하지 않은 안내문이 {pendingGuides.length}개 있어요.</Text>
        <Button label="연결할 일정 고르기" variant="secondary"
          onPress={() => router.push({ pathname: '/guide-link', params: { planId: pendingGuides[0] } })} />
      </Card>}
      {hasRecovery ? (
        <Card style={styles.recovery}>
          <Text style={styles.recoveryTitle}>처리가 끝나지 않은 안내문이 있어요</Text>
          <Text style={styles.emptyBody}>자동으로 다시 보내지 않아요. 현재 상태를 먼저 확인해 주세요.</Text>
          <Button label="처리 상태 확인" variant="secondary" onPress={() => router.push('/redact-complete')} />
        </Card>
      ) : null}

      {more.length > 0 ? (
        <>
          <SectionTitle>다가오는 일정</SectionTitle>
          {more.map((item) => (
            <ScheduleRow key={item.key} item={item} onPress={() => openSchedule(item)} />
          ))}
        </>
      ) : null}

      {upcoming.length === 0 && past.length > 0 ? (
        <>
          <SectionTitle>지난 일정</SectionTitle>
          {past.slice(0, 3).map((item) => (
            <ScheduleRow key={item.key} item={item} onPress={() => openSchedule(item)} />
          ))}
        </>
      ) : null}

      {undated.length > 0 ? (
        <>
          <SectionTitle>날짜를 확인해 주세요</SectionTitle>
          {undated.map((item) => (
            <ScheduleRow key={item.key} item={item} onPress={() => openSchedule(item)} />
          ))}
        </>
      ) : null}

      {items.length > 0 ? (
        <Button label="달력에서 전체 보기" variant="outline" size="large" onPress={() => router.push('/calendar')} />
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

function NextCard({ item }: { item: ScheduleItem }) {
  const distance = distanceText(item.dateKey, new Date());
  const place = [item.hospital, item.place].filter(Boolean).join(' · ');
  return (
    <Pressable
      accessibilityRole="button"
      accessibilityLabel={`다음 병원 가는 날, ${item.dateText ?? ''}, ${item.timeText ?? '시간 확인 필요'}, ${item.title}. 눌러서 자세히 보기`}
      onPress={() => openSchedule(item)}
      style={({ pressed }) => [styles.next, pressed && styles.pressed]}
    >
      <View style={styles.nextTop}>
        <Text style={styles.nextLabel}>가장 가까운 병원 일정</Text>
        {distance ? (
          <View style={styles.distance}>
            <Text style={styles.distanceText}>{distance}</Text>
          </View>
        ) : null}
      </View>
      <Text style={styles.nextDate}>{item.dateText}</Text>
      <Text style={styles.nextTime}>{item.timeText ?? '시간을 확인해 주세요'}</Text>
      <View style={styles.nextPlace}>
        <Text style={styles.nextTitle}>{item.title}</Text>
        {place ? <Text style={styles.nextSub}>{place}</Text> : null}
      </View>
      <Text style={styles.nextMore}>자세히 보기 ›</Text>
    </Pressable>
  );
}

const styles = StyleSheet.create({
  recovery: { gap: spacing.sm },
  recoveryTitle: { fontSize: typo.heading.fontSize, lineHeight: typo.heading.lineHeight, fontWeight: '700', color: colors.text },
  empty: { gap: 6, alignItems: 'center', paddingVertical: spacing.lg },
  emptyTitle: { fontSize: typo.heading.fontSize, lineHeight: typo.heading.lineHeight, fontWeight: '700', color: colors.text },
  emptyBody: { textAlign: 'center', fontSize: typo.body.fontSize, lineHeight: typo.body.lineHeight, color: colors.textSub },
  next: { gap: 6, padding: spacing.lg, borderRadius: radius.card, backgroundColor: colors.card },
  pressed: { opacity: 0.9 },
  nextTop: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between' },
  nextLabel: { fontSize: typo.body.fontSize, lineHeight: typo.body.lineHeight, fontWeight: '700', color: colors.primary },
  distance: { paddingHorizontal: 12, paddingVertical: 3, borderRadius: radius.chip, backgroundColor: colors.card },
  distanceText: { fontSize: typo.small.fontSize, fontWeight: '700', color: colors.primary },
  nextDate: { fontSize: 30, lineHeight: 40, fontWeight: '700', color: colors.primary },
  nextTime: { fontSize: typo.title.fontSize + 2, lineHeight: 32, fontWeight: '700', color: colors.primary },
  nextPlace: { gap: 2, marginTop: 6, padding: 14, borderRadius: radius.button, backgroundColor: colors.background },
  nextTitle: { fontSize: typo.heading.fontSize, lineHeight: typo.heading.lineHeight, fontWeight: '700', color: colors.primary },
  nextSub: { fontSize: typo.body.fontSize, lineHeight: typo.body.lineHeight, color: colors.primary },
  nextMore: { marginTop: 4, textAlign: 'right', fontSize: typo.small.fontSize, fontWeight: '700', color: colors.primary },
  dev: { gap: spacing.sm, marginTop: spacing.md },
  devTitle: { paddingHorizontal: 4, fontSize: typo.small.fontSize, fontWeight: '700', color: colors.textSub },
});
