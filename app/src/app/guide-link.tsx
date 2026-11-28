import { router, Stack, useLocalSearchParams } from 'expo-router';
import { useState } from 'react';
import { Pressable, StyleSheet, View } from 'react-native';
import { AppText as Text } from '../components/AppText';
import { Badge } from '../components/Badge';
import { BottomSheet, SectionHeader } from '../components/Blocks';
import { Button } from '../components/Button';
import { Icon } from '../components/Icon';
import { PageTitle } from '../components/PageTitle';
import { Screen } from '../components/Screen';
import { InstructionChips } from '../features/plan/InstructionChips';
import { usePlanView } from '../features/plan/usePlanView';
import { PlanLoadState } from '../features/plan/PlanLoadState';
import { todayKey } from '../features/schedule/dateUtils';
import { linkGuide } from '../features/schedule/scheduleStore';
import { useSchedules, type ScheduleItem } from '../features/schedule/useSchedules';
import { openSchedule } from '../features/schedule/openSchedule';
import { colors, radius, shadow, spacing, typo } from '../theme';

/**
 * 안내문 일정 연결 (시안 ui_10_1~10_5). 날짜 없는 준비 안내문을 어느 일정에 챙길지 고른다.
 * 자동으로 연결하지 않고, 고른 뒤 한 번 더 확인을 받는다.
 */
export default function GuideLink() {
  const { planId, select } = useLocalSearchParams<{ planId: string; select?: string }>();
  const { view, status, retry, errorMessage } = usePlanView(planId);
  const { items, loading, hydrated } = useSchedules();
  // 일정 직접 입력 직후에 열리면 방금 만든 일정을 미리 골라 둔다. 연결은 여전히 확인을 받은 뒤에 한다.
  const [key, choose] = useState<string | null>(select ?? null);
  const [confirming, setConfirming] = useState(false);
  if (!view) return <PlanLoadState status={status === 'error' ? 'error' : 'loading'} onRetry={retry} errorMessage={errorMessage} />;
  const sameHospital = (item: ScheduleItem) => !!view.hospital && item.hospital === view.hospital;
  const candidates = items.filter(item => item.dateKey && item.dateKey >= todayKey())
    .sort((a, b) => Number(sameHospital(b)) - Number(sameHospital(a)));
  const selected = candidates.find(item => item.key === key);
  const count = view.unlinkedInstructions.length;
  const name = view.hospital ? `${view.hospital} 준비 안내` : '준비 안내';
  const addNew = () => router.push({ pathname: '/add', params: { guide: planId, hospital: view.hospital ?? '' } });

  return <Screen footer={<>
    {candidates.length > 0 ? <Button label="이 일정에 연결하기" size="large" disabled={!selected} onPress={() => setConfirming(true)} /> : null}
    <Button label="새 일정으로 등록하기" size="large" icon={candidates.length ? undefined : 'add-circle-outline'}
      variant={candidates.length ? 'secondary' : 'primary'} onPress={addNew} />
    <Button label="나중에 연결할게요" variant="link" onPress={() => router.navigate(select ? '/calendar' : '/archive')} />
  </>}>
    <Stack.Screen options={{ title: '안내문 연결' }} />
    <PageTitle title="이 안내문은 어느 일정의 안내인가요?" subtitle="연결할 일정을 선택하면 준비사항을 꼼꼼히 챙겨 드려요" />

    <View style={styles.guide}>
      <View style={styles.guideTop}>
        <View style={styles.docIcon}>
          <Icon name="description" size={28} />
          <Text style={styles.docLabel}>안내문</Text>
        </View>
        <View style={styles.guideHead}>
          <Badge label={`${view.hospital ?? '병원'} · 준비사항 ${count}개`} tone="neutral" />
          <Text style={styles.guideTitle}>{name}</Text>
        </View>
      </View>
      <InstructionChips items={view.unlinkedInstructions} />
    </View>

    {candidates.length > 0 ? <>
      <SectionHeader title="내 일정에서 고르기" right={<Text style={styles.selectedCount}>{selected ? '1개 선택됨' : `${candidates.length}개의 예정 일정`}</Text>} />
      <View accessibilityRole="radiogroup" style={styles.list}>
        {candidates.map(item => {
          const on = item.key === key;
          return <Pressable key={item.key} accessibilityRole="radio" accessibilityState={{ checked: on }}
            accessibilityLabel={[item.dateText, item.timeText, item.title, item.hospital, sameHospital(item) ? '같은 병원' : null].filter(Boolean).join(', ')}
            accessibilityHint={on ? '다시 누르면 선택을 취소해요' : undefined}
            onPress={() => choose(on ? null : item.key)} style={[styles.option, on && styles.optionOn]}>
            <View style={styles.optionBody}>
              <View style={styles.optionTop}>
                <Text style={[styles.optionWhen, on && styles.optionWhenOn]}>{[item.dateText, item.timeText].filter(Boolean).join(' ')}</Text>
                {sameHospital(item) ? <Badge label="같은 병원" tone={on ? 'success' : 'neutral'} /> : null}
              </View>
              <Text style={styles.optionTitle}>{item.title}</Text>
              {item.hospital || item.place ? <Text style={styles.optionSub}>{item.hospital ?? item.place}</Text> : null}
            </View>
            <View style={[styles.radio, on && styles.radioOn]}>
              {on ? <Icon name="check" size={24} color={colors.onPrimary} /> : null}
            </View>
          </Pressable>;
        })}
      </View>
    </> : <>
      <SectionHeader title="내 병원 일정" right="0개" />
      <View style={styles.empty}>
        <View style={styles.emptyIcon}><Icon name="event" size={36} /></View>
        <Text style={styles.emptyTitle}>{loading || !hydrated ? '일정을 불러오고 있어요' : '연결할 일정이 아직 없어요'}</Text>
        <Text style={styles.emptyBody}>병원에서 받은 날짜를 입력하면{'\n'}준비사항과 함께 새 일정으로 저장돼요</Text>
      </View>
    </>}

    <BottomSheet visible={confirming && !!selected} onClose={() => setConfirming(false)} icon="link"
      title={selected ? `${[selected.dateText, selected.title].filter(Boolean).join(' ')}에\n준비사항 ${count}개를 연결할까요?` : ''}
      message="연결하면 일정 상세에서 준비사항을 함께 볼 수 있어요">
      <View style={styles.sheetSummary}>
        <Icon name="description" size={22} />
        <Text style={styles.sheetSummaryText}>{name} · 준비사항 {count}개</Text>
      </View>
      <Button label="연결하기" size="large" onPress={() => {
        if (!selected) return;
        setConfirming(false);
        linkGuide(planId, selected.key);
        openSchedule(selected, { linked: true });
      }} />
      <Button label="다시 고르기" variant="link" onPress={() => setConfirming(false)} />
    </BottomSheet>
  </Screen>;
}

