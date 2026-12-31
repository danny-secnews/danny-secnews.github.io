// node --test tools/watch/test_ui.cjs · 실제 화면 스크립트와 로컬 자료만 사용한다.
"use strict";
const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const vm = require("node:vm");
const read = file => fs.readFileSync(__dirname + "/../../docs/n2sf/" + file, "utf8");
const catalog = JSON.parse(read("catalog.json"));

class Element {
  constructor(tag) {
    Object.assign(this, {tag, children: [], dataset: {}, value: "", checked: false});
  }
  append(...items) { this.children.push(...items); }
  replaceChildren(...items) { this.children = items; }
  get childElementCount() { return this.children.length; }
  get selectedOptions() { return this.children.filter(o => o.value === this.value); }
  add(option) { this.append(option); if (this.children.length === 1) this.value = option.value; }
  querySelector(tag) {
    for (const child of this.children) {
      const match = child.tag === tag ? child : child.querySelector?.(tag);
      if (match) return match;
    }
  }
  setAttribute(key, value) { this[key] = value; }
  focus() {}
  click() {}
}

async function page(status = JSON.parse(read("status.json"))) {
  const ui = {}, files = [], bar = new Element("progress");
  for (const [,tag,id] of read("index.html").matchAll(/<(\w+)[^>]*\sid="([^"]+)"/g))
    ui[id] = new Element(tag);
  for (const id of ["cloud", "privacy"]) ui[id].parentNode = {textContent:id};
  ui.sources.append(new Element("div"));
  ui.error.hidden = ui.review.hidden = ui.updates.hidden = true;
  const ctx = {
    document: {createElement: tag => new Element(tag), getElementById: id => ui[id], querySelector: () => bar},
    Option: class { constructor(text, value) { this.text = text; this.value = String(value); } },
    location: {hash:""}, window: {addEventListener() {}}, confirm: () => true,
    Blob, URL: class extends URL { static createObjectURL(blob) { files.push(blob); return "blob:test"; } },
    setTimeout() {},
    fetch: async name => ({ok: ["status.json","catalog.json"].includes(name),
      json: () => name === "status.json" ? status : catalog}),
  };
  vm.runInNewContext(read("watch.js"), ctx);
  await new Promise(resolve => setImmediate(resolve));
  assert.equal(ui.error.hidden, true);
  assert.equal(ui.review.hidden, false);
  assert.equal(ui.updates.hidden, false);
  return {...ui, files, bar, ctx, first: () => ui.checks.querySelector("select")};
}
function change(el, value) {
  if (typeof value === "boolean") el.checked = value;
  else el.value = value;
  el.onchange();
}

test("11개 모델의 설계 질문이 공통 점검에 추가된다", async () => {
  const p = await page();
  assert.equal(p.model.children.length, 12);
  assert.equal(p.bar.max, catalog.common.length);
  catalog.models.forEach(([, focus, title], i) => {
    change(p.model, String(i+1));
    assert.equal(p.focus.textContent, focus);
    assert.equal(p.bar.max, catalog.common.length + 1);
    assert.ok(p.checks.children.some(a => a.querySelector("h3").textContent === title));
  });
});

test("모델과 추가 범위에 따라 상태가 분리되며 초기화는 현재 범위에 한정된다", async () => {
  const p = await page();
  change(p.first(), "확인");
  change(p.model, "2");
  assert.equal(p.bar.value, 0);
  change(p.first(), "보완");
  change(p.cloud, true);
  change(p.privacy, true);
  assert.equal(p.bar.max, catalog.common.length + 1 + catalog.cloud.length + catalog.privacy.length);
  assert.equal(p.bar.value, 0);
  change(p.cloud, false);
  change(p.privacy, false);
  assert.equal(p.first().value, "보완");
  p.ctx.confirm = () => false;
  p.reset.onclick();
  assert.equal(p.bar.value, 1);
  p.ctx.confirm = () => true;
  p.reset.onclick();
  assert.equal(p.bar.value, 0);
  change(p.model, "0");
  assert.equal(p.first().value, "확인");
});

test("검색과 미검토·보완 필터가 전체 진행률을 바꾸지 않는다", async () => {
  const p = await page();
  p.query.value = catalog.common[0][2];
  p.query.oninput();
  assert.equal(p.checks.childElementCount, 1);
  change(p.todo, true);
  change(p.first(), "보완");
  assert.equal(p.checks.childElementCount, 1);
  change(p.first(), "확인");
  assert.equal(p.checks.childElementCount, 0);
  p.query.value = "";
  p.query.oninput();
  assert.equal(p.checks.childElementCount, catalog.common.length - 1);
  assert.equal(p.bar.value, 1);
});

