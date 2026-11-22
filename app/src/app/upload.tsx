import { router, useFocusEffect } from 'expo-router';
import { useCallback, useEffect, useState } from 'react';
import { ActivityIndicator, Alert, Image, Pressable, StyleSheet, Text, View } from 'react-native';
import { Button } from '../components/Button';
import { Screen } from '../components/Screen';
import { deleteWorkingCopy, sweepWorkDirectory } from '../features/redaction/fileCleanup';
import { getImageSession, MAX_PAGES, removePage, setPendingImage, useImageSession } from '../features/redaction/imageSession';
import { pickDocumentImage } from '../features/redaction/pickImage';
import { discardPendingImage } from '../features/redaction/sessionFiles';
import { colors, fontSize, lineHeight, radius, spacing } from '../theme';
export default function Upload() {
    const { pages } = useImageSession();
    const [preparing, setPreparing] = useState(false);
    const canAddMore = pages.length < MAX_PAGES;
    useEffect(() => {
        const current = getImageSession();
        if (!current.pending && !current.pages.length)
            void sweepWorkDirectory();
    }, []);
    useFocusEffect(useCallback(() => { void discardPendingImage(); }, []));
    const take = async (from: 'camera' | 'library') => {
        setPreparing(true);
        try {
            const image = await pickDocumentImage(from);
            if (!image)
                return;
            setPendingImage({ image, from });
            router.push('/review');
        }
        finally {
            setPreparing(false);
        }
    };
    const confirmRemove = (index: number) => {
        const page = pages[index];
        Alert.alert(`${index + 1}장째 사진을 뺄까요?`, undefined, [
            { text: '그대로 두기', style: 'cancel' },
            {
                text: '빼기',
                style: 'destructive',
                onPress: () => {
                    removePage(page.id);
                    void deleteWorkingCopy(page.source.uri);
                },
            },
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
        <Text style={styles.description}>종이 한 장씩 찍어요.{'\n'}여러 장이면 하나씩 더 찍을 수 있어요.</Text>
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
