import { router, Stack, useFocusEffect } from 'expo-router';
import { type ComponentRef, useCallback, useEffect, useLayoutEffect, useRef, useState } from 'react';
import { ActivityIndicator, Alert, BackHandler, Image, PixelRatio, Platform, StyleSheet, View, useWindowDimensions } from 'react-native';
import { AppText as Text } from '../components/AppText';
import { captureRef, releaseCapture } from 'react-native-view-shot';
import { Badge } from '../components/Badge';
import { StatusHero } from '../components/Blocks';
import { Button } from '../components/Button';
import { Icon } from '../components/Icon';
import { Screen } from '../components/Screen';
import { MaskLayer } from '../features/redaction/MaskLayer';
import { canFinalizePages, getImageSession, retryPageOcr, retryPageBarcodes, isPageProcessing, needsManualReview,
  setPagePreview, useImageSession, type CapturedPage } from '../features/redaction/imageSession';
import { deleteWorkingCopy, saveRedactedPreview } from '../features/redaction/fileCleanup';
import { processPendingPages } from '../features/redaction/processOcr';
import { outputSize } from '../features/redaction/redactImage';
import { discardPreviews } from '../features/redaction/sessionFiles';
import { colors, contentMaxWidth, fontSize, minTouchSize, radius, spacing } from '../theme';

function foundKinds(pages: CapturedPage[]) {
  return [...new Set(pages.flatMap(page => page.masks.flatMap(mask =>
    mask.kind !== 'stroke' && mask.source === 'automatic' && mask.reason ? [mask.reason.split(':')[0]] : [])))];
}
function ocrMessage(page: CapturedPage) {
  if (page.manualReviewConfirmed) return '직접 확인한 사진이에요.';
  if (page.ocrStatus === 'empty') return '글씨를 찾지 못했어요. 가릴 곳이 없는지 직접 확인해 주세요.';
  if (page.ocrStatus !== 'failed') return null;
  if (page.ocrError === 'language') return '한국어 인식을 사용할 수 없어요. 가릴 곳을 직접 확인해 주세요.';
  if (page.ocrError === 'module') return '이 실행 환경에서는 자동 인식을 사용할 수 없어요. 가릴 곳을 직접 확인해 주세요.';
  return '글씨를 읽지 못했어요. 다시 읽거나 가릴 곳을 직접 확인해 주세요.';
}
function barcodeMessage(page: CapturedPage) {
  if (page.manualReviewConfirmed || page.barcodeStatus !== 'failed') return null;
  return 'QR코드·바코드를 자동으로 확인하지 못했어요. 다시 찾거나 사진에서 직접 가려 주세요.';
}

// Cached iOS images can emit onLoadStart after onLoad.
function CaptureSourceImage({ pageId, uri, onReadyChange }: {
  pageId: string;
  uri: string;
  onReadyChange: (pageId: string, uri: string, ready: boolean) => void;
}) {
  const ready = useRef(false);
  useLayoutEffect(() => {
    onReadyChange(pageId, uri, ready.current);
    return () => onReadyChange(pageId, uri, false);
  }, [pageId, uri, onReadyChange]);
  return <Image source={{ uri }} style={StyleSheet.absoluteFill} resizeMode="stretch"
    onLoad={() => {
      ready.current = true;
      onReadyChange(pageId, uri, true);
    }}
    onError={() => {
      ready.current = false;
      onReadyChange(pageId, uri, false);
      Alert.alert('사진을 열지 못했어요', '이전 화면에서 사진을 다시 추가해 주세요.');
    }}/>;
}

