import { Stack, useLocalSearchParams, useRouter } from 'expo-router';
import { useEffect, useState } from 'react';
import { StyleSheet, Text, View } from 'react-native';

import { Button } from '../../../components/Button';
import { ListenButton } from '../../../components/ListenButton';

import { Card } from '../../../components/Card';
import { Notice } from '../../../components/Notice';
import { Screen } from '../../../components/Screen';
import { SectionTitle } from '../../../components/SectionTitle';
import { ContactsCard } from '../../../features/plan/ContactsCard';
import { EventCard } from '../../../features/plan/EventCard';
import { InstructionList } from '../../../features/plan/InstructionList';
import { PlanLoadState } from '../../../features/plan/PlanLoadState';
import { usePlanView } from '../../../features/plan/usePlanView';
import { addPlan, removePlan } from '../../../features/schedule/scheduleStore';
import { colors, fontSize, lineHeight } from '../../../theme';

/**
 * 안내·일정 화면: 병원 방문 일정을 날짜·시간 순으로 한눈에 보여 준다.
 * 일정을 누르면 해당 일정의 상세 안내(준비사항 체크리스트)로 이동한다.
 */
export default function ScheduleScreen() {
  const { planId } = useLocalSearchParams<{ planId: string }>();
  const router = useRouter();
  const { status, view, errorMessage, retry } = usePlanView(planId);
  const [confirming, setConfirming] = useState(false);

  // 결과를 불러오면 홈·캘린더에 일정이 보이도록 내 일정에 넣는다. (이미 있으면 그대로)
  useEffect(() => {
    if (status === 'ready' && planId) addPlan(planId);
  }, [status, planId]);

  if (status !== 'ready' || !view) {
    return (
      <PlanLoadState
        status={status === 'error' ? 'error' : 'loading'}
        errorMessage={errorMessage}
        onRetry={retry}
      />
    );
  }

  return (
    <Screen>
      <Stack.Screen
        options={{
          headerRight: () => <ListenButton onPress={() => router.push(`/result/${view.planId}/read?scope=all`)} />,
        }}
      />
      <View style={styles.header}>
        <Text accessibilityRole="header" style={styles.hospital}>
          {view.hospital ?? '병원 이름을 확인해 주세요'}
        </Text>
        <Text style={styles.count}>일정 {view.events.length}건</Text>
      </View>

      {view.outOfScope ? (
        <Notice
          title="병원 안내문이 아닌 것 같아요"
          message="안내문을 다시 찍어 주세요. 병원 이름과 날짜가 보이게 찍으면 더 잘 읽어요."
        />
      ) : view.mixed ? (
        <Notice
          title="여러 종류의 안내문이 섞여 있어요"
          message="일정이 맞는지 원문을 꼭 확인해 주세요."
        />
      ) : null}

      {view.reviewCount > 0 ? (
        <Notice
          title={`확인이 필요한 내용이 ${view.reviewCount}개 있어요`}
          message="표시된 항목은 원문을 확인하거나 병원에 문의해 주세요."
        />
      ) : null}

      {view.events.length === 0 ? (
        <Card>
          <Text style={styles.empty}>{view.unlinkedInstructions.length > 0
            ? '날짜가 정해진 일정은 없어요. 아래 안내를 확인해 주세요.'
            : '안내문에서 찾은 일정이 없어요.'}</Text>
        </Card>
      ) : (
        view.events.map((event) => (
          <EventCard
            key={event.id}
            planId={view.planId}
            event={event}
            onPress={() => router.push(`/result/${view.planId}/event/${event.id}`)}
          />
        ))
      )}

      {view.unlinkedInstructions.length > 0 ? (
        <>
          <SectionTitle>일정과 별도로 확인할 안내</SectionTitle>
          <InstructionList items={view.unlinkedInstructions} />
        </>
      ) : null}

      {view.contacts.length > 0 ? (
        <>
          <SectionTitle>문의처</SectionTitle>
          <ContactsCard contacts={view.contacts} />
        </>
      ) : null}

      {confirming ? (
        <View style={styles.confirm} accessibilityLiveRegion="polite">
          <Text style={styles.confirmText}>이 안내문의 일정을 내 일정에서 뺄까요?</Text>
          <Button
            label="빼기"
            onPress={() => {
              removePlan(view.planId);
              router.navigate('/');
            }}
          />
          <Button label="그대로 두기" variant="outline" onPress={() => setConfirming(false)} />
        </View>
      ) : (
        <Button label="내 일정에서 빼기" variant="outline" onPress={() => setConfirming(true)} />
      )}
    </Screen>
  );
}

const styles = StyleSheet.create({
  header: { gap: 2, paddingHorizontal: 4, paddingBottom: 4 },
  hospital: {
    fontSize: fontSize.title,
    lineHeight: lineHeight.title,
    fontWeight: '700',
    color: colors.text,
  },
  count: { fontSize: fontSize.body, lineHeight: lineHeight.body, color: colors.textSub },
  confirm: { gap: 12, padding: 16, borderRadius: 16, backgroundColor: colors.dangerBg },
  confirmText: { fontSize: fontSize.heading, lineHeight: lineHeight.heading, fontWeight: '700', color: colors.danger },
  empty: { fontSize: fontSize.body, lineHeight: lineHeight.body, color: colors.text },
});
