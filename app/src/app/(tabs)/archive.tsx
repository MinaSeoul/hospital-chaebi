import { router } from 'expo-router';
import { AppText as Text } from '../../components/AppText';
import { Button } from '../../components/Button';
import { Card } from '../../components/Card';
import { PageTitle } from '../../components/PageTitle';
import { Screen } from '../../components/Screen';
import { usePlanView } from '../../features/plan/usePlanView';
import { useScheduleStore } from '../../features/schedule/scheduleStore';
import { typo } from '../../theme';

function ArchivedResult({ id, linked }: { id: string; linked: boolean }) {
  const { view, plan, status } = usePlanView(id);
  return <Card>
    <Text style={typo.heading}>{view?.hospital ?? '병원 안내문'}</Text>
    <Text style={typo.body}>{view ? [view.events[0]?.title, view.events[0]?.dateText,
      `안내문 사진 ${plan?.document.pages.length ?? 0}장`].filter(Boolean).join(' · ')
      : status === 'loading' ? '불러오는 중이에요' : '결과를 다시 확인해 주세요'}</Text>
    {view && view.unlinkedInstructions.length > 0 && <Text style={typo.body}>{linked ? '준비사항 연결됨' : '연결할 일정을 골라 주세요'}</Text>}
    <Button label="안내문 결과 보기" variant="secondary" onPress={() => router.push(`/result/${id}`)} />
  </Card>;
}

export default function Archive() {
  const { archiveIds, guideLinks, hydrated } = useScheduleStore();
  return <Screen>
    <PageTitle title="보관한 안내문" subtitle="이 휴대폰에 저장한 분석 결과를 다시 볼 수 있어요." />
    {hydrated && !archiveIds.length && <Card><Text style={typo.body}>아직 보관한 안내문이 없어요.</Text></Card>}
    {[...archiveIds].reverse().map(id => <ArchivedResult key={id} id={id} linked={!!guideLinks[id]} />)}
    <Button label="안내문 촬영하기" onPress={() => router.push('/upload')} />
  </Screen>;
}
