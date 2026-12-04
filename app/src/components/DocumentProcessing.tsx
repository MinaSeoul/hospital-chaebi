import { useEffect, useRef, useState } from 'react';
import { AccessibilityInfo, Animated, Easing, ScrollView, StyleSheet, View } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { colors } from '../theme';
import { AppText as Text } from './AppText';
import { Icon } from './Icon';

const mint = '#E6F8EF';
const scanGreen = '#006C52';

function ScanLine({ travel, privacy }: { travel: number; privacy: boolean }) {
  const position = useRef(new Animated.Value(0)).current;
  const [reduceMotion, setReduceMotion] = useState(true);
  useEffect(() => {
    let active = true;
    void AccessibilityInfo.isReduceMotionEnabled().then(value => { if (active) setReduceMotion(value); });
    const listener = AccessibilityInfo.addEventListener('reduceMotionChanged', setReduceMotion);
    return () => { active = false; listener.remove(); };
  }, []);
  useEffect(() => {
    position.setValue(reduceMotion ? travel / 2 : 0);
    if (reduceMotion) return;
    const move = (toValue: number) => Animated.timing(position, {
      toValue, duration: 1200, easing: Easing.inOut(Easing.ease), useNativeDriver: true, isInteraction: false,
    });
    const loop = Animated.loop(Animated.sequence([move(travel), move(0)]));
    loop.start();
    return () => loop.stop();
  }, [position, reduceMotion, travel]);
  return <Animated.View style={[s.beam, { transform: [{ translateY: position }] }]}>
    <View style={[s.trail, privacy && s.privacyTrail]}/>
    <View style={{ height: privacy ? 2.5 : 2, backgroundColor: privacy ? colors.brand : scanGreen }}/>
  </Animated.View>;
}

function Corners({ privacy = false }: { privacy?: boolean }) {
  const size = privacy ? 24 : 16;
  const inset = privacy ? -6 : 12;
  return <>{[true, false].flatMap(top => [true, false].map(left =>
    <View key={String(top) + String(left)} style={{
      position: 'absolute', width: size, height: size, borderColor: privacy ? colors.brand : scanGreen,
      ...(top ? { top: inset, borderTopWidth: 3 } : { bottom: inset, borderBottomWidth: 3 }),
      ...(left ? { left: inset, borderLeftWidth: 3 } : { right: inset, borderRightWidth: 3 }),
      borderTopLeftRadius: top && left ? 5 : 0, borderTopRightRadius: top && !left ? 5 : 0,
      borderBottomLeftRadius: !top && left ? 5 : 0, borderBottomRightRadius: !top && !left ? 5 : 0,
    }}/>,
  ))}</>;
}

function PrivacyPaper() {
  return <View style={s.frame} accessibilityElementsHidden importantForAccessibility="no-hide-descendants">
    <Corners privacy/>
    <View style={s.paper}>
      <View style={s.paperHeader}><Icon name="local-hospital" size={14} color={colors.brand}/>
        <View style={[s.rule, { width: 64, backgroundColor: '#B5D7CB' }]}/>
        <View style={[s.rule, { width: 28, marginLeft: 'auto' }]}/>
      </View>
      <View style={s.rule}/><View style={s.row}><View style={[s.rule, { flex: 1, backgroundColor: '#D4E8DE' }]}/><View style={[s.rule, { flex: 2 }]}/></View>
      <View style={[s.rule, { width: '80%' }]}/>
      <View style={s.row}>{[0, 1].map(i => <View key={i} style={s.mask}><View style={s.dot}/><View style={s.maskLine}/></View>)}</View>
      <View style={s.paperFoot}><View style={s.barcode}>{[2,1,3,1,2,3,1,2].map((width, i) =>
        <View key={i} style={{ width, height: 19, backgroundColor: '#829990' }}/>)}</View>
        <View style={s.seal}><Icon name="verified" size={14} color={colors.brand}/></View>
      </View>
      <ScanLine privacy travel={186}/>
    </View>
    <View style={s.shield}><Icon name="security" size={20} color="white"/></View>
  </View>;
}

