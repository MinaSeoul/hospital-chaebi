import { router, Stack, useLocalSearchParams } from 'expo-router';
import { Button } from '../components/Button';
import { InfoBox } from '../components/Blocks';
import { PageTitle } from '../components/PageTitle';
import { Screen } from '../components/Screen';
import { AutomaticPreparationLinks } from '../features/plan/AutomaticPreparationLinks';
import { usePlanView } from '../features/plan/usePlanView';
import { PlanLoadState } from '../features/plan/PlanLoadState';

export default function GuideLink() {
  const { planId } = useLocalSearchParams<{ planId: string }>();
  const { view, status, retry, errorMessage } = usePlanView(planId);
  if (!view) return <PlanLoadState status={status === 'error' ? 'error' : 'loading'} onRetry={retry} errorMessage={errorMessage} />;
  return <Screen footer={<Button label="보관함으로" size="large" onPress={() => router.replace('/archive')} />}>
    <Stack.Screen options={{ title: '준비 안내 연결' }} />
    <PageTitle title="준비 안내를 일정에 연결해요" subtitle="같은 안내문의 일정에는 바로 연결하고, 저장된 다른 일정과는 맞는지 여쭤본 뒤 연결해요. 바꾸거나 연결을 풀 수도 있어요." />
    <AutomaticPreparationLinks view={view} />
    {!view.linkableInstructions.length ? <InfoBox tone="info" icon="info-outline" message="특정 일정과 연결할 준비 안내는 없어요. 공통·생활 안내는 보관함에서 볼 수 있어요." /> : null}
    <Button label="예약 일정 직접 추가하기" variant="secondary" icon="add"
      onPress={() => router.push({ pathname: '/add', params: { hospital: view.hospital ?? '', linkFrom: planId } })} />
  </Screen>;
}
