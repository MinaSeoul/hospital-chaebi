import { View } from 'react-native';
import { InfoBox } from '../../components/Blocks';
import type { InstructionView } from './viewModel';

export function ReferenceInstructions({ items }: { items: InstructionView[] }) {
  const titles = [...new Set(items.flatMap(item => item.referenceTitle ? [item.referenceTitle] : []))];
  if (!titles.length) return null;
  return <View>
    <InfoBox tone="neutral" icon="info-outline" title={titles.join(' · ')}
      message="이용하실 때 안내문 사진에서 자세한 내용을 볼 수 있어요. 따로 완료 표시를 하지 않아도 돼요." />
  </View>;
}
