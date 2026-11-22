import { useLocalSearchParams, useRouter } from 'expo-router';
import { StyleSheet, Text, View } from 'react-native';

import { Card } from '../../../components/Card';
import { Notice } from '../../../components/Notice';
import { Screen } from '../../../components/Screen';
import { SectionTitle } from '../../../components/SectionTitle';
import { ContactsCard } from '../../../features/plan/ContactsCard';
import { EventCard } from '../../../features/plan/EventCard';
import { InstructionList } from '../../../features/plan/InstructionList';
import { PlanLoadState } from '../../../features/plan/PlanLoadState';
import { usePlanView } from '../../../features/plan/usePlanView';
import { colors, fontSize, lineHeight } from '../../../theme';

/**
 * 안내·일정 화면: 병원 방문 일정을 날짜·시간 순으로 한눈에 보여 준다.
 * 일정을 누르면 해당 일정의 상세 안내(준비사항 체크리스트)로 이동한다.
 */
export default function ScheduleScreen() {
  const { planId } = useLocalSearchParams<{ planId: string }>();
  const router = useRouter();
  const { status, view, errorMessage, retry } = usePlanView(planId);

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
      <View style={styles.header}>
        <Text accessibilityRole="header" style={styles.hospital}>
          {view.hospital ?? '병원 이름을 확인해 주세요'}
        </Text>
        <Text style={styles.count}>일정 {view.events.length}건</Text>
      </View>

      {view.reviewCount > 0 ? (
        <Notice
          title={`확인이 필요한 내용이 ${view.reviewCount}개 있어요`}
          message="표시된 항목은 원문을 확인하거나 병원에 문의해 주세요."
        />
      ) : null}

      {view.events.length === 0 ? (
        <Card>
          <Text style={styles.empty}>안내문에서 찾은 일정이 없어요.</Text>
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
          <SectionTitle>어느 일정의 안내인지 확인이 필요해요</SectionTitle>
          <InstructionList items={view.unlinkedInstructions} />
        </>
      ) : null}

      {view.contacts.length > 0 ? (
        <>
          <SectionTitle>문의처</SectionTitle>
          <ContactsCard contacts={view.contacts} />
        </>
      ) : null}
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
  empty: { fontSize: fontSize.body, lineHeight: lineHeight.body, color: colors.text },
});
