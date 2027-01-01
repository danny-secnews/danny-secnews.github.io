/* 발행 목록, 일자별 기사와 점검 기록만 읽는다. 기사 요약이나 추적 요청은 추가하지 않는다. */
(() => {
  "use strict";
  const $ = id => document.getElementById(id);
  const svgNS = "http://www.w3.org/2000/svg";
  const {categories, day, dateKey, validDate, weekOf, dateOnly, validItem, newest, readJSON, readIssue, readWeek} = window.Briefings;
  const pageSize = 10;
  const daily = new Map();
  const md = key => key.slice(5, 10).replace("-", ".");
  const weekday = key => "일월화수목금토"[new Date(key).getUTCDay()];
  const niceDate = key => {
    const [y, m, d] = key.split("-").map(Number);
    return y + "년 " + m + "월 " + d + "일 (" + weekday(key) + ")";
  };
  let selected, latest, lastReport, active = "all", limit = pageSize;
  let articles = [], weekly = [], stories = [], slide = 0;
  let grade = "all", repeated = [];
  const grades = {all: "전체", urgent: "긴급", important: "중요", normal: "일반"};
  const weight = {urgent: 2, important: 1, normal: 0};
  const byPriority = (a,b) => (weight[b.priority] ?? -1) - (weight[a.priority] ?? -1) ||
    Number(!!b.official) - Number(!!a.official) || Number(b.state === "updated") - Number(a.state === "updated") ||
    newest(a,b);
  let mode, searchScope = "", loadID = 0;

  function el(tag, text, cls) {
    const node = document.createElement(tag);
    if (text != null) node.textContent = text;
    if (cls) node.className = cls;
    return node;
  }
  function svg(tag, attrs) {
    const node = document.createElementNS(svgNS, tag);
    for (const [key, val] of Object.entries(attrs)) node.setAttribute(key, val);
    return node;
  }
  function icon(name) {
    const node = svg("svg", {class: "icon", "aria-hidden": "true"});
    node.append(svg("use", {href: "#" + name}));
    return node;
  }
  function link(text, url, external = false) {
    const node = el("a", text);
    node.href = url;
    if (external) {
      node.target = "_blank";
      node.rel = "noopener noreferrer";
    }
    return node;
  }
  function button(label, cls) {
    const node = el("button", label, cls);
    node.type = "button";
    return node;
  }
  function time(text, iso) {
    const node = el("time", text);
    node.dateTime = iso;
    return node;
  }

  function timestamp(it) {
    const key = it.published.slice(0, 10);
    if (!validDate(key)) return el("span");
    if (dateOnly(it)) return time(md(key), key);
    return time(md(key) + " " + it.published.slice(11, 16), it.published);
  }
  function chooseStories() {
    stories = [];
    for (const cat of ["privacy", "domestic", "global", "kisa"]) {
      const item = articles.filter(it => it.cat === cat).sort(byPriority)[0];
      if (item) stories.push(item);
    }
    stories.sort(byPriority);
    slide = 0;
    showStory();
  }
  function showStory() {
    const item = stories[slide];
    $("story-grade").textContent = item?.priority === "urgent" ? "긴급 이슈" :
      item?.priority === "important" ? "중요 이슈" : "주요 이슈";
    const title = el("h2");
    title.append(item ? link(item.title, item.link, true) : link("데일리 브리핑 보기", "daily/"));
    $("story").replaceChildren(title);
    document.querySelector(".carousel").hidden = stories.length < 2;
    if (!item) return;
    title.firstChild.title = item.title;
    title.classList.toggle("long", item.title.length > 35);
    const info = el("p");
    info.append(item.source, "·", timestamp(item), icon("up-right"));
    $("story").append(info);
    $("position").replaceChildren(el("b", slide + 1), " / " + stories.length);
  }
  function move(step) {
    if (!stories.length) return;
    slide = (slide + step + stories.length) % stories.length;
    showStory();
  }
  $("back").onclick = () => move(-1);
  $("forward").onclick = () => move(1);
  const feature = document.querySelector(".feature");
  let originX;
  feature.addEventListener("touchstart", e => { originX = e.touches[0].clientX; }, {passive: true});
  feature.addEventListener("touchend", e => {
    const dx = e.changedTouches[0].clientX - originX;
    if (Math.abs(dx) > 60) move(dx < 0 ? 1 : -1);
  }, {passive: true});

  // 발행물 건수의 합계다. 중복 제거한 검색 결과 수와 구분한다.
  function drawWeek(keys) {
    const counts = keys.map(key => daily.get(key)?.total);
    const known = counts.filter(Number.isFinite);
    const sum = known.reduce((a, b) => a + b, 0);
    const prev = weekOf(dateKey(Date.parse(keys[0]) - day)).map(key => daily.get(key)?.total);
    const previousSum = prev.reduce((a, b) => a + b, 0);
    $("range").textContent = md(keys[0]) + " – " + md(keys[6]);
    const big = el("strong", known.length ? sum : "–");
    big.append(el("small", "건"));
    $("total").replaceChildren(big);
    if (known.length === 7 && prev.every(Number.isFinite) && previousSum > 0) {
      const change = (sum - previousSum) / previousSum * 100;
      const prefix = change === 0 ? "" : change > 0 ? "↑ " : "↓ ";
      const delta = el("span", prefix + Math.abs(change).toFixed(1) + "%", change > 0 ? "change up" : "change");
      $("total").append(delta, "직전 7일 대비");
    } else {
      $("total").append("발행 " + known.length + "일 기준");
    }

    const chart = $("chart");
    const plot = svg("svg", {viewBox: "0 0 600 100", preserveAspectRatio: "none", "aria-hidden": "true"});
    const grad = svg("linearGradient", {id: "area", x1: 0, y1: 0, x2: 0, y2: 1});
    for (const [offset, opacity] of [[0, .22], [1, .015]]) {
      grad.append(svg("stop", {offset, "stop-color": "var(--blue)", "stop-opacity": opacity}));
    }
    plot.append(grad);
    for (const y of [0, 48, 96]) {
      plot.append(svg("path", {d: "M0 " + y + "h600", stroke: "var(--line)", "stroke-dasharray": "4 4", "vector-effect": "non-scaling-stroke"}));
    }
    chart.replaceChildren(plot);
    const high = Math.max(...known, 1);
    const low = Math.max(0, Math.min(...known) - high * .18);
    let path = "", start = 0;
    keys.forEach((key, i) => {
      const value = counts[i];
      const cell = button(null, "day");
      cell.append(el("span", md(key)));
      const label = niceDate(key) + (Number.isFinite(value) ? " · " + value + "건" : daily.has(key) ? " · 집계 없음" : " · 미발행");
      cell.title = label;
      if (!Number.isFinite(value)) cell.append(el("small", daily.has(key) ? "집계 없음" : "미발행", "sr-only"));
      cell.disabled = !daily.has(key);
      if (i === 6) cell.setAttribute("aria-current", "date");
      cell.onclick = () => goTo(key);
      chart.append(cell);
      if (!Number.isFinite(value)) return; // 결측 구간을 0으로 그리거나 선으로 잇지 않는다.
      const x = i * 100, y = 5 + 86 * (high - value) / (high - low);
      const point = el("i", null, "point");
      point.style.setProperty("--y", y + "%");
      point.append(el("b", value));
      cell.append(" ", point, el("small", "건", "sr-only"));
      if (!path) {
        start = x;
        path = "M" + x + " " + y;
      } else {
        path += " L" + x + " " + y;
      }
      if (!Number.isFinite(counts[i + 1])) {
        plot.append(svg("path", {d: path + " V100 H" + start + "Z", fill: "url(#area)"}));
        plot.append(svg("path", {d: path, stroke: "var(--blue)", fill: "none", "stroke-width": 2.5,
          "stroke-linejoin": "round", "vector-effect": "non-scaling-stroke"}));
        path = "";
      }
    });
  }

  function renderAdvisories() {
    const list = $("advisories");
    list.replaceChildren();
    const notices = weekly.filter(it => it.cat === "kisa" && it.source === "KISA 보안공지").slice(0, 5);
    for (const it of notices) {
      const row = el("li");
      const a = link(null, it.link, true);
      const patch = /업데이트|패치/.test(it.title);
      a.append(el("span", patch ? "패치" : "공지", patch ? "advisory-kind" : "advisory-kind attention"),
        el("span", it.title), timestamp(it));
      row.append(a);
      list.append(row);
    }
    if (!notices.length) list.append(el("li", "선택한 발행일을 포함해 7일간 수집된 공지가 없습니다.", "empty"));
  }
  function renderReports(manifest) {
    const today = dateKey(Date.now() + 9 * 3600000);
    lastReport = manifest.find(it => ["kisa-cert", "law"].includes(it.cat) && validDate(it.date) && it.date <= today)?.date;
    for (const [cat, label] of [["kisa-cert", "KISA 주간 리포트"], ["law", "법령·제도 분석"]]) {
      const item = manifest.find(it => it.cat === cat);
      const block = el("div", null, "report");
      const row = el("div", null, "row");
      const all = link(label, cat + "/");
      all.className = "minor";
      all.append(icon("next"));
      row.append(all);
      block.append(row);
      if (item && item.url.startsWith(cat + "/")) {
        row.append(time(item.date.replaceAll("-", "."), item.date));
        const batch = manifest.filter(it => it.cat === cat && it.date === item.date && it.url.startsWith(cat + "/"));
        for (const report of batch.slice(0, 3)) {
          const title = link(report.title, report.url);
          title.className = "title";
          block.append(title);
        }
      }
      $("series").append(block);
    }
    // 통합판은 같은 날짜의 데일리 원본과 별도 발행물이다. 주간 합계에는 더하지 않는다.
    const specials = manifest.filter(it => it.cat === "daily" && /^daily\/security-news-\d{4}-\d\d-\d\d\.html$/.test(it.url));
    if (specials.length) {
      const archive = el("details", null, "report specials");
      archive.append(el("summary", "지난 데일리 통합판"));
      for (const item of specials) archive.append(link(item.title, item.url));
      $("series").append(archive);
    }
  }

  // 저장한 기사와 테마는 이 브라우저에만 남는다. 저장소 차단 시 세션 내에서만 사용한다.
  const storageKey = "secnews:saved";
  const saved = new Map();
  try {
    const existing = JSON.parse(localStorage.getItem(storageKey) || "[]");
    for (const item of existing) if (validItem(item)) saved.set(item.identity || item.link, item);
  } catch { /* private browsing */ }
  function syncBookmarks() {
    $("saved-open").classList.toggle("filled", saved.size > 0);
    document.querySelectorAll("button.save").forEach(btn => {
      const on = saved.has(btn.dataset.link);
      btn.setAttribute("aria-pressed", String(on));
      btn.title = on ? "저장 취소" : "기사 저장";
      btn.setAttribute("aria-label", btn.title + " · " + btn.dataset.title);
    });
  }
  let toastTimer;
  function toast(message) {
    const target = $("dialog").open ? $("dialog") : document.body;
    target.append($("toast"));
    $("toast").textContent = message;
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => { $("toast").textContent = ""; }, 2500);
  }
  function toggle(item, btn) {
    const id = item.identity || item.link;
    const remove = saved.has(id);
    if (remove) saved.delete(id);
    else saved.set(id, item);
    try {
      localStorage.setItem(storageKey, JSON.stringify([...saved.values()]));
      toast(remove ? "저장을 취소했습니다." : "이 브라우저에 기사를 저장했습니다.");
    } catch {
      toast("브라우저에서 저장을 차단해 이 화면에서만 변경됩니다.");
    }
    if ($("dialog").open && mode === "saved") {
      const next = btn.closest("li").nextElementSibling || btn.closest("li").previousElementSibling;
      btn.closest("li").remove();
      if (!saved.size) renderResults();
      (next?.querySelector("button") || $("close-dialog")).focus();
    }
    syncBookmarks();
  }
  function articleRow(item) {
    const row = el("li");
    const a = link(null, item.link, true);
    const meta = el("div", null, "meta");
    if (Object.hasOwn(weight, item.priority)) {
      meta.append(el("span", grades[item.priority], "badge " + item.priority));
    }
    meta.append(el("span", item.label, "badge " + item.cat));
    if (item.official) meta.append(el("span", "공식", "badge global"));
    meta.append(item.source, timestamp(item));
    for (const cv of item.cves || []) meta.append(el("span", cv, "badge"));
    a.append(meta, el("h3", item.title));
    if (item.reason) a.append(el("p", item.reason, "grade-reason"));
    if (item.state === "updated" && validDate(item.previous)) {
      meta.append(el("span", md(item.previous) + " 대비 제목 또는 CVE 변경", "badge revised"));
    }
    const btn = button(null, "save icon-btn");
    btn.append(icon("bookmark"));
    btn.dataset.link = item.identity || item.link;
    btn.dataset.title = item.title;
    btn.onclick = () => toggle(item, btn);
    row.append(a, btn);
    return row;
  }
  function inCategory(it) { return active === "all" || it.cat === active; }
  function resetSources() {
    const counts = new Map();
    for (const item of articles.filter(inCategory)) {
      counts.set(item.publisher, (counts.get(item.publisher) || 0) + 1);
    }
    const entries = [...counts].sort(([a],[b]) => a.localeCompare(b, "ko"));
    $("publisher").replaceChildren(new Option("전체 발행처 " + counts.size + "곳", ""),
      ...entries.map(([name,n]) => new Option(name + " · " + n + "건", name)));
    $("duplicates").open = false;
    const group = repeated.filter(inCategory);
    $("duplicates").hidden = !group.length;
    $("repeat-label").textContent = "이전에 실린 기사 " + group.length + "건";
    $("repeat-list").replaceChildren(...group.map(item => {
      const li = el("li");
      if (validDate(item.previous)) {
        li.append(link(md(item.previous) + " 수록", "?date=" + item.previous + "#feed"));
      }
      li.append(link(item.title + " ↗", item.link, true));
      return li;
    }));
    grade = "all";
  }
  function renderFeed() {
    const publisher = $("publisher").value;
    $("publisher-label").textContent = $("publisher").selectedOptions[0].textContent;
    const group = articles.filter(it => inCategory(it) && (!publisher || publisher === it.publisher));
    for (const btn of $("grades").children) {
      const id = btn.dataset.id;
      const count = id === "all" ? group.length : group.filter(it => it.priority === id).length;
      btn.replaceChildren(grades[id] + " ", el("b", count));
      btn.setAttribute("aria-pressed", String(grade === id));
    }
    const items = group.filter(it => grade === "all" || it.priority === grade);
    switch ($("sort").value) {
      case "major": items.sort(byPriority); break;
      case "source": items.sort((a,b) => a.source.localeCompare(b.source, "ko") || newest(a,b)); break;
      default: items.sort(newest);
    }
    $("count").textContent = items.length;
    $("articles").replaceChildren(...items.slice(0, limit).map(articleRow));
    if (!items.length) $("articles").append(el("li", "선택한 조건에 맞는 기사가 없습니다.", "empty"));
    $("more").hidden = limit >= items.length;
    for (const cat of $("categories").children) cat.setAttribute("aria-pressed", String(cat.dataset.id === active));
    syncBookmarks();
  }
  for (const [key, name] of Object.entries(categories)) {
    const tab = button(name);
    tab.dataset.id = key;
    tab.onclick = () => { active = key; limit = pageSize; resetSources(); renderFeed(); };
    $("categories").append(tab);
  }
  for (const key of Object.keys(grades)) {
    const choice = button(grades[key]);
    choice.dataset.id = key;
    choice.onclick = () => { grade = key; limit = pageSize; renderFeed(); };
    $("grades").append(choice);
  }
  $("publisher").onchange = () => { grade = "all"; limit = pageSize; renderFeed(); };
  $("sort").onchange = () => {
    $("sort-label").textContent = $("sort").selectedOptions[0].textContent;
    limit = pageSize;
    renderFeed();
  };
  $("more").onclick = () => {
    const first = limit;
    limit += pageSize;
    renderFeed();
    $("articles").children[first]?.querySelector("a").focus({preventScroll: true});
  };

  let searchDays = 90, kind = "all", searchRequest = 0, usingLocal = false;
  function showRows(items, message) {
    const list = $("results");
    $("info").textContent = message;
    list.replaceChildren();
    list.scrollTop = 0;
    if (!items.length) list.append(el("li", mode === "search" ? "일치하는 자료가 없습니다." : "뉴스 옆의 북마크를 눌러 기사를 저장하세요.", "empty"));
    let position = 0;
    function next() {
      const batch = items.slice(position, mode === "saved" ? items.length : position+25);
      list.append(...batch.map(articleRow));
      position += batch.length;
      if (position < items.length) {
        const more = button("검색 결과 더보기", "more");
        const li = el("li");
        li.append(more);
        list.append(li);
        more.onclick = () => {
          li.remove();
          const i = position;
          next();
          list.children[i]?.querySelector("a")?.focus({preventScroll:true});
        };
      }
      syncBookmarks();
    }
    next();
  }
  async function renderResults() {
    const request = ++searchRequest;
    usingLocal = false;
    if (mode !== "search") return showRows([...saved.values()].reverse(), "이 브라우저에 저장한 자료입니다.");
    const query = $("query").value.trim();
    const words = query.toLowerCase().split(/\s+/);
    const local = () => kind === "report" ? [] : weekly.filter(it => {
      const text = [it.title, it.source, ...it.cves].join(" ").toLowerCase();
      return words.every(q => text.includes(q));
    });
    const fallback = () => {
      usingLocal = true;
      showRows(local(), "통합 색인에 연결하지 못했습니다. " + searchScope + " 뉴스만 검색 가능");
    };
    if (!window.SecNewsSearch) return fallback();
    showRows(local().slice(0, 10), "발행 자료를 검색하고 있습니다.");
    try {
      const asOf = selected === latest && lastReport > latest && kind !== "news" ? lastReport : selected;
      const result = await window.SecNewsSearch.search(query, {date:asOf, days:searchDays, kind});
      if (request !== searchRequest) return;
      const rows = result.items.filter(validItem);
      if (result.incomplete) {
        usingLocal = true;
        const links = new Set(rows.map(r => r.identity || r.link));
        rows.push(...local().filter(r => !links.has(r.identity || r.link)));
      }
      showRows(rows, result.from + " ~ " + result.to + " · 중복 제외 " + rows.length + "건" +
        (result.incomplete ? " (일부 자료 미확인)" : ""));
    } catch { if (request === searchRequest) fallback(); }
  }
  if ($("search-options")) {
    for (const option of $("search-options").querySelectorAll("button")) {
      option.onclick = () => {
        for (const btn of option.parentElement.children) btn.setAttribute("aria-pressed", String(btn === option));
        if (option.dataset.days) searchDays = Number(option.dataset.days);
        else kind = option.dataset.kind;
        renderResults();
      };
    }
  }
  function showDialog(which) {
    mode = which;
    const search = mode === "search";
    $("dialog-title").textContent = search ? "뉴스·분석 통합 검색" : "저장한 자료";
    if ($("search-options")) $("search-options").hidden = !search || !window.SecNewsSearch;
    document.querySelector(".search-field").hidden = !search;
    $("query").value = "";
    renderResults();
    $("dialog").showModal();
    $(search ? "query" : "close-dialog").focus();
  }
  $("search-open").onclick = () => showDialog("search");
  $("saved-open").onclick = () => showDialog("saved");
  $("close-dialog").onclick = () => $("dialog").close();
  $("dialog").onclick = e => {
    if (e.target !== $("dialog")) return;
    const r = $("dialog").getBoundingClientRect();
    if (e.clientX < r.left || e.clientX > r.right || e.clientY < r.top || e.clientY > r.bottom) $("dialog").close();
  };
  $("query").oninput = renderResults;
  document.addEventListener("keydown", event => {
    if (event.key === "/" && !event.ctrlKey && !event.altKey && !event.metaKey && !document.querySelector("dialog[open]") && !$("search-open").disabled) {
      event.preventDefault();
      showDialog("search");
    }
  });
  const system = matchMedia("(prefers-color-scheme: dark)");
  let preference = document.documentElement.dataset.theme;
  function paintTheme() {
    const dark = preference ? preference === "dark" : system.matches;
    document.documentElement.dataset.theme = dark ? "dark" : "light";
    $("theme").replaceChildren(icon(dark ? "sun" : "moon"));
    $("theme").title = dark ? "라이트 모드" : "다크 모드";
    $("theme").setAttribute("aria-label", $("theme").title);
  }
  $("theme").onclick = () => {
    preference = document.documentElement.dataset.theme === "dark" ? "light" : "dark";
    paintTheme();
    try { localStorage.setItem("secnews:theme", preference); } catch {}
  };
  system.addEventListener?.("change", paintTheme);
  paintTheme();
  syncBookmarks();

  // 공개 확인은 기사 수집과 별개의 관측이다. 늦은 확인만으로 지각 발행을 단정하지 않는다.
  const monitor = $("monitor-dialog");
  const localTime = new Intl.DateTimeFormat("ko-KR", {
    timeZone: "Asia/Seoul", hourCycle: "h23", hour: "2-digit", minute: "2-digit", second: "2-digit"
  });
  const clock = iso => iso && Number.isFinite(Date.parse(iso)) ? localTime.format(new Date(iso)) : "–";
  const monitorDate = () => selected && selected !== latest ? selected : dateKey(Date.now() + 9 * 3600000);
  const timing = row => row?.on_time === true ? "정시 확인" : row?.on_time === false ? "마감 후 확인" : "미확인";
  const trigger = type => type === "schedule" ? "예약" : type === "workflow_dispatch" ? "수동·보조" : "미확인";
  const sourceOK = s => s.status === "ok" || s.status === "empty";
  const sourceLabels = {ok: "정상", empty: "신규 없음", timeout: "시간 초과", network: "연결 오류", http: "HTTP 오류", parse: "형식 오류"};
  const resultLabels = {confirmed: "공개 확인", collection_failed: "수집 실패", build_failed: "생성 실패",
    publish_failed: "발행 실패", unverified: "공개 미확인"};
  const actionLabels = {publish: "첫 발행", refresh: "보강", force: "재발행", skip: "기존 호 점검", probe: "별도 점검"};
  let records, checking = false;

  function describeRun(event, action, result) {
    return [trigger(event), actionLabels[action] || "점검", resultLabels[result] || "결과 미확인"].join(" · ");
  }
  function runLink(id, attempt) {
    const path = "https://github.com/danny-secnews/danny-secnews.github.io/actions/runs/" + id;
    return link("실행 기록", /^\d+$/.test(attempt) ? path + "/attempts/" + attempt : path, true);
  }
  function renderRuns(runs) {
    const details = el("details", null, "monitor-runs");
    details.append(el("summary", "실행 이력 " + runs.length + "회"));
    for (const run of [...runs].reverse()) {
      const line = el("p", clock(run.started_at) + " · " + describeRun(run.trigger, run.action, run.result));
      const errors = Object.keys(run.errors || {}).length;
      if (errors) line.append(el("b", " · 수집원 오류 " + errors + "곳", "monitor-alert"));
      if (/^\d+$/.test(run.id)) line.append(" ", runLink(run.id, run.attempt));
      details.append(line);
    }
    return details;
  }

  function renderSources(row) {
    const block = el("section", null, "monitor-detail");
    const list = row.sources;
    const healthy = list.filter(sourceOK).length;
    const head = el("div", null, "row");
    head.append(el("h3", "수집원별 결과"), el("strong", list.length ? "정상 " + healthy + " / " + list.length : "기록 없음"));
    block.append(head);
    if (!list.length) return block;
    const scope = row.source_result === "probe" ? "별도 점검입니다. 공개된 기사와 다를 수 있습니다."
      : row.source_result === "unverified" ? "저장소에 반영했지만 공개 여부는 확인되지 않았습니다."
      : row.source_result === "failed" ? "실패한 수집 결과로, 공개본에 반영되지 않았습니다." : "발행에 사용한 수집 결과입니다.";
    block.append(el("p", clock(row.sources_at) + " · " + scope));
    const table = el("table");
    table.id = "monitor-sources";
    table.append(el("caption", "주소별 수집 상태와 기사 수", "sr-only"));
    const titles = table.createTHead().insertRow();
    for (const label of ["수집원", "결과", "읽음", "후보", "선정"]) titles.append(el("th", label));
    const body = table.createTBody();
    for (const s of [...list].sort((a, b) => b.streak - a.streak || Number(sourceOK(a)) - Number(sourceOK(b)))) {
      const tr = body.insertRow();
      tr.append(el("th", s.name));
      const status = s.status === "http" && s.http_status ? "HTTP " + s.http_status : sourceLabels[s.status] || "미확인";
      const cell = tr.insertCell();
      cell.append(el("span", status, "badge " + (sourceOK(s) ? s.status === "ok" ? "global" : "" : "attention")));
      if (!sourceOK(s) && s.streak >= 2) cell.append(el("b", s.streak + "회 연속 실패"));
      else if (s.attempts > 1) cell.append(el("small", s.attempts + "회 시도"));
      for (const n of [s.parsed, s.recent, s.included]) tr.insertCell().textContent = sourceOK(s) && Number.isInteger(n) ? n : "–";
    }
    block.append(table, el("p", "후보는 수집 기간 안의 기사이며, 선정은 분야별 조건과 중복 제거를 적용한 건수입니다. ‘신규 없음’은 정상 응답입니다."));
    return block;
  }

  function showMonitorDay(key) {
    const row = records.get(key);
    for (const btn of $("monitor-week").children) btn.setAttribute("aria-pressed", String(btn.dataset.date === key));
    const panel = $("monitor-day");
    const title = el("div", null, "row");
    title.append(el("h3", niceDate(key)), el("strong", timing(row), "badge " + (row?.on_time === false ? "attention" : "")));
    panel.replaceChildren(title);
    if (!row) {
      panel.append(el("p", "이 날짜의 점검 기록이 없어 공개 시각과 수집 상태를 확인할 수 없습니다."));
      return;
    }
    const times = el("dl");
    const updated = row.latest_generated_at && row.latest_generated_at !== row.first_generated_at;
    for (const [label, stamp] of [["첫 수집", row.first_generated_at], ["첫 공개 확인", row.first_confirmed_at],
      ["보강 수집", updated ? row.latest_generated_at : null], ["최근 점검", row.last_checked_at]]) {
      const field = el("div");
      field.append(el("dt", label), el("dd", clock(stamp)));
      times.append(field);
    }
    panel.append(times);
    if (row.first_confirmed_at) {
      panel.append(el("p", "첫 확인 방식은 " + trigger(row.first_trigger) + "입니다. 실제 공개 시각은 첫 확인보다 이를 수 있습니다."));
    }
    const summary = el("p", describeRun(row.last_trigger, row.last_action, row.last_result),
      row.last_result === "confirmed" ? "" : "monitor-alert");
    if (/^\d+$/.test(row.run_id)) summary.append(" ", runLink(row.run_id));
    panel.append(summary);
    if (row.last_result !== "confirmed" && row.last_success_at) {
      panel.append(el("p", "마지막으로 공개를 확인한 시각은 " + clock(row.last_success_at) + "입니다."));
    }
    if (Array.isArray(row.runs) && row.runs.length > 1) panel.append(renderRuns(row.runs));
    panel.append(renderSources(row));
  }

  function renderMonitor() {
    if (!monitor) return; // 이전 HTML이 캐시에 남아 있어도 기사와 검색은 그대로 작동한다.
    const date = monitorDate();
    const row = records?.get(date);
    const list = row?.sources || [];
    const errors = list.filter(s => !sourceOK(s));
    const alert = $("monitor-warning");
    const opener = $("monitor-open");
    const summary = [];
    if (!checking && !records) summary.push("발행·수집 상태를 불러오지 못했습니다.");
    if (records && selected === latest && !row && Date.now() > Date.parse(date + "T08:40:00+09:00")) {
      summary.push("오늘 점검 기록이 아직 없습니다. 정시 공개 여부는 미확인입니다.");
    }
    if (row && row.last_result !== "confirmed") summary.push("최근 점검 결과는 ‘" + (resultLabels[row.last_result] || "미확인") + "’입니다.");
    if (errors.length) {
      const scope = row.source_result === "probe" ? "별도 점검" : "최근 수집";
      summary.push(scope + "에서 수집원 " + errors.length + "곳에 오류가 있었습니다.");
      const repeated = errors.filter(s => s.streak >= 2);
      if (repeated.length) summary.push(repeated.map(s => s.name).join(", ") + "에서 2회 이상 연속으로 실패했습니다.");
    }
    alert.textContent = summary.join(" ");
    alert.hidden = !summary.length;
    opener.classList.toggle("monitor-alert", !!summary.length);
    opener.hidden = false;
    const count = list.length ? (list.length - errors.length) + "/" + list.length : checking ? "…" : "미확인";
    $("monitor-count").textContent = count;
    opener.title = niceDate(date) + " · " + timing(row) + (list.length ? " · 수집원 정상 " + count : "");
    if (!monitor.open) return;
    $("monitor-refresh").disabled = checking;
    $("monitor-message").textContent = checking ? "상태를 확인하고 있습니다." : !records ? "점검 기록을 읽지 못했습니다. 다시 확인해 주세요." : "";
    $("monitor-week").hidden = !records;
    $("monitor-day").hidden = !records;
    const span = $("monitor-window");
    span.hidden = !records || selected !== latest;
    if (!records) return;
    if (!span.hidden) {
      const since = dateKey(Date.parse(date) - 29 * day);
      const recent = [...records.values()].filter(item => item.date >= since && item.date <= date);
      const timely = recent.filter(item => item.on_time === true).length;
      const late = recent.filter(item => item.on_time === false).length;
      span.textContent = "최근 30일 · 정시 확인 " + timely + "일 · 마감 후 확인 " + late
        + "일 · 미확인 " + (30 - timely - late) + "일 (기록 시작 전 포함)";
    }
    $("monitor-week").replaceChildren(...weekOf(date).map(key => {
      const item = records.get(key);
      const btn = button(null);
      btn.dataset.date = key;
      btn.append(el("span", md(key)), el("b", timing(item)));
      btn.disabled = !item;
      if (item?.on_time === false) btn.className = "monitor-alert";
      btn.onclick = () => showMonitorDay(key);
      return btn;
    }));
    showMonitorDay(date);
  }
  async function readMonitor() {
    if (checking) return;
    checking = true;
    renderMonitor();
    try {
      const data = await readJSON("monitor");
      if (data.version !== 1 || !Array.isArray(data.days) || !data.days.every(row =>
        validDate(row?.date) && Array.isArray(row.sources) && row.sources.every(s => typeof s?.name === "string")
        && (row.runs == null || (Array.isArray(row.runs) && row.runs.every(r => typeof r?.started_at === "string"))))) throw new Error();
      records = new Map(data.days.map(row => [row.date, row]));
    } catch {
      records = null;
    } finally {
      checking = false;
      renderMonitor();
    }
  }
  if (monitor) {
    $("monitor-open").onclick = () => {
      monitor.showModal();
      renderMonitor();
      $("monitor-body").scrollTop = 0;
    };
    $("monitor-close").onclick = () => monitor.close();
    $("monitor-refresh").onclick = readMonitor;
    readMonitor();
  }

  function warning(message, url, label) {
    const note = $("notice");
    note.hidden = false;
    if (note.childNodes.length) note.append(" ");
    note.append(message);
    if (url) note.append(" ", link(label, url));
  }
  function setStatus(issue) {
    const stamp = $("collected");
    const generated = issue?.generated || "";
    const stale = dateKey(Date.now() + 9 * 3600000) > dateKey(Date.parse(latest) + day);
    stamp.textContent = generated ? generated.slice(11, 16) + " KST 수집" : "";
    stamp.className = selected !== latest ? "past" : stale ? "stale" : "";
    if (selected !== latest) {
      const back = button("최신호로");
      back.onclick = () => goTo(latest);
      stamp.replaceChildren(back);
    } else if (stale) {
      warning("마지막 발행일은 " + niceDate(latest) + "입니다. 이후 발행 자료가 없습니다.", "daily/", "데일리 확인");
    }
  }
  function showIncomplete(incomplete, key) {
    if (!incomplete.length) return;
    warning(incomplete.map(md).join(", ") + " 자료를 읽지 못해 일부 뉴스·공지가 빠졌습니다.", daily.get(incomplete[0]).url, "해당 호 보기");
    const retry = button("다시 시도");
    retry.onclick = () => load(key);
    $("notice").append(" ", retry);
  }

  async function completeWeek(id, key, issue) {
    // 첫 화면의 글꼴과 지난 6일치 요청이 겹치지 않게 잠깐 양보한다.
    // 공지 바로가기, 날짜 전환, 오류 복구는 즉시 처리한다.
    if (id === 1 && issue && location.hash !== "#kisa" && document.fonts?.status === "loading") {
      await Promise.race([document.fonts.ready, new Promise(resolve => setTimeout(resolve, 145))]);
      if (id !== loadID) return;
    }
    const {keys, weekly: week, incomplete} = await readWeek(key, daily, issue);
    if (id !== loadID) return;
    weekly = week;
    searchScope = md(keys[0]) + " – " + md(key) + " 발행분" + (incomplete.length ? " (일부 누락)" : "");
    $("search-open").disabled = !weekly.length && !window.SecNewsSearch;
    renderAdvisories();
    if (issue) showIncomplete(incomplete, key);
    if (usingLocal && $("dialog").open && mode === "search") renderResults();
  }

  async function load(key) {
    const id = ++loadID;
    ++searchRequest;
    selected = key;
    const current = readIssue(key);
    renderMonitor();
    $("date").value = key;
    const pendingActions = document.querySelector("#action-panel[aria-busy]");
    if (pendingActions) pendingActions.hidden = key !== dateKey(Date.now() + 9 * 3600000);
    window.dispatchEvent(new Event("secnews:date"));
    $("date-label").textContent = niceDate(key);
    $("notice").hidden = true;
    $("notice").replaceChildren();
    $("share").hidden = true;
    $("search-open").disabled = true;
    $("collected").textContent = "불러오는 중";
    $("advisories").replaceChildren(el("li", "최근 공지를 불러오는 중입니다.", "empty loading"));
    const keys = weekOf(key);
    drawWeek(keys);
    const issue = await current;
    if (id !== loadID) return;
    let rows = issue?.items || [];
    if (rows.some(it => !it.priority) && window.SecNewsSearch?.issueRows) {
      try {
        const historic = await Promise.race([
          window.SecNewsSearch.issueRows(key),
          new Promise(resolve => setTimeout(() => resolve([]), 3500))
        ]);
        rows = rows.map(it => historic.find(old => old.link === it.link && old.title === it.title) || it);
      } catch { /* 분류 자료를 읽지 못해도 기존 일반호는 표시한다. */ }
    }
    if (id !== loadID) return; // 응답을 기다리는 동안 발행일이 바뀐 경우
    setStatus(issue);
    articles = rows.filter(it => it.state !== "repeat");
    repeated = [...(issue?.repeated || []), ...rows.filter(it => it.state === "repeat")];
    $("grades").hidden = articles.some(it => !it.priority);
    if ($("grades").hidden) warning("일부 긴급도 자료를 읽지 못해 분류 필터를 숨겼습니다.");
    weekly = [...(issue?.items || [])].sort(newest);
    searchScope = md(key) + " 발행분 (주간 자료 확인 중)";
    $("search-open").disabled = !weekly.length && !window.SecNewsSearch;
    $("share").hidden = !issue;
    active = "all";
    limit = pageSize;
    resetSources();
    chooseStories();
    renderFeed();
    if (!issue) {
      showIncomplete([key], key);
      $("articles").replaceChildren(el("li", "뉴스를 불러오지 못했습니다.", "empty"));
      $("count").textContent = "";
      $("story").querySelector("a").href = daily.get(key).url;
    }
    if ($("dialog").open && mode === "search") renderResults();
    // 주간 공지와 예비 검색 자료를 기다리지 않고 본 목록과 필터 상태를 유지한다.
    completeWeek(id, key, issue).catch(() => {
      if (id !== loadID) return;
      searchScope = md(key) + " 발행분 (주간 자료 누락)";
      $("advisories").replaceChildren(el("li", "주간 공지를 불러오지 못했습니다.", "empty"));
      if (issue) showIncomplete(keys.filter(d => daily.has(d) && d !== key), key);
    });
  }
  function requestedDate() {
    const key = new URL(location.href).searchParams.get("date");
    return daily.has(key) ? key : latest;
  }
  function goTo(key) {
    if (!daily.has(key) || key === selected) return;
    const url = new URL(location.href);
    if (key === latest) url.searchParams.delete("date");
    else url.searchParams.set("date", key);
    url.hash = "";
    history.pushState(null, "", url);
    load(key);
    $("date").focus({preventScroll: true});
  }
  $("date").onchange = () => goTo($("date").value);
  window.addEventListener("popstate", () => { if (latest) load(requestedDate()); });
  $("share").onclick = async () => {
    const url = new URL(daily.get(selected).url, document.baseURI).href;
    const text = "보안정보 브리핑 · " + niceDate(selected) + "\n" + url;
    try {
      await navigator.clipboard.writeText(text);
      toast("발행일이 고정된 브리핑 링크를 복사했습니다.");
    } catch {
      window.prompt("아래 링크를 복사하세요.", text);
    }
  };

  async function start() {
    $("search-open").disabled = true;
    const {items} = await readJSON("manifest");
    renderReports(items);
    let group;
    for (const item of items) {
      if (item.cat !== "daily" || !validDate(item.date) || item.url !== "daily/" + item.date + ".html") continue;
      daily.set(item.date, item);
      const month = item.date.slice(0, 7);
      if (group?.label !== month) {
        group = el("optgroup");
        group.label = month;
        $("date").append(group);
      }
      const option = el("option", niceDate(item.date) + (Number.isFinite(item.total) ? " · " + item.total + "건" : ""));
      option.value = item.date;
      group.append(option);
    }
    latest = daily.keys().next().value;
    if (!latest) throw new Error("발행 목록이 비었습니다.");
    $("date").disabled = false;
    await load(requestedDate());
    if (location.hash === "#kisa" || location.hash === "#feed") $(location.hash.slice(1)).scrollIntoView();
  }
  start().catch(error => {
    console.error("브리핑", error);
    warning("발행 목록을 읽지 못했습니다. 잠시 후 다시 시도하세요.", "daily/", "데일리 브리핑 열기");
    $("collected").textContent = "";
    $("date-label").textContent = "발행일 확인 불가";
    if ($("action-panel")) $("action-panel").hidden = true;
    $("date").disabled = true;
    $("categories").hidden = true;
    $("sort").disabled = true;
    $("articles").replaceChildren(el("li", "뉴스를 불러오지 못했습니다.", "empty"));
  });
})();
