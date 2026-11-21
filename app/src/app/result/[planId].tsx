import { useLocalSearchParams } from 'expo-router';
import { useEffect, useState } from 'react';
import { ActivityIndicator, ScrollView, StyleSheet, Text } from 'react-native';

import { getPlan, PlanApiError } from '../../api/plans';
import { colors, fontSize, spacing } from '../../theme';
import type { VisitPlan } from '../../types/visitPlan';

/**
 * 안내·일정 결과 화면. (최유노팀 안내·일정 화면 담당)
 * 지금은 데이터 연결만 확인하는 자리표시이며, 일정표·준비사항·확인필요 표시로 교체한다.
 */
export default function Result() {
  const { planId } = useLocalSearchParams<{ planId: string }>();
  const [plan, setPlan] = useState<VisitPlan | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    setPlan(null);
    setError(null);
    getPlan(planId)
      .then((p) => !cancelled && setPlan(p))
      .catch((e: unknown) => {
        if (cancelled) return;
        setError(e instanceof PlanApiError ? e.message : '결과를 불러오지 못했어요.');
      });
    return () => {
      cancelled = true;
    };
  }, [planId]);

  if (error) return <Text style={styles.error}>{error}</Text>;
  if (!plan) return <ActivityIndicator style={styles.loading} size="large" color={colors.primary} />;

  return (
    <ScrollView contentContainerStyle={styles.container}>
      <Text style={styles.title}>{plan.document.hospital ?? '병원 미확인'}</Text>
      <Text style={styles.text}>일정 {plan.events.length}건</Text>
      <Text style={styles.text}>준비사항 {plan.instructions.length}건</Text>
      <Text style={styles.text}>
        확인 필요 {plan.instructions.filter((i) => i.needs_review).length}건
      </Text>
    </ScrollView>
  );
}

const styles = StyleSheet.create({
  container: { padding: spacing.lg, gap: spacing.sm },
  loading: { flex: 1 },
  title: { fontSize: fontSize.title, fontWeight: '700', color: colors.text },
  text: { fontSize: fontSize.body, color: colors.text },
  error: { padding: spacing.lg, fontSize: fontSize.body, color: colors.warning },
});
