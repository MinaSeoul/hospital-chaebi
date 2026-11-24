import { BIRTH_YEARS_BEFORE_NOW, GLUED_NAME_EXCLUDE, HOSPITAL_ONLY_CONTEXT, HOSPITAL_PHONE_CONTEXT, KEEP_LABELS, KIND_LABELS, LABEL_BULLET, LABEL_PREFIXES, NOT_NAME_BEFORE_NIM, NOT_NAME_SUFFIXES, NOT_NAME_WORDS, PHONE_SAFE_CONTEXT, PII_LABELS, type PiiKind, RE_AGE_SEX, RE_CARD, RE_DATE, RE_ID_LIKE, RE_MOBILE, RE_RRN, STAFF_SUFFIXES, } from './piiRules';
import type { NormalizedRect, OCRElement, OCRLine, OcrFrame } from './types';
export type KnownValues = {
    ids: string[];
    names: string[];
    births: string[];
};
type Candidate = {
    kind: PiiKind;
    reason: string;
    frame: OcrFrame;
    weak?: boolean;
};
type LabelHit = {
    kind: PiiKind;
    start: number;
    end: number;
    word: string;
};
const RE_STAFF = new RegExp(`^[가-힣]{2,4}(${STAFF_SUFFIXES.join('|')})`);
// 띄어쓰기와 기호를 지운 형태로 비교. OCR은 ':'를 ';'로 자주 잘못 읽는다.
const compact = (s: string) => s.replace(/[\s=:：;；·.\-\[\]()\/■□◆◇▶▣☆★※•]/g, '');
const compactName = (s: string) => {
    const text = compact(s);
    const value = text.replace(/^[|│┃]+|[|│┃]+$/g, '');
    // 테두리를 지운 다음 칸의 항목명이 환자 이름으로 해석되지 않게 한다.
    return value !== text && (isLabel(value) || KEEP_LABELS.some((label) => value.startsWith(label))) ? text : value;
};
const clamp01 = (v: number) => Math.max(0, Math.min(1, v));
const overlap = (a: OcrFrame, b: OcrFrame) => a.x < b.x + b.w && b.x < a.x + a.w && a.y < b.y + b.h && b.y < a.y + a.h;
function editDistance(a: string, b: string): number {
    const dp: number[][] = Array.from({ length: a.length + 1 }, (_, i) => [i, ...Array<number>(b.length).fill(0)]);
    for (let j = 1; j <= b.length; j++)
        dp[0][j] = j;
    for (let i = 1; i <= a.length; i++)
        for (let j = 1; j <= b.length; j++)
            dp[i][j] = Math.min(dp[i - 1][j] + 1, dp[i][j - 1] + 1, dp[i - 1][j - 1] + (a[i - 1] === b[j - 1] ? 0 : 1));
    return dp[a.length][b.length];
}
function matchLabel(text: string): {
    kind: PiiKind;
    word: string;
} | null {
    const t = compact(text);
    if (!t)
        return null;
    if (KEEP_LABELS.includes(t))
        return null;
    if (LABEL_BULLET.test(t) && t.length > 2) {
        const m = matchLabel(t.slice(1));
        if (m)
            return m;
    }
    for (const group of PII_LABELS)
        for (const w of group.words) {
            if (t === w)
                return { kind: group.kind, word: w };
            if (LABEL_PREFIXES.some((p) => t === p + w))
                return { kind: group.kind, word: t };
            if (['patient_id', 'rrn', 'birth'].includes(group.kind) && w.length >= 4 && t.length === w.length && editDistance(t, w) <= 1)
                return { kind: group.kind, word: w };
        }
    return null;
}
const isLabel = (text: string) => KEEP_LABELS.includes(compact(text)) || matchLabel(text) !== null;
function keepLabelEnd(els: OCRElement[], k: number): number {
    let acc = '';
    for (let j = k; j < Math.min(els.length, k + 8); j++) {
        acc += compact(els[j].text);
        if (KEEP_LABELS.includes(acc))
            return j;
        if (acc.length > 8)
            break;
    }
    return -1;
}
function ageSexIn(text: string): RegExpMatchArray | null {
    const m = text.match(RE_AGE_SEX);
    if (!m || m.index === undefined)
        return null;
    const before = text[m.index - 1] ?? '';
    const after = text[m.index + m[0].length] ?? '';
    if (/[A-Za-z0-9\/.]/.test(before) || /[0-9\/]/.test(after))
        return null;
    if ((m[0].match(/\d+/g) ?? []).some((n) => +n > 120))
        return null;
    return m;
}
function pageSlope(lines: OCRLine[]): number {
    const slopes = lines.flatMap((l) => {
        if (l.elements.length < 2)
            return [];
        const a = l.elements[0].frame, b = l.elements[l.elements.length - 1].frame;
        const dx = b.x + b.w / 2 - (a.x + a.w / 2);
        if (dx < 50)
            return [];
        const v = (b.y + b.h / 2 - (a.y + a.h / 2)) / dx;
        return Math.abs(v) < 0.3 ? [v] : [];
    }).sort((x, y) => x - y);
    return slopes.length ? slopes[Math.floor(slopes.length / 2)] : 0;
}
function sameRow(label: OcrFrame, cell: OcrFrame, slope: number): boolean {
    const ov = Math.min(label.y + label.h, cell.y + cell.h) - Math.max(label.y, cell.y);
    if (ov > Math.min(label.h, cell.h) * 0.5)
        return true;
    const lcx = label.x + label.w / 2, lcy = label.y + label.h / 2;
    const dy = cell.y + cell.h / 2 - (lcy + slope * (cell.x + cell.w / 2 - lcx));
    return Math.abs(dy) < Math.min(label.h, cell.h) * 0.5;
}
function union(frames: OcrFrame[]): OcrFrame {
    const x0 = Math.min(...frames.map((f) => f.x));
    const y0 = Math.min(...frames.map((f) => f.y));
    const x1 = Math.max(...frames.map((f) => f.x + f.w));
    const y1 = Math.max(...frames.map((f) => f.y + f.h));
    return { x: x0, y: y0, w: x1 - x0, h: y1 - y0 };
}
function findLabelsInLine(line: OCRLine): LabelHit[] {
    const hits: LabelHit[] = [];
    const els = line.elements;
    for (let i = 0; i < els.length; i++) {
        const keepEnd = keepLabelEnd(els, i);
        if (keepEnd >= 0) {
            i = keepEnd;
            continue;
        }
        let acc = '';
        for (let j = i; j < Math.min(els.length, i + 6); j++) {
            if (j > i && /^[ㄱ-ㅣ]$/.test(compact(els[j].text)))
                continue;
            acc += els[j].text;
            const m = matchLabel(acc);
            if (m) {
                hits.push({ kind: m.kind, start: i, end: j, word: m.word });
                i = j;
                break;
            }
            if (compact(acc).length > 7)
                break;
        }
    }
    return hits;
}
// 주소 칸이 병원 주소인지 판단한다. 위아래 줄은 병원 전용 단어만 보고,
// 전화 단서는 같은 줄에 환자 칸 이름(주소·성명·환자명 등)이 없을 때만 본다.
function isHospitalAddress(lines: OCRLine[], li: number, patientRow: boolean): boolean {
    const line = lines[li];
    if (HOSPITAL_ONLY_CONTEXT.test(line.text))
        return true;
    if (!patientRow && HOSPITAL_PHONE_CONTEXT.test(line.text))
        return true;
    return [lines[li - 1], lines[li + 1]].some((l) => l && HOSPITAL_ONLY_CONTEXT.test(l.text));
}
function valueLooksRight(kind: PiiKind, text: string): boolean {
    const t = kind === 'name' ? compactName(text) : compact(text);
    if (!t)
        return false;
    switch (kind) {
        case 'name': return /^[가-힣]{2,4}/.test(t) && !RE_STAFF.test(t);
        case 'birth': return /\d{2,4}\D?\d{2}\D?\d{2}/.test(t);
        case 'age_sex': return /\d{1,3}/.test(t) || /^(남|여|남자|여자|M|F)$/i.test(t);
        case 'card': return /\d{3,}/.test(t);
        case 'diagnosis': return t.length >= 2;
        case 'patient_id': return /\d{4,}/.test(t);
        case 'rrn': return /\d{2}[\d*]{4}/.test(t);
        case 'phone': return /\d{3,}/.test(t);
        case 'address': return t.length >= 4;
    }
}
function spanOf(line: OCRLine, target: string): OcrFrame | null {
    const els = line.elements;
    for (let i = 0; i < els.length; i++) {
        let acc = '';
        for (let j = i; j < els.length; j++) {
            acc += els[j].text.replace(/\s/g, '');
            if (acc.includes(target))
                return union(els.slice(i, j + 1).map((e) => e.frame));
            if (!target.startsWith(acc) && !acc.startsWith(target.slice(0, acc.length)))
                break;
        }
    }
    return null;
}
function birthForms(yy: string, mm: string, dd: string): string[] {
    const yyyy = (+yy > 30 ? '19' : '20') + yy;
    return [`${yyyy}${mm}${dd}`, `${yyyy}-${mm}-${dd}`, `${yyyy}.${mm}.${dd}`, `${yy}${mm}${dd}`];
}
function collectKnown(lines: OCRLine[], found: Candidate[]): KnownValues {
    const k: KnownValues = { ids: [], names: [], births: [] };
    const textIn = (f: OcrFrame) => lines.flatMap((l) => l.elements)
        .filter((e) => e.frame.x >= f.x - 1 && e.frame.x + e.frame.w <= f.x + f.w + 1 && e.frame.y >= f.y - 1 && e.frame.y + e.frame.h <= f.y + f.h + 1)
        .map((e) => e.text).join('');
    for (const r of found) {
        const t = textIn(r.frame);
        if (r.kind === 'patient_id') {
            const m = t.match(/\d{5,}/);
            if (m && !/^(\d)\1+$/.test(m[0]))
                k.ids.push(m[0]);
        }
        if (r.kind === 'name') {
            const c = compact(t);
            const m = c.match(/^[가-힣]{2,4}/);
            if (m && !RE_STAFF.test(c))
                k.names.push(m[0].replace(/님$/, ''));
        }
        if (r.kind === 'rrn') {
            const m = t.match(/(\d{2})(\d{2})(\d{2})\s*-/);
            if (m)
                k.births.push(...birthForms(m[1], m[2], m[3]));
        }
        if (r.kind === 'birth') {
            const m = t.match(/(?:19|20)?(\d{2})\D?(\d{2})\D?(\d{2})/);
            if (m)
                k.births.push(...birthForms(m[1], m[2], m[3]));
        }
    }
    return { ids: [...new Set(k.ids)], names: [...new Set(k.names)], births: [...new Set(k.births)] };
}
function matchKnown(t: string, k: KnownValues): PiiKind | null {
    if (!t)
        return null;
    for (const id of k.ids) {
        if (t.includes(id))
            return 'patient_id';
        for (let len = Math.min(id.length, 8); len >= 6; len--)
            for (let i = 0; i + len <= id.length; i++) {
                const sub = id.slice(i, i + len);
                if (!/^(\d)\1+$/.test(sub) && t.includes(sub))
                    return 'patient_id';
            }
    }
    if (k.names.some((name) => t === name || (t.startsWith(name) && t.length <= name.length + 6)))
        return 'name';
    if (k.births.some((b) => t.includes(b)))
        return 'birth';
    return null;
}
const normText = (s: string) => s
    .replace(/[\u2010-\u2015\u2212\uFE58\uFE63\uFF0D]/g, '-')
    .replace(/\uFF0F/g, '/').replace(/\uFF1A/g, ':').replace(/\uFF08/g, '(').replace(/\uFF09/g, ')').replace(/\uFF0E/g, '.')
    .replace(/[\u00A0\u3000]/g, ' ');
