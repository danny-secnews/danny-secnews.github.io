/* 발행된 manifest와 일자별 JSON만 읽는다. 기사 요약이나 추적 요청은 추가하지 않는다. */
(() => {
  "use strict";
  const $ = id => document.getElementById(id);
  const svgNS = "http://www.w3.org/2000/svg";
  const {categories, day, dateKey, validDate, weekOf, dateOnly, validItem, newest, readJSON, readWeek} = window.Briefings;
  const pageSize = 10;
  const daily = new Map();
  const md = key => key.slice(5, 10).replace("-", ".");
  const weekday = key => "일월화수목금토"[new Date(key).getUTCDay()];
  const niceDate = key => {
    const [y, m, d] = key.split("-").map(Number);
    return y + "년 " + m + "월 " + d + "일 (" + weekday(key) + ")";
  };
  let selected, latest, active = "all", limit = pageSize;
  let articles = [], weekly = [], stories = [], slide = 0;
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
    // 분야별 1건. 국내 사고·유출 키워드가 제목에 직접 나온 기사부터 노출한다.
    stories = [];
    for (const cat of ["privacy", "domestic", "global", "kisa"]) {
      const group = articles.filter(it => it.cat === cat);
      const item = group.find(it => it.highlight && /유출|탈취|침해|랜섬웨어|제로데이|해킹/.test(it.title))
        || group.find(it => it.highlight) || group[0];
      if (item) stories.push(item);
    }
    slide = 0;
    showStory();
  }
  function showStory() {
    const item = stories[slide];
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
        const title = link(item.title, item.url);
        title.className = "title";
        block.append(title);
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
    for (const item of existing) if (validItem(item)) saved.set(item.link, item);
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
    const remove = saved.has(item.link);
    if (remove) saved.delete(item.link);
    else saved.set(item.link, item);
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
    meta.append(el("span", item.label, "badge " + item.cat), item.source, timestamp(item));
    for (const cv of item.cves || []) meta.append(el("span", cv, "badge"));
    a.append(meta, el("h3", item.title));
    const btn = button(null, "save icon-btn");
    btn.append(icon("bookmark"));
    btn.dataset.link = item.link;
    btn.dataset.title = item.title;
    btn.onclick = () => toggle(item, btn);
    row.append(a, btn);
    return row;
  }
  function renderFeed() {
    const items = articles.filter(it => active === "all" || it.cat === active);
    switch ($("sort").value) {
      case "major": items.sort((a,b) => Number(b.highlight) - Number(a.highlight) || newest(a,b)); break;
      case "source": items.sort((a,b) => a.source.localeCompare(b.source, "ko") || newest(a,b)); break;
      default: items.sort(newest);
    }
    $("count").textContent = items.length;
    $("articles").replaceChildren(...items.slice(0, limit).map(articleRow));
    if (!items.length) $("articles").append(el("li", "해당 분야에 수집된 기사가 없습니다.", "empty"));
    $("more").hidden = limit >= items.length;
    for (const cat of $("categories").children) cat.setAttribute("aria-pressed", String(cat.dataset.id === active));
    syncBookmarks();
  }
  for (const [key, name] of Object.entries(categories)) {
    const tab = button(name);
    tab.dataset.id = key;
    tab.onclick = () => { active = key; limit = pageSize; renderFeed(); };
    $("categories").append(tab);
  }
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

  function renderResults() {
    const search = mode === "search";
    const query = $("query").value.trim().toLowerCase().split(/\s+/);
    const items = search ? weekly.filter(it => {
      const text = [it.title, it.source, ...it.cves].join(" ").toLowerCase();
      return query.every(q => text.includes(q));
    }) : [...saved.values()].reverse();
    $("info").textContent = search ? searchScope + " · 중복 제외 " + items.length + "건" : "이 브라우저에 저장한 기사입니다.";
    $("results").replaceChildren(...items.map(articleRow));
    if (!items.length) $("results").append(el("li", search ? "일치하는 기사가 없습니다." : "뉴스 옆의 북마크를 눌러 기사를 저장하세요.", "empty"));
    $("results").scrollTop = 0;
    syncBookmarks();
  }
  function showDialog(which) {
    mode = which;
    const search = mode === "search";
    $("dialog-title").textContent = search ? "뉴스 검색" : "저장한 기사";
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
    if (event.key === "/" && !event.ctrlKey && !event.altKey && !event.metaKey && !$("dialog").open && !$("search-open").disabled) {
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
  async function load(key) {
    const id = ++loadID;
    selected = key;
    $("date").value = key;
    $("date-label").textContent = niceDate(key);
    $("notice").hidden = true;
    $("notice").replaceChildren();
    $("share").hidden = true;
    $("search-open").disabled = true;
    $("collected").textContent = "불러오는 중";
    const keys = weekOf(key);
    drawWeek(keys);
    const {issue, weekly: week, incomplete} = await readWeek(key, daily);
    if (id !== loadID) return; // 응답을 기다리는 동안 발행일이 바뀐 경우
    setStatus(issue);
    if (incomplete.length) {
      warning(incomplete.map(md).join(", ") + " 자료를 읽지 못해 일부 뉴스·공지가 빠졌습니다.", daily.get(incomplete[0]).url, "해당 호 보기");
      const retry = button("다시 시도");
      retry.onclick = () => load(key);
      $("notice").append(" ", retry);
    }
    articles = issue?.items || [];
    weekly = week;
    searchScope = md(keys[0]) + " – " + md(key) + " 발행분" + (incomplete.length ? " (일부 누락)" : "");
    $("search-open").disabled = !weekly.length;
    $("share").hidden = !issue;
    active = "all";
    limit = pageSize;
    chooseStories();
    renderFeed();
    renderAdvisories();
    if (!issue) {
      $("articles").replaceChildren(el("li", "뉴스를 불러오지 못했습니다.", "empty"));
      $("count").textContent = "";
      $("story").querySelector("a").href = daily.get(key).url;
    }
    if ($("dialog").open && mode === "search") renderResults();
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
    $("date").disabled = true;
    $("categories").hidden = true;
    $("sort").disabled = true;
    $("articles").replaceChildren(el("li", "뉴스를 불러오지 못했습니다.", "empty"));
  });
})();
