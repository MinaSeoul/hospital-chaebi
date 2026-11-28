import { router, Stack, useLocalSearchParams } from 'expo-router';
import { useState } from 'react';
import { Pressable, StyleSheet, View } from 'react-native';
import { AppText as Text } from '../components/AppText';
import { Badge } from '../components/Badge';
import { BottomSheet, InfoBox, SectionHeader } from '../components/Blocks';
import { Button } from '../components/Button';
import { Icon } from '../components/Icon';
import { PageTitle } from '../components/PageTitle';
import { Screen } from '../components/Screen';
import { SourceEvidence } from '../features/plan/SourceEvidence';
import { InstructionChips } from '../features/plan/InstructionChips';
import { usePlanView } from '../features/plan/usePlanView';
import { PlanLoadState } from '../features/plan/PlanLoadState';
import { todayKey } from '../features/schedule/dateUtils';
import { linkGuide } from '../features/schedule/scheduleStore';
import { useSchedules, type ScheduleItem } from '../features/schedule/useSchedules';
import { openSchedule } from '../features/schedule/openSchedule';
import { colors, radius, shadow, spacing, typo } from '../theme';

/** 사용자가 고른 준비 안내와 일정의 연결을 확인 후 저장한다. */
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
  const instructions = view.linkableInstructions;
  const count = instructions.length;
  const contentChecks = instructions.filter(item => item.review.kind === 'content').length;
  const name = view.hospital ? `${view.hospital} 준비 안내` : '준비 안내';
  const addNew = () => router.push({ pathname: '/add', params: { guide: planId, hospital: view.hospital ?? '' } });

  if (!count) return <Screen>
    <Stack.Screen options={{ title: '안내 내용' }} />
    <PageTitle title="일정을 고를 필요가 없는 안내예요" subtitle="수납·운영시간·생활 안내는 일정과 별도로 확인해 주세요." />
    <InstructionChips items={view.unlinkedInstructions} />
    <SourceEvidence planId={planId} evidence={view.unlinkedInstructions.flatMap(item => item.evidence)} />
    <Button label="안내문 보관함으로" onPress={() => router.navigate('/archive')} />
  </Screen>;

  return <Screen footer={<>
    {candidates.length > 0 ? <Button label="이 일정에 연결하기" size="large" disabled={!selected} onPress={() => setConfirming(true)} /> : null}
    <Button label="새 일정으로 등록하기" size="large" icon={candidates.length ? undefined : 'add-circle-outline'}
      variant={candidates.length ? 'secondary' : 'primary'} onPress={addNew} />
    <Button label="나중에 연결할게요" variant="link" onPress={() => router.navigate(select ? '/calendar' : '/archive')} />
  </>}>
    <Stack.Screen options={{ title: '안내문 연결' }} />
    <PageTitle title="어느 일정의 준비인지 골라 주세요" subtitle="준비할 대상을 정하는 단계예요. 같은 병원이어도 자동으로 연결하지 않아요." />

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
      <InstructionChips items={instructions} />
      <SourceEvidence planId={planId} evidence={instructions.flatMap(item => item.evidence)} />
    </View>

    <InfoBox tone="info" icon="link" title={`위 준비사항 ${count}개를 한 일정에 연결해요`}
      message="서로 다른 검사의 준비가 섞여 있으면 한꺼번에 연결하지 말고, 나중에 연결하거나 병원에 확인해 주세요." />
    {contentChecks > 0 ? <InfoBox tone="caution" icon="priority-high" title={`내용 확인도 ${contentChecks}개 필요해요`}
      message="일정을 선택해도 읽기 불확실한 내용은 확인 대상으로 남아요. 위 안내문 사진과 비교해 주세요." /> : null}

    {candidates.length > 0 ? <>
      <SectionHeader title="내 일정에서 고르기" right={<Text style={styles.selectedCount}>{selected ? '1개 선택됨' : `${candidates.length}개의 예정 일정`}</Text>} />
      <View accessibilityRole="radiogroup" style={styles.list}>
        {candidates.map(item => {
          const on = item.key === key;
          return <Pressable key={item.key} accessibilityRole="radio" accessibilityState={{ checked: on }}
            accessibilityLabel={[item.dateText, item.timeText, item.title, item.hospital, sameHospital(item) ? '같은 병원' : null].filter(Boolean).join(', ')}
            onPress={() => choose(item.key)} style={[styles.option, on && styles.optionOn]}>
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
      message="위 준비사항 전체를 이 일정에서 보여 드려요. 기존 연결이 있으면 이 일정으로 바뀌며, 내용 확인 표시는 그대로 남아요.">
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
