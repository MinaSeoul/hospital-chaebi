import { router, useFocusEffect } from 'expo-router';
import { useCallback, useEffect, useRef, useState } from 'react';
import { ActivityIndicator, Alert, Image, Modal, Pressable, StyleSheet, View, useWindowDimensions } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { AppText as Text } from '../components/AppText';
import { Button } from '../components/Button';
import { StatusHero } from '../components/Blocks';
import { Icon } from '../components/Icon';
import { Screen } from '../components/Screen';
import { deleteWorkingCopy } from '../features/redaction/fileCleanup';
import { cleanupFiles } from '../features/redaction/workFiles';
import { documentCapture, CaptureError } from '../features/documentCapture';
import { setContinuation, documentPageGroups, getImageSession, getSessionGeneration, MAX_PAGES, addImages, setPendingImage, useImageSession } from '../features/redaction/imageSession';
import { pickDocumentImage } from '../features/redaction/pickImage';
import { discardPendingImage, discardPage, sweepInactiveFiles } from '../features/redaction/sessionFiles';
import { colors, fontSize, lineHeight, radius, spacing } from '../theme';
export default function Upload() {
    const { pages } = useImageSession();
    const [preparing, setPreparing] = useState<'camera' | 'photo' | null>(null);
    const [previewId, setPreviewId] = useState<string | null>(null);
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
      <View style={styles.frame} accessible accessibilityLabel="안내문 모서리를 초록 모서리 안에 맞춰 주세요">
        <View style={[styles.corner, styles.cornerTL]}/>
        <View style={[styles.corner, styles.cornerTR]}/>
        <View style={[styles.corner, styles.cornerBL]}/>
        <View style={[styles.corner, styles.cornerBR]}/>
        <View style={styles.frameIcon}><Icon name="description" size={44}/></View>
        <Text style={styles.frameText}>안내문 모서리를{'\n'}<Text style={styles.frameStrong}>초록 모서리 안</Text>에 맞춰 주세요</Text>
      </View>
      <View style={styles.buttonGroup}>
        <Button label="촬영하기" icon="photo-camera" size="large" onPress={() => void take('camera')}/>
        <Button label="앨범에서 선택하기" icon="photo-library" size="large" variant="secondary" onPress={() => void take('library')}/>
      </View>
      <Text style={styles.hint}>여러 장을 이어서 찍을 수 있어요. 가리기 전 사진은 휴대폰 밖으로 나가지 않아요.</Text>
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
        {canAddMore ? (<Pressable accessibilityRole="button" accessibilityLabel="한 장 더 찍기" onPress={() => void take('camera')} style={[styles.thumb, styles.addThumb]}>
            <Icon name="add" size={40} color={colors.textSub}/>
          </Pressable>) : null}
      </View>

      {pages.length > 1 && <View style={styles.securityCard}>
        <View style={styles.groupHead}>
          <Icon name="collections-bookmark" size={24}/>
          <Text style={styles.securityTitle}>같은 안내문의 다음 장인가요?</Text>
        </View>
        <Text style={styles.description}>앞 사진에 이어지는 장이면 눌러서 묶어 주세요.</Text>
        {pages.slice(1).map((page, i) => (
          <Pressable key={page.id} accessibilityRole="checkbox"
            accessibilityState={{ checked: !!page.continuesPrevious }}
            onPress={() => setContinuation(page.id, !page.continuesPrevious)}
            style={styles.groupOption}>
            <Image source={{ uri: page.source.uri }} style={styles.mini} />
            <Text style={[styles.description, { flex: 1 }]}>{i + 2}장째 · {page.continuesPrevious ? '앞 장과 같은 안내문' : '별도 안내문'}</Text>
            <Icon name={page.continuesPrevious ? 'check-box' : 'check-box-outline-blank'} size={30}/>
          </Pressable>
        ))}
        <Text accessibilityLiveRegion="polite" style={styles.description}>
          {documentPageGroups(pages).map((group, i) => `안내문 ${i + 1} · 사진 ${group.map(index => index + 1).join(', ')}번`).join('\n')}
        </Text>
      </View>}

      {!canAddMore ? <Text style={styles.limit}>한 번에 {MAX_PAGES}장까지 정리할 수 있어요.</Text> : null}

      <View style={styles.buttonGroup}>
        {canAddMore ? <Button label="사진 더 찍기" icon="photo-camera" size="large" variant="secondary" onPress={() => void take('camera')}/> : null}
        {canAddMore ? <Button label="앨범에서 더 고르기" icon="photo-library" variant="secondary" onPress={() => void take('library')}/> : null}
      </View>
      <Text style={styles.hint}>사진을 누르면 크게 볼 수 있어요. 모두 준비됐으면 아래의 개인정보 가리기를 눌러 주세요.</Text>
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
    groupOption: { minHeight: 64, padding: 8, backgroundColor: colors.card, borderRadius: 12, flexDirection: 'row', alignItems: 'center', gap: 12 },
    mini: { width: 40, height: 50 },
    groupHead: { flexDirection: 'row', alignItems: 'center', gap: spacing.xs },
    guideTitle: { color: colors.text, fontSize: 26, lineHeight: 36, fontWeight: '800', textAlign: 'center', paddingTop: spacing.md },
    frame: { minHeight: 360, borderRadius: 24, borderWidth: 1, borderColor: colors.border, backgroundColor: colors.card, alignItems: 'center', justifyContent: 'center', gap: spacing.md, padding: spacing.xl },
    corner: { position: 'absolute', width: 44, height: 44, borderColor: colors.brand },
    cornerTL: { top: 32, left: 32, borderTopWidth: 5, borderLeftWidth: 5, borderTopLeftRadius: 10 },
    cornerTR: { top: 32, right: 32, borderTopWidth: 5, borderRightWidth: 5, borderTopRightRadius: 10 },
    cornerBL: { bottom: 32, left: 32, borderBottomWidth: 5, borderLeftWidth: 5, borderBottomLeftRadius: 10 },
    cornerBR: { bottom: 32, right: 32, borderBottomWidth: 5, borderRightWidth: 5, borderBottomRightRadius: 10 },
    frameIcon: { width: 88, height: 88, borderRadius: 20, backgroundColor: colors.primarySoft, alignItems: 'center', justifyContent: 'center' },
    frameText: { color: colors.text, fontSize: fontSize.bodyLarge, lineHeight: 28, fontWeight: '700', textAlign: 'center' },
    frameStrong: { color: colors.success },
    title: { color: colors.text, fontSize: 28, lineHeight: 38, fontWeight: '800' },
    description: { color: colors.textSub, fontSize: fontSize.body, lineHeight: lineHeight.body },
    buttonGroup: { gap: spacing.sm, marginTop: spacing.md },
    securityCard: { backgroundColor: colors.primarySoft, borderRadius: radius.card, padding: spacing.md, gap: spacing.xs },
    securityTitle: { color: colors.primary, fontSize: fontSize.body, fontWeight: '800' },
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
    hint: { color: colors.textSub, fontSize: fontSize.caption, lineHeight: 22, textAlign: 'center' },
});