test("검색 결과가 없어도 CSV와 초안은 전체 범위의 상태와 근거를 포함한다", async () => {
  const p = await page();
  change(p.model, "2");
  change(p.cloud, true);
  change(p.first(), "보완");
  p.query.value = "__no_match__";
  p.query.oninput();
  assert.equal(p.checks.childElementCount, 0);
  p.csv.onclick();
  p.draft.onclick();
  const [csv, draft] = await Promise.all(p.files.map(file => file.text()));
  assert.equal(csv.trimEnd().split("\r\n").length, p.bar.max + 1);
  for (const text of [csv, draft]) {
    for (const term of [catalog.models[1][2], catalog.cloud[0][0], catalog.references.model[1], "보완"])
      assert.ok(text.includes(term));
    assert.ok(!text.includes(catalog.privacy[0][0]));
  }
  assert.equal(p.ctx.csvCell(' =1"'), '"\' =1"""');
});

test("N2SF를 먼저 보여 주고 분야별 변경 이력을 필터링한다", async () => {
  const p = await page();
  const notices = p.notices.children;
  assert.equal(notices[0].dataset.topic, "N2SF");
  for (const topic of ["N2SF", "CSAP", "개인정보보호", ""]) {
    change(p.topic, topic);
    assert.deepEqual(notices.filter(n => !n.hidden).map(n => n.id).sort(),
      catalog.notices.filter(n => !topic || n.topic === topic).map(n => n.id).sort());
  }
});

test("첫 수집 전에는 변경 없음으로 표시하지 않는다", async () => {
  const p = await page({version:1, checked_at:null, sources:[], history:[], weekly:null});
  assert.equal(p.sources.hidden, true);
  assert.match(p.summary.textContent, /첫 수집/);
});

test("손상된 수집 기록은 미확인으로 표시하고 점검표는 유지한다", async () => {
  const p = await page({version:1, checked_at:"invalid", sources:[], weekly:{}});
  assert.equal(p.sources.hidden, true);
  assert.match(p.summary.textContent, /미확인/);
  assert.equal(p.bar.max, catalog.common.length);
});

test("온전한 직전 주만 변경 없음으로 표시하고 오래된 기록은 보류한다", async () => {
  const now = new Date();
  const kst = new Date(now.getTime()+9*3600000);
  const day = i => new Date(kst.getTime()-86400000*i).toISOString().slice(0,10);
  const lastSunday = kst.getUTCDay() || 7;
  const history = Array.from({length:7}, (_, i) =>
    ({date:day(lastSunday+6-i), complete:true, changes:[]}));
  const state = {version:1, checked_at:now.toISOString(), history,
    sources:[{id:"guide", label:"지침", url:"https://www.ncsc.go.kr/", status:"unchanged"}],
    weekly:{start:history[0].date, end:history[6].date, days:7, complete:true, changes:[]}};
  const heading = async () => (await page(state)).summary.querySelector("h3").textContent;
  assert.match(await heading(), /후보 없음/);
  history[2].complete = false;
  assert.match(await heading(), /보류/);
  history[2].unconfirmed = ["guide"];
  state.sources.push({id:"law", label:"법령", url:"https://www.law.go.kr/", status:"unchanged"});
  const partial = await page(state);
  assert.ok(partial.summary.children.some(x => x.textContent?.includes("비교 완료 1곳")));
  assert.ok(partial.summary.children.some(x => x.textContent?.includes("미확인 · 지침")));
  history[2].unconfirmed = [];
  history[2].complete = true;
  state.checked_at = new Date(now.getTime()-48*3600000).toISOString();
  assert.match(await heading(), /보류/);
});

test("수집원 오류와 변경을 동시에 표시한다", async () => {
  const state = {version:1, checked_at:new Date().toISOString(),
    history:[{date:"2026-12-28", complete:false, changes:["guide"]}],
    sources:[{id:"guide", label:"지침", url:"https://www.ncsc.go.kr/", status:"error", added:[]}],
    weekly:{start:"2026-12-28", end:"2027-01-03", days:1, complete:false, changes:["guide"]}};
  const p = await page(state);
  assert.match(p.summary.querySelector("h3").textContent, /후보 1곳/);
  assert.equal(p.summary.querySelector("a").href, state.sources[0].url);
  assert.ok(p.summary.children.some(x => x.className === "warn" && x.textContent.includes("지침")));
});
