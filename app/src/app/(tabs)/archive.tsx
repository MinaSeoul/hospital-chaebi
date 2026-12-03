import { router } from 'expo-router';
import { useState } from 'react';
import { Pressable, StyleSheet, View } from 'react-native';

import { AppText as Text } from '../../components/AppText';
import { Badge, type BadgeTone } from '../../components/Badge';
import { BottomSheet, SectionHeader } from '../../components/Blocks';
import { Button } from '../../components/Button';
import { Card } from '../../components/Card';
import { Icon } from '../../components/Icon';
import { Screen } from '../../components/Screen';
import { daysLeft } from '../../features/archive/guidePhotoRules';
import { useGuidePhotos } from '../../features/archive/guidePhotos';
import { usePlanView } from '../../features/plan/usePlanView';
import { usePreparationLinks } from '../../features/plan/preparationLinkStore';
import { pendingPreparationInstructions, type InstructionLink, type LinkCandidate } from '../../features/plan/preparationLinks';
import { removePlan, useScheduleStore } from '../../features/schedule/scheduleStore';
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

/** 저장 전 일정과 연결할 준비 안내를 보관함에서 이어서 처리한다. 안내문은 여기서 지울 수 있다. */
export default function Archive() {
  const { archiveIds, planIds, guideLinks, hydrated } = useScheduleStore();
  const { items, linksReady } = useSchedules();
  const preparation = usePreparationLinks();
  const candidates = items.flatMap(item => item.linkCandidate ? [item.linkCandidate] : []);
  const photos = useGuidePhotos();
  const newestFirst = [...archiveIds].reverse();
  const [deleting, setDeleting] = useState<string | null>(null);
  const deletingSaved = deleting !== null && planIds.includes(deleting);

  return <Screen>
    {hydrated && !archiveIds.length ? (
      <Card style={styles.empty}>
        <View style={styles.emptyIcon}><Icon name="inventory-2" size={40} /></View>
        <Text style={styles.emptyTitle}>아직 보관한 안내문이 없어요</Text>
        <Text style={styles.emptyBody}>병원 안내문을 찍으면{'\n'}분석 결과와 가린 사진이 여기에 남아요</Text>
      </Card>
    ) : (
      <>
        <SectionHeader title="보관한 안내문" right={`총 ${archiveIds.length}개`} sub="저장이나 연결이 남은 안내문이 먼저 나와요" />
        {/* 할 일이 남은 안내문을 위로. 상태는 결과를 불러와야 알 수 있어, 목록을 두 번 그리며 카드가 자기 차례에만 나온다. */}
        <View style={styles.list}>
          {(['todo', 'done'] as const).flatMap((pass) => newestFirst.map((id) => (
            <ArchivedResult key={`${pass}:${id}`} pass={pass} id={id} saved={planIds.includes(id)}
              links={preparation.links[id] ?? {}} legacyTarget={guideLinks[id]} candidates={candidates} linksReady={linksReady} photos={photos[id]}
              onDelete={() => setDeleting(id)} />
          )))}
        </View>
      </>
    )}

    <BottomSheet visible={deleting !== null} onClose={() => setDeleting(null)} icon="delete-outline" tone="danger"
      title="이 안내문을 삭제할까요?"
      message={deletingSaved
        ? '저장한 일정과 준비사항, 체크 기록, 가린 사진이 이 앱에서 모두 지워져요. 휴대폰 달력에 넣은 일정은 달력 앱에서 따로 지워 주세요.'
        : '저장하지 않은 안내문이에요. 분석 결과와 가린 사진, 연결한 준비사항 기록이 이 앱에서 지워져요.'}>
      <Button label="삭제하기" size="large" variant="danger" onPress={() => {
        if (deleting) removePlan(deleting);
        setDeleting(null);
      }} />
      <Button label="그대로 두기" size="large" variant="secondary" onPress={() => setDeleting(null)} />
    </BottomSheet>
  </Screen>;
}

/** 예: ‘4월 17일 (월) 오전 9시 30분’. 올해가 아닌 안내문에는 연도를 앞에 붙인다. */
function whenText(dateText: string | null, yearText: string | null, time: string | null | undefined) {
  if (!dateText) return null;
  const year = yearText && yearText !== `${new Date().getFullYear()}년` ? `${yearText} ` : '';
  return `${year}${dateText}${time ? ` ${time}` : ''}`;
}

