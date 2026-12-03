import { router } from 'expo-router';
import { StyleSheet, View } from 'react-native';

import { AppText as Text } from '../../components/AppText';
import { Badge, type BadgeTone } from '../../components/Badge';
import { IconRow, SectionHeader } from '../../components/Blocks';
import { Button } from '../../components/Button';
import { Card } from '../../components/Card';
import { Icon } from '../../components/Icon';
import { PageTitle } from '../../components/PageTitle';
import { Screen } from '../../components/Screen';
import { daysLeft } from '../../features/archive/guidePhotoRules';
import { useGuidePhotos } from '../../features/archive/guidePhotos';
import { usePlanView } from '../../features/plan/usePlanView';
import { usePreparationLinks } from '../../features/plan/preparationLinkStore';
import { pendingPreparationInstructions, type InstructionLink, type LinkCandidate } from '../../features/plan/preparationLinks';
import { useScheduleStore } from '../../features/schedule/scheduleStore';
import { useSchedules } from '../../features/schedule/useSchedules';
import { colors, radius, shadow, spacing, typo } from '../../theme';
import type { IconName } from '../../components/Icon';

/** 안내문 하나의 상태. 할 일이 남은 것(연결 필요, 저장 전)을 먼저 보여 준다. */
type ArchiveStatus = 'link' | 'unsaved' | 'saved' | 'linked' | 'guide' | 'checking';

const STATUS: Record<ArchiveStatus, { chip: string; tone: BadgeTone; icon: IconName; action: string; todo: boolean }> = {
  link: { chip: '일정 선택', tone: 'caution', icon: 'link', action: '연결할 일정 고르기', todo: true },
  unsaved: { chip: '저장 전', tone: 'caution', icon: 'edit-calendar', action: '일정 저장 이어서 하기', todo: true },
  saved: { chip: '일정에 저장됨', tone: 'success', icon: 'event-available', action: '저장한 일정 보기', todo: false },
  linked: { chip: '일정에 연결됨', tone: 'success', icon: 'link', action: '연결한 준비사항 보기', todo: false },
  guide: { chip: '안내 보관됨', tone: 'neutral', icon: 'description', action: '안내 내용 보기', todo: false },
  checking: { chip: '연결 상태 확인', tone: 'neutral', icon: 'sync', action: '연결 상태 확인하기', todo: true },
};

/** 저장 전 일정과 연결할 준비 안내를 보관함에서 이어서 처리한다. */
export default function Archive() {
  const { archiveIds, planIds, guideLinks, hydrated } = useScheduleStore();
  const { items, linksReady } = useSchedules();
  const preparation = usePreparationLinks();
  const candidates = items.flatMap(item => item.linkCandidate ? [item.linkCandidate] : []);
  const photos = useGuidePhotos();
  const newestFirst = [...archiveIds].reverse();

  return <Screen>
    <PageTitle title="안내문 보관함"
      subtitle="찍은 안내문이 여기에 모여요. 저장하지 않은 일정이나 날짜 없는 준비 안내도 여기서 이어서 정리할 수 있어요." />
    {hydrated && !archiveIds.length ? (
      <Card style={styles.empty}>
        <View style={styles.emptyIcon}><Icon name="inventory-2" size={40} /></View>
        <Text style={styles.emptyTitle}>아직 보관한 안내문이 없어요</Text>
        <Text style={styles.emptyBody}>병원 안내문을 찍으면{'\n'}분석 결과와 가린 사진이 여기에 남아요</Text>
      </Card>
    ) : (
      <>
        <SectionHeader title="보관한 안내문" right={`총 ${archiveIds.length}개`} />
        {/* 할 일이 남은 안내문을 위로. 상태는 결과를 불러와야 알 수 있어, 목록을 두 번 그리며 카드가 자기 차례에만 나온다. */}
        <View style={styles.list}>
          {(['todo', 'done'] as const).flatMap((pass) => newestFirst.map((id) => (
            <ArchivedResult key={`${pass}:${id}`} pass={pass} id={id} saved={planIds.includes(id)}
              links={preparation.links[id] ?? {}} legacyTarget={guideLinks[id]} candidates={candidates} linksReady={linksReady} photos={photos[id]} />
          )))}
        </View>
      </>
    )}
    <Button label="안내문 촬영하기" icon="photo-camera" size="large" onPress={() => router.push('/upload')} />
  </Screen>;
}

