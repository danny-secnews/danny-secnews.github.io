/* 월별 공개 색인만 읽는다. 검색어·관심 제품은 브라우저 밖으로 전송하지 않는다. */
(function (host) {
  "use strict";
  const ALIASES = [
    ["mongodb", "몽고db", "몽고디비"], ["webmin", "웹민"],
    ["f5", "에프파이브"], ["bigip", "빅아이피"], ["servicenow", "서비스나우"],
    ["keycloak", "키클록", "키클락"], ["onlyoffice", "온리오피스", "ascensiosystem"],
    ["vmware", "브이엠웨어"], ["fortinet", "포티넷"], ["fortiweb", "포티웹"],
    ["cisco", "시스코"], ["citrix", "시트릭스"], ["wordpress", "워드프레스"],
    ["microsoft", "마이크로소프트"], ["windows", "윈도우"], ["linux", "리눅스"],
    ["apache", "아파치"], ["apple", "애플"], ["oracle", "오라클"],
    ["kisa", "보호나라", "한국인터넷진흥원"], ["개인정보위", "개인정보보호위원회", "pipc"],
    ["개인정보보호법", "개보법", "pipa"], ["정보통신망법", "망법"],
    ["개인정보보호책임자", "cpo"], ["정보보호최고책임자", "ciso"],
    ["랜섬웨어", "ransomware"], ["취약점", "vulnerability"], ["피싱", "phishing"]
  ];
  const normalize = value => String(value || "").normalize("NFKC").toLowerCase()
    .replace(/[^a-z0-9가-힣]+/g, "");
  const aliases = new Map();
  for (const group of ALIASES) for (const term of group) aliases.set(term, group);
  const day = 86400000;
  const isoDay = ms => new Date(ms).toISOString().slice(0, 10);
  const validDate = value => typeof value === "string" && /^\d{4}-\d\d-\d\d$/.test(value) &&
    Number.isFinite(Date.parse(value)) && isoDay(Date.parse(value)) === value;
  const columns = new WeakMap();

  function fields(row) {
    if (!columns.has(row)) {
      const words = row.terms ? row.terms.split(" ").map(normalize) : [];
      columns.set(row, {
        title: normalize(row.title), source: normalize(row.source + " " + row.label),
        codes: (row.cves || []).map(normalize), words: words.length ? new Set(words) : null, terms: words.join(" ")
      });
    }
    return columns.get(row);
  }

  function queryParts(query) {
    // CVE 번호와 띄어 쓴 제품명도 같은 별칭으로 처리한다.
    const text = query.trim().normalize("NFKC")
      .replace(/\bcve[\s-]*(\d{4})[\s-]*(\d{4,})\b/gi, "CVE-$1-$2")
      .replace(/(f5|에프파이브)[\s-]*(big[\s-]*ip|빅아이피)/gi, "F5 BIG-IP");
    const words = text.split(/\s+/).map(normalize).filter(Boolean);
    const parts = [];
    for (let i = 0; i < words.length;) {
      let end = Math.min(i + 4, words.length);
      while (end > i + 1 && !aliases.has(words.slice(i, end).join(""))) end--;
      const key = words.slice(i, end).join("");
      parts.push(aliases.get(key) || [key]);
      i = end;
    }
    return parts;
  }

  function relevance(row, parts) {
    const f = fields(row);
    let total = 0;
    for (const group of parts) {
      let best = 0;
      for (const word of group) {
        if (f.codes.includes(word)) best = Math.max(best, 100);
        else if (/^cve\d{8,}$/.test(word)) continue; // 완전한 CVE는 접두어 검색을 하지 않는다.
        else if (f.title.startsWith(word)) best = Math.max(best, 50);
        else if (f.title.includes(word)) best = Math.max(best, 40);
        else if (f.words?.has(word)) best = Math.max(best, 46);
        else if (f.source.includes(word)) best = Math.max(best, 30);
        else if (f.terms.includes(word)) best = Math.max(best, 24);
        else if (f.codes.some(code => code.startsWith(word))) best = Math.max(best, 12);
      }
      if (!best) return -1;
      total += best;
    }
    return total + (row.cat === "kisa" ? 3 : 0);
  }

  function rank(query, rows, {kind = "all"} = {}) {
    const parts = queryParts(query);
    if (query.trim() && !parts.length) return [];
    const unique = new Map();
    for (const row of rows) {
      if (kind === "news" && row.cat === "report" || kind === "report" && row.cat !== "report") continue;
      const score = parts.length ? relevance(row, parts) : 0;
      if (score < 0) continue;
      // 날짜를 먼저 좁힌 뒤 동일한 원문 주소의 최근 수록분을 남긴다.
      const id = row.identity || row.link;
      const prev = unique.get(id);
      if (!prev || row.date > prev.row.date) unique.set(id, {row, score});
    }
    const codes = new Set(parts.flat());
    return [...unique.values()].sort((a, b) => b.score - a.score ||
      b.row.date.localeCompare(a.row.date) || b.row.published.localeCompare(a.row.published) ||
      a.row.link.localeCompare(b.row.link)).map(({row}) => {
        const {terms, cves, ...out} = row;
        // 주간 리포트에는 수십 개의 CVE가 들어갈 수 있으므로 검색 번호를 먼저 보인다.
        out.cves = [...(cves || [])].sort((a,b) => Number(codes.has(normalize(b))) - Number(codes.has(normalize(a)))).slice(0, 3);
        return out;
      });
  }

  const root = typeof document === "undefined" ? "" : document.documentElement.dataset.root || "";
  const files = new Map();
  function load(file, validate) {
    if (!files.has(file)) {
      const promise = fetch(root + "data/search/" + file, {cache: "no-cache"}).then(async response => {
        if (!response.ok) throw new Error("검색 색인 요청 오류");
        const data = await response.json();
        if (!validate(data)) throw new Error("검색 색인 형식 오류");
        return data;
      }).catch(err => {
        files.delete(file); // 일시적인 장애라면 다음 검색에 다시 받는다.
        throw err;
      });
      files.set(file, promise);
    }
    return files.get(file);
  }

  function validRow(row, month) {
    return validDate(row?.date) && row.date.startsWith(month) && typeof row.title === "string" &&
      typeof row.source === "string" && typeof row.published === "string" && Array.isArray(row.cves) &&
      typeof row.link === "string" && /^https:\/\/[^/\s]/i.test(row.link);
  }

  async function search(query, {date, days = 90, kind = "all"} = {}) {
    const catalog = await load("catalog.json", meta => meta.version === 1 && validDate(meta.from) &&
      validDate(meta.to) && Array.isArray(meta.months) && meta.months.every(m => /^\d{4}-\d\d$/.test(m.month)));
    const to = validDate(date) ? date : catalog.to;
    const start = isoDay(Date.parse(to) - (([7, 90, 365].includes(days) ? days : 90) - 1) * day);
    const from = to < catalog.from ? to : start < catalog.from ? catalog.from : start;
    const months = catalog.months.filter(m => m.month >= from.slice(0, 7) && m.month <= to.slice(0, 7));
    let incomplete = to < catalog.from || to > catalog.to;
    const chunks = await Promise.all(months.map(async ({month, count}) => {
      try {
        return await load(month + ".json", rows => Array.isArray(rows) && rows.length === count &&
          rows.every(row => validRow(row, month)));
      } catch {
        incomplete = true;
        return [];
      }
    }));
    const rows = chunks.flat().filter(row => row.date >= from && row.date <= to);
    return {items: rank(query, rows, {kind}), from, to, incomplete};
  }
  // 옛 일반호 자체는 그대로 두고 선택한 날짜의 분류만 검색 자료에서 보충한다.
  async function issueRows(date) {
    if (!validDate(date)) return [];
    const month = date.slice(0, 7);
    const rows = await load(month + ".json", data => Array.isArray(data) && data.every(r => validRow(r, month)));
    return rows.filter(r => r.date === date && r.cat !== "report");
  }
  const api = {search, rank, issueRows};
  if (typeof module === "object" && module.exports) module.exports = api;
  else host.SecNewsSearch = api;
})(globalThis);
