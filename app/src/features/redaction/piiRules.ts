export type PiiKind = 'name' | 'patient_id' | 'rrn' | 'birth' | 'age_sex' | 'phone' | 'address' | 'card' | 'diagnosis';
export const KIND_LABELS: Record<PiiKind, string> = {
    name: '이름',
    patient_id: '환자번호',
    rrn: '주민등록번호',
    birth: '생년월일',
    age_sex: '나이·성별',
    phone: '개인 연락처',
    address: '주소',
    card: '카드번호',
    diagnosis: '병명',
};
export const PII_LABELS: {
    kind: PiiKind;
    words: string[];
}[] = [
    { kind: 'name', words: ['성명', '환자성명', '이름', '환자명', '고객명', '고객성명', '검진자명', '수진자명'] },
    { kind: 'patient_id', words: ['등록번호', '환자번호', '병원등록번호', '병록번호', '진찰카드번호', '차트번호'] },
    { kind: 'rrn', words: ['주민번호', '주민등록번호'] },
    { kind: 'birth', words: ['생년월일', '출생일'] },
    { kind: 'age_sex', words: ['연령', '나이', '성별', '나이성별', '성별나이', 'SA'] },
    { kind: 'phone', words: ['연락처', '연락가능한번호', '휴대폰', '휴대전화', '핸드폰', '자택전화', '집전화', '자택전화번호', '집전화번호'] },
    { kind: 'address', words: ['주소', '자택주소', '집주소'] },
    { kind: 'card', words: ['카드번호', '승인번호'] },
    { kind: 'diagnosis', words: ['임상소견', '진단명', '상병명'] },
];
export const LABEL_PREFIXES = ['병원', '환자', '고객', '검진자', '수진자', '보호자'];
export const KEEP_LABELS = [
    '진료의', '진료의사', '진료교수', '의사명', '처방의', '담당의', '담당의사', '담당교수',
    '담당치료사', '치료사', '의뢰의', '진료과진료의', '수납확인', '대표자', '주치의',
    '사업자등록번호', '사업자번호', '사업장소재지', '대표전화', '대표번호', '문의', '전화번호', '병원주소',
    '진료과', '진료과명', '의뢰과', '진료일', '진료일자', '진료일시', '진료시간', '예약일', '예약일시',
    '예약일자', '예약시간', '검사일자', '재진일', '입원예정일', '퇴원일', '출력일시', '출력일자',
    '검사명', '검사실', '진료실', '위치', '장소', '진료장소', '검진장소', '내원장소', '가실곳', '가셔야할곳',
    '접수', '순서', '항목', '진단료', '진단서',
];
export const STAFF_SUFFIXES = ['교수', '의사', '원장', '선생님', '치료사', '간호사'];
export const NOT_NAME_BEFORE_NIM = ['고객', '환자', '보호자', '회원', '여러분', '하나', '선생', '교수', '검진자', '산모', '수진자'];
export const NOT_NAME_WORDS = ['오픈카드', '재진', '초진', '신환', '외래', '입원', '수납', '미수납', '진료', '검사', '예약', '접수', '본관', '별관', '신관'];
export const GLUED_NAME_EXCLUDE = ['이름'];
export const NOT_NAME_SUFFIXES = ['과', '센터', '실', '병원', '병동', '층', '관', '팀', '부'];
export const LABEL_BULLET = /^[1lIㅣ|ㆍ]/;
// 병원에서만 쓰는 단어. 주소와 같은 줄과 위아래 줄에서 본다. '병원등록번호' 같은 환자 칸 이름은 제외한다.
export const HOSPITAL_ONLY_CONTEXT = /(병원(?!\s*등록\s*번호)|의료원|센터|오시는\s*길|약도|응급실|대표\s*(?:번호|전화))/;
// 전화 단서. 환자 칸에도 집 전화가 있으므로 같은 줄에서만, 환자 칸 이름이 없을 때만 본다.
export const HOSPITAL_PHONE_CONTEXT = /(전화|TEL|☎|(?:^|\D)0[2-9]\d?-\d{3,4}-\d{4})/i;
export const RE_RRN = /(?:^|\D)\d{2}(?:0[1-9]|1[0-2]|\*\*)(?:0[1-9]|[12]\d|3[01]|\*\*)\s*-\s*[1-4*]/;
export const RE_MOBILE = /01[016789][-\s.)]?\d{3,4}[-\s.]?\d{4}/;
export const PHONE_SAFE_CONTEXT = /(대표|문의|예약|콜센터|상담|변경|ARS)/;
export const RE_CARD = /\d{4}-[\d*]{4}-[\d*]{4}-\d{4}/;
export const RE_DATE = /(19\d{2}|20\d{2})\s?[-./년]\s?\d{1,2}\s?[-./월]\s?\d{1,2}/;
export const BIRTH_YEARS_BEFORE_NOW = 12;
export const RE_AGE_SEX = /[(\[]?(?:[MF남여]\/\d{1,3}세?|\d{1,3}세?\/[MF남여]|\d{1,3}\([MF남여]\)|\/\d{1,3}세\)?)[)\]]?/;
export const RE_ID_LIKE = /^(TEST-|[A-Z]{1,2})?\d{7,10}$/;