export function PrivacyProcessing({ progress }: { progress: string }) {
  return <SafeAreaView style={s.screen}>
    <ScrollView contentContainerStyle={s.privacyPage}>
      <Text accessibilityRole="header" style={s.nav}>안내문 찍기</Text>
      <View style={s.main}>
        <PrivacyPaper/>
        <View style={s.badge}><View style={s.dot}/><Text style={s.badgeText}>안심 자동 가림 중</Text></View>
        <Text accessibilityRole="header" style={s.title}>가릴 정보를 찾고 있어요</Text>
        <Text style={s.description}>{'주민등록번호, 이름, 바코드를\n자동으로 안전하게 가립니다'}</Text>
        <Text accessibilityLabel={`잠시만 기다려 주세요. ${progress}`} style={s.wait}>잠시만 기다려 주세요 (약 2~3초 소요)</Text>
      </View>
      <View style={s.footer}><View style={s.footerIcon}><Icon name="verified-user" color={colors.brand}/></View>
        <View style={{ flex: 1 }}><Text style={s.footerTitle}>안심하고 이용하세요</Text>
          <Text style={s.footerText}>{'가려진 정보만 안전하게 처리되며,\n원본 사진은 외부에 절대 저장되지 않아요'}</Text>
        </View>
      </View>
    </ScrollView>
  </SafeAreaView>;
}

export function SendingProgress({ title, progress }: { title: string; progress?: string }) {
  return <SafeAreaView style={s.screen}>
    <ScrollView contentContainerStyle={s.sendPage}>
      <View style={s.sendHeader}><Icon name="local-hospital" color={scanGreen}/><Text style={s.sendLabel}>병원 일정 분석</Text></View>
      <View style={s.sendPaper} accessibilityElementsHidden importantForAccessibility="no-hide-descendants">
        <Corners/><ScanLine privacy={false} travel={281}/>
        <View style={s.scanIcon}><Icon name="document-scanner" color={scanGreen}/></View>
        {[80, 56, 40].map(width => <View key={width} style={[s.rule, { width, height: 6, backgroundColor: '#E0F2EA' }]}/>)}
      </View>
      <Text accessibilityRole="header" accessibilityLiveRegion="polite" accessibilityLabel={progress && `${title}. ${progress}`} style={s.sendTitle}>{title}</Text>
      <Text style={s.sendDescription}>잠시만 기다려 주세요</Text>
      <View style={s.lock}><Icon name="lock" size={16} color={colors.textSub}/><Text style={s.lockText}>개인정보 안심 보호 중</Text></View>
    </ScrollView>
  </SafeAreaView>;
}

