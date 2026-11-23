import { router, Stack } from 'expo-router';
import { useEffect, useRef, useState } from 'react';
import { ActivityIndicator, Alert, Image, StyleSheet, Text, View, useWindowDimensions } from 'react-native';
import { Button } from '../components/Button';
import { Screen } from '../components/Screen';
import { acceptPendingImage, getSessionGeneration, setPendingImage, useImageSession } from '../features/redaction/imageSession';
import { pickDocumentImage } from '../features/redaction/pickImage';
import { deleteWorkingCopy } from '../features/redaction/fileCleanup';
import { discardPendingImage } from '../features/redaction/sessionFiles';
import { colors, fontSize, radius, spacing } from '../theme';
export default function Review() {
    const { pending, pages } = useImageSession();
    const { height: windowHeight } = useWindowDimensions();
    const [retaking, setRetaking] = useState(false);
    const busy = useRef(false);
    const mounted = useRef(true);
    useEffect(() => { mounted.current = true; return () => { mounted.current = false; }; }, []);
    useEffect(() => {
        if (!pending && !retaking)
            router.back();
    }, [pending, retaking]);
    const retake = async () => {
        if (!pending || busy.current) return;
        busy.current = true;
        const generation = getSessionGeneration();
        setRetaking(true);
        try {
            const image = await pickDocumentImage();
            if (!image) return;
            if (!mounted.current || generation !== getSessionGeneration()) { await deleteWorkingCopy(image.uri); return; }
            const remaining = await discardPendingImage();
            setPendingImage({ image });
            if (remaining) Alert.alert('사진 정리 확인', '이전 사진을 삭제하지 못했어요.');
        } catch {
            if (mounted.current) Alert.alert('사진을 열지 못했어요', '다시 선택해 주세요.');
        } finally {
            busy.current = false;
            if (mounted.current) setRetaking(false);
        }
    };
    const accept = () => { if (!acceptPendingImage()) Alert.alert('사진 개수 확인', '한 번에 5장까지 추가할 수 있어요.'); };
    const pageNumber = pages.length + 1;
    return (<Screen>
      <Stack.Screen options={{ title: `${pageNumber}장째 확인` }}/>
      {retaking || !pending ? (<View style={styles.loading}><ActivityIndicator size="large" color={colors.primary}/></View>) : (<>
          <Text style={styles.title}>잘 찍혔어요.{'\n'}글씨가 잘 보이나요?</Text>
          <View style={styles.photoCard}>
            <Image source={{ uri: pending.image.uri }} style={[styles.photo, { height: windowHeight * 0.5 }]} resizeMode="contain" accessibilityLabel={`${pageNumber}장째로 찍은 안내문 사진`}/>
          </View>
          <Text style={styles.description}>글씨가 흐리거나 잘렸으면 다시 찍어 주세요.</Text>
          <View style={styles.row}>
            <View style={styles.flex}>
              <Button label={'다시 고르기'} variant="secondary" onPress={() => void retake()}/>
            </View>
            <View style={styles.flex}>
              <Button label="✓ 잘 보여요" onPress={accept}/>
            </View>
          </View>
        </>)}
    </Screen>);
}
const styles = StyleSheet.create({
    title: { color: colors.text, fontSize: 28, lineHeight: 38, fontWeight: '800' },
    description: { color: colors.textSub, fontSize: fontSize.body, lineHeight: 24 },
    photoCard: { backgroundColor: colors.card, borderRadius: radius.card, padding: spacing.xs },
    photo: { width: '100%', borderRadius: radius.button },
    row: { flexDirection: 'row', gap: spacing.sm },
    flex: { flex: 1 },
    loading: { minHeight: 480, alignItems: 'center', justifyContent: 'center' },
});
