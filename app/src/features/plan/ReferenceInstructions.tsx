import { tidyText } from './tidyText';
import { StyleSheet, View } from 'react-native';
import { InfoBox } from '../../components/Blocks';
import { spacing } from '../../theme';
import { stripListMarks } from './tidyText';
import type { InstructionView } from './viewModel';

export function ReferenceInstructions({ items }: { items: InstructionView[] }) {
  const titles = [...new Set(items.flatMap(item => item.referenceTitle ? [item.referenceTitle] : []))];
  const information = items.filter(item => item.informational);
  if (!titles.length && !information.length) return null;
  return <View style={styles.list}>
    {information.map(item => <InfoBox key={item.id} tone="neutral" icon="info-outline"
      title={`${item.categoryLabel} 안내`} message={stripListMarks(item.text)} />)}
    {titles.length ? <InfoBox tone="neutral" icon="info-outline" title={titles.join(' · ')}
      message="이용하실 때 안내문 사진에서 자세한 내용을 볼 수 있어요. 따로 완료 표시를 하지 않아도 돼요." /> : null}
  </View>;
}

const styles = StyleSheet.create({ list: { gap: spacing.sm } });
