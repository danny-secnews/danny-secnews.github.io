"use strict";
const el = id => document.getElementById(id);
const today = new Date(Date.now() + 9 * 3600000).toISOString().slice(0, 10);
function node(tag, text, cls) {
  const n = document.createElement(tag);
  if (text) n.textContent = text;
  if (cls) n.className = cls;
  return n;
}
function link([title, url]) {
  const a = node("a", title + " ↗");
  if (new URL(url).protocol !== "https:") throw Error("URL");
  a.href = url;
  return a;
}
async function data(name) {
  const r = await fetch(name, {cache:"no-cache"});
  if (!r.ok) throw Error(name);
  return r.json();
}
function download(name, type, value) {
  const url = URL.createObjectURL(new Blob([value], {type:type + ";charset=utf-8"}));
  const a = node("a");
  a.download = name;
  a.href = url;
  a.click();
  setTimeout(() => URL.revokeObjectURL(url), 30000);
}
function csvCell(value) {
  const prefix = /^[\s]*[=+@-]/.test(value) ? "'" : "";
  return '"' + prefix + value.replaceAll('"', '""') + '"';
}

function review(catalog) {
  const model = el("model"), query = el("query"), todo = el("todo");
  const states = ["미검토", "확인", "보완", "해당 없음"];
  const selections = new Map();
  const options = ["cloud","privacy"];
  let rows, results;
  model.add(new Option("공통 검토 · 모델 선정 전", "0"));
  catalog.models.forEach(([name], i) => model.add(new Option((i+1) + ". " + name, i+1)));

  function scope() {
    return [model.selectedOptions[0].text, ...options.filter(id => el(id).checked)
      .map(id => el(id).parentNode.textContent)].join(" / ");
  }
  function selectScope() {
    rows = [...catalog.common];
    const item = catalog.models[Number(model.value)-1];
    el("focus").textContent = item ? item[1] :
      "기관의 적용 범위와 업무정보 등급부터 확인하세요. 모델을 선택하면 해당 설계 질문이 추가됩니다.";
    if (item) rows.splice(5, 0, [...item.slice(2), "model", "설계 담당"]);
    for (const id of options) if (el(id).checked) rows.push(...catalog[id]);
    if (!selections.has(scope())) selections.set(scope(), rows.map(() => states[0]));
    results = selections.get(scope());
    render();
  }
  function update() {
    const count = results.filter(s => s !== states[0]).length;
    el("progress").textContent = '상태 지정 ' + count + ' / ' + rows.length;
    const bar = document.querySelector("progress");
    bar.max = rows.length;
    bar.value = count;
  }
  function render() {
    const checks = el("checks");
    checks.replaceChildren();
    rows.forEach(([title, question, proof, ref, owner], i) => {
      const source = catalog.references[ref];
      const haystack = [title, question, proof, owner, source[0]].join(" ").toLowerCase();
      if (!haystack.includes(query.value.trim().toLowerCase())) return;
      if (todo.checked && ![states[0],states[2]].includes(results[i])) return;
      const article = node("article"), header = node("div", "", "row");
      const select = node("select");
      select.setAttribute("aria-label", title + " 검토 상태");
      for (const state of states) select.add(new Option(state, state));
      select.value = results[i];
      select.onchange = () => {
        results[i] = select.value;
        if (todo.checked) {
          render();
          (checks.querySelector("select") || todo).focus();
        } else update();
      };
      header.append(node("h3", title), select);
      const evidence = node("p", "", "hint");
      evidence.append(node("b", owner + " · 증빙 예시 "), proof);
      article.append(header, node("p", question), evidence, link(source));
      checks.append(article);
    });
    el("found").textContent = checks.childElementCount ?
      checks.childElementCount + "개 표시 · 점검 질문과 담당 역할은 편집 제안입니다." : "조건에 맞는 항목이 없습니다.";
    update();
  }
  function report() {
    return rows.map(([title, question, proof, ref, owner], i) =>
      [title, results[i], owner, question, proof, ...catalog.references[ref]]);
  }
  el("csv").onclick = () => {
    const grid = [["내보낸 날짜(KST)", "범위", "항목", "상태", "담당 제안", "점검 질문", "증빙 예시",
      "참고 근거", "원문", "판단 근거", "보완 대책", "담당자", "목표일"],
      ...report().map(row => [today, scope(), ...row, "", "", "", ""])];
    download("SecNews-" + today + ".csv", "text/csv",
      "\uFEFF" + grid.map(row => row.map(csvCell).join(",")).join("\r\n") + "\r\n");
  };
  el("draft").onclick = () => {
    const lines = ["# N2SF 보안기술검토서 초안", "", today + " KST · " + scope(),
      "자료 기준 " + catalog.reviewed + " · SecNews 실무 제안. 기관의 공식 검토를 대체하지 않습니다.",
      "", "## 사업 범위와 판단 근거", el("focus").textContent, "",
      "- 업무기능 및 정보등급 / 시스템·도메인 / 연계 경로 / 적용 판본을 내부에서 보완하세요.",
      "- 미검토 " + results.filter(s=>s===states[0]).length + "건 · 보완 " +
        results.filter(s=>s===states[2]).length + "건", ""];
    for (const [title, state, owner, question, proof, label, url] of report()) {
      lines.push("## " + title + " · " + state, question, "", "- 담당 역할 제안 · " + owner,
        "- 증빙 예시 · " + proof, "- [" + label + "](" + url + ")",
        "- 적용·제외 근거 / 증빙 위치 ____", "- 보완 대책 / 담당자 / 목표일 / 재확인 결과 ____", "");
    }
    download("N2SF-" + today + ".md", "text/markdown", lines.join("\n"));
  };
  el("reset").onclick = () => {
    if (confirm("현재 선택한 범위의 검토 상태를 모두 지울까요?")) {
      selections.delete(scope());
      selectScope();
    }
  };
  for (const id of ["model", ...options]) el(id).onchange = selectScope;
  query.oninput = render;
  todo.onchange = render;
  selectScope();
  el("review").hidden = false;
}

