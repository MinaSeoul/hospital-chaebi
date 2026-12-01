const PREFIX = /^\s*\[([^\]]+)\]\s*/;
const SUFFIX = /\s*\(([^()]*)\)\s*$/;
const SHORT_QUALIFIER = /^[가-힣]{1,4}$/;

export function splitTitle(title: string): { main: string; extra: string | null } {
  let main = title.trim();
  const extras: string[] = [];
  const prefix = PREFIX.exec(main);
  if (prefix && main.slice(prefix[0].length).trim()) {
    extras.push(prefix[1].trim());
    main = main.slice(prefix[0].length).trim();
  }
  const tail: string[] = [];
  for (let m = SUFFIX.exec(main); m; m = SUFFIX.exec(main)) {
    const inner = m[1].trim();
    const rest = main.slice(0, m.index).trim();
    if (!inner || SHORT_QUALIFIER.test(inner) || rest.length < 2) break;
    tail.unshift(inner);
    main = rest;
  }
  extras.push(...tail);
  return { main, extra: extras.length ? extras.join(' · ') : null };
}
