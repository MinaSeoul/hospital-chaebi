import { router, useFocusEffect } from 'expo-router';
import { useCallback, useEffect, useRef, useState } from 'react';
import { ActivityIndicator, Alert, Image, Pressable, StyleSheet, View } from 'react-native';
import { AppText as Text } from '../components/AppText';
import { Button } from '../components/Button';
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
    const [preparing, setPreparing] = useState(false);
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
        setPreparing(true);
        try {
            if (from === 'camera') {
                const result = await documentCapture.capture(MAX_PAGES - getImageSession().pages.length);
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
            if (mounted.current) setPreparing(false);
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
        <ActivityIndicator size="large" color={colors.primary}/>
        <Text style={styles.loadingTitle}>사진을 준비하고 있어요</Text>
        <Text style={styles.description}>사진은 휴대폰 안에서만 처리해요.</Text>
      </View>
    </Screen>);
    if (!pages.length)
        return (<Screen>
      <View style={styles.hero}>
        <Text style={styles.title}>병원에서 받은{'\n'}안내문을 찍어 주세요</Text>
        <Text style={styles.description}>종이 테두리를 맞춰 찍어요.{'\n'}여러 장을 이어서 찍을 수 있어요.</Text>
      </View>
      <View style={styles.buttonGroup}>
        <Button label="📷  안내문 찍기" onPress={() => void take('camera')}/>
        <Button label="앨범에서 고르기" variant="secondary" onPress={() => void take('library')}/>
      </View>
      <View style={styles.securityCard}>
        <Text style={styles.securityTitle}>사진은 휴대폰 안에서만 처리해요</Text>
        <Text style={styles.securityText}>이름과 번호를 먼저 가린 뒤에만 보내요. 가리기 전 사진은 밖으로 나가지 않아요.</Text>
      </View>
    </Screen>);
    const allTaken = !canAddMore;
    return (<Screen>
      <View style={styles.countRow}>
        <Text style={styles.countNumber}>{pages.length}</Text>
        <Text style={styles.countUnit}>장 찍었어요</Text>
      </View>

      <View style={styles.thumbs}>
        {pages.map((page, index) => (<Pressable key={page.id} accessibilityRole="button" accessibilityLabel={`${index + 1}장째 사진. 누르면 뺄 수 있어요`} onPress={() => confirmRemove(index)} style={styles.thumb}>
            <Image source={{ uri: page.source.uri }} style={styles.thumbImage} resizeMode="cover"/>
            <View style={styles.thumbBadge}><Text style={styles.thumbBadgeText}>{index + 1}</Text></View>
          </Pressable>))}
        {canAddMore ? (<Pressable accessibilityRole="button" accessibilityLabel="한 장 더 찍기" onPress={() => void take('camera')} style={[styles.thumb, styles.addThumb]}>
            <Text style={styles.addText}>＋</Text>
          </Pressable>) : null}
      </View>

      {pages.length > 1 && <View style={styles.securityCard}>
        <Text style={styles.securityTitle}>같은 안내문의 다음 장인가요?</Text>
        <Text style={styles.description}>앞 사진에 이어지는 장이면 눌러서 묶어 주세요.</Text>
        {pages.slice(1).map((page, i) => (
          <Pressable key={page.id} accessibilityRole="checkbox"
            accessibilityState={{ checked: !!page.continuesPrevious }}
            onPress={() => setContinuation(page.id, !page.continuesPrevious)}
            style={styles.groupOption}>
            <Image source={{ uri: page.source.uri }} style={styles.mini} />
            <Text style={[styles.description, { flex: 1 }]}>{i + 2}장째 · {page.continuesPrevious ? '앞 장과 같은 안내문' : '별도 안내문'}</Text>
            <Text style={styles.securityTitle}>{page.continuesPrevious ? '☑' : '□'}</Text>
          </Pressable>
        ))}
        <Text accessibilityLiveRegion="polite" style={styles.description}>
          {documentPageGroups(pages).map((group, i) => `안내문 ${i + 1} · 사진 ${group.map(index => index + 1).join(', ')}번`).join('\n')}
        </Text>
      </View>}

      <Text style={styles.question}>
        {allTaken ? `안내문 ${pages.length}장을\n모두 찍으셨나요?` : '다른 안내문이\n더 있으신가요?'}
      </Text>
      {allTaken ? <Text style={styles.limit}>한 번에 {MAX_PAGES}장까지 정리할 수 있어요.</Text> : null}

      <View style={styles.buttonGroup}>
        {canAddMore ? <Button label="📷  한 장 더 찍기" onPress={() => void take('camera')}/> : null}
        <Button label={`다 찍었어요 (${pages.length}장)`} variant={canAddMore ? 'secondary' : 'primary'} onPress={() => router.push('/redact')}/>
        {canAddMore ? (<Pressable accessibilityRole="button" onPress={() => void take('library')} style={styles.linkButton}>
            <Text style={styles.linkText}>앨범에서 고르기</Text>
          </Pressable>) : null}
      </View>
      <Text style={styles.hint}>잘못 찍은 사진은 눌러서 뺄 수 있어요.</Text>
    </Screen>);
}
const styles = StyleSheet.create({
    groupOption: { minHeight: 64, padding: 8, backgroundColor: colors.card, borderRadius: 12, flexDirection: 'row', alignItems: 'center', gap: 12 },
    mini: { width: 40, height: 50 },
    hero: { paddingTop: spacing.lg, gap: spacing.sm },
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
    thumbs: { flexDirection: 'row', flexWrap: 'wrap', justifyContent: 'center', gap: spacing.sm },
    thumb: {
        width: 84,
        height: 112,
        borderRadius: radius.button,
        borderWidth: 1,
        borderColor: colors.border,
        backgroundColor: colors.card,
    },
    thumbImage: { width: '100%', height: '100%', borderRadius: radius.button },
    thumbBadge: {
        position: 'absolute',
        bottom: -10,
        alignSelf: 'center',
        width: 28,
        height: 28,
        borderRadius: 14,
        backgroundColor: colors.primary,
        alignItems: 'center',
        justifyContent: 'center',
    },
    thumbBadgeText: { color: colors.onPrimary, fontSize: fontSize.caption, fontWeight: '800' },
    addThumb: { borderStyle: 'dashed', borderWidth: 2, alignItems: 'center', justifyContent: 'center' },
    addText: { color: colors.textSub, fontSize: 32, fontWeight: '600' },
    question: { color: colors.text, fontSize: 24, lineHeight: 34, fontWeight: '800', textAlign: 'center', marginTop: spacing.md },
    limit: { color: colors.textSub, fontSize: fontSize.body, textAlign: 'center' },
    linkButton: { minHeight: 48, alignItems: 'center', justifyContent: 'center' },
    linkText: { color: colors.primary, fontSize: fontSize.body, fontWeight: '700' },
    hint: { color: colors.textSub, fontSize: fontSize.caption, textAlign: 'center' },
});