function publications(catalog) {
  const list = el("notices");
  el("asof").textContent = catalog.reviewed +
    " 기준 · N2SF 먼저 표시 · 우선은 착수 전, 계획은 일정에 반영, 참고는 관련 사업에 활용하는 편집 제안입니다.";
  const ordered = [...catalog.notices].sort((a,b) =>
    Number(b.topic === "N2SF") - Number(a.topic === "N2SF") || b.date.localeCompare(a.date));
  for (const item of ordered) {
    const d = node("details"), title = node("summary");
    d.id = item.id;
    d.dataset.topic = item.topic;
    title.append(node("span", item.topic + " · " + item.priority, "badge"), item.title);
    const when = item.effective ? "시행 " + item.effective : "별도 시행일 없음";
    d.append(title, node("time", item.date + " · " + item.kind + " · " + when),
      node("p", item.change), node("p", item.action),
      node("p", "증빙 · " + item.evidence, "hint"), link(catalog.references[item.ref]));
    list.append(d);
  }
  el("topic").onchange = () => {
    for (const d of list.children) d.hidden = !!el("topic").value && d.dataset.topic !== el("topic").value;
  };
  function showHash() {
    const target = el(location.hash.slice(1));
    if (target && target.parentNode === list) {
      el("topic").value = "";
      el("topic").onchange();
      target.open = true;
      target.scrollIntoView();
    }
  }
  window.addEventListener("hashchange", showHash);
  const future = ordered.filter(x => x.effective && x.effective >= today)
    .sort((a,b) => a.effective.localeCompare(b.effective));
  for (const item of future) {
    const days = Math.round((Date.parse(item.effective)-Date.parse(today))/86400000);
    const a = node("a");
    a.href = "#" + item.id;
    a.append(node("time", item.effective + " · " + (days ? "D-" + days : "오늘 시행")), item.title);
    a.onclick = () => { if (location.hash === a.hash) showHash(); };
    el("calendar").append(a);
  }
  if (!future.length) el("calendar").textContent = "등록 자료 중 예정된 시행일이 없습니다.";
  el("updates").hidden = false;
  showHash();
}

