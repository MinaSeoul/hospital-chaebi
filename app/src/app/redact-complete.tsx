import { router, Stack } from 'expo-router';
import { useEffect, useRef, useState } from 'react';
import { ActivityIndicator, BackHandler, Image, StyleSheet, Text, View } from 'react-native';
import { API_MOCK_MODE, MOCK_PLAN_ID, PlanApiError, createPlan, createPlanFromDocuments, getDocumentOcr, sendDocument, type DocumentOcrResult } from '../api/plans';
import { Button } from '../components/Button';
import { Screen } from '../components/Screen';
import { getImageSession, getRedactedFiles, useImageSession } from '../features/redaction/imageSession';
import { folderSaveTarget, isFolderSaveEnabled, saveRedactedToFolder } from '../features/redaction/saveToFolder';
import { colors, fontSize, radius, spacing } from '../theme';
const MAX_PARALLEL = 2;
type SendTarget = 'plan' | 'ocr';
export default function RedactComplete() {
    const { pages } = useImageSession();
    const [sending, setSending] = useState(false);
    const [ocrResults, setOcrResults] = useState<DocumentOcrResult[] | null>(null);
    const sendTarget = useRef<SendTarget>('plan');
    const sendingRef = useRef(false);
    const leaving = useRef(false);
    const mounted = useRef(true);
    useEffect(() => { mounted.current = true; return () => { mounted.current = false; }; }, []);
    useEffect(() => {
        if (!sending) return;
        const subscription = BackHandler.addEventListener('hardwareBackPress', () => true);
        return () => subscription.remove();
    }, [sending]);
    const previews = pages.flatMap((page) => (page.previewUri ? [page.previewUri] : []));
    let ready = false;
    try { getRedactedFiles(pages); ready = true; } catch {}
    useEffect(() => {
        if (!ready && !sending && !leaving.current)
            router.back();
    }, [ready, sending]);
    const [failure, setFailure] = useState<{
        message: string;
        notReady: boolean;
        failedPages: number[];
        canRetry: boolean;
    } | null>(null);
    const [progress, setProgress] = useState<{
        done: number;
        total: number;
        step: 'documents' | 'plan' | 'ocr';
    } | null>(null);
    const documentIds = useRef<(string | null)[]>([]);
    const uploadedFiles = useRef<string[]>([]);
    const savedToFolder = useRef(false);
    const openResult = async (planId: string) => {
        leaving.current = true;
        router.dismissAll();
        router.push(`/result/${planId}`);
    };
    const send = async (target: SendTarget = 'plan') => {
        if (sendingRef.current || !ready) return;
        sendingRef.current = true;
        sendTarget.current = target;
        setSending(true);
        setFailure(null);
        setOcrResults(null);
        try {
            const snapshot = getImageSession().pages;
            const files = getRedactedFiles(snapshot);
            if (isFolderSaveEnabled && !savedToFolder.current) {
                await saveRedactedToFolder(snapshot);
                savedToFolder.current = true;
            }
            if (API_MOCK_MODE) {
                await openResult(await createPlan([]));
                return;
            }
            const total = files.length;
            if (files.length !== uploadedFiles.current.length || files.some((uri, index) => uri !== uploadedFiles.current[index])) {
                documentIds.current = Array<string | null>(total).fill(null);
                uploadedFiles.current = [...files];
            }
            const queue = documentIds.current.flatMap((id, index) => id ? [] : [index]);
            const failedPages: number[] = [];
            const errors: unknown[] = [];
            const doneCount = () => documentIds.current.filter(Boolean).length;
            setProgress({ done: doneCount(), total, step: 'documents' });
            const worker = async () => {
                for (let index = queue.shift(); index !== undefined && mounted.current; index = queue.shift()) {
                    try {
                        documentIds.current[index] = await sendDocument([{ uri: files[index], name: `page-${index + 1}.jpg`, type: 'image/jpeg' }]);
                    } catch (error) {
                        failedPages.push(index);
                        errors.push(error);
                    }
                    if (mounted.current) setProgress({ done: doneCount(), total, step: 'documents' });
                }
            };
            await Promise.all(Array.from({ length: Math.min(MAX_PARALLEL, queue.length) }, worker));
            if (!mounted.current) return;
            if (failedPages.length) { fail(errors, failedPages.sort((a, b) => a - b)); return; }
            if (target === 'ocr' && __DEV__) {
                setProgress({ done: total, total, step: 'ocr' });
                const results = await Promise.all(documentIds.current.map(id => getDocumentOcr(id!)));
                if (mounted.current) setOcrResults(results);
                return;
            }
            setProgress({ done: total, total, step: 'plan' });
            await openResult(await createPlanFromDocuments(documentIds.current as string[]));
        } catch (error) {
            if (mounted.current) fail([error], []);
        } finally {
            sendingRef.current = false;
            if (mounted.current) setSending(false);
        }
    };
    const fail = (errors: unknown[], failedPages: number[]) => {
        const first = errors[0];
        const reason = first instanceof PlanApiError ? first.message : '안내문을 보내지 못했어요. 연결을 확인하고 다시 보내 주세요.';
        const partial = failedPages.length && failedPages.length < previews.length;
        setFailure({
            message: partial ? `${failedPages.map(i => i + 1).join(', ')}장째를 보내지 못했어요. ${reason}` : reason,
            notReady: errors.some(error => error instanceof PlanApiError && error.code === 'server_not_ready'),
            failedPages,
            canRetry: !errors.some(error => error instanceof PlanApiError && (error.status === 410 || error.status === 422)),
        });
        setProgress(null);
    };
    if (sending || !ready)
        return (<Screen>
      <Stack.Screen options={{ gestureEnabled: false, headerBackVisible: false }}/>
      <View style={styles.loading}>
        <ActivityIndicator size="large" color={colors.primary}/>
        <Text style={styles.loadingTitle}>
          {progress?.step === 'plan' ? '안내문을 정리하고 있어요' : progress?.step === 'ocr' ? '저장된 OCR 결과를 확인하고 있어요' : '안내문을 보내고 있어요'}
        </Text>
        {progress?.step === 'documents' ? (<Text style={styles.progressText}>{progress.done}/{progress.total}장 보내는 중</Text>) : null}
      </View>
    </Screen>);
    return (<Screen>
      <Stack.Screen options={{ gestureEnabled: true, headerBackVisible: true }}/>
      {previews.map((uri, index) => (<View key={uri} style={styles.previewCard}>
          {previews.length > 1 ? (<Text style={styles.pageLabel}>
              {index + 1}장{failure?.failedPages.includes(index) ? <Text style={styles.failedMark}>  · 못 보냄</Text> : null}
            </Text>) : null}
          <Image source={{ uri }} style={styles.preview} resizeMode="contain" accessibilityLabel={`${index + 1}장째 가린 사진`}/>
        </View>))}

      <View style={styles.consent}>
        <Text style={styles.consentLine}>✓  가린 사진 <Text style={styles.bold}>{previews.length}장</Text>만 보냅니다</Text>
        <Text style={styles.consentLine}>✓  날짜·장소·준비물을 찾는 데만 씁니다</Text>
        <Text style={styles.consentLine}>✓  이름·번호가 가려졌는지 확인해 주세요</Text>
        <Text style={styles.consentLine}>가린 사진·결과는 서버에 저장되며, 자동 삭제는 아직 보장되지 않아요.</Text>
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

      {__DEV__ && !API_MOCK_MODE ? (
        <Button label="Azure OCR 확인" variant="secondary" onPress={() => void send('ocr')}/>
      ) : null}
      {__DEV__ && ocrResults ? (
        <View style={styles.ocrResults}>
          <Text style={styles.ocrTitle}>Azure OCR 결과</Text>
          <Text style={styles.ocrText}>Blob에 저장된 인식 결과입니다. 일정 생성은 실행하지 않았습니다.</Text>
          {ocrResults.map((document, index) => (
            <View key={document.document_id} style={styles.ocrPage}>
              <Text selectable style={styles.ocrText}>{index + 1}번째 업로드 · {document.processing_status}{'\n'}문서 ID: {document.document_id}</Text>
              {document.needs_review ? <Text style={styles.reviewNotice}>인식 결과에 확인이 필요한 항목이 있습니다.</Text> : null}
              {document.pages.map(page => (
                <View key={page.page} style={styles.ocrPage}>
                  <Text style={styles.ocrText}>{page.page}페이지 · {page.ocr_input?.ocr.model_id ?? page.processing_status}</Text>
                  <Text selectable style={styles.ocrText}>{page.error?.message ?? (page.ocr_input?.ocr.text || '인식된 글자가 없습니다.')}</Text>
                </View>
              ))}
            </View>
          ))}
        </View>
      ) : null}

      <View style={styles.row}>
        <View style={styles.cancel}>
          <Button label="취소" variant="secondary" onPress={() => router.back()}/>
        </View>
        <View style={styles.flex}>
          <Button label={failure && !failure.canRetry ? '담당자 확인 필요' : !failure ? '보내기' : failure.failedPages.length && failure.failedPages.length < previews.length ? `${failure.failedPages.length}장 다시 보내기` : '다시 보내기'} disabled={failure?.canRetry === false} onPress={() => void send(failure ? sendTarget.current : 'plan')}/>
        </View>
      </View>
    </Screen>);
}
const styles = StyleSheet.create({
    ocrResults: { padding: spacing.md, gap: spacing.md, backgroundColor: colors.card, borderRadius: radius.card },
    ocrPage: { gap: spacing.sm },
    ocrTitle: { color: colors.text, fontSize: fontSize.bodyLarge, fontWeight: '800' },
    ocrText: { color: colors.text, fontSize: fontSize.body, lineHeight: 26 },
    reviewNotice: { color: colors.caution, fontSize: fontSize.body },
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
