/* 일자별 발행 자료를 읽는 공통 모듈. 선택한 발행일을 포함한 7일을 보여 준다. */
(() => {
  "use strict";
  const categories = { all: "전체", domestic: "국내", global: "해외", privacy: "개인정보", kisa: "KISA" };
  const cache = new Map();
  const root = document.documentElement.dataset.root || "";
  const day = 86400000;
  const dateKey = t => new Date(t).toISOString().slice(0, 10);
  const validDate = key => /^\d{4}-\d\d-\d\d$/.test(key) && !isNaN(Date.parse(key)) && dateKey(key) === key;
  const weekOf = key => Array.from({length: 7}, (_, i) => dateKey(Date.parse(key) - (6 - i) * day));

  function validItem(item) {
    if (typeof item?.title !== "string" || !item.title.trim() || typeof item.source !== "string") return false;
    try { return ["https:", "http:"].includes(new URL(item.link).protocol); }
    catch { return false; }
  }

  async function readJSON(name) {
    // 첫 요청만 재사용한다. 일반호 검증과 실패 시 재시도는 기존 경로로 처리한다.
    const pending = window.secNewsInitial;
    if (pending?.has(name)) {
      const request = pending.get(name);
      pending.delete(name);
      const result = await request;
      if (result != null) return result;
    }
    const response = await fetch(root + "data/" + name + ".json", {cache: "no-cache"});
    if (!response.ok) throw new Error("HTTP " + response.status);
    return response.json();
  }
  function readIssue(key) {
    if (!cache.has(key)) {
      const request = readJSON(key).then(data => {
        if (data.date !== key || !Array.isArray(data.categories)) throw new Error("발행일 또는 자료 형식 오류");
        const format = (item, cat, name) => ({
          title: item.title, source: item.source, link: item.link, published: item.published || "",
          cat, label: categories[cat] || name, highlight: !!item.highlight,
          publisher: item.publisher || item.source, official: !!item.official,
          priority: item.priority, reason: item.reason, identity: item.identity,
          state: item.state, previous: item.previous,
          cves: Array.isArray(item.cves) ? item.cves : []
        });
        const items = data.categories.flatMap(c => c.items.filter(validItem).map(it => format(it, c.id, c.name)));
        const repeated = (data.repeated || []).filter(validItem).map(it => format(it, it.cat));
        return {items, repeated, generated: data.generated_at};
      }).catch(() => {
        cache.delete(key);
        return null;
      });
      cache.set(key, request);
    }
    return cache.get(key);
  }

  // 날짜만 있는 공지에 수집기가 붙이는 마감 시각(23:59)은 노출하지 않는다.
  const dateOnly = it => it.published.length <= 10 || (it.published.slice(11, 16) === "23:59" &&
    (it.cat === "kisa" || it.source === "개인정보보호위원회 보도자료"));
  const sortKey = it => dateOnly(it) ? it.published.slice(0, 10) : it.published;
  const newest = (a, b) => sortKey(b).localeCompare(sortKey(a));

  async function readWeek(key, dates, current) {
    const keys = weekOf(key);
    const issues = await Promise.all(keys.map(d => {
      if (d === key && current !== undefined) return current;
      return dates.has(d) ? readIssue(d) : null;
    }));
    const incomplete = keys.filter((d, i) => dates.has(d) && !issues[i]);
    const unique = new Map();
    for (const data of issues) for (const item of data?.items || []) unique.set(item.identity || item.link, item);
    const weekly = [...unique.values()].sort(newest);
    return {keys, weekly, incomplete, issue: issues[6]};
  }
  window.Briefings = {categories, day, dateKey, validDate, weekOf, dateOnly, validItem, newest, readJSON, readIssue, readWeek};
})();
