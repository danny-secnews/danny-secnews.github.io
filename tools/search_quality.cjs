/* 운영 자료 스냅샷에 대한 회귀 시험. 검색어는 기기 밖으로 전송하지 않는다. */
"use strict";
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const engine = require("../docs/assets/search-engine.js");
const end = "2026-12-30";
const seen = [];
let failedMonth = "2026-11";
global.fetch = async file => {
  assert.match(file, /^data\/search\/(catalog|\d{4}-\d\d)\.json$/);
  seen.push(file);
  if (failedMonth && file.includes(failedMonth)) return {ok:false};
  return {ok:true, json:async () => JSON.parse(fs.readFileSync(path.join(__dirname, "../docs", file), "utf8"))};
};

// 기준일의 제품 4개, CVE 3개, 정책·공지 3개와 장기 검색 10개. 정답은 실제 발행 원문 주소 끝부분이다.
const queries = [
  ["몽고 DB", "nttId=73346"],
  ["서비스나우", "nttId=73344"],
  ["키클록", "nttId=73342"],
  ["F5 빅아이피", "kisa_weekly_2026-12-21_public.html"],
  ["CVE-2026-138442", "idxno=148185"],
  ["CVE 2026 81735", "bytedance-ai-agent/"],
  ["CVE-2026-41225", "kisa_weekly_2026-12-21_public.html"],
  ["개인정보위 델인터내셔널", "nttId=12759"],
  ["고객정보조회API", "2026-12-30-api-access-review.html"],
  ["KISA 연말연시", "nttId=73345"],
  ["망법 시행령", "2026-10-01-network-act-amendment.html"],
  ["개보법 시행령", "2026-09-11-pipa-amendment.html"],
  ["침해사고 대응 안내서", "incident-response-guide-2026-10-summary.html"],
  ["CVE-2026-76460", "kisa_weekly_2026-09-14_public.html"],
  ["CVE-2026-88771", "kisa_weekly_2026-09-28_public.html"],
  ["CVE-2026-87902", "kisa_weekly_2026-09-21_public.html"],
  ["온리오피스", "nttId=73339"],
  ["웹민", "nttId=73347"],
  ["보안뉴스 이수시스템", "idxno=148348"],
  ["연휴 통합판", "security-news-2026-09-28.html"]
];

async function quality(days, cases, target) {
  let hits = 0;
  for (const [query, expected] of cases) {
    const {items, incomplete} = await engine.search(query, {date:end, days});
    assert.equal(incomplete, false);
    const rank = items.findIndex(item => item.link.endsWith(expected)) + 1;
    if (rank > 0 && rank <= 5) hits++;
    else console.log("상위 5건 밖", query, expected, rank || "결과 없음");
  }
  console.log(days + "일 선택 · 상위 5건 적중", hits + "/" + cases.length);
  assert(hits >= target);
}

async function main() {
  const opts = {date:end, days:7};
  const week = await engine.search("", opts);
  assert.deepEqual(seen, ["data/search/catalog.json", "data/search/2026-12.json"]);
  assert.equal(week.from, "2026-12-24");
  assert.equal(week.to, end);
  assert(week.items.every((r,i) => i === 0 || r.date <= week.items[i-1].date));
  assert.equal(new Set(week.items.map(row => row.link)).size, week.items.length);
  const prior = await engine.search("몽고디비", {date:"2026-12-29", days:7});
  assert.equal(prior.items[0].date, "2026-12-29");
  assert(prior.items.every(item => item.date < end));
  const partial = await engine.search("조회 API", {date:end, days:90});
  assert.equal(partial.incomplete, true);
  assert(partial.items.length);
  assert(!seen.includes("data/search/2026-09.json"));
  failedMonth = "";
  await quality(90, queries.slice(0,10), 9);
  await quality(365, queries, 18);
  for (const [a, b] of [["F5BIG-IP", "에프파이브 빅아이피"], ["서비스 나우", "ServiceNow"],
                        ["MongoDB", "몽고 DB"], ["개인정보보호위원회", "개인정보위"]]) {
    assert.deepEqual((await engine.search(a, {date:end})).items, (await engine.search(b, {date:end})).items);
  }
  assert.equal(seen.filter(file => file.endsWith("2026-11.json")).length, 2);
  const all = await engine.search("", {date:end, days:365});
  const reports = await engine.search("", {date:end, days:365, kind:"report"});
  const news = await engine.search("", {date:end, days:365, kind:"news"});
  assert.equal(all.items.length, news.items.length + reports.items.length);
  assert(reports.items.length >= 11 && reports.items.every(row => row.cat === "report"));
  assert(news.items.every(row => row.cat !== "report"));
  assert.equal((await engine.search("CVE-2026-138442", opts)).items[0].cves[0], "CVE-2026-138442");
  assert.equal((await engine.search("CVE-2026-13844", opts)).items.length, 0);
  assert.equal(engine.rank("이수시스템", news.items)[0].link.endsWith("idxno=148348"),true);
  console.log("실보유 범위", all.from, all.to, "고유 기사", news.items.length, "분석·통합판", reports.items.length);
}
main().catch(err => { console.error(err); process.exitCode = 1; });