export default function Redact() {
  const { pages, notice } = useImageSession();
  const { width: windowWidth } = useWindowDimensions();
  const pageRefs = useRef(new Map<string, ComponentRef<typeof View>>());
  const loaded = useRef(new Map<string, string>());
  const [, setImageVersion] = useState(0);
  const setImageReady = useCallback((pageId: string, uri: string, ready: boolean) => {
    const wasReady = loaded.current.get(pageId) === uri;
    if (ready === wasReady) return;
    if (ready) loaded.current.set(pageId, uri);
    else loaded.current.delete(pageId);
    setImageVersion(value => value + 1);
  }, []);
  const [blacking, setBlacking] = useState(false);
  const busy = useRef(false);
  const renderedBlackMasks = useRef<(() => void) | null>(null);
  useLayoutEffect(() => {
    if (blacking) renderedBlackMasks.current?.();
  }, [blacking]);
  const mounted = useRef(true);
  const reading = pages.some(isPageProcessing);
  useEffect(() => {
    mounted.current = true;
    if (!getImageSession().pages.length) router.back();
    return () => { mounted.current = false; renderedBlackMasks.current?.(); };
  }, []);
  useEffect(() => {
    if (pages.some(page => page.ocrStatus === 'pending' || page.barcodeStatus === 'pending')) void processPendingPages();
  }, [pages]);
  useEffect(() => {
    if (!blacking) return;
    const subscription = BackHandler.addEventListener('hardwareBackPress', () => true);
    return () => subscription.remove();
  }, [blacking]);
  useFocusEffect(useCallback(() => {
    void discardPreviews().then(count => {
      if (count) Alert.alert('사진 정리 확인', '이전 가림 사진 일부를 삭제하지 못했어요.');
    });
  }, []));

  const blackOut = async () => {
    const snapshot = getImageSession().pages;
    if (busy.current || !canFinalizePages(snapshot) || !snapshot.every(page => loaded.current.get(page.id) === page.source.uri)) return;
    busy.current = true;
    const masksCommitted = new Promise<void>(resolve => { renderedBlackMasks.current = resolve; });
    setBlacking(true);
    try {
      await masksCommitted;
      await new Promise<void>(resolve => requestAnimationFrame(() => requestAnimationFrame(() => resolve())));
      for (const page of snapshot) {
        if (!mounted.current) throw new Error('화면이 닫혔어요.');
        const target = pageRefs.current.get(page.id);
        if (!target) throw new Error('사진을 표시하지 못했어요.');
        const size = outputSize(page.source);
        const scale = Platform.OS === 'ios' ? PixelRatio.get() : 1;
        let capture: string | null = null;
        let preview: string | null = null;
        try {
          capture = await captureRef(target, { format: 'jpg', result: 'tmpfile', quality: 0.9,
            width: size.width / scale, height: size.height / scale });
          preview = await saveRedactedPreview(capture);
          if (!mounted.current || !setPagePreview(page.id, preview, page.maskRevision)) {
            throw new Error('사진이 변경됐어요. 다시 확인해 주세요.');
          }
          preview = null;
        } finally {
          if (capture) releaseCapture(capture);
          if (preview) await deleteWorkingCopy(preview);
        }
      }
      if (mounted.current) router.push('/redact-complete');
    } catch {
      const remaining = await discardPreviews();
      if (mounted.current) Alert.alert('가리지 못했어요', remaining
        ? '임시 사진 일부도 정리하지 못했어요. 앱을 다시 열어 확인해 주세요.' : '사진을 다시 확인한 뒤 눌러 주세요.');
    } finally {
      renderedBlackMasks.current = null;
      busy.current = false;
      if (mounted.current) setBlacking(false);
    }
  };
  if (reading) return <View style={styles.fill}><View style={styles.overlay}>
    <Badge label="안심 자동 가림 중" icon="security" tone="primary"/>
    <StatusHero icon="verified-user" shape="square" title="가릴 정보를 찾고 있어요"
      message={'주민등록번호, 이름, 바코드를\n찾아서 가릴게요'}/>
    <ActivityIndicator size="large" color={colors.primary}/>
    <Text style={styles.description}>{pages.filter(page => !isPageProcessing(page)).length}/{pages.length}장 확인 중</Text>
    <View style={styles.safeCard}>
      <Icon name="verified-user" size={24}/>
      <View style={{ flex: 1 }}>
        <Text style={styles.safeTitle}>안심하고 이용하세요</Text>
        <Text style={styles.description}>휴대폰 안에서 처리해요. 가리기 전 사진은 밖으로 나가지 않아요.</Text>
      </View>
    </View>
  </View></View>;
  const kinds = foundKinds(pages);
  const autoCount = pages.reduce((sum, page) => sum + page.masks.filter(mask => mask.kind !== 'stroke' && mask.source === 'automatic').length, 0);
  const cardWidth = Math.min(windowWidth, contentMaxWidth) - spacing.md * 2 - spacing.sm * 2;
  const imagesReady = pages.every(page => loaded.current.get(page.id) === page.source.uri);
  return <View style={styles.fill}>
    <Stack.Screen options={{ gestureEnabled: !blacking, headerBackVisible: !blacking }}/>
    <Screen scrollEnabled={!blacking}>
      <Text style={styles.title}>개인정보와 코드를{'\n'}가릴게요</Text>
      <Text style={styles.description}>분홍 점선 안에 가릴 정보가 들어갔는지 확인해 주세요.{'\n'}빠진 곳은 직접 가릴 수 있어요.</Text>
      <View style={styles.summary}>
        <View style={styles.summaryIcon}><Icon name="visibility" size={28} color={colors.caution}/></View>
        <View style={{ flex: 1 }}>
          <Text style={styles.summaryText}>{autoCount ? `${pages.length}장에서 ${autoCount}곳을 찾았어요` : '자동으로 찾은 곳이 없어요'}</Text>
          <Text style={styles.summarySub}>{autoCount ? `(${kinds.slice(0, 4).join(' · ')})` : '사진을 직접 확인해 주세요.'}</Text>
        </View>
      </View>
      {notice ? <View style={styles.notice}><Text style={styles.noticeText}>{notice}</Text></View> : null}
      {pages.map((page, index) => {
        const height = cardWidth * page.source.height / page.source.width;
        const message = ocrMessage(page);
        return <View key={page.id} style={styles.pageCard}>
          <View style={styles.pageHead}>
            <Text style={styles.pageLabel}>{index + 1}장 / {pages.length}장</Text>
            {!message && !barcodeMessage(page) ? <Badge label={page.manualReviewConfirmed ? '직접 확인 완료' : '자동 감지 완료'} icon="verified" tone="success"/> : null}
          </View>
          <View ref={node => { if (node) pageRefs.current.set(page.id, node); else pageRefs.current.delete(page.id); }}
            collapsable={false} style={{ width: cardWidth, height }}>
            <CaptureSourceImage key={`${page.id}:${page.source.uri}`} pageId={page.id}
              uri={page.source.uri} onReadyChange={setImageReady}/>
            <MaskLayer masks={page.masks} width={cardWidth} height={height} variant={blacking ? 'black' : 'highlight'}/>
          </View>
          <View style={styles.checkHint}>
            <Icon name="touch-app" size={22} color={colors.brand}/>
            <Text style={styles.checkHintText}>가려진 위치가 맞는지 확인해 주세요</Text>
          </View>
          {message ? <Text style={styles.noticeText}>{message}</Text> : null}
          {barcodeMessage(page) ? <Text style={styles.noticeText}>{barcodeMessage(page)}</Text> : null}
          {['failed', 'empty'].includes(page.ocrStatus) ? <Button label="글씨 다시 읽기" variant="secondary" disabled={blacking} onPress={() => retryPageOcr(page.id)}/> : null}
          {page.barcodeStatus === 'failed' ? <Button label="QR·바코드 다시 찾기" variant="secondary" disabled={blacking} onPress={() => retryPageBarcodes(page.id)}/> : null}
          <Button label={needsManualReview(page) ? '직접 확인하고 가리기' : pages.length > 1 ? '이 장에서 가릴 곳 더 고르기' : '이 사진에서 가릴 곳 더 고르기'}
            icon="add-box" variant="secondary" disabled={blacking}
            onPress={() => router.push({ pathname: '/redact-edit', params: { pageId: page.id } })}/>
        </View>;
      })}
      <Text style={styles.hint}>QR·바코드는 내용과 관계없이 가려요.{'\n'}빠진 개인정보나 코드는 직접 가려 주세요.</Text>
      <Button label="검게 가리기" icon="shield" size="large" disabled={blacking || !imagesReady || !canFinalizePages(pages)} onPress={() => void blackOut()}/>
    </Screen>
    {blacking ? <View style={styles.overlay}>
      <ActivityIndicator size="large" color={colors.primary}/>
      <StatusHero icon="shield" shape="square" title="검게 가리고 있어요"/>
      <Text style={styles.description}>가린 사진을 만들고 있어요</Text>
    </View> : null}
  </View>;
}
const styles = StyleSheet.create({
    fill: { flex: 1, backgroundColor: colors.background },
    overlay: {
        position: 'absolute',
        left: 0,
        right: 0,
        top: 0,
        bottom: 0,
        backgroundColor: colors.background,
        alignItems: 'center',
        justifyContent: 'center',
        gap: spacing.md,
        padding: spacing.lg,
    },
    title: { color: colors.text, fontSize: 26, lineHeight: 36, fontWeight: '800' },
    description: { color: colors.textSub, fontSize: fontSize.body, lineHeight: 24, textAlign: 'left' },
    summary: { flexDirection: 'row', alignItems: 'center', gap: spacing.sm, backgroundColor: colors.cautionBg, borderRadius: 20, padding: spacing.md, borderWidth: 1, borderColor: colors.cautionBorder },
    summaryIcon: { width: 52, height: 52, borderRadius: 26, backgroundColor: colors.card, alignItems: 'center', justifyContent: 'center' },
    summaryText: { color: colors.text, fontSize: fontSize.heading, lineHeight: 28, fontWeight: '800' },
    summarySub: { color: colors.caution, fontSize: fontSize.body, lineHeight: 26, fontWeight: '700' },
    pageHead: { flexDirection: 'row', flexWrap: 'wrap', alignItems: 'center', justifyContent: 'space-between', gap: spacing.xs, paddingHorizontal: 4 },
    checkHint: { flexDirection: 'row', alignItems: 'center', justifyContent: 'center', gap: 6 },
    checkHintText: { color: colors.textSub, fontSize: fontSize.caption, lineHeight: 22 },
    safeCard: { flexDirection: 'row', alignItems: 'flex-start', gap: spacing.sm, alignSelf: 'stretch', padding: spacing.md, borderRadius: radius.card, backgroundColor: colors.card },
    safeTitle: { color: colors.text, fontSize: fontSize.body, fontWeight: '800' },
    notice: { backgroundColor: colors.cautionBg, borderRadius: radius.card, padding: spacing.md },
    noticeText: { color: colors.caution, fontSize: fontSize.caption, lineHeight: 20 },
    pageCard: { backgroundColor: colors.card, borderRadius: 20, padding: spacing.sm, paddingTop: spacing.md, gap: spacing.sm },
    pageLabel: { color: colors.text, fontSize: fontSize.body, fontWeight: '800' },
    hint: { color: colors.textSub, fontSize: fontSize.caption, textAlign: 'center' },
});