function splitElement(e: OCRElement): OCRElement[] {
    const text = normText(e.text);
    if (!/\s/.test(text.trim()))
        return [{ text: text.trim(), frame: e.frame }];
    const total = [...text].length;
    const out: OCRElement[] = [];
    const re = /\S+/g;
    let m: RegExpExecArray | null;
    while ((m = re.exec(text))) {
        const start = [...text.slice(0, m.index)].length;
        const len = [...m[0]].length;
        out.push({ text: m[0], frame: { x: e.frame.x + (e.frame.w * start) / total, y: e.frame.y, w: (e.frame.w * len) / total, h: e.frame.h } });
    }
    return out;
}
function cutElement(e: OCRElement, n: number): OCRElement[] {
    const chars = [...e.text];
    const w = (e.frame.w * n) / chars.length;
    return [
        { text: chars.slice(0, n).join(''), frame: { ...e.frame, w } },
        { text: chars.slice(n).join(''), frame: { ...e.frame, x: e.frame.x + w, w: e.frame.w - w } },
    ];
}
function splitGlued(e: OCRElement): OCRElement[] {
    const chars = [...e.text];
    const colon = chars.findIndex((c) => c === ':' || c === '：' || c === ';' || c === '；');
    if (colon > 0 && colon < chars.length - 1 && /[가-힣A-Za-z]/.test(chars.slice(0, colon).join(''))) {
        const [label, value] = cutElement(e, colon + 1);
        return [label, ...splitGlued(value)];
    }
    for (let n = chars.length - 1; n >= 2; n--) {
        const head = chars.slice(0, n).join('');
        const rest = chars.slice(n).join('');
        const m = matchLabel(head);
        if (!m || compact(head) !== head)
            continue;
        if (m.kind === 'name' && (GLUED_NAME_EXCLUDE.includes(head) || !/^[가-힣]{2,4}$/.test(rest) || RE_STAFF.test(rest)))
            continue;
        if (valueLooksRight(m.kind, rest))
            return cutElement(e, n);
    }
    return [e];
}
export function normalizeLines(lines: OCRLine[]): OCRLine[] {
    return lines.map((l) => {
        const base = l.elements?.length ? l.elements : [{ text: l.text, frame: l.frame }];
        return { text: normText(l.text), frame: l.frame, elements: base.flatMap(splitElement).flatMap(splitGlued) };
    });
}
function detectWithKnown(linesIn: OCRLine[], imgW: number, imgH: number, opts: {
    known?: KnownValues;
    pad?: number;
} = {}): {
    masks: NormalizedRect[];
    known: KnownValues;
} {
    const lines = normalizeLines(linesIn);
    const pad = opts.pad ?? 0.005;
    const raw: Candidate[] = [];
    const slope = pageSlope(lines);
    for (const [li, line] of lines.entries()) {
        const hits = findLabelsInLine(line);
        for (const h of hits) {
            if (h.kind === 'address' && isHospitalAddress(lines, li, hits.length > 0))
                continue;
            const vals: OCRElement[] = [];
            const nextLabelStart = hits.find((x) => x.start > h.end)?.start ?? line.elements.length;
            let nameLen = 0;
            for (let k = h.end + 1; k < nextLabelStart; k++) {
                if (keepLabelEnd(line.elements, k) >= 0)
                    break;
                const piece = line.elements[k].text;
                const c = h.kind === 'name' ? compactName(piece) : compact(piece);
                if (!c) {
                    if (vals.length && /[()\/]/.test(piece))
                        vals.push(line.elements[k]);
                    continue;
                }
                if (h.kind === 'name') {
                    if (/^[가-힣]{1,4}$/.test(c) && nameLen + c.length <= 4 && !RE_STAFF.test(c)) {
                        vals.push(line.elements[k]);
                        nameLen += c.length;
                        continue;
                    }
                    if (nameLen && ageSexIn(piece.replace(/\s/g, ''))) {
                        vals.push(line.elements[k]);
                        continue;
                    }
                    if (!nameLen && /^[가-힣]{2,4}님?$/.test(c)) {
                        vals.push(line.elements[k]);
                        nameLen = 4;
                        continue;
                    }
                    break;
                }
                if (['patient_id', 'rrn', 'birth', 'card', 'phone', 'age_sex'].includes(h.kind)) {
                    if (/[\d*]/.test(c) || /^(TEST|[A-Z]{1,3})?\d/.test(c) || (h.kind === 'age_sex' && /^(세|[MF남여]|남자|여자|[MF남여]\d{1,3}세?)$/i.test(c))) {
                        vals.push(line.elements[k]);
                        continue;
                    }
                    if (vals.length || h.kind !== 'age_sex')
                        break;
                    continue;
                }
                vals.push(line.elements[k]);
            }
            const valText = vals.map((v) => v.text).join('');
            if (vals.length && valueLooksRight(h.kind, valText)) {
                raw.push({ kind: h.kind, reason: `이름표 '${h.word}' 옆 값`, frame: union(vals.map((v) => v.frame)) });
                continue;
            }
            const lf = line.frame;
            const cells = lines
                .filter((o) => o !== line && o.frame.x > lf.x + lf.w / 2 && o.frame.x + o.frame.w / 2 > lf.x + lf.w && sameRow(lf, o.frame, slope))
                .sort((a, b) => a.frame.x - b.frame.x);
            const cand = cells[0];
            if (cand && cand.frame.x - (lf.x + lf.w) < imgW * 0.25 && !isLabel(cand.text) && valueLooksRight(h.kind, cand.text)) {
                const frames = [cand.frame];
                if (h.kind === 'age_sex') {
                    for (const next of cells.slice(1)) {
                        const last = frames[frames.length - 1];
                        if (next.frame.x - (last.x + last.w) > lf.h * 2 || isLabel(next.text) || !valueLooksRight('age_sex', next.text))
                            break;
                        frames.push(next.frame);
                    }
                }
                raw.push({ kind: h.kind, reason: `이름표 '${h.word}' 옆 칸`, frame: union(frames) });
            }
        }
        for (const el of line.elements) {
            if (RE_RRN.test(el.text))
                raw.push({ kind: 'rrn', reason: '주민번호 형식', frame: el.frame });
            if (RE_MOBILE.test(el.text) && !PHONE_SAFE_CONTEXT.test(line.text))
                raw.push({ kind: 'phone', reason: '휴대폰 번호 형식', frame: el.frame });
        }
    }
    const sortedLines = [...lines].sort((a, b) => a.frame.y - b.frame.y);
    for (const r of raw.filter((x) => x.kind === 'diagnosis')) {
        let last = r.frame;
        for (const o of sortedLines) {
            const gap = o.frame.y - (last.y + last.h);
            if (gap < -last.h * 0.7 || gap > last.h * 1.2)
                continue;
            if (Math.abs(o.frame.x - r.frame.x) > r.frame.w * 0.6 && o.frame.x > r.frame.x + 40)
                continue;
            if (/^[\[［(]/.test(o.text.trim()) || findLabelsInLine(o).length || KEEP_LABELS.some((w) => compact(o.text).startsWith(w)))
                break;
            raw.push({ kind: 'diagnosis', reason: '병명 다음 줄', frame: o.frame });
            last = o.frame;
        }
    }
    for (const line of lines) {
        const els = line.elements;
        for (let i = 0; i < els.length; i++) {
            let acc = '';
            for (let j = i; j < Math.min(els.length, i + 5); j++) {
                acc += compact(els[j].text);
                const m = acc.match(/^([가-힣]{2,4})님/) ?? (j === i ? acc.match(/([가-힣]{2,4})님/) : null);
                if (m) {
                    if (!NOT_NAME_BEFORE_NIM.includes(m[1]) && !NOT_NAME_BEFORE_NIM.some((w) => m[1].endsWith(w)))
                        raw.push({ kind: 'name', reason: "'○○님' 형태 이름", frame: union(els.slice(i, j + 1).map((e) => e.frame)) });
                    i = j;
                    break;
                }
                if (acc.length > 6 || !/^[가-힣]*$/.test(acc))
                    break;
            }
        }
    }
    const thisYear = new Date().getFullYear();
    for (const line of lines) {
        const lineStart = raw.length;
        line.elements.forEach((el, index) => {
            const t = el.text;
            if (RE_CARD.test(t))
                raw.push({ kind: 'card', reason: '카드번호 형식', frame: el.frame });
            const idc = t.replace(/^[|:：]+/, '').trim();
            const dm8 = idc.match(/^(19|20)(\d{2})(0[1-9]|1[0-2])(0[1-9]|[12]\d|3[01])$/);
            const recentDate = dm8 && +(dm8[1] + dm8[2]) >= thisYear - BIRTH_YEARS_BEFORE_NOW;
            if (RE_ID_LIKE.test(idc) && !recentDate && !PHONE_SAFE_CONTEXT.test(line.text) && !/^(\d)\1+$/.test(idc.replace(/^\D+/, '')))
                raw.push({ kind: 'patient_id', reason: '환자번호 모양 (구분 기호 없는 7~10자리 숫자)', frame: el.frame, weak: true });
            if (compact(t) && ageSexIn(t))
                raw.push({ kind: 'age_sex', reason: '나이/성별 형식', frame: el.frame });
            const dm = t.match(RE_DATE);
            if (dm && +dm[1] < thisYear - BIRTH_YEARS_BEFORE_NOW) {
                raw.push({ kind: 'birth', reason: `오래된 날짜(${dm[1]}년) → 생년월일로 판단`, frame: el.frame });
                const next = line.elements[index + 1];
                if (next && /^\(.{1,8}\)$/.test(next.text.trim()))
                    raw.push({ kind: 'age_sex', reason: '생년월일 뒤 괄호 (나이·성별)', frame: next.frame });
            }
        });
        for (let i = 0; i + 1 < line.elements.length; i++) {
            const a = compact(line.elements[i].text);
            const b = compact(line.elements[i + 1].text);
            if (/^(남|여|M|F)$/i.test(a) && /^\d{1,3}(\D|$)/.test(b) && !/^\d{1,2}(시|:)/.test(b)) {
                const prev = i > 0 && /^\($/.test(line.elements[i - 1].text.trim()) ? [line.elements[i - 1]] : [];
                raw.push({ kind: 'age_sex', reason: '성별 + 나이', frame: union([...prev, line.elements[i], line.elements[i + 1]].map((e) => e.frame)) });
            }
        }
        const am = ageSexIn(line.text.replace(/\s/g, ''));
        if (am) {
            const span = spanOf(line, am[0]);
            if (span)
                raw.push({ kind: 'age_sex', reason: '나이/성별 형식', frame: span });
        }
        for (const age of raw.slice(lineStart).filter((r) => r.kind === 'age_sex')) {
            const before = line.elements.filter((e) => e.frame.x + e.frame.w <= age.frame.x + 2).at(-1);
            const nm = before ? compact(before.text) : '';
            if (before && /^[가-힣]{2,4}$/.test(nm) && !isLabel(before.text) && !RE_STAFF.test(nm) && !NOT_NAME_WORDS.includes(nm))
                raw.push({ kind: 'name', reason: '나이·성별 바로 앞 이름', frame: before.frame });
        }
    }
    const idFrames = raw.filter((r) => r.kind === 'patient_id').map((r) => r.frame);
    for (const line of lines) {
        const nm = compact(line.text);
        if (line.elements.length !== 1 || !/^[가-힣]{2,4}$/.test(nm) || isLabel(line.text) || RE_STAFF.test(nm) || NOT_NAME_WORDS.includes(nm) || NOT_NAME_SUFFIXES.some((s) => nm.endsWith(s)))
            continue;
        const f = line.frame;
        const nearId = idFrames.some((id) => {
            const h = Math.max(f.h, id.h);
            const gapX = id.x - (f.x + f.w);
            const leftOf = Math.abs(f.y + f.h / 2 - (id.y + id.h / 2)) < h * 0.6 && gapX >= -2 && gapX < h * 3;
            const gapY = id.y - (f.y + f.h);
            const above = gapY >= -h * 0.3 && gapY < h && Math.abs(f.x - id.x) < h * 1.5;
            return leftOf || above;
        });
        if (nearId)
            raw.push({ kind: 'name', reason: '환자번호 옆·위 이름', frame: f });
    }
    const found = collectKnown(lines, raw.filter((r) => !r.weak));
    const known: KnownValues = {
        ids: [...new Set([...found.ids, ...(opts.known?.ids ?? [])])],
        names: [...new Set([...found.names, ...(opts.known?.names ?? [])])],
        births: [...new Set([...found.births, ...(opts.known?.births ?? [])])],
    };
    const hasWholeValue = (t: string) => known.ids.some((id) => t.includes(id)) || known.names.some((name) => t.includes(name)) || known.births.some((b) => t.includes(b));
    for (const line of lines) {
        const els = line.elements;
        for (let i = 0; i < els.length; i++) {
            for (let n = 1; n <= 3 && i + n <= els.length; n++) {
                const win = els.slice(i, i + n);
                const t = compact(win.map((e) => e.text).join(''));
                const hit = matchKnown(t, known);
                if (!hit)
                    continue;
                let w = win;
                const whole = hasWholeValue(t);
                while (w.length > 1) {
                    const rest = compact(w.slice(1).map((e) => e.text).join(''));
                    if (whole ? hasWholeValue(rest) : matchKnown(rest, known) === hit && !/\d/.test(compact(w[0].text)))
                        w = w.slice(1);
                    else
                        break;
                }
                raw.push({ kind: hit, reason: '앞에서 찾은 값이 다시 나옴', frame: union(w.map((e) => e.frame)) });
                break;
            }
            const next = els[i + 1];
            const idHere = known.ids.some((id) => compact(els[i].text).includes(id)) || RE_ID_LIKE.test(els[i].text.trim());
            if (next && idHere && /^[가-힣]{2,4}$/.test(compact(next.text))) {
                const nm = compact(next.text);
                if (!isLabel(next.text) && !RE_STAFF.test(nm) && !NOT_NAME_WORDS.includes(nm))
                    raw.push({ kind: 'name', reason: '환자번호 바로 뒤 이름', frame: next.frame });
            }
        }
    }
    const allEls = lines.flatMap((l) => l.elements);
    const jamo = allEls.filter((e) => /^[ㄱ-ㅣ]+$/.test(compact(e.text)));
    for (const r of raw) {
        for (const j of jamo) {
            const xOv = Math.min(r.frame.x + r.frame.w, j.frame.x + j.frame.w) - Math.max(r.frame.x, j.frame.x);
            const below = j.frame.y - r.frame.y;
            const small = j.frame.h <= r.frame.h && j.frame.y + j.frame.h <= r.frame.y + r.frame.h * 1.6;
            if (xOv > 0 && below >= 0 && below < r.frame.h * 1.2 && small)
                r.frame = union([r.frame, j.frame]);
        }
    }
    const heights = allEls.map((e) => e.frame.h).sort((a, b) => a - b);
    const medH = heights.length ? heights[Math.floor(heights.length / 2)] : 0;
    for (const r of raw) {
        if (medH && r.kind !== 'diagnosis' && r.frame.h > medH * 2) {
            const lineH = Math.max(medH * 1.6, ...allEls
                .filter((e) => e.frame.x >= r.frame.x - 1 && e.frame.x + e.frame.w <= r.frame.x + r.frame.w + 1)
                .map((e) => e.frame.h)
                .filter((h) => h <= medH * 2));
            const cy = r.frame.y + r.frame.h / 2;
            if (lineH < r.frame.h)
                r.frame = { ...r.frame, y: cy - lineH / 2, h: lineH };
        }
    }
    const merged: Candidate[] = [];
    for (const r of raw) {
        const m = merged.find((x) => overlap(x.frame, r.frame));
        if (m) {
            m.frame = union([m.frame, r.frame]);
            if (!m.reason.includes(r.reason))
                m.reason += `, ${r.reason}`;
        }
        else
            merged.push({ ...r });
    }
    const masks: NormalizedRect[] = merged.map((r, i) => {
        const f = r.frame;
        const xOv = (e: OCRElement) => Math.min(f.x + f.w, e.frame.x + e.frame.w) - Math.max(f.x, e.frame.x) > 0;
        const above = allEls.filter((e) => xOv(e) && e.frame.y + e.frame.h <= f.y + 1).map((e) => e.frame.y + e.frame.h);
        const below = allEls.filter((e) => xOv(e) && e.frame.y >= f.y + f.h - 1).map((e) => e.frame.y);
        const top = Math.max(f.y - f.h * 0.25, above.length ? Math.max(...above) + 1 : -Infinity);
        const bottom = Math.min(f.y + f.h * 1.25, below.length ? Math.min(...below) - 1 : Infinity);
        const left = clamp01(f.x / imgW - pad);
        const right = clamp01((f.x + f.w) / imgW + pad);
        const y0 = clamp01(top / imgH);
        const y1 = clamp01(bottom / imgH);
        return {
            id: `auto-${i + 1}`,
            x: left,
            y: y0,
            width: right - left,
            height: y1 - y0,
            source: 'automatic',
            reason: `${KIND_LABELS[r.kind]}: ${r.reason}`,
        };
    });
    return { masks, known: found };
}
export function detectPrivacyMasks(lines: OCRLine[], imageWidth: number, imageHeight: number, opts: {
    known?: KnownValues;
    pad?: number;
} = {}): NormalizedRect[] {
    return detectWithKnown(lines, imageWidth, imageHeight, opts).masks;
}
export function detectPrivacyMasksBatch(pages: {
    lines: OCRLine[];
    width: number;
    height: number;
}[]): NormalizedRect[][] {
    const all: KnownValues = { ids: [], names: [], births: [] };
    for (const page of pages) {
        const k = detectWithKnown(page.lines, page.width, page.height).known;
        all.ids.push(...k.ids);
        all.names.push(...k.names);
        all.births.push(...k.births);
    }
    const known = { ids: [...new Set(all.ids)], names: [...new Set(all.names)], births: [...new Set(all.births)] };
    return pages.map((page) => detectWithKnown(page.lines, page.width, page.height, { known }).masks);
}
