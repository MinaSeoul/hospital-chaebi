import { router } from 'expo-router';
import { useEffect, useRef, useState } from 'react';
import { ActivityIndicator, Alert, Image, Platform, StyleSheet, Text, View } from 'react-native';
import { API_MOCK_MODE, MOCK_PLAN_ID, PlanApiError, createPlan, createPlanFromDocuments, sendDocument } from '../api/plans';
import { Button } from '../components/Button';
import { Screen } from '../components/Screen';
import { useImageSession } from '../features/redaction/imageSession';
import { folderSaveTarget, isFolderSaveEnabled, saveRedactedToFolder } from '../features/redaction/saveToFolder';
import { discardImageSession } from '../features/redaction/sessionFiles';
import { colors, fontSize, radius, spacing } from '../theme';
const MAX_PARALLEL = 2;
export default function RedactComplete() {
    const { pages } = useImageSession();
    const [sending, setSending] = useState(false);
    const previews = pages.flatMap((page) => (page.previewUri ? [page.previewUri] : []));
    const ready = pages.length > 0 && previews.length === pages.length;
    useEffect(() => {
        if (!ready && !sending)
            router.back();
    }, [ready, sending]);
    const [failure, setFailure] = useState<{
        message: string;
        notReady: boolean;
        failedPages: number[];
    } | null>(null);
    const [progress, setProgress] = useState<{
        done: number;
        total: number;
        step: 'documents' | 'plan';
    } | null>(null);
    const documentIds = useRef<(string | null)[]>([]);
    const savedToFolder = useRef(false);
    const openResult = async (planId: string) => {
        router.dismissAll();
        router.push(`/result/${planId}`);
        await discardImageSession();
    };
    const send = async () => {
        setSending(true);
        setFailure(null);
        if (isFolderSaveEnabled && !savedToFolder.current) {
            try {
                const batchId = await saveRedactedToFolder(pages);
                savedToFolder.current = true;
                console.log(`[보내기] data/redacted 저장 완료: ${batchId}`);
            }
            catch (error) {
                console.warn('[보내기] 폴더 저장 실패', error);
                setSending(false);
                Alert.alert('저장 폴더로 보내지 못했어요', `${error instanceof Error ? error.message : String(error)}\n\n노트북에서 수신기(python3 tools/redacted_receiver.py)가 켜져 있고 같은 와이파이인지 확인해 주세요.${Platform.OS === 'ios' ? '\n아이폰은 설정 > 개인정보 보호 > 로컬 네트워크에서 이 앱이 켜져 있어야 해요.' : ''}`);
                return;
            }
        }
        else if (!isFolderSaveEnabled && __DEV__) {
            console.warn('[보내기] EXPO_PUBLIC_REDACTED_SAVE_URL이 비어 있어 폴더에 저장하지 않았어요.');
        }
        if (API_MOCK_MODE) {
            await openResult(await createPlan([]));
            return;
        }
        const total = previews.length;
        if (documentIds.current.length !== total)
            documentIds.current = Array<string | null>(total).fill(null);
        const queue = documentIds.current.flatMap((id, index) => (id ? [] : [index]));
        const failedPages: number[] = [];
        const errors: unknown[] = [];
        const doneCount = () => documentIds.current.filter(Boolean).length;
        setProgress({ done: doneCount(), total, step: 'documents' });
        const worker = async () => {
            for (let index = queue.shift(); index !== undefined; index = queue.shift()) {
                try {
                    documentIds.current[index] = await sendDocument([{ uri: previews[index], name: `page-${index + 1}.jpg`, type: 'image/jpeg' }]);
                }
                catch (error) {
                    failedPages.push(index);
                    errors.push(error);
                }
                setProgress({ done: doneCount(), total, step: 'documents' });
            }
        };
        await Promise.all(Array.from({ length: Math.min(MAX_PARALLEL, queue.length) }, worker));
        if (failedPages.length) {
            fail(errors, failedPages.sort((x, y) => x - y));
            return;
        }
        try {
            setProgress({ done: total, total, step: 'plan' });
            await openResult(await createPlanFromDocuments(documentIds.current as string[]));
        }
        catch (error) {
            fail([error], []);
        }
    };
    const fail = (errors: unknown[], failedPages: number[]) => {
        errors.forEach((error) => console.warn('[보내기] 서버 전송 실패', error instanceof PlanApiError ? { code: error.code, detail: error.detail } : error));
        const first = errors[0];
        const reason = first instanceof PlanApiError ? first.message : '안내문을 보내지 못했어요. 다시 보내 주세요.';
        const partial = failedPages.length && failedPages.length < previews.length;
        setFailure({
            message: partial ? `${failedPages.map((i) => i + 1).join(', ')}장째를 보내지 못했어요. ${reason}` : reason,
            notReady: errors.some((error) => error instanceof PlanApiError && error.code === 'server_not_ready'),
            failedPages,
        });
        setProgress(null);
        setSending(false);
    };
    if (sending || !ready)
        return (<Screen>
      <View style={styles.loading}>
        <ActivityIndicator size="large" color={colors.primary}/>
        <Text style={styles.loadingTitle}>
          {progress?.step === 'plan' ? '안내문을 정리하고 있어요' : '안내문을 보내고 있어요'}
        </Text>
        {progress?.step === 'documents' ? (<Text style={styles.progressText}>{progress.done}/{progress.total}장 보내는 중</Text>) : null}
      </View>
    </Screen>);
    return (<Screen>
      {previews.map((uri, index) => (<View key={uri} style={styles.previewCard}>
          {previews.length > 1 ? (<Text style={styles.pageLabel}>
              {index + 1}장{failure?.failedPages.includes(index) ? <Text style={styles.failedMark}>  · 못 보냄</Text> : null}
            </Text>) : null}
          <Image source={{ uri }} style={styles.preview} resizeMode="contain" accessibilityLabel={`${index + 1}장째 가린 사진`}/>
        </View>))}

      <View style={styles.consent}>
        <Text style={styles.consentLine}>✓  가린 사진 <Text style={styles.bold}>{previews.length}장</Text>만 보냅니다</Text>
        <Text style={styles.consentLine}>✓  날짜·장소·준비물을 찾는 데만 씁니다</Text>
        <Text style={styles.consentLine}>✓  <Text style={styles.bold}>7일</Text> 보관한 뒤 <Text style={styles.bold}>지웁니다</Text></Text>
      </View>

      {failure ? (<View style={styles.failure} accessibilityRole="alert">
          <Text style={styles.failureTitle}>{failure.notReady ? '서버가 아직 준비 중이에요' : '보내지 못했어요'}</Text>
          <Text style={styles.failureText}>
            {failure.notReady ? '안내문 분석 기능이 곧 열려요. 지금은 예시 결과로 화면을 먼저 볼 수 있어요.' : failure.message}
          </Text>
          {__DEV__ && savedToFolder.current ? (<Text style={styles.devInfo}>개발용 폴더 저장은 완료됐어요 (data/redacted). 서버 전송 단계만 실패했어요.</Text>) : null}
          {failure.notReady ? (<Button label="예시 결과 먼저 보기" variant="secondary" onPress={() => void openResult(MOCK_PLAN_ID)}/>) : null}
        </View>) : null}

      {__DEV__ ? (<Text style={styles.devInfo}>
          서버: {API_MOCK_MODE ? '예시 결과 (EXPO_PUBLIC_API_BASE_URL 비어 있음)' : process.env.EXPO_PUBLIC_API_BASE_URL}
          {'\n'}개발용 폴더 저장: {folderSaveTarget ? `켜짐 → ${folderSaveTarget}` : '꺼짐 (EXPO_PUBLIC_REDACTED_SAVE_URL 비어 있음)'}
        </Text>) : null}

      <View style={styles.row}>
        <View style={styles.cancel}>
          <Button label="취소" variant="secondary" onPress={() => router.back()}/>
        </View>
        <View style={styles.flex}>
          <Button label={!failure ? '보내기' : failure.failedPages.length && failure.failedPages.length < previews.length ? `${failure.failedPages.length}장 다시 보내기` : '다시 보내기'} onPress={() => void send()}/>
        </View>
      </View>
    </Screen>);
}
const styles = StyleSheet.create({
    previewCard: { backgroundColor: colors.card, borderRadius: radius.card, padding: spacing.sm, gap: spacing.xs },
    pageLabel: { color: colors.text, fontSize: fontSize.body, fontWeight: '800' },
    preview: { width: '100%', height: 380, borderRadius: radius.button },
    consent: { backgroundColor: colors.successBg, borderRadius: radius.card, padding: spacing.md, gap: spacing.sm },
    consentLine: { color: colors.text, fontSize: fontSize.bodyLarge, lineHeight: 26 },
    bold: { fontWeight: '800' },
    row: { flexDirection: 'row', gap: spacing.sm },
    cancel: { flex: 1 },
    flex: { flex: 2 },
    loading: { minHeight: 520, alignItems: 'center', justifyContent: 'center', gap: spacing.md },
    failure: { backgroundColor: colors.cautionBg, borderRadius: radius.card, padding: spacing.md, gap: spacing.sm },
    failureTitle: { color: colors.caution, fontSize: fontSize.bodyLarge, fontWeight: '800' },
    failureText: { color: colors.text, fontSize: fontSize.body, lineHeight: 24 },
    failedMark: { color: colors.caution, fontWeight: '800' },
    progressText: { color: colors.textSub, fontSize: fontSize.bodyLarge, fontWeight: '700' },
    devInfo: { color: colors.textSub, fontSize: 12, textAlign: 'center' },
    loadingTitle: { color: colors.text, fontSize: fontSize.title, fontWeight: '800', textAlign: 'center' },
});
