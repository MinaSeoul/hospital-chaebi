import { tidyText } from './tidyText';
import { useRef, useState } from 'react';
import { ScrollView, View } from 'react-native';
import { AppText as Text } from '../../components/AppText';
import { BottomSheet, InfoBox } from '../../components/Blocks';
import { Button } from '../../components/Button';
import { spacing, typo } from '../../theme';
import { confirmInstruction } from './planStore';
import { SourceEvidence } from './SourceEvidence';
import { stripListMarks } from './tidyText';
import type { InstructionView } from './viewModel';

export function InstructionContentReview({ planId, item }: { planId: string; item: InstructionView }) {
  const [open, setOpen] = useState(false);
  const [busy, setBusy] = useState(false);
  const [failed, setFailed] = useState(false);
  const saving = useRef(false);
  if (!(item.contentReview?.needsReview ?? (item.review.kind === 'content' && item.review.needsReview))) return null;
  async function confirm() {
    if (saving.current) return;
    saving.current = true; setBusy(true); setFailed(false);
    try { await confirmInstruction(planId, item.id); setOpen(false); }
    catch { setFailed(true); }
    finally { saving.current = false; setBusy(false); }
  }
  return <>
    <Button label="안내 내용 확인하기" variant="outline" onPress={() => { setFailed(false); setOpen(true); }} />
    <BottomSheet visible={open} onClose={() => { if (!busy) setOpen(false); }} title="안내문과 같은 내용인가요?" icon="fact-check"
      message="아래 내용과 조건을 안내문에서 확인해 주세요. 다르거나 잘 모르겠으면 확인하지 않고 닫아도 돼요.">
      <View style={{ gap: spacing.sm }}>
        <ScrollView style={{ maxHeight: 280 }} contentContainerStyle={{ gap: spacing.sm }}>
          <Text style={typo.body}>{stripListMarks(item.text)}</Text>
          {item.condition ? <Text style={typo.body}>해당하는 경우: {item.condition}</Text> : null}
          <SourceEvidence planId={planId} evidence={item.evidence} />
        </ScrollView>
        {failed ? <InfoBox tone="caution" message="확인 내용을 저장하지 못했어요. 다시 시도해 주세요." /> : null}
        <Button label={busy ? '저장 중' : '원문과 같아요'} disabled={busy} onPress={() => void confirm()} />
        <Button label="확인하지 않고 닫기" variant="link" disabled={busy} onPress={() => setOpen(false)} />
      </View>
    </BottomSheet>
  </>;
}
