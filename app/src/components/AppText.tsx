import { isLoaded } from 'expo-font';
import { StyleSheet, Text, type TextProps } from 'react-native';

export function AppText({ style, ...props }: TextProps) {
  const weight = StyleSheet.flatten(style)?.fontWeight;
  const n = weight === 'bold' ? 700 : Number(weight);
  const family = n >= 800 ? 'PretendardExtraBold' : n >= 600 ? 'PretendardBold' : 'Pretendard';
  return <Text lineBreakStrategyIOS="hangul-word" {...props} style={[style, isLoaded(family) && { fontFamily: family, fontWeight: 'normal' }]} />;
}
