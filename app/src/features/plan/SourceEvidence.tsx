import { useState } from 'react';
import { StyleSheet, View } from 'react-native';
import { AppText as Text } from '../../components/AppText';
import { Button } from '../../components/Button';
import { IconRow } from '../../components/Blocks';
import { useGuidePhotos } from '../archive/guidePhotos';
import { colors, radius, shadow, spacing, typo } from '../../theme';
import { EvidencePhotoViewer } from './EvidencePhotoViewer';
import { tidyText } from './tidyText';
import { evidencePhotoGroups } from './evidencePhotos';
import type { EvidenceView } from './viewModel';

export function SourceEvidence({ evidence, planId, collapsed = false }: {
  evidence: readonly EvidenceView[];
  planId: string;
  collapsed?: boolean;
}) {
  const photos = useGuidePhotos()[planId];
  const [open, setOpen] = useState(false);
  const groups = evidencePhotoGroups(evidence);
  const items = groups.flat();
  return <View style={styles.source}>
    {!collapsed ? <>
      <Text style={styles.title}>안내문에 적힌 내용</Text>
      {items.map(item => <IconRow key={item.id} icon="description" tone="default">{tidyText(item.text)}</IconRow>)}
    </> : null}
    {items.length ? <Button label="안내문 사진·내용 보기" icon="image" variant="outline" onPress={() => setOpen(true)} />
      : <Text style={styles.empty}>확인할 수 있는 원문 문장이 없어요.</Text>}
    {open ? <EvidencePhotoViewer key={planId} evidence={items} photos={photos} onClose={() => setOpen(false)} /> : null}
  </View>;
}

const styles = StyleSheet.create({
  source: { gap: spacing.sm, padding: spacing.md, borderRadius: 20, backgroundColor: colors.card, ...shadow.card },
  title: { flexShrink: 1, fontSize: typo.body.fontSize, fontWeight: '700', color: colors.text },
  empty: { padding: spacing.sm, borderRadius: radius.button, backgroundColor: colors.surface, ...typo.small, color: colors.textSub },
});