const styles = StyleSheet.create({
  guide: { gap: spacing.md, padding: 20, borderRadius: 20, backgroundColor: colors.card, ...shadow.card },
  guideTop: { flexDirection: 'row', alignItems: 'center', gap: spacing.sm },
  docIcon: { width: 64, height: 72, borderRadius: radius.button, backgroundColor: colors.surface, alignItems: 'center', justifyContent: 'center', gap: 2 },
  docLabel: { fontSize: typo.small.fontSize, color: colors.textSub },
  guideHead: { flex: 1, gap: 6 },
  guideTitle: { fontSize: typo.title.fontSize, lineHeight: typo.title.lineHeight, fontWeight: '700', color: colors.text },
  selectedCount: { fontSize: typo.small.fontSize, fontWeight: '700', color: colors.success },
  list: { gap: spacing.sm },
  option: {
    flexDirection: 'row', alignItems: 'center', gap: spacing.sm, padding: 20,
    borderRadius: 20, borderWidth: 2, borderColor: 'transparent', backgroundColor: colors.card, ...shadow.card,
  },
  optionOn: { borderColor: colors.brand, backgroundColor: colors.surface },
  optionBody: { flex: 1, gap: 4 },
  optionTop: { flexDirection: 'row', flexWrap: 'wrap', alignItems: 'center', gap: spacing.xs },
  optionWhen: { fontSize: typo.body.fontSize, lineHeight: typo.body.lineHeight, fontWeight: '600', color: colors.textSub },
  optionWhenOn: { color: colors.success, fontWeight: '700' },
  optionTitle: { fontSize: typo.title.fontSize, lineHeight: typo.title.lineHeight, fontWeight: '700', color: colors.text },
  optionSub: { fontSize: typo.body.fontSize, lineHeight: typo.body.lineHeight, color: colors.textSub },
  radio: { width: 40, height: 40, borderRadius: 20, borderWidth: 6, borderColor: colors.surface, backgroundColor: colors.card, alignItems: 'center', justifyContent: 'center' },
  radioOn: { borderWidth: 0, backgroundColor: colors.primary },
  empty: { alignItems: 'center', gap: spacing.sm, padding: spacing.xl, borderRadius: 20, backgroundColor: colors.card },
  emptyIcon: { width: 72, height: 72, borderRadius: 36, backgroundColor: colors.surface, alignItems: 'center', justifyContent: 'center' },
  emptyTitle: { textAlign: 'center', fontSize: typo.title.fontSize, lineHeight: typo.title.lineHeight, fontWeight: '700', color: colors.text },
  emptyBody: { textAlign: 'center', fontSize: typo.body.fontSize, lineHeight: typo.body.lineHeight, color: colors.textSub },
  sheetSummary: { flexDirection: 'row', alignItems: 'center', gap: spacing.xs, padding: spacing.md, borderRadius: radius.card, backgroundColor: colors.surface },
  sheetSummaryText: { flex: 1, fontSize: typo.body.fontSize, lineHeight: typo.body.lineHeight, fontWeight: '600', color: colors.text },
});
