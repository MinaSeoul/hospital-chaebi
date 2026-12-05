import { Stack, useLocalSearchParams } from 'expo-router';
import { useRef, useState } from 'react';
import { Image, ScrollView, StyleSheet, View, type ScrollViewInstance } from 'react-native';
import { useSafeAreaInsets } from 'react-native-safe-area-context';

import { AppText as Text } from '../../components/AppText';
import { InfoBox } from '../../components/Blocks';
import { Badge } from '../../components/Badge';
import { daysLeft, decodeBoxes, isExpired, type Box } from '../../features/archive/guidePhotoRules';
import { useGuidePhotos } from '../../features/archive/guidePhotos';
import { usePlanView } from '../../features/plan/usePlanView';
import { colors, radius, shadow, spacing, typo } from '../../theme';

/**
 * 보관함의 ‘가린 사진 보기’. 서버로 보낸 가린 사진을 장 순서대로 보여 준다.
 * 서버 기한(구형 기록 30일)까지 남는다. iOS에서는 두 손가락으로 크게 볼 수 있다.
 * page(1부터)를 주면 그 장으로 바로 내려가고 ‘확인할 내용이 있는 장’ 표시를 붙인다(내용 확인 화면에서 열 때).
 * boxes(사진 안 위치, 0~1)를 주면 그 장의 사진 위에 딥로즈 테두리를 그린다.
 */
export default function GuidePhotos() {
  const { planId, page, boxes } = useLocalSearchParams<{ planId: string; page?: string; boxes?: string }>();
  const marks = decodeBoxes(boxes);
  const target = page ? Number(page) : null;
  const scroll = useRef<ScrollViewInstance>(null);
  // 앞 장 사진이 불러와지며 높이가 바뀌면 목표 장의 위치도 바뀐다. 사용자가 직접 넘기기 전까지는 다시 맞춘다.
  const userScrolled = useRef(false);
  const goTo = (y: number) => {
    if (userScrolled.current) return;
    scroll.current?.scrollTo({ y: Math.max(0, y - spacing.sm), animated: false });
  };
  const photos = useGuidePhotos()[planId ?? ''];
  const { view } = usePlanView(planId);
  const insets = useSafeAreaInsets();

  if (!photos || isExpired(photos, Date.now())) {
    return (
      <View style={styles.empty}>
        <InfoBox tone="neutral" icon="image-not-supported" title="볼 수 있는 사진이 없어요"
          message="가린 사진의 보관 기간이 지났거나 이 휴대폰에 사진이 없는 안내문이에요." />
      </View>
    );
  }
  const left = daysLeft(photos, Date.now());

  return (
    <ScrollView ref={scroll} onScrollBeginDrag={() => { userScrolled.current = true; }} style={styles.root} contentContainerStyle={[styles.content, { paddingBottom: spacing.xl + insets.bottom }]}
      maximumZoomScale={4} minimumZoomScale={1}>
      <Stack.Screen options={{ title: '가린 안내문 사진' }} />
      <View style={styles.head}>
        <Text accessibilityRole="header" style={styles.title}>{view?.hospital ?? '병원 안내문'}</Text>
        <View style={styles.chips}>
          <Badge label={`사진 ${photos.files.length}장`} tone="neutral" icon="photo-library" />
          <Badge label={left > 0 ? `${left}일 뒤 자동 삭제` : '오늘 자동 삭제'} tone="caution" icon="schedule" />
        </View>
        <Text style={styles.sub}>서버로 보낸 가린 사진이에요. 가리기 전 원본은 남기지 않아요.</Text>
      </View>
      {photos.files.map((uri, i) => (
        <View key={uri} onLayout={(e) => { if (target && target > 1 && i + 1 === target) goTo(e.nativeEvent.layout.y); }}>
          <Page uri={uri} n={i + 1} total={photos.files.length} marked={i + 1 === target} boxes={i + 1 === target ? marks : []} />
        </View>
      ))}
    </ScrollView>
  );
}

function Page({ uri, n, total, marked, boxes }: { uri: string; n: number; total: number; marked: boolean; boxes: Box[] }) {
  const [ratio, setRatio] = useState(0.72);
  const [failed, setFailed] = useState(false);
  return (
    <View style={[styles.page, marked && styles.pageMarked]}>
      <View style={styles.pageTop}>
        <Text style={styles.pageLabel}>{n}장째 / {total}장</Text>
        {marked ? <Badge label="확인할 내용이 있는 장" tone="caution" icon="priority-high" /> : null}
      </View>
      {failed ? (
        <InfoBox tone="neutral" icon="broken-image" title="이 사진을 열지 못했어요" />
      ) : (
        // 사진 칸의 비율을 사진과 똑같이 맞춰서, 0~1 위치를 그대로 칸의 %로 쓸 수 있게 한다.
        <View style={[styles.frame, { aspectRatio: ratio }]}>
          <Image source={{ uri }} accessible
            accessibilityLabel={`가린 안내문 사진 ${n}장째${boxes.length ? `, 확인할 부분 ${boxes.length}곳 표시` : ''}`}
            onLoad={(e) => { const { width, height } = e.nativeEvent.source; if (width && height) setRatio(width / height); }}
            onError={() => setFailed(true)}
            style={styles.image} resizeMode="stretch" />
          {boxes.map(([l, t, r, b], k) => (
            <View key={k} pointerEvents="none" style={[styles.box, {
              left: `${l * 100}%`, top: `${t * 100}%`, width: `${(r - l) * 100}%`, height: `${(b - t) * 100}%`,
            }]} />
          ))}
        </View>
      )}
    </View>
  );
}

const styles = StyleSheet.create({
  root: { flex: 1, backgroundColor: colors.background },
  content: { padding: spacing.md, gap: spacing.md },
  empty: { flex: 1, padding: spacing.md, backgroundColor: colors.background },
  head: { gap: spacing.xs },
  title: { fontSize: typo.title.fontSize, lineHeight: typo.title.lineHeight, fontWeight: '700', color: colors.text },
  chips: { flexDirection: 'row', flexWrap: 'wrap', gap: spacing.xs },
  sub: { fontSize: typo.small.fontSize, lineHeight: typo.small.lineHeight, color: colors.textSub },
  page: { gap: spacing.xs, padding: spacing.sm, borderRadius: radius.card, backgroundColor: colors.card, ...shadow.card },
  pageMarked: { borderWidth: 2, borderColor: colors.caution },
  pageTop: { flexDirection: 'row', flexWrap: 'wrap', alignItems: 'center', justifyContent: 'space-between', gap: spacing.xs },
  pageLabel: { fontSize: typo.small.fontSize, lineHeight: typo.small.lineHeight, fontWeight: '700', color: colors.primary },
  frame: { width: '100%', borderRadius: radius.button, overflow: 'hidden', backgroundColor: colors.surface },
  image: { width: '100%', height: '100%' },
  // 글자를 가리지 않도록 테두리와 아주 옅은 칠만 한다
  box: { position: 'absolute', borderWidth: 3, borderRadius: 6, borderColor: colors.caution, backgroundColor: 'rgba(166, 27, 91, 0.08)' },
});
