import { router, Stack } from 'expo-router';
import { useEffect, useRef, useState } from 'react';
import { ActivityIndicator, Alert, AppState, BackHandler, Image, StyleSheet, View } from 'react-native';
import { AppText as Text } from '../components/AppText';
import { API_MOCK_MODE, MOCK_PLAN_ID, PlanApiError, createPlan, createPlanFromDocuments, getDocumentOcr, getOperation, sendDocumentResult, type DocumentOcrResult } from '../api/plans';
import { listRecoveryRecords, removeRecoveryRecord, saveRecoveryRecord } from '../api/recoveryStore';
import { MAX_USER_RETRIES, RECOVERY_MAX_AGE_MS, isOperationErrorDetail, mayUserRetry, pollOperation, recoveryMessage, type RecoveryRecord } from '../api/requestRecovery';
import { Button } from '../components/Button';
import { Screen } from '../components/Screen';
import { documentPageGroups, replacePage, getImageSession, getRedactedFiles, useImageSession } from '../features/redaction/imageSession';
import { documentCapture } from '../features/documentCapture';
import { deleteWorkingCopy } from '../features/redaction/fileCleanup';
import { discardPreviews, discardImageSession } from '../features/redaction/sessionFiles';
import { folderSaveTarget, isFolderSaveEnabled, saveRedactedToFolder } from '../features/redaction/saveToFolder';
import { colors, fontSize, radius, spacing } from '../theme';
const MAX_PARALLEL = 1;
type SendTarget = 'plan' | 'ocr';
export default function RedactComplete() {
    const { pages } = useImageSession();
    const [sending, setSending] = useState(false);
    const [ocrResults, setOcrResults] = useState<DocumentOcrResult[] | null>(null);
    const [recoveryLoaded, setRecoveryLoaded] = useState(false);
    const [recovery, setRecovery] = useState<RecoveryRecord | null>(null);
    const sendTarget = useRef<SendTarget>('plan');
    const sendingRef = useRef(false);
    const leaving = useRef(false);
    const mounted = useRef(true);
    const appActive = useRef(true);
    useEffect(() => { mounted.current = true; return () => { mounted.current = false; }; }, []);
    useEffect(() => {
        const subscription = AppState.addEventListener('change', state => { appActive.current = state === 'active'; });
        return () => subscription.remove();
    }, []);
    useEffect(() => {
        void listRecoveryRecords().then(records => {
            if (!mounted.current) return;
            if (getImageSession().pages.length === 0)
                setRecovery(records.sort((a, b) => b.startedAt - a.startedAt)[0] ?? null);
            setRecoveryLoaded(true);
        });
    }, []);
    useEffect(() => {
        if (!sending) return;
        const subscription = BackHandler.addEventListener('hardwareBackPress', () => true);
        return () => subscription.remove();
    }, [sending]);
    const previews = pages.flatMap((page) => (page.previewUri ? [page.previewUri] : []));
    const visiblePreviews = previews.length ? previews : (recovery?.fileUris ?? []);
    let ready = false;
    try { getRedactedFiles(pages); ready = true; } catch {}
    ready = ready || !!recovery?.fileUris?.length;
    useEffect(() => {
        if (recoveryLoaded && !ready && !sending && !leaving.current)
            router.back();
    }, [ready, sending, recoveryLoaded]);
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
    const savedToFolder = useRef(false);
    const openResult = async (planId: string) => {
        if (recovery) await removeRecoveryRecord(recovery.id);
        leaving.current = true;
        router.dismissAll();
        router.push({ pathname: `/result/${planId}`, params: { analyzed: '1' } });
    };
    const send = async (target: SendTarget = 'plan', resumeRecord?: RecoveryRecord) => {
        if (sendingRef.current || !ready) return;
        sendingRef.current = true;
        sendTarget.current = target;
        setSending(true);
        setFailure(null);
        setOcrResults(null);
        let activeRecovery = resumeRecord ?? recovery;
        let automaticResume: RecoveryRecord | null = null;
        try {
            const snapshot = getImageSession().pages;
            const files = snapshot.length ? getRedactedFiles(snapshot) : (activeRecovery?.fileUris ?? []);
            const groups = activeRecovery?.pageGroups ?? (activeRecovery ? files.map((_, i) => [i]) : documentPageGroups(snapshot));
            if (isFolderSaveEnabled && !savedToFolder.current) {
                await saveRedactedToFolder(snapshot);
                savedToFolder.current = true;
            }
            if (API_MOCK_MODE) {
                await openResult(await createPlan([]));
                return;
            }
            if (!activeRecovery) {
                const now = Date.now();
                activeRecovery = {
                    id: `request-${now}-${Math.random().toString(16).slice(2)}`,
                    kind: 'ocr', startedAt: now, expiresAt: now + RECOVERY_MAX_AGE_MS,
                    operationId: null, resultId: null, state: null, errorCode: null,
                    persistingAutoRetries: 0, userRetries: 0, consecutiveGetFailures: 0,
                    fileUris: [...files], pageGroups: groups, documentIds: Array(groups.length).fill(null),
                };
                await saveRecoveryRecord(activeRecovery);
                setRecovery(activeRecovery);
            }
            const total = groups.length;
            documentIds.current = activeRecovery.documentIds?.length === total
                ? [...activeRecovery.documentIds] : Array<string | null>(total).fill(null);
            const queue = documentIds.current.flatMap((id, index) => id ? [] : [index]);
            const failedPages: number[] = [];
            const errors: unknown[] = [];
            const doneCount = () => documentIds.current.filter(Boolean).length;
            setProgress({ done: doneCount(), total, step: 'documents' });
            const worker = async () => {
                for (let index = queue.shift(); index !== undefined && mounted.current; index = queue.shift()) {
                    try {
                        if (activeRecovery!.activePage !== index) {
                            activeRecovery = { ...activeRecovery!, activePage: index, startedAt: Date.now(), operationId: null,
                                state: null, errorCode: null, persistingAutoRetries: 0, userRetries: 0, consecutiveGetFailures: 0 };
                            await saveRecoveryRecord(activeRecovery);
                            if (mounted.current) setRecovery(activeRecovery);
                        }
                        const result = await sendDocumentResult(groups[index].map(page => ({ uri: files[page], name: `page-${page + 1}.jpg`, type: 'image/jpeg' })));
                        documentIds.current[index] = result.document_id;
                        const unread = result.processing_status === 'partial' ? result.pages
                            .filter(page => page.processing_status === 'failed' || page.error)
                            .map(page => groups[index][page.page - 1]).filter(Number.isInteger) : [];
                        activeRecovery = { ...activeRecovery!, unreadPages: [...(activeRecovery!.unreadPages ?? []), ...unread],
                            activePage: null, documentIds: [...documentIds.current], operationId: null, state: null, errorCode: null };
                        await saveRecoveryRecord(activeRecovery);
                    } catch (error) {
                        const detail = error instanceof PlanApiError ? error.detail : null;
                        const reported = detail && typeof detail === 'object' && 'failed_pages' in detail && Array.isArray(detail.failed_pages)
                            ? detail.failed_pages.flatMap(item => {
                                const page = groups[index][item?.page - 1];
                                return Number.isInteger(page) ? [page] : [];
                            }) : [];
                        failedPages.push(...(reported.length ? reported : groups[index]));
                        errors.push(error);
                        break;
                    }
                    if (mounted.current) setProgress({ done: doneCount(), total, step: 'documents' });
                }
            };
            await Promise.all(Array.from({ length: Math.min(MAX_PARALLEL, queue.length) }, worker));
            if (!mounted.current) return;
            activeRecovery = { ...activeRecovery, documentIds: [...documentIds.current] };
            await saveRecoveryRecord(activeRecovery);
            setRecovery(activeRecovery);
            if (failedPages.length) {
                const first = errors[0];
                if (first instanceof PlanApiError && isOperationErrorDetail(first.detail)) {
                    activeRecovery = { ...activeRecovery, operationId: first.detail.operation_id, state: first.detail.state,
                        errorCode: first.code, expiresAt: first.status === 410 ? Date.now() : activeRecovery.expiresAt };
                    if (first.detail.state === 'persisting' && first.detail.retryable && activeRecovery.persistingAutoRetries < 1) {
                        activeRecovery = { ...activeRecovery, persistingAutoRetries: activeRecovery.persistingAutoRetries + 1 };
                        automaticResume = activeRecovery;
                    }
                    await saveRecoveryRecord(activeRecovery);
                    setRecovery(activeRecovery);
                }
                fail(errors, failedPages.sort((a, b) => a - b));
                if (automaticResume) setTimeout(() => void send(target, automaticResume!), 0);
                return;
            }
            if (target === 'ocr' && __DEV__) {
                setProgress({ done: total, total, step: 'ocr' });
                const results = await Promise.all(documentIds.current.map(id => getDocumentOcr(id!)));
                if (mounted.current) setOcrResults(results);
                return;
            }
            if (activeRecovery.unreadPages?.length && !activeRecovery.acceptedPartial) return;
            setProgress({ done: total, total, step: 'plan' });
            if (activeRecovery.kind === 'ocr') {
                const planStartedAt = Date.now();
                activeRecovery = { ...activeRecovery, kind: 'plan', startedAt: planStartedAt,
                    expiresAt: planStartedAt + RECOVERY_MAX_AGE_MS, documentIds: documentIds.current as string[],
                    operationId: null, state: null, errorCode: null, persistingAutoRetries: 0,
                    userRetries: 0, consecutiveGetFailures: 0 };
            }
            await saveRecoveryRecord(activeRecovery);
            setRecovery(activeRecovery);
            const planId = await createPlanFromDocuments(documentIds.current as string[]);
            await removeRecoveryRecord(activeRecovery.id);
            setRecovery(null);
            await openResult(planId);
        } catch (error) {
            if (error instanceof PlanApiError && activeRecovery && isOperationErrorDetail(error.detail)) {
                activeRecovery = { ...activeRecovery, operationId: error.detail.operation_id, state: error.detail.state, errorCode: error.code };
                if (error.status === 410) activeRecovery.expiresAt = Date.now();
                if (error.detail.state === 'persisting' && error.detail.retryable && activeRecovery.persistingAutoRetries < 1) {
                    activeRecovery = { ...activeRecovery, persistingAutoRetries: activeRecovery.persistingAutoRetries + 1 };
                    automaticResume = activeRecovery;
                }
                await saveRecoveryRecord(activeRecovery);
                if (mounted.current) setRecovery(activeRecovery);
                if (['preparing', 'calling'].includes(activeRecovery.state ?? '')) {
                    const tracked = activeRecovery;
                    const outcome = await pollOperation(tracked.startedAt, () => getOperation(tracked.operationId!), {
                        shouldStop: () => !mounted.current || !appActive.current,
                        onStatus: async status => {
                            activeRecovery = { ...activeRecovery!, state: status.state, resultId: status.result_id, consecutiveGetFailures: 0 };
                            await saveRecoveryRecord(activeRecovery);
                            if (mounted.current) setRecovery(activeRecovery);
                        },
                    });
                    if (outcome.reason === 'status') {
                        if (outcome.status.state === 'completed' && outcome.status.result_id) {
                            if (activeRecovery.kind === 'plan') {
                                await removeRecoveryRecord(activeRecovery.id);
                                setRecovery(null);
                                await openResult(outcome.status.result_id);
                                return;
                            }
                            const ids = [...(activeRecovery.documentIds ?? [])];
                            const missing = ids.findIndex(id => !id);
                            if (missing >= 0) ids[missing] = outcome.status.result_id;
                            activeRecovery = { ...activeRecovery, documentIds: ids, operationId: null, state: null, resultId: null };
                            automaticResume = activeRecovery;
                        } else if (outcome.status.state === 'persisting' && outcome.status.retryable && activeRecovery.persistingAutoRetries < 1) {
                            activeRecovery = { ...activeRecovery, persistingAutoRetries: activeRecovery.persistingAutoRetries + 1 };
                            automaticResume = activeRecovery;
                        }
                        await saveRecoveryRecord(activeRecovery);
                        if (mounted.current) setRecovery(activeRecovery);
                    } else if (outcome.reason === 'network') {
                        activeRecovery = { ...activeRecovery, consecutiveGetFailures: 3 };
                        await saveRecoveryRecord(activeRecovery);
                        if (mounted.current) setRecovery(activeRecovery);
                    } else if (outcome.reason === 'http') {
                        if (outcome.error instanceof PlanApiError && outcome.error.status === 410) {
                            await removeRecoveryRecord(activeRecovery.id);
                            setRecovery(null);
                        }
                        if (mounted.current) fail([outcome.error], []);
                    }
                }
            }
            if (mounted.current && !automaticResume) fail([error], []);
        } finally {
            sendingRef.current = false;
            if (mounted.current) setSending(false);
        }
        if (automaticResume && mounted.current) void send(target, automaticResume);
    };
    const checkRecoveryStatus = async () => {
        if (!recovery?.operationId || sendingRef.current) return;
        sendingRef.current = true;
        setSending(true);
        try {
            const status = await getOperation(recovery.operationId);
            const updated = { ...recovery, state: status.state, resultId: status.result_id, consecutiveGetFailures: 0 };
            await saveRecoveryRecord(updated);
            setRecovery(updated);
            if (status.state === 'completed' && status.result_id) {
                if (updated.kind === 'plan') await openResult(status.result_id);
                else {
                    const ids = [...(updated.documentIds ?? [])];
                    const index = updated.activePage ?? ids.findIndex(id => !id);
                    if (index >= 0) ids[index] = status.result_id;
                    const next = { ...updated, documentIds: ids, activePage: null, operationId: null, state: null };
                    await saveRecoveryRecord(next);
                    setRecovery(next);
                    sendingRef.current = false;
                    await send('plan', next);
                }
                return;
            }
            const message = recoveryMessage(updated.errorCode ?? '', status.state);
            setFailure({ message: message ?? '현재 처리 상태를 확인했어요.', notReady: false, failedPages: [],
                canRetry: !['rejected', 'expired', 'uncertain'].includes(status.state) });
        } catch (error) {
            if (error instanceof PlanApiError && [401, 404, 410].includes(error.status ?? 0)) {
                if (error.status === 410) await removeRecoveryRecord(recovery.id);
                fail([error], []);
            } else {
                const failures = recovery.consecutiveGetFailures + 1;
                const updated = { ...recovery, consecutiveGetFailures: failures };
                await saveRecoveryRecord(updated);
                setRecovery(updated);
                fail([new PlanApiError('network', failures >= 3 ? '처리 상태를 확인하지 못했어요. 잠시 후 다시 확인해 주세요.' : '연결을 확인하고 다시 시도해 주세요.')], []);
            }
        } finally {
            sendingRef.current = false;
            if (mounted.current) setSending(false);
        }
    };
    const continueRecovery = async () => {
        if (!recovery || !mayUserRetry(recovery)) return;
        const updated = { ...recovery, userRetries: recovery.userRetries + 1 };
        await saveRecoveryRecord(updated);
        setRecovery(updated);
        void send('plan', updated);
    };
    const cancel = async () => {
        if (recovery) {
            await removeRecoveryRecord(recovery.id);
            setRecovery(null);
            leaving.current = true;
            router.dismissAll();
            router.replace('/');
            return;
        }
        router.back();
    };
    const fail = (errors: unknown[], failedPages: number[]) => {
        const first = errors[0];
        const reason = first instanceof PlanApiError ? first.message : '안내문을 보내지 못했어요. 연결을 확인하고 다시 보내 주세요.';
        const partial = failedPages.length && failedPages.length < visiblePreviews.length;
        setFailure({
            message: partial ? `${failedPages.map(i => i + 1).join(', ')}장째를 보내지 못했어요. ${reason}` : reason,
            notReady: errors.some(error => error instanceof PlanApiError && error.code === 'server_not_ready'),
            failedPages,
            canRetry: !(first instanceof PlanApiError) || ['network', 'timeout'].includes(first.code),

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
        {progress?.step === 'documents' ? (<Text style={styles.progressText}>{progress.done}/{progress.total}개 안내문 보내는 중</Text>) : null}
      </View>
    </Screen>);
    const startOver = async (path: '/add' | '/upload') => {
        leaving.current = true;
        if (recovery) await removeRecoveryRecord(recovery.id);
        await discardImageSession();
        router.dismissAll();
        router.push(path);
    };
    const retake = async (index: number) => {
        const page = getImageSession().pages[index];
        if (!page || sendingRef.current) return;
        sendingRef.current = true;
        try {
            const scan = await documentCapture.capture(1);
            const image = scan.pages[0];
            if (!image) {
                if (scan.status !== 'cancelled') Alert.alert('사진을 준비하지 못했어요', '다시 찍어 주세요.');
                return;
            }
            if (!mounted.current || !replacePage(page.id, image)) {
                await deleteWorkingCopy(image.uri);
                return;
            }
            leaving.current = true;
            if (recovery) await removeRecoveryRecord(recovery.id);
            await Promise.all([discardPreviews(), deleteWorkingCopy(page.source.uri), deleteWorkingCopy(page.previewUri)]);
            router.replace('/redact');
        } catch {
            Alert.alert('사진을 다시 찍지 못했어요', '카메라와 사진을 확인해 주세요.');
        } finally {
            sendingRef.current = false;
        }
    };
    const unread = recovery?.unreadPages ?? [];
    if (recovery && unread.length && !recovery.acceptedPartial && !failure) return <Screen>
      <Text accessibilityRole="header" style={styles.loadingTitle}>{visiblePreviews.length}장 중 {unread.length}장을 읽지 못했어요</Text>
      <Text style={styles.consentLine}>{unread.map(i => i + 1).join(', ')}번째 사진을 확인해 주세요. 읽은 장의 일정만 먼저 확인할 수 있어요.</Text>
      {unread.map(i => pages[i] && <Button key={i} label={`${i + 1}장째만 다시 찍기`} variant="secondary" onPress={() => void retake(i)} />)}
      <Button label="읽은 장으로 계속하기" onPress={() => void send('plan', { ...recovery, acceptedPartial: true })} />
      <Button label="안내문 다시 찍기" variant="secondary" onPress={() => void startOver('/upload')} />
    </Screen>;
    return (<Screen>
      <Stack.Screen options={{ gestureEnabled: true, headerBackVisible: true }}/>
      {visiblePreviews.map((uri, index) => (<View key={uri} style={styles.previewCard}>
          {visiblePreviews.length > 1 ? (<Text style={styles.pageLabel}>
              {index + 1}장{failure?.failedPages.includes(index) ? <Text style={styles.failedMark}>  · 못 보냄</Text> : null}
            </Text>) : null}
          <Image source={{ uri }} style={styles.preview} resizeMode="contain" accessibilityLabel={`${index + 1}장째 가린 사진`}/>
        </View>))}

      <View style={styles.consent}>
        <Text style={styles.consentLine}>✓  가린 사진 <Text style={styles.bold}>{visiblePreviews.length}장</Text>만 보냅니다</Text>
        <Text style={styles.consentLine}>✓  날짜·장소·준비물을 찾는 데만 씁니다</Text>
        <Text style={styles.consentLine}>✓  이름·번호가 가려졌는지 확인해 주세요</Text>
        <Text style={styles.consentLine}>가린 사진·결과는 서버에 저장되며, 자동 삭제는 아직 보장되지 않아요.</Text>
      </View>

      {(failure || recovery?.operationId) ? (<View style={styles.failure} accessibilityRole="alert">
          <Text style={styles.failureTitle}>{failure?.notReady ? '서버가 아직 준비 중이에요' : '보내지 못했어요'}</Text>
          <Text style={styles.failureText}>
            {failure?.notReady ? '안내문 분석 기능이 곧 열려요. 지금은 예시 결과로 화면을 먼저 볼 수 있어요.' : failure?.message ?? '현재 처리 상태를 확인해 주세요.'}
          </Text>
          {__DEV__ && savedToFolder.current ? (<Text style={styles.devInfo}>개발용 폴더 저장은 완료됐어요 (data/redacted). 서버 전송 단계만 실패했어요.</Text>) : null}
          {failure?.failedPages.map(i => pages[i] && <Button key={i} label={`${i + 1}장째 다시 찍기`} variant="secondary" onPress={() => void retake(i)} />)}
          <Button label="안내문 다시 찍기" variant="secondary" onPress={() => void startOver('/upload')} />
          <Button label="일정 직접 입력하기" variant="outline" onPress={() => void startOver('/add')} />
          {failure?.notReady ? (<Button label="예시 결과 먼저 보기" variant="secondary" onPress={() => void openResult(MOCK_PLAN_ID)}/>) : null}
          {recovery?.operationId ? (<Button label="처리 상태 확인" variant="secondary" onPress={() => void checkRecoveryStatus()}/>) : null}
          {recovery && mayUserRetry(recovery) ? (<Button label="이어서 처리" onPress={() => void continueRecovery()}/>) : null}
          {recovery?.state === 'retryable' && recovery.userRetries >= MAX_USER_RETRIES ? (
            <Text style={styles.failureText}>계속 처리되지 않아 확인이 필요해요. 담당자에게 문의해 주세요.</Text>
          ) : null}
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
          <Button label="취소" variant="secondary" onPress={() => void cancel()}/>
        </View>
        <View style={styles.flex}>
          {(!failure || failure.canRetry) && !recovery?.operationId && <Button label={!failure ? '가린 사진 보내기' : failure.failedPages.length && failure.failedPages.length < previews.length ? `${failure.failedPages.length}장 다시 보내기` : '다시 보내기'} disabled={failure?.canRetry === false} onPress={() => void send(failure ? sendTarget.current : 'plan')}/>}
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