function ArchivedResult({ pass, id, saved, links, legacyTarget, candidates, linksReady, photos }: {
  pass: 'todo' | 'done';
  id: string;
  saved: boolean;
  links: Record<string, InstructionLink>;
  legacyTarget?: string;
  candidates: LinkCandidate[];
  linksReady: boolean;
  photos?: { savedAt: number; files: string[] };
}) {
  const { view, plan, status } = usePlanView(id);
  const guideOnly = !!view && view.events.length === 0;
  const pending = view && linksReady ? pendingPreparationInstructions(view, links, candidates, legacyTarget) : [];
  const needsLink = pending.length > 0;
  const linked = !!view?.linkableInstructions.length && linksReady && !needsLink;
  const state: ArchiveStatus = guideOnly ? (view.linkableInstructions.length && !linksReady ? 'checking'
    : needsLink ? 'link' : linked ? 'linked' : 'guide') : saved ? 'saved' : 'unsaved';
  const s = STATUS[state];
  const first = view?.events[0];
  const pageCount = plan?.document.pages.length ?? 0;
  const left = photos ? daysLeft(photos, Date.now()) : null;

  // 불러오는 중이거나 실패한 카드는 ‘할 일’ 쪽에 한 번만 보여 준다.
  if ((view ? s.todo : true) !== (pass === 'todo')) return null;

  const open = () => {
    if (state === 'link' || state === 'linked' || state === 'checking') router.push({ pathname: '/guide-link', params: { planId: id } });
    else router.push(`/result/${id}`);
  };

  return (
    <View style={styles.card}>
      <View style={styles.top}>
        <Badge label={s.chip} tone={s.tone} icon={s.icon} />
        {pageCount ? <Text style={styles.pages}>사진 {pageCount}장</Text> : null}
      </View>
      <Text style={styles.hospital}>{view?.hospital ?? '병원 안내문'}</Text>
      {view ? (
        first ? (
          <IconRow icon="event">{[first.title, first.dateText].filter(Boolean).join(' · ')}{view.events.length > 1 ? ` 외 ${view.events.length - 1}개` : ''}</IconRow>
        ) : (
          <IconRow icon="checklist">{view.unlinkedInstructions.length ? `준비사항 ${view.unlinkedInstructions.length}개 · 날짜 없는 안내` : '일정과 별도로 보관한 안내'}</IconRow>
        )
      ) : (
        <Text style={styles.loading}>{status === 'loading' ? '불러오고 있어요' : '결과를 불러오지 못했어요'}</Text>
      )}
      <Button label={s.action} size="large" variant={s.todo ? 'primary' : 'secondary'} onPress={open} />
      {!guideOnly && needsLink ? <>
        <Text style={styles.loading}>연결할 일정을 고를 준비 안내가 {pending.length}개 있어요.</Text>
        <Button label="준비 안내 연결하기" variant="outline"
          onPress={() => router.push({ pathname: '/guide-link', params: { planId: id } })} />
      </> : null}
      {photos ? (
        <Button label={`가린 사진 보기 (${photos.files.length}장 · ${left ? `${left}일 남음` : '오늘까지'})`} icon="image"
          variant="outline" onPress={() => router.push({ pathname: '/guide-photos/[planId]', params: { planId: id } })} />
      ) : null}
    </View>
  );
}

const styles = StyleSheet.create({
  list: { gap: spacing.sm },
  card: { gap: spacing.xs, padding: 20, borderRadius: 20, backgroundColor: colors.card, ...shadow.card },
  top: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', gap: spacing.xs },
  pages: { fontSize: typo.small.fontSize, lineHeight: typo.small.lineHeight, color: colors.textSub },
  hospital: { fontSize: typo.title.fontSize, lineHeight: typo.title.lineHeight, fontWeight: '700', color: colors.text },
  loading: { fontSize: typo.body.fontSize, lineHeight: typo.body.lineHeight, color: colors.textSub },
  empty: { gap: spacing.sm, alignItems: 'center', paddingVertical: spacing.xl },
  emptyIcon: { width: 72, height: 72, borderRadius: radius.card, backgroundColor: colors.surface, alignItems: 'center', justifyContent: 'center' },
  emptyTitle: { textAlign: 'center', fontSize: typo.title.fontSize, lineHeight: typo.title.lineHeight, fontWeight: '700', color: colors.text },
  emptyBody: { textAlign: 'center', fontSize: typo.body.fontSize, lineHeight: typo.body.lineHeight, color: colors.textSub },
});
