import { router, useFocusEffect } from 'expo-router';
import { type ComponentRef, useCallback, useEffect, useRef, useState } from 'react';
import { ActivityIndicator, Alert, Image, PixelRatio, Platform, Pressable, StyleSheet, Text, View, useWindowDimensions } from 'react-native';
import { captureRef } from 'react-native-view-shot';
import { Button } from '../components/Button';
import { Screen } from '../components/Screen';
import { MaskLayer } from '../features/redaction/MaskLayer';
import { getImageSession, setPageOcr, setPagePreview, setSessionNotice, useImageSession, type CapturedPage, } from '../features/redaction/imageSession';
import { getNativeOcrAvailability, recognizeKoreanText } from '../features/redaction/localOcr';
import { detectPrivacyMasksBatch } from '../features/redaction/piiDetector';
import { outputSize } from '../features/redaction/redactImage';
import { discardPreviews } from '../features/redaction/sessionFiles';
import { colors, fontSize, minTouchSize, radius, spacing } from '../theme';
function foundKinds(pages: CapturedPage[]) {
    const kinds = pages.flatMap((page) => page.masks.flatMap((mask) => (mask.kind !== 'stroke' && mask.source === 'automatic' && mask.reason ? [mask.reason.split(':')[0]] : [])));
    return [...new Set(kinds)];
}
export default function Redact() {
    const session = useImageSession();
    const { pages } = session;
    const { width: windowWidth } = useWindowDimensions();
    const pageRefs = useRef(new Map<string, ComponentRef<typeof View>>());
    const [reading, setReading] = useState<{
        done: number;
        total: number;
    } | null>(() => {
        const unread = pages.filter((page) => page.ocrLines === null).length;
        return unread ? { done: 0, total: unread } : null;
    });
    const [blacking, setBlacking] = useState(false);
    const readingRef = useRef(false);
    useEffect(() => {
        if (!getImageSession().pages.length)
            router.back();
    }, []);
    useEffect(() => {
        const unread = pages.filter((page) => page.ocrLines === null);
        if (!unread.length || readingRef.current)
            return;
        readingRef.current = true;
        void (async () => {
            const availability = getNativeOcrAvailability();
            const linesById = new Map<string, NonNullable<CapturedPage['ocrLines']>>();
            let failed = 0;
            setReading({ done: 0, total: unread.length });
            for (const [index, page] of unread.entries()) {
                if (availability.available) {
                    try {
                        linesById.set(page.id, await recognizeKoreanText(page.source.uri, page.source.width, page.source.height));
                    }
                    catch {
                        failed += 1;
                        linesById.set(page.id, []);
                    }
                }
                else {
                    linesById.set(page.id, []);
                }
                setReading({ done: index + 1, total: unread.length });
            }
            const latest = getImageSession().pages;
            const batch = latest.map((page) => ({
                lines: linesById.get(page.id) ?? page.ocrLines ?? [],
                width: page.source.width,
                height: page.source.height,
            }));
            const detected = detectPrivacyMasksBatch(batch);
            latest.forEach((page, index) => {
                if (linesById.has(page.id))
                    setPageOcr(page.id, linesById.get(page.id)!, detected[index]);
            });
            if (!availability.available) {
                setSessionNotice(availability.reason === 'expo-go'
                    ? 'Expo Go에서는 자동으로 찾지 못해요. 가릴 곳을 직접 골라 주세요. (개발 빌드에서는 자동으로 찾아요)'
                    : '웹에서는 자동으로 찾지 못해요. 가릴 곳을 직접 골라 주세요.');
            }
            else if (failed) {
                setSessionNotice(`${failed}장은 글씨를 읽지 못했어요. 그 장은 가릴 곳을 직접 골라 주세요.`);
            }
            else {
                setSessionNotice(null);
            }
            readingRef.current = false;
            setReading(null);
        })();
    }, [pages]);
    useFocusEffect(useCallback(() => { void discardPreviews(); }, []));
    const blackOut = async () => {
        setBlacking(true);
        try {
            await new Promise<void>((resolve) => requestAnimationFrame(() => requestAnimationFrame(() => resolve())));
            for (const page of getImageSession().pages) {
                const target = pageRefs.current.get(page.id);
                if (!target)
                    throw new Error('가림 이미지를 캡처할 화면을 찾지 못했어요.');
                const size = outputSize(page.source);
                const scale = Platform.OS === 'ios' ? PixelRatio.get() : 1;
                const uri = await captureRef(target, {
                    format: 'jpg',
                    result: 'tmpfile',
                    quality: 0.9,
                    width: size.width / scale,
                    height: size.height / scale,
                });
                setPagePreview(page.id, uri);
            }
        }
        catch (error) {
            console.warn('[검게 가리기] 이미지 만들기 실패', error);
            await discardPreviews();
            setBlacking(false);
            Alert.alert('가리지 못했어요', __DEV__ ? String(error) : '잠시 후 다시 눌러 주세요.');
            return;
        }
        setBlacking(false);
        router.push('/redact-complete');
    };
    if (reading)
        return (<View style={styles.fill}>
      <View style={styles.overlay}>
        <ActivityIndicator size="large" color={colors.primary}/>
        <Text style={styles.loadingTitle}>이름과 번호를 찾고 있어요</Text>
        <Text style={styles.description}>
          {reading ? `${reading.total}장 중 ${reading.done}장 읽음 · ` : ''}휴대폰 안에서만 처리해요
        </Text>
      </View>
    </View>);
    const kinds = foundKinds(pages);
    const autoCount = pages.reduce((sum, page) => sum + page.masks.filter((mask) => mask.kind !== 'stroke' && mask.source === 'automatic').length, 0);
    const cardWidth = windowWidth - spacing.md * 2 - spacing.sm * 2;
    return (<View style={styles.fill}>
    <Screen scrollEnabled={!blacking}>
      <Text style={styles.title}>이름과 번호를{'\n'}가릴게요</Text>
      <Text style={styles.description}>병원 밖으로 이름이 나가지 않게{'\n'}노란 칸을 검게 가려서 보내요.</Text>

      <View style={styles.summary}>
        <Text style={styles.summaryText}>
          {autoCount
            ? `${pages.length}장에서 ${autoCount}곳을 찾았어요\n(${kinds.slice(0, 4).join(', ')})`
            : '자동으로 찾은 곳이 없어요.\n가릴 곳이 있으면 직접 골라 주세요.'}
        </Text>
      </View>
      {session.notice ? <View style={styles.notice}><Text style={styles.noticeText}>{session.notice}</Text></View> : null}

      {pages.map((page, index) => {
            const height = cardWidth * (page.source.height / page.source.width);
            return (<View key={page.id} style={styles.pageCard}>
            <Text style={styles.pageLabel}>{index + 1}장 / {pages.length}장</Text>
            <View ref={(node) => {
                    if (node)
                        pageRefs.current.set(page.id, node);
                    else
                        pageRefs.current.delete(page.id);
                }} collapsable={false} style={{ width: cardWidth, height }}>
              <Image source={{ uri: page.source.uri }} style={StyleSheet.absoluteFill} resizeMode="stretch"/>
              <MaskLayer masks={page.masks} width={cardWidth} height={height} variant={blacking ? 'black' : 'highlight'}/>
            </View>
            <Pressable accessibilityRole="button" onPress={() => router.push({ pathname: '/redact-edit', params: { pageId: page.id } })} style={styles.moreButton}>
              <Text style={styles.moreText}>＋ 이 장에서 가릴 곳 더 고르기</Text>
            </Pressable>
          </View>);
        })}

      <Text style={styles.hint}>손글씨, 바코드·QR은 자동으로 못 찾을 수 있어요.</Text>
      <Button label="검게 가리기" onPress={() => void blackOut()}/>
    </Screen>
    {blacking ? (<View style={styles.overlay}>
        <ActivityIndicator size="large" color={colors.primary}/>
        <Text style={styles.loadingTitle}>검게 가리고 있어요</Text>
        <Text style={styles.description}>수정한 가림을 이미지에 합치고 있어요</Text>
      </View>) : null}
    </View>);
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
    loadingTitle: { color: colors.text, fontSize: fontSize.title, fontWeight: '800', textAlign: 'center' },
    title: { color: colors.text, fontSize: 28, lineHeight: 38, fontWeight: '800' },
    description: { color: colors.textSub, fontSize: fontSize.body, lineHeight: 24, textAlign: 'left' },
    summary: { backgroundColor: '#FFF8D6', borderRadius: radius.card, padding: spacing.md, borderWidth: 1, borderColor: '#F2D46B' },
    summaryText: { color: colors.text, fontSize: fontSize.body, lineHeight: 24, fontWeight: '700' },
    notice: { backgroundColor: colors.cautionBg, borderRadius: radius.card, padding: spacing.md },
    noticeText: { color: colors.caution, fontSize: fontSize.caption, lineHeight: 20 },
    pageCard: { backgroundColor: colors.card, borderRadius: radius.card, padding: spacing.sm, gap: spacing.sm },
    pageLabel: { color: colors.text, fontSize: fontSize.body, fontWeight: '800' },
    moreButton: {
        minHeight: minTouchSize,
        borderRadius: radius.button,
        borderWidth: 1,
        borderColor: colors.border,
        alignItems: 'center',
        justifyContent: 'center',
    },
    moreText: { color: colors.primary, fontSize: fontSize.body, fontWeight: '700' },
    hint: { color: colors.textSub, fontSize: fontSize.caption, textAlign: 'center' },
});