function snapshot(state) {
  const summary = el("summary"), details = el("sources");
  if (state.version !== 1) throw Error();
  if (state.checked_at === null && !state.sources.length) {
    summary.textContent = "첫 수집 전입니다. 매주 월요일 직전 월~일의 변경 후보를 집계합니다.";
    details.hidden = true;
    return;
  }
  const age = Date.now() - Date.parse(state.checked_at);
  const names = {baseline:"첫 확인", changed:"변경 후보", unchanged:"동일", error:"확인 실패"};
  const week = state.weekly, rows = state.sources;
  if (!Number.isFinite(age) || !rows.length || !Array.isArray(week.changes) ||
      rows.some(s => !Object.hasOwn(names,s.status)) || !Array.isArray(state.history) ||
      !Number.isInteger(week.days) || week.days < 0 || week.days > 7 ||
      Date.parse(week.end) - Date.parse(week.start) !== 6*86400000 ||
      new Date(week.start).getUTCDay() !== 1) throw Error();
  const days = state.history.filter(d => d.date >= week.start && d.date <= week.end);
  const events = new Set(days.flatMap(d => d.changes));
  const gaps = new Set(days.flatMap(d => d.unconfirmed || []));
  if (days.length !== week.days || new Set(days.map(d => d.date)).size !== days.length ||
      events.size !== week.changes.length || week.changes.some(id => !events.has(id)) ||
      [...events, ...gaps].some(id => !rows.some(s => s.id === id))) throw Error();
  const failed = rows.filter(s => s.status === "error").length;
  const changed = rows.filter(s => s.status === "changed").length;
  const sinceEnd = (Date.parse(today) - Date.parse(week.end))/86400000;
  const stale = age > 36*3600000 || age < -300000 || sinceEnd < 1 || sinceEnd > 7;
  const complete = !stale && !gaps.size && week.complete === true && week.days === 7 &&
    days.every(d => d.complete === true);
  const text = week.changes.length ? "변경 후보 " + week.changes.length + "곳" :
    complete ? "비교한 범위에서 변경 후보 없음" : "변경 여부 확인 보류";
  summary.replaceChildren(node("time", week.start + " ~ " + week.end),
    node("h3", text + (complete ? "" : " · 불완전")),
    node("p", week.days + "일 기록 · 목록 이동이나 파일 교체도 포함됩니다. 기준 개정 여부는 원문을 확인하세요."));
  if (stale) summary.append(node("p","기록 시각을 확인하세요. 최신 상태를 보장할 수 없습니다.","warn"));
  if (!stale && week.days === 7 && gaps.size && days.every(d => d.complete || d.unconfirmed?.length)) {
    const covered = rows.filter(s => !gaps.has(s.id));
    summary.append(node("p", "7일간 비교 완료 " + covered.length + "곳 · 이 중 변경 후보 " +
      covered.filter(s => events.has(s.id)).length + "곳"));
    summary.append(node("p", "일부 또는 전체 기간 미확인 · " +
      rows.filter(s => gaps.has(s.id)).map(s => s.label).join(", "), "warn"));
  }
  for (const s of rows.filter(s => events.has(s.id) || s.status === "changed")) {
    const event = node("p");
    event.append(node("b", events.has(s.id) ? "직전 주 · " : "최근 수집 · "), link([s.label, s.url]));
    summary.append(event);
    if (s.added.length && s.last_change) summary.append(node("p", "최근 목록 진입 · " +
      s.last_change.slice(0,10) + " · " + s.added[0], "hint"));
  }
  summary.append(node("p", state.checked_at.slice(0,16).replace("T"," ") + " KST · 최근 수집", "hint"),
    node("b", rows.length + "곳 중 변경 후보 " + changed + "곳 · 실패 " + failed + "곳"));
  if (failed) summary.append(node("p", "최근 수집 실패 · " +
    rows.filter(s => s.status === "error").map(s => s.label).join(", "), "warn"));
  if (rows.some(s => s.status === "baseline")) summary.append(node("p","첫 확인 자료는 비교에서 제외합니다."));
  const body = details.querySelector("div");
  body.append(node("p","직전 주에 변경된 출처를 표시합니다. 차이는 출처별 마지막 변경 시점 기준이며 목록 진입·이탈은 각 3건까지 표시합니다."));
  for (const s of rows) {
    const row = node("article");
    row.append(link([s.label,s.url]), node("p", names[s.status] + (s.reason ? " (" + s.reason + ")" : "") +
      (week.changes.includes(s.id) ? " · 직전 주 변경" : ""), s.status==="error" ? "warn" : ""));
    if (s.last_success) row.append(node("p","마지막 성공 " + s.last_success.slice(0,16).replace("T"," "), "hint"));
    if (s.last_change) {
      row.append(node("p", s.last_change.slice(0,10) + " · SHA-256 앞 10자리", "hint"),
        node("code", s.previous_digest.slice(0,10) + " → " + s.digest.slice(0,10)));
      for (const name of s.added) row.append(node("p","목록 진입 · " + name));
      for (const name of s.removed) row.append(node("p","목록 이탈 · " + name));
    }
    body.append(row);
  }
}
data("catalog.json").then(c => { review(c); publications(c); }).catch(() => {
  el("error").hidden = false;
  el("error").textContent = "점검 자료를 읽지 못했습니다. 공식 자료를 확인하세요.";
});
data("status.json").then(snapshot).catch(() => {
  el("summary").textContent = "수집 기록을 확인할 수 없습니다. 변경 여부는 미확인입니다.";
  el("sources").hidden = true;
});
