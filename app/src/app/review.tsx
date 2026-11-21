import { router, Stack } from 'expo-router';
import { useEffect, useState } from 'react';
import { ActivityIndicator, Image, StyleSheet, Text, View, useWindowDimensions } from 'react-native';
import { Button } from '../components/Button';
import { Screen } from '../components/Screen';
import { acceptPendingImage, setPendingImage, useImageSession } from '../features/redaction/imageSession';
import { pickDocumentImage } from '../features/redaction/pickImage';
import { discardPendingImage } from '../features/redaction/sessionFiles';
import { colors, fontSize, radius, spacing } from '../theme';
export default function Review() {
    const { pending, pages } = useImageSession();
    const { height: windowHeight } = useWindowDimensions();
    const [retaking, setRetaking] = useState(false);
    useEffect(() => {
        if (!pending && !retaking)
            router.back();
    }, [pending, retaking]);
    const retake = async () => {
        if (!pending)
            return;
        const from = pending.from;
        setRetaking(true);
        await discardPendingImage();
        const image = await pickDocumentImage(from);
        if (image)
            setPendingImage({ image, from });
        setRetaking(false);
    };
    const accept = () => acceptPendingImage();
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
              <Button label={pending.from === 'camera' ? '다시 찍기' : '다시 고르기'} variant="secondary" onPress={() => void retake()}/>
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
