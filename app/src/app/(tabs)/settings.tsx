import { Screen } from '../../components/Screen';
import { SectionTitle } from '../../components/SectionTitle';
import { Card } from '../../components/Card';
import { AppText as Text } from '../../components/AppText';
import { typo } from '../../theme';

export default function Settings() {
  return <Screen>
    <SectionTitle>사용법</SectionTitle>
    <Card>
      <Text style={typo.heading}>안내문은 어떻게 찍나요?</Text>
      <Text style={typo.body}>아래 가운데 ‘촬영’을 눌러 주세요. 사진이 여러 장이면 같은 안내문에 속한 장을 묶고, 개인정보가 가려졌는지 확인한 뒤 보내세요.</Text>
    </Card>
    <Card>
      <Text style={typo.heading}>찍은 안내문은 어디서 보나요?</Text>
      <Text style={typo.body}>‘보관함’에서 분석 결과를 다시 열 수 있어요. 저장한 일정은 ‘홈’이나 ‘달력’에서 확인하세요.</Text>
    </Card>
    <SectionTitle>앱 사용 문의</SectionTitle>
    <Text style={typo.body}>문의 채널을 준비하고 있어요.</Text>
    <SectionTitle>내 일정 보관</SectionTitle>
    <Text style={typo.body}>일정과 체크한 준비사항은 이 휴대폰에 저장돼요. 앱을 지우거나 휴대폰을 바꾸면 자동으로 옮겨지지 않아요.</Text>
  </Screen>;
}
