import MaterialIcons from '@expo/vector-icons/MaterialIcons';
import type { ComponentProps } from 'react';

import { colors } from '../theme';

export type IconName = ComponentProps<typeof MaterialIcons>['name'];

/**
 * 시안(Material Symbols)과 같은 계열의 아이콘. 뜻은 항상 옆의 한국어 라벨로도 전달하므로
 * 화면 읽기 프로그램에서는 아이콘을 건너뛴다.
 */
export function Icon({ name, size = 24, color = colors.primary }: { name: IconName; size?: number; color?: string }) {
  return (
    <MaterialIcons
      name={name}
      size={size}
      color={color}
      accessible={false}
      importantForAccessibility="no"
      accessibilityElementsHidden
    />
  );
}
