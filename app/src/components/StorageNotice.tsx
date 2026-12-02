import { useState, useSyncExternalStore } from 'react';
import { storageGuard } from '../features/schedule/storage';
import { InfoBox } from './Blocks';
import { Button } from './Button';

export function StorageNotice() {
  const state = useSyncExternalStore(storageGuard.subscribe, storageGuard.snapshot, storageGuard.snapshot);
  const [busy, setBusy] = useState(false);
  if (state.readFailed) return <InfoBox tone="caution" title="저장된 내용을 읽지 못했어요"
    message="기존 내용을 덮어쓰지 않도록 저장을 멈췄어요. 변경을 계속하기 전에 앱을 다시 열어 주세요." />;
  if (!state.writeFailed) return null;
  return <InfoBox tone="caution" title="변경 내용이 아직 기기에 저장되지 않았어요"
    message="지금 앱을 닫으면 변경 내용이 사라질 수 있어요. 저장을 다시 시도해 주세요.">
    <Button label={busy ? '저장 중' : '저장 다시 시도'} disabled={busy} variant="secondary" onPress={() => {
      setBusy(true); void storageGuard.retry().finally(() => setBusy(false));
    }} />
  </InfoBox>;
}
