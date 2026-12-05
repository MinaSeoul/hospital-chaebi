import { isLoaded } from 'expo-font';
import { StyleSheet, Text, type TextProps } from 'react-native';

import { MAX_FONT_SCALE } from '../theme';

export function AppText({ style, ...props }: TextProps) {
  const weight = StyleSheet.flatten(style)?.fontWeight;
  const n = weight === 'bold' ? 700 : Number(weight);
  const family = n >= 800 ? 'PretendardExtraBold' : n >= 600 ? 'PretendardBold' : 'Pretendard';
  return <Text lineBreakStrategyIOS="hangul-word" maxFontSizeMultiplier={MAX_FONT_SCALE} {...props} style={[style, isLoaded(family) && { fontFamily: family, fontWeight: 'normal' }]} />;
}
