import { isLoaded } from 'expo-font';
import { StyleSheet, Text, type TextProps } from 'react-native';

export function AppText({ style, ...props }: TextProps) {
  const weight = StyleSheet.flatten(style)?.fontWeight;
  const family = weight === 'bold' || Number(weight) >= 600 ? 'PretendardBold' : 'Pretendard';
  return <Text {...props} style={[style, isLoaded(family) && { fontFamily: family, fontWeight: 'normal' }]} />;
}
