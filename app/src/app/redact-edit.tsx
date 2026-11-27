import { router, Stack, useLocalSearchParams } from 'expo-router';
import { useEffect, useState } from 'react';
import { StyleSheet } from 'react-native';
import { AppText as Text } from '../components/AppText';
import { Button } from '../components/Button';
import { InfoBox } from '../components/Blocks';
import { Screen } from '../components/Screen';
import { RedactionCanvas } from '../features/redaction/RedactionCanvas';
import { confirmManualReview, setPageMasks, useImageSession } from '../features/redaction/imageSession';
import { colors, fontSize } from '../theme';
export default function RedactEdit() {
    const { pageId } = useLocalSearchParams<{
        pageId: string;
    }>();
    const { pages } = useImageSession();
    const [drawing, setDrawing] = useState(false);
    const index = pages.findIndex((page) => page.id === pageId);
    const page = pages[index];
    useEffect(() => {
        if (!page)
            router.back();
    }, [page]);
    if (!page)
        return null;
    return (<Screen scrollEnabled={!drawing}>
      <Stack.Screen options={{ title: `${index + 1}장째 더 가리기` }}/>
      <Text accessibilityRole="header" style={styles.title}>가릴 곳을 그어 주세요</Text>
      <InfoBox tone="info" icon="draw" title="가리고 싶은 곳을 손가락으로 문질러 주세요"
        message="잘못 가린 곳은 살짝 누르면 지워져요."/>
      <RedactionCanvas image={page.source} masks={page.masks} onChange={(masks) => setPageMasks(page.id, masks)} onDrawingChange={setDrawing}/>
      <Button label="가림 완료하고 돌아가기" icon="check-circle" size="large" disabled={drawing} onPress={() => { confirmManualReview(page.id); router.back(); }}/>
    </Screen>);
}
const styles = StyleSheet.create({
    title: { color: colors.text, fontSize: 26, lineHeight: 36, fontWeight: '800' },
    description: { color: colors.textSub, fontSize: fontSize.body, lineHeight: 24 },
});
