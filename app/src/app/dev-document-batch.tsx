import { Redirect, Stack, useLocalSearchParams } from 'expo-router';
import * as FileSystem from 'expo-file-system/legacy';
import { useEffect, useRef, useState, type ComponentRef } from 'react';
import { AppState, Image, PixelRatio, Platform, Text, View, useWindowDimensions } from 'react-native';
import { captureRef, releaseCapture } from 'react-native-view-shot';
import { albumCapture } from '../features/documentCapture/albumCapture';
import { BatchStageError, createBatchProcessor, parseBatchManifest, validBatchId } from '../features/redaction/batchWorkflow';
import { createScannedWorkingCopy, deleteWorkingCopy } from '../features/redaction/fileCleanup';
import { detectBarcodeMasks } from '../features/redaction/localBarcodes';
import { recognizeKoreanText } from '../features/redaction/localOcr';
import { MaskLayer } from '../features/redaction/MaskLayer';
import { detectPrivacyMasksBatch } from '../features/redaction/piiDetector';
import { outputSize, REDACTED_JPEG_QUALITY } from '../features/redaction/redactImage';
import type { LocalImage, NormalizedRect } from '../features/redaction/types';

let activeRun: string | null = null;
type Frame = { image: LocalImage; masks: NormalizedRect[] };

export default function BatchRoute() {
  const { run } = useLocalSearchParams<{ run?: string }>();
  if (!__DEV__ || Platform.OS !== 'android' || !validBatchId(run)) return <Redirect href="/" />;
  return <BatchRunner key={run} run={run} />;
}

function BatchRunner({ run }: { run: string }) {
  const [frame, setFrame] = useState<Frame | null>(null);
  const [status, setStatus] = useState('일괄 처리 준비');
  const target = useRef<ComponentRef<typeof View>>(null);
  const imageReady = useRef<null | { resolve(): void; reject(): void }>(null);
  const dimensions = useWindowDimensions();
  const width = frame ? Math.min(dimensions.width - 32, (dimensions.height - 220) * frame.image.width / frame.image.height) : 1;
  const height = frame ? width * frame.image.height / frame.image.width : 1;

  useEffect(() => {
    if (activeRun) { setStatus('다른 일괄 처리가 진행 중입니다.'); return; }
    activeRun = run;
    let cancelled = false;
    const root = `${FileSystem.cacheDirectory}dev-document-batch/${run}/`;
    const subscription = AppState.addEventListener('change', state => { if (state !== 'active') cancelled = true; });
    const checkActive = () => { if (cancelled) throw new Error('Batch cancelled'); };
    const write = async (name: string, value: unknown) => {
      await FileSystem.writeAsStringAsync(root + name + '.tmp', JSON.stringify(value));
      await FileSystem.moveAsync({ from: root + name + '.tmp', to: root + name });
    };
    const process = createBatchProcessor({
      prepare: createScannedWorkingCopy,
      detect: image => { checkActive(); return albumCapture.detect(image); },
      correct: (image, quad) => albumCapture.correct(image, quad, () => !cancelled),
      recognize: image => { checkActive(); return recognizeKoreanText(image.uri, image.width, image.height); },
      codes: image => { checkActive(); return detectBarcodeMasks(image); },
      privacy: detectPrivacyMasksBatch,
      remove: deleteWorkingCopy,
      async save(image, masks, destination) {
        checkActive();
        await new Promise<void>((resolve, reject) => {
          const timer = setTimeout(() => { imageReady.current = null; reject(new Error('Image load timeout')); }, 15000);
          imageReady.current = {
            resolve: () => { clearTimeout(timer); resolve(); },
            reject: () => { clearTimeout(timer); reject(new Error('Image load failed')); },
          };
          setFrame({ image, masks });
        });
        await new Promise<void>(resolve => requestAnimationFrame(() => requestAnimationFrame(() => resolve())));
        checkActive();
        if (!target.current) throw new Error('Missing capture view');
        const size = outputSize(image);
        const scale = Platform.OS === 'ios' ? PixelRatio.get() : 1;
        let temporary: string | undefined;
        try {
          temporary = await captureRef(target.current, { format: 'jpg', result: 'tmpfile', quality: REDACTED_JPEG_QUALITY,
            width: size.width / scale, height: size.height / scale });
          checkActive();
          await FileSystem.copyAsync({ from: temporary, to: destination });
          return size;
        } finally { if (temporary) releaseCapture(temporary); }
      },
    });
    void (async () => {
      try {
        if (!(await FileSystem.getInfoAsync(root + 'manifest.json')).exists) {
          setStatus('종료된 일괄 처리입니다. PC에서 새 작업을 실행해 주세요.');
          return;
        }
        const manifest = parseBatchManifest(JSON.parse(await FileSystem.readAsStringAsync(root + 'manifest.json')));
        await FileSystem.makeDirectoryAsync(root + 'out/', { intermediates: true });
        const results: unknown[] = [];
        for (const [index, item] of manifest.items.entries()) {
          checkActive();
          const file = root + 'out/' + item.id + '.jpg';
          if ((await FileSystem.getInfoAsync(root + 'out/' + item.id + '.json')).exists) {
            throw new Error('Run already processed; use a new run ID');
          }
          setStatus(`${index + 1}/${manifest.items.length} · ${item.id}`);
          const started = Date.now();
          let result: unknown;
          try {
            result = { id: item.id, ...await process(root + 'in/' + item.file, file), elapsedMs: Date.now() - started };
          } catch (error) {
            await FileSystem.deleteAsync(file, { idempotent: true });
            result = { id: item.id, status: 'failed', stage: error instanceof BatchStageError ? error.stage : 'unknown' };
          }
          await write('out/' + item.id + '.json', result);
          results.push(result);
          await FileSystem.deleteAsync(root + 'in/' + item.file, { idempotent: true });
        }
        await write('complete.json', { version: 1, results });
        if (!cancelled) { setFrame(null); setStatus(`${results.length}장 처리 완료 · 결과는 검수 전입니다.`); }
      } catch (error) {
        await write('aborted.json', { status: 'aborted', reason: error instanceof Error ? error.message : 'unknown' });
        if (!cancelled) setStatus('처리가 중단됐습니다. PC 실행 기록을 확인하세요.');
      } finally { activeRun = null; subscription.remove(); }
    })();
    return () => { cancelled = true; imageReady.current?.reject(); imageReady.current = null; };
  }, [run]);

  return <View style={{ flex: 1, padding: 16, alignItems: 'center', backgroundColor: '#eee' }}>
    <Stack.Screen options={{ title: '개발용 문서 일괄 처리', gestureEnabled: false }} />
    <Text style={{ marginBottom: 12 }}>{status}</Text>
    <Text style={{ marginBottom: 16 }}>USB 연결과 화면 켜짐을 유지하세요.</Text>
    {frame && <View ref={target} collapsable={false} style={{ width, height, backgroundColor: 'white' }}>
      <Image key={frame.image.uri} source={{ uri: frame.image.uri }} resizeMode="stretch" fadeDuration={0} style={{ width, height }}
        onLoad={() => { imageReady.current?.resolve(); imageReady.current = null; }}
        onError={() => { imageReady.current?.reject(); imageReady.current = null; }} />
      <MaskLayer masks={frame.masks} width={width} height={height} />
    </View>}
  </View>;
}
