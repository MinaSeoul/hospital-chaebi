import { router, Stack } from 'expo-router';
import { useEffect, useRef, useState } from 'react';
import { Alert, AppState, BackHandler, Image, StyleSheet, View } from 'react-native';
import { AppText as Text } from '../components/AppText';
import { API_MOCK_MODE, MOCK_PLAN_ID, PlanApiError, createPlan, createPlanFromDocuments, getDocumentOcr, getOperation, prepareDeviceRequestContext, sendDocumentResult, type DocumentOcrResult } from '../api/plans';
import { listRecoveryRecords, removeRecoveryRecord, saveRecoveryRecord } from '../api/recoveryStore';
import { MAX_USER_RETRIES, RECOVERY_MAX_AGE_MS, isOperationErrorDetail, mayAutoResumeAfterRunning, mayUserRetry, pollOperation, recoveryMessage, recoveryAuth, type RecoveryRecord } from '../api/requestRecovery';
import { isCredentialRecoveryError } from '../api/deviceTokenCore';
import { SendingProgress } from '../components/DocumentProcessing';
import { Badge } from '../components/Badge';
import { InfoBox, StatusHero } from '../components/Blocks';
import { Button } from '../components/Button';
import { Icon } from '../components/Icon';
import { PageTitle } from '../components/PageTitle';
import { Screen } from '../components/Screen';
import { documentPageGroups, replacePage, getImageSession, getRedactedFiles, useImageSession } from '../features/redaction/imageSession';
import { documentCapture } from '../features/documentCapture';
import { deleteWorkingCopy } from '../features/redaction/fileCleanup';
import { discardPreviews, discardImageSession } from '../features/redaction/sessionFiles';
import { keepGuidePhotos } from '../features/archive/guidePhotos';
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
    /**
     * 결과 화면을 연다. 보낸 가린 사진은 보관함에서 30일 동안 다시 볼 수 있게 먼저 남겨 둔다(원본은 남기지 않는다).
     * 복구 기록을 지우면 그 사진 파일도 지워지므로, 반드시 복구 기록을 지우기 전에 keepGuidePhotos를 부른다.
     */
    const openResult = async (planId: string, files: readonly string[]) => {
        await keepGuidePhotos(planId, files);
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
            if (isFolderSaveEnabled && !savedToFolder.current) {
                await saveRedactedToFolder(snapshot);
                savedToFolder.current = true;
            }
            if (API_MOCK_MODE) {
                await openResult(await createPlan([]), files);
                return;
            }
            if (activeRecovery && snapshot.length && (!activeRecovery.fileUris
                || files.length !== activeRecovery.fileUris.length
                || files.some((uri, index) => uri !== activeRecovery!.fileUris![index]))) {
                // A newly selected batch must not inherit a legacy batch's identity.
                activeRecovery = null;
            }
            const groups = activeRecovery?.pageGroups ?? (activeRecovery ? files.map((_, i) => [i]) : documentPageGroups(snapshot));
            if (!activeRecovery) {
                const now = Date.now();
                activeRecovery = {
                    id: `request-${now}-${Math.random().toString(16).slice(2)}`,
                    kind: 'ocr', startedAt: now, expiresAt: now + RECOVERY_MAX_AGE_MS,
                    operationId: null, resultId: null, state: null, errorCode: null,
                    persistingAutoRetries: 0, userRetries: 0, consecutiveGetFailures: 0,
                    fileUris: [...files], pageGroups: groups, documentIds: Array(groups.length).fill(null),
                    deviceAuth: await prepareDeviceRequestContext(),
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
                        const result = await sendDocumentResult(groups[index].map(page => ({ uri: files[page], name: `page-${page + 1}.jpg`, type: 'image/jpeg' })), undefined, recoveryAuth(activeRecovery!));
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
                if (first instanceof PlanApiError && isCredentialRecoveryError(first.code)) {
                    activeRecovery = { ...activeRecovery, errorCode: first.code };
                    await saveRecoveryRecord(activeRecovery);
                    setRecovery(activeRecovery);
                }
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
                const results = await Promise.all(documentIds.current.map(id => getDocumentOcr(id!, recoveryAuth(activeRecovery!))));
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
            let retention: import('../types/visitPlan').VisitPlan['retention'];
            const planId = await createPlanFromDocuments(documentIds.current as string[], recoveryAuth(activeRecovery),
                value => { retention = value; });
            await keepGuidePhotos(planId, files, groups.map((pages, i) => ({ id: documentIds.current[i] ?? null, pages })), retention);
            await removeRecoveryRecord(activeRecovery.id);
            setRecovery(null);
            await openResult(planId, []);
        } catch (error) {
            let shownError: unknown = error;
            if (error instanceof PlanApiError && activeRecovery && isCredentialRecoveryError(error.code)) {
                activeRecovery = { ...activeRecovery, errorCode: error.code };
                await saveRecoveryRecord(activeRecovery);
                if (mounted.current) setRecovery(activeRecovery);
            }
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
                    const outcome = await pollOperation(tracked.startedAt, () => getOperation(tracked.operationId!, recoveryAuth(tracked)), {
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
                                await keepGuidePhotos(outcome.status.result_id, activeRecovery.fileUris ?? [], withDocuments(activeRecovery), outcome.status.expires_at ?? undefined);
                                await removeRecoveryRecord(activeRecovery.id);
                                setRecovery(null);
                                await openResult(outcome.status.result_id, []);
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
                        } else if (mayAutoResumeAfterRunning(activeRecovery, outcome.status)) {
                            activeRecovery = { ...activeRecovery, runningAutoResumes: (activeRecovery.runningAutoResumes ?? 0) + 1 };
                            automaticResume = activeRecovery;
                        } else {
                            // 처음 받은 '처리 중' 문구 대신 조회로 바뀐 상태에 맞는 문구를 보여 준다.
                            const message = recoveryMessage(activeRecovery.errorCode ?? '', outcome.status.state);
                            if (message) shownError = new PlanApiError(error.code, message, error.detail, error.status);
                        }
                        await saveRecoveryRecord(activeRecovery);
                        if (mounted.current) setRecovery(activeRecovery);
                    } else if (outcome.reason === 'network') {
                        activeRecovery = { ...activeRecovery, consecutiveGetFailures: 3 };
                        await saveRecoveryRecord(activeRecovery);
                        if (mounted.current) setRecovery(activeRecovery);
                    } else if (outcome.reason === 'http') {
                        if (outcome.error instanceof PlanApiError && isCredentialRecoveryError(outcome.error.code)) {
                            activeRecovery = { ...activeRecovery, errorCode: outcome.error.code };
                            await saveRecoveryRecord(activeRecovery);
                            if (mounted.current) setRecovery(activeRecovery);
                        }
                        if (outcome.error instanceof PlanApiError && outcome.error.status === 410) {
                            await removeRecoveryRecord(activeRecovery.id);
                            setRecovery(null);
                        }
                        shownError = outcome.error;
                    }
                }
            }
            if (mounted.current && !automaticResume) fail([shownError], []);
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
            const status = await getOperation(recovery.operationId, recoveryAuth(recovery));
            const updated = { ...recovery, state: status.state, resultId: status.result_id, consecutiveGetFailures: 0 };
            await saveRecoveryRecord(updated);
            setRecovery(updated);
            if (status.state === 'completed' && status.result_id) {
                if (updated.kind === 'plan') {
                    await keepGuidePhotos(status.result_id, updated.fileUris ?? [], withDocuments(updated), status.expires_at ?? undefined);
                    await openResult(status.result_id, []);
                }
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
            if (error instanceof PlanApiError && isCredentialRecoveryError(error.code)) {
                const updated = { ...recovery, errorCode: error.code };
                await saveRecoveryRecord(updated);
                setRecovery(updated);
                fail([error], []);
                return;
            }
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
        return <>
          <Stack.Screen options={{ headerShown: false, gestureEnabled: false, headerBackVisible: false }}/>
          <SendingProgress progress={progress?.step === 'documents' ? `${progress.done}/${progress.total}개 안내문 보내는 중` : undefined}
            title={progress?.step === 'plan' ? '병원 일정을 찾고 있어요'
            : progress?.step === 'ocr' ? '저장된 OCR 결과를 확인하고 있어요' : '안내문을 보내고 있어요'}/>
        </>;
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
    if (recovery && unread.length && !recovery.acceptedPartial && !failure) return <Screen footer={<>
      <Button label="읽은 장으로 계속하기" size="large" onPress={() => void send('plan', { ...recovery, acceptedPartial: true })} />
      {unread.map(i => pages[i] && <Button key={i} label={`${i + 1}장째만 다시 찍기`} size="large" variant="secondary" onPress={() => void retake(i)} />)}
      <Button label="안내문 다시 찍기" variant="link" onPress={() => void startOver('/upload')} />
    </>}>
      <Stack.Screen options={{ headerShown: true, gestureEnabled: true, headerBackVisible: true }}/>
      <StatusHero icon="priority-high" tone="danger" title={`${visiblePreviews.length}장 중 ${unread.length}장을 읽지 못했어요`}
        message={`읽은 ${visiblePreviews.length - unread.length}장으로 먼저 일정을 만들 수 있어요`}/>
      <View style={styles.card}>
        <View style={styles.thumbRow}>
          {visiblePreviews.map((uri, index) => {
            const bad = unread.includes(index);
            return <View key={uri} style={styles.thumbCol} accessible accessibilityLabel={`${index + 1}장째 ${bad ? '읽지 못함' : '읽음'}`}>
              <View>
                <Image source={{ uri }} style={[styles.thumb, bad && styles.thumbBad]} resizeMode="cover"/>
                <View style={[styles.thumbMark, { backgroundColor: bad ? colors.danger : colors.success }]}>
                  <Icon name={bad ? 'priority-high' : 'check'} size={22} color={colors.onPrimary}/>
                </View>
              </View>
              <Text style={[styles.thumbLabel, bad && styles.thumbLabelBad]}>{index + 1}장째</Text>
            </View>;
          })}
        </View>
        <InfoBox tone="info" icon="info-outline" message={`${unread.map(i => i + 1).join(', ')}장째만 다시 찍어서 보낼 수 있어요.`}/>
      </View>
    </Screen>;
    const failedCount = failure?.failedPages.length ?? 0;
    const partialFailure = failedCount > 0 && failedCount < visiblePreviews.length;
    const showRetry = (!failure || failure.canRetry) && !recovery?.operationId;
    const failed = !!(failure || recovery?.operationId);
    return (<Screen footer={<>
      {showRetry ? <Button size="large" icon={failure ? 'refresh' : 'send'}
        label={!failure ? '가린 사진 보내기' : partialFailure ? `실패한 ${failedCount}장 다시 보내기` : '다시 보내기'}
        disabled={failure?.canRetry === false} onPress={() => void send(failure ? sendTarget.current : 'plan')}/> : null}
      {recovery && mayUserRetry(recovery) ? (<Button label="이어서 처리" size="large" icon="sync" onPress={() => void continueRecovery()}/>) : null}
      {failed ? <Button label="나중에 다시 시도하고 홈으로 가기" icon="home" variant="secondary" onPress={() => void cancel()}/>
        : <Button label={recovery ? '취소하고 홈으로 가기' : '가림 수정하기'} icon={recovery ? 'home' : 'edit'} variant="secondary" onPress={() => void cancel()}/>}
    </>}>
      <Stack.Screen options={{ headerShown: true, gestureEnabled: true, headerBackVisible: true }}/>
      {failed ? <>
        <StatusHero icon={failure?.notReady ? 'hourglass-top' : failure?.canRetry ? 'wifi-off' : 'error-outline'} tone="danger" shape="square"
          title={failure?.notReady ? '서버가 아직 준비 중이에요' : failure?.canRetry ? '안내문 전송이 잠시 멈췄어요' : '보내지 못했어요'}
          message={failure?.notReady ? '안내문 분석 기능이 곧 열려요. 지금은 예시 결과로 화면을 먼저 볼 수 있어요.' : failure?.message ?? '현재 처리 상태를 확인해 주세요.'}/>
        <View style={styles.card}>
          <View style={styles.statusHead}>
            <Icon name="checklist" size={26}/>
            <Text style={styles.statusTitle}>전송 현황 확인 (총 {visiblePreviews.length}장)</Text>
            {failedCount ? <Text style={styles.statusCount}>{failedCount}장 대기 중</Text> : null}
          </View>
          {visiblePreviews.map((uri, index) => {
            const bad = !!failure && (failure.failedPages.length === 0 || failure.failedPages.includes(index));
            return <View key={uri} style={[styles.statusRow, bad ? styles.statusRowBad : styles.statusRowGood]}>
              <Image source={{ uri }} style={styles.statusThumb} resizeMode="cover" accessibilityLabel={`${index + 1}장째 가린 사진`}/>
              <View style={{ flex: 1, gap: 4 }}>
                <Text style={styles.statusName}>{index + 1}장째</Text>
                {!failure ? <Badge label="처리 상태 확인 필요" icon="sync" tone="neutral"/>
                  : bad ? <Badge label="다시 보내기 필요" icon="error-outline" tone="danger"/> : <Badge label="전송 완료" icon="check" tone="success"/>}
              </View>
            </View>;
          })}
          {partialFailure ? <InfoBox tone="info" icon="shield" message="이미 보낸 장은 다시 보내지 않고, 보내지 못한 장만 다시 보내요."/> : null}
        </View>
        {failure?.canRetry ? <View style={styles.card}>
          <View style={styles.statusHead}>
            <Icon name="support-agent" size={26}/>
            <Text style={styles.statusTitle}>이렇게 해보시면 도움이 돼요</Text>
          </View>
          <Step n={1} text="휴대폰의 와이파이(Wi-Fi) 또는 모바일 데이터가 켜져 있는지 확인해 주세요."/>
          <Step n={2} text="전파 신호가 잘 닿는 곳에서 아래 다시 보내기 단추를 눌러 주세요."/>
        </View> : null}
        {__DEV__ && savedToFolder.current ? (<Text style={styles.devInfo}>개발용 폴더 저장은 완료됐어요 (data/redacted). 서버 전송 단계만 실패했어요.</Text>) : null}
        {failure?.failedPages.map(i => pages[i] && <Button key={i} label={`${i + 1}장째 다시 찍기`} icon="photo-camera" variant="secondary" onPress={() => void retake(i)} />)}
        {failure?.notReady ? (<Button label="예시 결과 먼저 보기" variant="secondary" onPress={() => void openResult(MOCK_PLAN_ID, [])}/>) : null}
        {recovery?.operationId ? (<Button label="처리 상태 확인" icon="sync" variant="secondary" onPress={() => void checkRecoveryStatus()}/>) : null}
        {recovery?.state === 'retryable' && recovery.userRetries >= MAX_USER_RETRIES ? (
          <InfoBox tone="caution" icon="error-outline" message="계속 처리되지 않아 확인이 필요해요. 담당자에게 문의해 주세요."/>
        ) : null}
        <Button label="안내문 다시 찍기" icon="photo-camera" variant="outline" onPress={() => void startOver('/upload')} />
        <Button label="일정 직접 입력하기" icon="edit-calendar" variant="outline" onPress={() => void startOver('/add')} />
      </> : <>
        <PageTitle eyebrow={<Badge label="보내기 전 확인" icon="verified-user" tone="neutral"/>}
          title={'개인정보를 가렸어요'} subtitle={'가려진 사진으로 병원 일정을 분석할게요.\n보내기 전에 한 번 더 확인해 주세요.'}/>
        {visiblePreviews.map((uri, index) => (<View key={uri} style={styles.previewCard}>
          <View style={styles.previewHead}>
            <Badge label="가린 사진" icon="check-circle" tone="success"/>
            <Badge label={`총 ${visiblePreviews.length}장 중 ${index + 1}번째`} tone="neutral"/>
          </View>
          <Image source={{ uri }} style={styles.preview} resizeMode="contain" accessibilityLabel={`${index + 1}장째 가린 사진`}/>
        </View>))}
        <View style={styles.consent}>
          <View style={styles.statusHead}>
            <View style={styles.shield}><Icon name="shield" size={22} color={colors.onPrimary}/></View>
            <Text style={styles.statusTitle}>보내기 전에 확인해 주세요</Text>
          </View>
          <ConsentLine title={`가린 사진 ${visiblePreviews.length}장만 보내요`} text="이름·번호가 가려졌는지 사진에서 한 번 더 확인해 주세요."/>
          <ConsentLine title="일정을 찾는 데만 써요" text="날짜·장소·준비물을 찾는 데만 씁니다."/>
          <ConsentLine title="내 일정과 준비 안내를 연결해요" text="예정 일정의 병원·검사명·날짜·시간을 서버로 보내 함께 비교해요. 연결은 이 휴대폰에 저장돼요."/>
          <ConsentLine title="서버 보관 안내" text="가린 사진·결과는 서버에 저장되며, 자동 삭제는 아직 보장되지 않아요."/>
          <ConsentLine title="가린 사진 보관" text="일정에 따른 보관 기한까지 사진을 다시 볼 수 있어요. 날짜를 확인할 수 없으면 저장 후 30일 동안 보관해요."/>
        </View>
      </>}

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

    </Screen>);
}
function Step({ n, text }: { n: number; text: string }) {
    return <View style={styles.step}>
      <View style={styles.stepNum}><Text style={styles.stepNumText}>{n}</Text></View>
      <Text style={styles.stepText}>{text}</Text>
    </View>;
}
/** 복구 기록에 남은 문서 ID와 장 묶음을 사진 보관용 목록으로 바꾼다 */
function withDocuments(record: RecoveryRecord) {
    return (record.pageGroups ?? []).map((pages, i) => ({ id: record.documentIds?.[i] ?? null, pages }));
}
function ConsentLine({ title, text }: { title: string; text: string }) {
    return <View style={styles.consentRow}>
      <Icon name="check" size={24} color={colors.success}/>
      <View style={{ flex: 1 }}>
        <Text style={styles.consentTitle}>{title}</Text>
        <Text style={styles.consentLine}>{text}</Text>
      </View>
    </View>;
}
const styles = StyleSheet.create({
    card: { backgroundColor: colors.card, borderRadius: 20, padding: spacing.md, gap: spacing.sm },
    thumbRow: { flexDirection: 'row', flexWrap: 'wrap', justifyContent: 'center', gap: spacing.sm },
    thumbCol: { alignItems: 'center', gap: 6 },
    thumb: { width: 88, height: 112, borderRadius: radius.button, backgroundColor: colors.surface },
    thumbBad: { opacity: 0.6 },
    thumbMark: { position: 'absolute', top: 6, right: 6, width: 32, height: 32, borderRadius: 16, alignItems: 'center', justifyContent: 'center' },
    thumbLabel: { color: colors.text, fontSize: fontSize.body, fontWeight: '700' },
    thumbLabelBad: { color: colors.danger },
    statusHead: { flexDirection: 'row', alignItems: 'center', gap: spacing.xs },
    statusTitle: { flex: 1, color: colors.text, fontSize: fontSize.heading, lineHeight: 28, fontWeight: '800' },
    statusCount: { color: colors.textSub, fontSize: fontSize.caption, fontWeight: '700' },
    statusRow: { flexDirection: 'row', alignItems: 'center', gap: spacing.sm, padding: spacing.sm, borderRadius: radius.card },
    statusRowGood: { backgroundColor: colors.surface },
    statusRowBad: { backgroundColor: colors.dangerBg },
    statusThumb: { width: 72, height: 72, borderRadius: radius.button, backgroundColor: colors.card },
    statusName: { color: colors.text, fontSize: fontSize.body, fontWeight: '800' },
    step: { flexDirection: 'row', alignItems: 'flex-start', gap: spacing.sm, padding: spacing.sm, borderRadius: radius.card, backgroundColor: colors.surface },
    stepNum: { width: 32, height: 32, borderRadius: 16, backgroundColor: colors.primary, alignItems: 'center', justifyContent: 'center' },
    stepNumText: { color: colors.onPrimary, fontSize: fontSize.caption, fontWeight: '800' },
    stepText: { flex: 1, color: colors.text, fontSize: fontSize.body, lineHeight: 26 },
    previewHead: { flexDirection: 'row', flexWrap: 'wrap', justifyContent: 'space-between', gap: spacing.xs },
    shield: { width: 36, height: 36, borderRadius: 10, backgroundColor: colors.primary, alignItems: 'center', justifyContent: 'center' },
    consentRow: { flexDirection: 'row', alignItems: 'flex-start', gap: spacing.xs },
    consentTitle: { color: colors.text, fontSize: fontSize.body, lineHeight: 26, fontWeight: '800' },
    ocrResults: { padding: spacing.md, gap: spacing.md, backgroundColor: colors.card, borderRadius: radius.card },
    ocrPage: { gap: spacing.sm },
    ocrTitle: { color: colors.text, fontSize: fontSize.bodyLarge, fontWeight: '800' },
    ocrText: { color: colors.text, fontSize: fontSize.body, lineHeight: 26 },
    reviewNotice: { color: colors.caution, fontSize: fontSize.body },
    previewCard: { backgroundColor: colors.card, borderRadius: 20, padding: spacing.md, gap: spacing.sm },
    preview: { width: '100%', height: 380, borderRadius: radius.button },
    consent: { backgroundColor: colors.surface, borderRadius: 20, padding: spacing.md, gap: spacing.sm },
    consentLine: { color: colors.textSub, fontSize: fontSize.body, lineHeight: 26 },
    bold: { fontWeight: '800' },
    devInfo: { color: colors.textSub, fontSize: 12, textAlign: 'center' },
});