function ArchivedResult({ pass, id, saved, links, legacyTarget, candidates, linksReady, photos, onDelete }: {
  pass: 'todo' | 'done';
  id: string;
  saved: boolean;
  links: Record<string, InstructionLink>;
  legacyTarget?: string;
  candidates: LinkCandidate[];
  linksReady: boolean;
  photos?: { savedAt: number; files: string[] };
  onDelete: () => void;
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

  // 일정 앱이므로 ‘언제, 무슨 일정인지’를 맨 위에 크게, 병원과 사진 수는 아래에 작게 보여 준다.
  const when = first ? whenText(first.dateText, first.yearText, first.times[0]?.text) : null;
  const more = view && view.events.length > 1 ? ` 외 ${view.events.length - 1}개` : '';
  const photoMeta = [pageCount ? `사진 ${pageCount}장` : null, photos ? `가린 사진 ${left ? `${left}일 남음` : '오늘까지'}` : null].filter(Boolean).join(' · ');

  return (
    <View style={styles.card}>
      <View style={styles.top}>
        <Badge label={s.chip} tone={s.tone} icon={s.icon} />
      </View>
      {view ? (
        first ? (
          <>
            <Text style={[styles.when, !when && styles.whenMissing]}>{when ?? '날짜 확인 필요'}</Text>
            <Text style={styles.what}>{first.title}{more}</Text>
          </>
        ) : (
          <>
            <Text style={styles.when}>날짜 없는 안내</Text>
            <Text style={styles.what}>{view.unlinkedInstructions.length ? `준비사항 ${view.unlinkedInstructions.length}개` : '일정과 별도로 보관한 안내'}</Text>
          </>
        )
      ) : (
        <Text style={styles.what}>{status === 'loading' ? '불러오고 있어요' : '결과를 불러오지 못했어요'}</Text>
      )}
      {view?.hospital ? <Text style={styles.hospital}>{view.hospital}</Text> : null}
      {photoMeta ? <Text style={styles.meta}>{photoMeta}</Text> : null}
      <View style={styles.actions}>
        <Button label={s.action} size="large" variant={s.todo ? 'primary' : 'secondary'} onPress={open} />
        {!guideOnly && needsLink ? <>
          <Text style={styles.meta}>연결할 일정을 고를 준비 안내가 {pending.length}개 있어요.</Text>
          <Button label="준비 안내 연결하기" variant="outline"
            onPress={() => router.push({ pathname: '/guide-link', params: { planId: id } })} />
        </> : null}
        {photos ? (
          <Button label="가린 사진 보기" icon="image" variant="outline"
            onPress={() => router.push({ pathname: '/guide-photos/[planId]', params: { planId: id } })} />
        ) : null}
      </View>
      {/* 지우기는 주요 버튼과 떨어뜨려 카드 맨 아래, 구분선 밑에 둔다. 실수로 누르지 않게 하고, 찾기는 쉽게. */}
      <Pressable accessibilityRole="button" accessibilityLabel="이 안내문 삭제" onPress={onDelete}
        style={({ pressed }) => [styles.delete, pressed && styles.pressed]}>
        <Icon name="delete-outline" size={22} color={colors.danger} />
        <Text style={styles.deleteText}>이 안내문 삭제</Text>
      </Pressable>
    </View>
  );
}

const styles = StyleSheet.create({
  list: { gap: spacing.sm },
  card: { gap: 4, padding: 20, borderRadius: 20, backgroundColor: colors.card, ...shadow.card },
  top: { flexDirection: 'row', marginBottom: 4 },
  delete: { flexDirection: 'row', alignItems: 'center', justifyContent: 'center', gap: 6, minHeight: 52, marginTop: spacing.sm, marginHorizontal: -20, marginBottom: -8, borderTopWidth: 1, borderColor: colors.border },
  deleteText: { fontSize: typo.small.fontSize, lineHeight: typo.small.lineHeight, fontWeight: '700', color: colors.danger },
  pressed: { opacity: 0.75 },
  when: { fontSize: typo.title.fontSize, lineHeight: typo.title.lineHeight, fontWeight: '800', color: colors.primary },
  whenMissing: { color: colors.caution },
  what: { fontSize: typo.heading.fontSize, lineHeight: typo.heading.lineHeight, fontWeight: '700', color: colors.text },
  hospital: { fontSize: typo.body.fontSize, lineHeight: typo.body.lineHeight, color: colors.text },
  meta: { fontSize: typo.small.fontSize, lineHeight: typo.small.lineHeight, color: colors.textSub },
  actions: { gap: spacing.xs, marginTop: spacing.sm },
  empty: { gap: spacing.sm, alignItems: 'center', paddingVertical: spacing.xl },
  emptyIcon: { width: 72, height: 72, borderRadius: radius.card, backgroundColor: colors.surface, alignItems: 'center', justifyContent: 'center' },
  emptyTitle: { textAlign: 'center', fontSize: typo.title.fontSize, lineHeight: typo.title.lineHeight, fontWeight: '700', color: colors.text },
  emptyBody: { textAlign: 'center', fontSize: typo.body.fontSize, lineHeight: typo.body.lineHeight, color: colors.textSub },
});
