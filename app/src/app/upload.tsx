import { router, useFocusEffect } from 'expo-router';
import { useCallback, useEffect, useRef, useState } from 'react';
import { ActivityIndicator, Alert, Image, Modal, Pressable, StyleSheet, View, useWindowDimensions } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { AppText as Text } from '../components/AppText';
import { Button } from '../components/Button';
import { BottomSheet, StatusHero } from '../components/Blocks';
import { Icon } from '../components/Icon';
import { Screen } from '../components/Screen';
import { deleteWorkingCopy } from '../features/redaction/fileCleanup';
import { cleanupFiles } from '../features/redaction/workFiles';
import { documentCapture, CaptureError } from '../features/documentCapture';
import { getImageSession, getSessionGeneration, MAX_PAGES, addImages, setPendingImage, useImageSession } from '../features/redaction/imageSession';
import { PageGroupCard } from '../features/redaction/PageGroupCard';
import { pickDocumentImage } from '../features/redaction/pickImage';
import { discardPendingImage, discardPage, sweepInactiveFiles } from '../features/redaction/sessionFiles';
import { colors, fontSize, lineHeight, radius, spacing } from '../theme';
export default function Upload() {
    const { pages } = useImageSession();
    const [preparing, setPreparing] = useState<'camera' | 'photo' | null>(null);
    const [previewId, setPreviewId] = useState<string | null>(null);
    const [choosing, setChoosing] = useState(false);
    const { height } = useWindowDimensions();
    const preview = pages.find(page => page.id === previewId);
    const busy = useRef(false);
    const mounted = useRef(true);
    const canAddMore = pages.length < MAX_PAGES;
    const reportCleanup = (count: number) => {
        if (count) Alert.alert('사진 정리 확인', '일부 임시 사진을 삭제하지 못했어요. 앱을 다시 열어 확인해 주세요.');
    };
    useEffect(() => {
        mounted.current = true;
        void Promise.all([sweepInactiveFiles(), documentCapture.checkAvailability()]).catch(() => reportCleanup(1));
        return () => { mounted.current = false; };
    }, []);
    useFocusEffect(useCallback(() => { void discardPendingImage().then(reportCleanup); }, []));
    const take = async (from: 'camera' | 'library') => {
        if (busy.current || getImageSession().pages.length >= MAX_PAGES) return;
        busy.current = true;
        const generation = getSessionGeneration();
        setPreparing(from === 'camera' ? 'camera' : 'photo');
        try {
            if (from === 'camera') {
                const result = await documentCapture.capture(MAX_PAGES - getImageSession().pages.length, () => {
                    if (mounted.current) setPreparing('photo');
                });
                reportCleanup(result.cleanupFailures);
                if (result.status === 'cancelled') return;
                if (!mounted.current || generation !== getSessionGeneration() || !addImages(result.pages)) {
                    reportCleanup(await cleanupFiles(result.pages.map(page => page.uri), deleteWorkingCopy));
                    return;
                }
                if (result.failedPages.length) {
                    Alert.alert('사진을 다시 추가해 주세요', `${result.failedPages.join(', ')}번째 사진을 준비하지 못했어요.${result.pages.length ? ' 나머지 사진은 보관했어요.' : ''}`);
                }
            } else {
                const image = await pickDocumentImage();
                if (!image) return;
                if (!mounted.current || generation !== getSessionGeneration()) { await deleteWorkingCopy(image.uri); return; }
                setPendingImage({ image });
                router.push('/review');
            }
        } catch (error) {
            if (mounted.current) Alert.alert('사진을 준비하지 못했어요', error instanceof Error ? error.message : '다시 시도해 주세요.');
            if (error instanceof CaptureError) reportCleanup(error.cleanupFailures);
        } finally {
            busy.current = false;
            if (mounted.current) setPreparing(null);
        }
    };
    const confirmRemove = (index: number) => {
        const page = pages[index];
        Alert.alert(`${index + 1}장째 사진을 뺄까요?`, undefined, [
            { text: '그대로 두기', style: 'cancel' },
            { text: '빼기', style: 'destructive', onPress: () => { void discardPage(page.id).then(reportCleanup); } },
        ]);
    };
    if (preparing)
        return (<Screen>
      <View style={styles.loading}>
        <StatusHero icon="document-scanner" shape="square" title={preparing === 'camera' ? '카메라를 열고 있어요' : '사진을 준비하고 있어요'} message="사진은 휴대폰 안에서만 처리해요."/>
        <ActivityIndicator size="large" color={colors.primary}/>
      </View>
    </Screen>);
    if (!pages.length)
        return (<Screen>
      <Text accessibilityRole="header" style={styles.guideTitle}>안내문 전체가 화면에{'\n'}들어오게 찍어 주세요</Text>
      {/* 화면 높이에 맞춰 안내 상자 높이를 줄여, 제목·버튼·안내문이 스크롤 없이 한 화면에 들어오게 한다. */}
      <View style={[styles.frame, { minHeight: Math.min(360, Math.max(220, height * 0.34)) }]} accessible accessibilityLabel="안내문 모서리를 초록 모서리 안에 맞춰 주세요">
        <View style={[styles.corner, styles.cornerTL]}/>
        <View style={[styles.corner, styles.cornerTR]}/>
        <View style={[styles.corner, styles.cornerBL]}/>
        <View style={[styles.corner, styles.cornerBR]}/>
        <View style={styles.frameIcon}><Icon name="description" size={44}/></View>
        <Text style={styles.frameText}>안내문 모서리를{'\n'}<Text style={styles.frameStrong}>초록 모서리 안</Text>에 맞춰 주세요</Text>
      </View>
      <View style={[styles.buttonGroup, { marginTop: 0 }]}>
        <Button label="촬영하기" icon="photo-camera" size="large" onPress={() => void take('camera')}/>
        <Button label="앨범에서 선택하기" icon="photo-library" size="large" variant="secondary" onPress={() => void take('library')}/>
      </View>
      <View style={styles.hintGroup}>
        <Text style={styles.hint}>여러 장을 이어서 찍을 수 있어요.</Text>
        <Text style={styles.hint}>가리기 전 사진은 휴대폰 안에만 있어요.</Text>
      </View>
    </Screen>);
    return (<Screen footer={<Button label={`개인정보 가리기 (${pages.length}장)`} icon="shield" size="large" onPress={() => router.push('/redact')}/>}>
      <View style={styles.countRow}>
        <Text style={styles.countNumber}>{pages.length}</Text>
        <Text style={styles.countUnit}>장 준비됐어요</Text>
      </View>

      <View style={styles.thumbs}>
        {pages.map((page, index) => (<View key={page.id} style={styles.thumbGroup}>
          <Pressable accessibilityRole="button" accessibilityLabel={`${index + 1}장째 사진 크게 보기`} onPress={() => setPreviewId(page.id)} style={styles.thumb}>
            <Image source={{ uri: page.source.uri }} style={styles.thumbImage} resizeMode="cover"/>
            <View style={styles.thumbBadge}><Text style={styles.thumbBadgeText}>{index + 1}</Text></View>
          </Pressable>
          <Pressable accessibilityRole="button" accessibilityLabel={`${index + 1}장째 사진 빼기`} onPress={() => confirmRemove(index)} style={styles.linkButton}>
            <Text style={styles.linkText}>사진 빼기</Text>
          </Pressable>
        </View>))}
        {canAddMore ? (<Pressable accessibilityRole="button" accessibilityLabel="사진 더 추가하기" accessibilityHint="촬영하거나 앨범에서 고르는 선택창이 열려요" onPress={() => setChoosing(true)} style={[styles.thumb, styles.addThumb]}>
            <Icon name="add" size={40} color={colors.textSub}/>
          </Pressable>) : null}
      </View>

      <PageGroupCard pages={pages} />

      {!canAddMore ? <Text style={styles.limit}>한 번에 {MAX_PAGES}장까지 정리할 수 있어요.</Text> : null}

      <View style={styles.buttonGroup}>
        {canAddMore ? <Button label="사진 더 찍기" icon="photo-camera" size="large" variant="secondary" onPress={() => void take('camera')}/> : null}
        {canAddMore ? <Button label="앨범에서 더 고르기" icon="photo-library" variant="secondary" onPress={() => void take('library')}/> : null}
      </View>
      <Text style={styles.hint}>사진을 누르면 크게 볼 수 있어요. 모두 준비됐으면 아래의 개인정보 가리기를 눌러 주세요.</Text>
      <BottomSheet visible={choosing} onClose={() => setChoosing(false)} icon="add-a-photo" title="사진을 어떻게 추가할까요?">
        <Button label="촬영하기" icon="photo-camera" size="large" onPress={() => { setChoosing(false); void take('camera'); }}/>
        <Button label="앨범에서 선택하기" icon="photo-library" size="large" variant="secondary" onPress={() => { setChoosing(false); void take('library'); }}/>
        <Button label="취소" variant="link" onPress={() => setChoosing(false)}/>
      </BottomSheet>
      {preview ? <Modal visible animationType="slide" onRequestClose={() => setPreviewId(null)}>
        <SafeAreaView style={{ flex: 1, backgroundColor: colors.background }}>
          <Screen footer={<Button label="사진 확인 완료" onPress={() => setPreviewId(null)} />}>
            <Text accessibilityRole="header" style={styles.title}>{pages.indexOf(preview) + 1}장째 사진</Text>
            <Image source={{ uri: preview.source.uri }} resizeMode="contain" style={{ width: '100%', height: height * 0.65 }} />
          </Screen>
        </SafeAreaView>
      </Modal> : null}
    </Screen>);
}
const styles = StyleSheet.create({
    guideTitle: { color: colors.text, fontSize: 26, lineHeight: 36, fontWeight: '800', textAlign: 'center', paddingTop: spacing.md },
    frame: { minHeight: 360, borderRadius: 24, borderWidth: 1, borderColor: colors.border, backgroundColor: colors.card, alignItems: 'center', justifyContent: 'center', gap: spacing.md, padding: spacing.lg },
    corner: { position: 'absolute', width: 44, height: 44, borderColor: colors.brand },
    cornerTL: { top: 24, left: 24, borderTopWidth: 5, borderLeftWidth: 5, borderTopLeftRadius: 10 },
    cornerTR: { top: 24, right: 24, borderTopWidth: 5, borderRightWidth: 5, borderTopRightRadius: 10 },
    cornerBL: { bottom: 24, left: 24, borderBottomWidth: 5, borderLeftWidth: 5, borderBottomLeftRadius: 10 },
    cornerBR: { bottom: 24, right: 24, borderBottomWidth: 5, borderRightWidth: 5, borderBottomRightRadius: 10 },
    frameIcon: { width: 88, height: 88, borderRadius: 20, backgroundColor: colors.primarySoft, alignItems: 'center', justifyContent: 'center' },
    frameText: { color: colors.text, fontSize: fontSize.bodyLarge, lineHeight: 28, fontWeight: '700', textAlign: 'center' },
    // 안쪽 글자는 부모의 굵기를 물려받지 않아(앱 글꼴이 굵기별로 나뉘어 있음) 굵기를 직접 지정해야 다른 글자와 같아진다.
    frameStrong: { color: colors.success, fontWeight: '700' },
    title: { color: colors.text, fontSize: 28, lineHeight: 38, fontWeight: '800' },
    buttonGroup: { gap: spacing.sm, marginTop: spacing.md },
    securityText: { color: colors.textSub, fontSize: fontSize.caption, lineHeight: 20 },
    loading: { minHeight: 520, alignItems: 'center', justifyContent: 'center', gap: spacing.md },
    loadingTitle: { color: colors.text, fontSize: fontSize.title, fontWeight: '800', textAlign: 'center' },
    countRow: { flexDirection: 'row', alignItems: 'baseline', justifyContent: 'center', gap: 4, paddingTop: spacing.md },
    countNumber: { color: colors.primary, fontSize: 56, lineHeight: 64, fontWeight: '800' },
    countUnit: { color: colors.text, fontSize: fontSize.title, fontWeight: '700' },
    thumbs: { flexDirection: 'row', flexWrap: 'wrap', justifyContent: 'center', columnGap: spacing.sm, rowGap: spacing.lg, paddingBottom: spacing.sm },
    thumbGroup: { width: 96, gap: spacing.sm },
    thumb: {
        width: 96,
        height: 128,
        borderRadius: 18,
        borderWidth: 1.5,
        borderColor: colors.border,
        backgroundColor: colors.card,
    },
    thumbImage: { width: '100%', height: '100%', borderRadius: 16 },
    thumbBadge: {
        position: 'absolute',
        bottom: -10,
        alignSelf: 'center',
        width: 34,
        height: 34,
        borderRadius: 17,
        borderWidth: 2,
        borderColor: colors.card,
        backgroundColor: colors.primary,
        alignItems: 'center',
        justifyContent: 'center',
    },
    thumbBadgeText: { color: colors.onPrimary, fontSize: fontSize.caption, fontWeight: '800' },
    addThumb: { borderStyle: 'dashed', borderWidth: 2, borderColor: colors.textSub, alignItems: 'center', justifyContent: 'center' },
    addText: { color: colors.textSub, fontSize: 32, fontWeight: '600' },
    question: { color: colors.text, fontSize: 24, lineHeight: 34, fontWeight: '800', textAlign: 'center', marginTop: spacing.md },
    limit: { color: colors.textSub, fontSize: fontSize.body, textAlign: 'center' },
    linkButton: { minHeight: 48, alignItems: 'center', justifyContent: 'center' },
    linkText: { color: colors.primary, fontSize: fontSize.body, fontWeight: '700' },
    hintGroup: { gap: 2 },
    hint: { color: colors.textSub, fontSize: fontSize.caption, lineHeight: 22, textAlign: 'center' },
});