const s = StyleSheet.create({
  screen: { flex: 1, backgroundColor: colors.background },
  privacyPage: { flexGrow: 1, width: '100%', maxWidth: 430, alignSelf: 'center', paddingHorizontal: 20, paddingBottom: 16 },
  nav: { minHeight: 48, textAlign: 'center', paddingVertical: 10, fontSize: 19, fontWeight: '700', color: colors.text },
  main: { flexGrow: 1, alignItems: 'center', justifyContent: 'center', paddingVertical: 24 },
  frame: { width: 230, height: 210, alignItems: 'center', justifyContent: 'center', marginBottom: 24 },
  paper: { width: 190, height: 190, borderRadius: 12, borderWidth: 1, borderColor: '#D5E7DE', backgroundColor: 'white',
    overflow: 'hidden', padding: 14, gap: 6, boxShadow: '0px 6px 16px rgba(31,75,62,0.12)' },
  paperHeader: { flexDirection: 'row', gap: 4, alignItems: 'center', borderBottomWidth: 1, borderColor: '#E8F1EC', paddingBottom: 4, marginBottom: 6 },
  rule: { height: 8, backgroundColor: '#EBF3EF', borderRadius: 4 },
  row: { flexDirection: 'row', gap: 6 },
  mask: { flex: 1, height: 20, borderRadius: 4, borderWidth: 1, borderStyle: 'dashed', borderColor: '#91CCB7', backgroundColor: mint,
    flexDirection: 'row', alignItems: 'center', paddingHorizontal: 6, gap: 4, marginTop: 6 },
  dot: { width: 8, height: 8, borderRadius: 4, backgroundColor: colors.brand },
  maskLine: { flex: 1, height: 6, backgroundColor: '#A2D7C4', borderRadius: 3 },
  paperFoot: { marginTop: 'auto', flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center' },
  barcode: { flexDirection: 'row', gap: 2, padding: 3, backgroundColor: '#F7FAF8' },
  seal: { borderWidth: 1, borderStyle: 'dashed', borderColor: colors.brand, width: 24, height: 24, borderRadius: 12, alignItems: 'center', justifyContent: 'center' },
  shield: { position: 'absolute', bottom: -8, right: -8, width: 40, height: 40, borderRadius: 12, borderWidth: 2,
    borderColor: 'white', backgroundColor: colors.primary, alignItems: 'center', justifyContent: 'center' },
  beam: { position: 'absolute', left: 0, right: 0, top: 0 },
  trail: { position: 'absolute', width: '100%', height: 48, experimental_backgroundImage: 'linear-gradient(to bottom, rgba(143,246,209,0.4), transparent)' },
  privacyTrail: { top: -32, height: 64, experimental_backgroundImage: 'linear-gradient(to bottom, transparent, rgba(46,156,124,0.25), transparent)' },
  badge: { flexDirection: 'row', alignItems: 'center', gap: 8, borderWidth: 1, borderColor: '#C1E7D7', backgroundColor: mint, borderRadius: 20, paddingHorizontal: 14, paddingVertical: 6, marginBottom: 12 },
  badgeText: { fontWeight: '700', fontSize: 14, color: scanGreen },
  title: { color: colors.text, fontWeight: '700', fontSize: 25, lineHeight: 32, textAlign: 'center' },
  description: { marginTop: 12, color: colors.textSub, textAlign: 'center', fontSize: 17, lineHeight: 27 },
  wait: { marginTop: 10, color: scanGreen, fontWeight: '600', fontSize: 15, textAlign: 'center' },
  footer: { backgroundColor: mint, borderWidth: 1, borderColor: colors.primarySoft, borderRadius: 16, padding: 16, gap: 14, flexDirection: 'row', alignItems: 'center' },
  footerIcon: { backgroundColor: 'white', borderRadius: 12, width: 40, height: 40, alignItems: 'center', justifyContent: 'center' },
  footerTitle: { fontSize: 15, fontWeight: '700', color: colors.primary },
  footerText: { fontSize: 14, lineHeight: 20, marginTop: 2, color: colors.textSub },
  sendPage: { paddingHorizontal: 24, paddingTop: 8, paddingBottom: 32, alignItems: 'center' },
  sendHeader: { alignSelf: 'stretch', flexDirection: 'row', alignItems: 'center', gap: 8, paddingBottom: 16 },
  sendLabel: { fontSize: 22, lineHeight: 32, fontWeight: '700', color: '#033428' },
  sendPaper: { width: 200, height: 283, marginTop: 136, marginBottom: 16, borderRadius: 8, backgroundColor: 'white', overflow: 'hidden',
    alignItems: 'center', justifyContent: 'center', gap: 6, boxShadow: '0px 1px 3px rgba(0,0,0,0.1)' },
  scanIcon: { width: 48, height: 48, borderRadius: 8, backgroundColor: '#E0F2EA', alignItems: 'center', justifyContent: 'center', marginBottom: 6 },
  sendTitle: { color: '#0F1E1A', textAlign: 'center', fontSize: 24, lineHeight: 34, fontWeight: '700' },
  sendDescription: { marginTop: 8, fontSize: 18, lineHeight: 29, color: '#414845', textAlign: 'center' },
  lock: { marginTop: 48, flexDirection: 'row', gap: 8, alignItems: 'center' },
  lockText: { color: colors.textSub, fontSize: 13, fontWeight: '600' },
});
