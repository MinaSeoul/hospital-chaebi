import { router, Stack, useLocalSearchParams } from 'expo-router';
import { useEffect, useState } from 'react';
import { Button } from '../components/Button';
import { Screen } from '../components/Screen';
import { RedactionCanvas } from '../features/redaction/RedactionCanvas';
import { confirmManualReview, setPageMasks, useImageSession } from '../features/redaction/imageSession';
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
    return (<Screen scrollEnabled={!drawing} footer={
      <Button label="가림 완료하고 돌아가기" icon="check-circle" size="large" disabled={drawing} onPress={() => { confirmManualReview(page.id); router.back(); }}/>
    }>
      <Stack.Screen options={{ title: `${index + 1}장째 가림 수정` }}/>
      <RedactionCanvas image={page.source} masks={page.masks} onChange={(masks) => setPageMasks(page.id, masks)} onDrawingChange={setDrawing}/>
    </Screen>);
}
