/* 입력한 관심사와 검색어는 이 브라우저에서만 처리한다. */
(() => {
  "use strict";
  const $ = id => document.getElementById(id);
  const root = document.documentElement.dataset.root || "";
  const topicId = document.documentElement.dataset.topic;
  const key = "secnews:interests:v1";
  const today = () => new Date(Date.now() + 32400000).toISOString().slice(0,10);
  const types = {original:"공식 공지", update:"보강", correction:"정정", withdrawal:"철회"};
  function node(tag, text, cls) {
    const n = document.createElement(tag);
    if (text != null) n.textContent = text;
    if (cls) n.className = cls;
    return n;
  }
  function anchor(text, url, cls) {
    const a = node("a", text, cls);
    const dest = new URL(url, document.baseURI);
    if (dest.protocol !== "https:" && dest.origin !== location.origin) throw Error("유효하지 않은 주소");
    a.href = dest.href;
    if (dest.origin !== location.origin) {
      a.target = "_blank";
      a.rel = "noopener noreferrer";
    }
    return a;
  }
  function button(label, click, cls) {
    const btn = node("button", label, cls);
    btn.type = "button";
    btn.onclick = click;
    return btn;
  }
  let timer;
  function notice(message) {
    if (!$("toast")) return;
    $("toast").textContent = message;
    clearTimeout(timer);
    timer = setTimeout(() => { $("toast").textContent = ""; }, 2800);
  }
  async function copy(text, message) {
    try {
      await navigator.clipboard.writeText(text);
      notice(message);
    } catch {
      window.prompt("아래 내용을 복사하세요.", text);
    }
  }
  document.querySelectorAll("[data-copy-url]").forEach(btn => {
    btn.onclick = () => copy(new URL(btn.dataset.copyUrl, document.baseURI).href, "RSS 주소를 복사했습니다.");
  });
  let prefs = {topics:[], words:[]};
  function readPrefs() {
    prefs = {topics:[], words:[]};
    try {
      const value = JSON.parse(localStorage.getItem(key) || "{}");
      if (Array.isArray(value.topics) && Array.isArray(value.words)) {
        prefs = {topics:value.topics.filter(x => typeof x === "string").slice(0,30),
          words:value.words.filter(x => typeof x === "string" && x.length <= 40 && x.trim()).slice(0,10)};
      }
    } catch {}
  }
  readPrefs();
  let desk, requestId = 0;
  function identity(link) {
    const url = new URL(link);
    const id = url.searchParams.get("nttId");
    if (id && ["www.boho.or.kr","www.pipc.go.kr","pipc.go.kr"].includes(url.hostname))
      return [url.hostname.replace(/^www\./,""), url.searchParams.get("bbsId"), id].join("/");
    return link;
  }
  const topics = () => desk.topics.filter(t => prefs.topics.includes(t.id));
  function save() {
    try { localStorage.setItem(key, JSON.stringify(prefs)); }
    catch { notice("이 브라우저에서 저장을 차단해 현재 화면에만 적용됩니다."); }
    sync();
  }
  function sync() {
    if (!desk) return;
    const count = topics().length + prefs.words.length;
    document.querySelectorAll("[data-follow]").forEach(btn => {
      const id = btn.dataset.follow, t = desk.topics.find(item => item.id === id);
      if (!t) return;
      btn.hidden = false;
      const active = prefs.topics.includes(id);
      btn.setAttribute("aria-pressed", String(active));
      btn.setAttribute("aria-label", t.title + (active ? " 관심 해제" : " 관심 등록"));
      btn.textContent = active ? "★ 관심 등록됨" : "☆ 관심 등록";
      btn.onclick = () => {
        prefs.topics = active ? prefs.topics.filter(k => k !== id) : [...prefs.topics, id];
        save();
      };
    });
    if ($("my-topics")) $("my-topics").textContent = count ? "내 관심 소식 " + count + " →" : "관심 주제 설정 →";
    if ($("favorites")) renderFavorites();
  }

  function renderFavorites() {
    const target = $("favorites");
    const form = node("form", null, "keyword-form");
    const input = node("input");
    input.type = "text";
    input.maxLength = 40;
    input.autocomplete = "off";
    input.placeholder = "제품명, 정책 또는 CVE 번호";
    input.setAttribute("aria-label","관심 키워드");
    const add = node("button", "키워드 추가", "hub-cta");
    add.type = "submit";
    form.append(input, add);
    form.onsubmit = e => {
      e.preventDefault();
      const word = input.value.trim().replace(/\s+/g, " ");
      if (!word) return input.focus();
      if (prefs.words.some(w => w.toLowerCase() === word.toLowerCase())) return notice("이미 등록한 키워드입니다.");
      if (prefs.words.length >= 10) return notice("키워드는 10개까지 저장할 수 있습니다.");
      prefs.words.push(word);
      save();
      target.querySelector("input").focus();
    };
    const chips = node("div",null,"fav-tags");
    const items = [...topics().map(t => [t.title,t.id]), ...prefs.words.map(w => [w,null])];
    for (const [label,id] of items) {
      const tag = button(label + " ×", () => {
        if (id) prefs.topics = prefs.topics.filter(k => k !== id);
        else prefs.words = prefs.words.filter(w => w !== label);
        save();
        target.querySelector("input").focus();
      });
      tag.setAttribute("aria-label", label + " 삭제");
      chips.append(tag);
    }
    const result = node("div");
    result.setAttribute("aria-live","polite");
    target.replaceChildren(form, chips, result);
    requestId++;
    if (items.length) showNews(result, topics(), prefs.words, 90, requestId);
    else result.append(node("p","위에서 주제를 고르거나 관심 키워드를 추가하세요.","quiet"));
  }

  async function showNews(target, chosen, words, days, ticket) {
    const matches = new Map();
    const wide = !topicId;
    const terms = [...new Set([...chosen.flatMap(t=>t.keywords), ...words])];
    const end = today();
    const since = new Date(Date.parse(end) - (days-1)*86400000).toISOString().slice(0,10);
    for (const event of desk.events) {
      if (event.date > end || event.date < since) continue;
      if (!chosen.some(t=>t.id===event.topic) &&
          !words.some(q=>(event.title+" "+event.note).toLowerCase().includes(q.toLowerCase()))) continue;
      // 정정·철회는 원문 URL이 같아도 각각 따로 표시한다.
      const id = ["correction","withdrawal"].includes(event.type) ? event.id : identity(event.link);
      if (!matches.has(id) || matches.get(id).date < event.date)
        matches.set(id,{...event,source:types[event.type]});
    }
    target.textContent = "관련 자료를 찾고 있습니다.";
    let incomplete = false, first = since;
    try {
      const results = await Promise.all(terms.map(q=>window.SecNewsSearch.search(q,{days,kind:"all",date:end})));
      for (const group of results) {
        incomplete ||= group.incomplete;
        if (group.from > first) first = group.from;
        for (const item of group.items) if (!matches.has(identity(item.link))) matches.set(identity(item.link),item);
      }
    } catch { incomplete = true; }
    if (wide && ticket !== requestId) return;
    const rows = [...matches.values()].sort((a,b)=>b.date.localeCompare(a.date));
    const list = node("ul",null,"hub-news");
    const controls = node("div",null,"hub-controls");
    target.replaceChildren(node("p",first+" ~ "+end+" · "+rows.length+"건"+(incomplete?" · 일부 자료 미확인":""),"quiet"),list,controls);
    if (!rows.length) list.append(node("li","일치하는 자료가 없습니다."));
    let pos = 0;
    function batch() {
      for (const row of rows.slice(pos,pos+6)) {
        const li=node("li"), a=anchor(null,row.link);
        const meta = node("small",row.date+" · "+row.source);
        if (row.type === "correction" || row.type === "withdrawal") meta.className="alert";
        a.append(meta,node("strong",row.title));li.append(a);list.append(li);
      }
      pos += 6;
      controls.replaceChildren();
      if (pos < rows.length) controls.append(button("더 보기",batch,"more"));
    }
    batch();
  }

  function details(item) {
    const wrap = node("div",null,"action-copy");
    const fields = node("dl");
    for (const [label,text] of [["대상",item.target],["영향",item.impact],["확인할 조치",item.action],
      ["완료 기준",item.evidence],["점검 시점",item.deadline]]) {
      fields.append(node("dt",label),node("dd",text));
    }
    const links = node("div",null,"sources");
    const report = anchor("분석 글 보기",root+item.report);
    links.append(anchor((item.source_label||"공식 원문")+" ↗",item.source),report);
    const roles = node("div",null,"copy-roles");
    const operator = "[운영자용] "+item.title+"\n대상 · "+item.target+"\n조치 · "+item.action+"\n완료 확인 · "+item.evidence;
    const manager = "[관리자용] "+item.title+"\n영향 · "+item.impact+"\n권고 시점 · "+item.deadline+"\n조치 · "+item.action;
    for (const [role,body] of [["운영자",operator],["관리자",manager]]) {
      roles.append(button(role+"용 복사",()=>copy(body+"\n근거 확인일 · "+item.reviewed+"\n원문 · "+item.source+
        "\n분석 · "+report.href, role+"용 점검 문구를 복사했습니다."),"star"));
    }
    wrap.append(fields,links,node("p","근거 확인 "+item.reviewed+" · 재검토 예정 "+item.expires,"quiet"),roles);
    return wrap;
  }
  const valid = (a, day) => a.reviewed <= day && day <= a.expires && a.published <= day &&
    ["action","evidence","impact","target","deadline","title","source","report"].every(k=>typeof a[k]==="string"&&a[k].trim()) &&
    /^https:\/\//.test(a.source) && /^(kisa-cert|law)\/[\w.-]+\.html$/.test(a.report);
  function paintActions() {
    const now = today();
    const actions = desk.actions.filter(a=>valid(a,now)).sort((a,b)=>a.priority-b.priority);
    if ($("action-detail")) {
      const panel = $("action-detail");
      panel.replaceChildren(node("h2","확인할 조치"));
      const active = actions.filter(a=>a.topic===topicId);
      for (const a of active) panel.append(node("h3",a.title),details(a));
      if (!active.length) panel.append(node("p","검토 대기 중입니다. 아래 공식 원문의 변경 내용을 먼저 확인하세요."));
      panel.hidden=false;
    }
    if (!$("action-panel")) return;
    const panel = $("action-panel");
    const area = $("action-list");
    const selected = $("date").value;
    if (!selected && $("date").disabled && panel.hasAttribute("aria-busy")) return;
    panel.removeAttribute("aria-busy");
    // 과거 호에는 현재의 조치를 소급해 붙이지 않는다.
    panel.hidden = !selected || selected !== now || !actions.length;
    area.replaceChildren();
    if (panel.hidden) return;
    actions.slice(0,3).forEach((a,i) => {
      const group = node("div",null,"priority-item");
      const action = button(null, () => {
        const expanded = action.getAttribute("aria-expanded") === "true";
        area.querySelectorAll("[aria-expanded]").forEach(btn=>btn.setAttribute("aria-expanded","false"));
        const box = $("action-expanded");
        box.hidden = expanded;
        if (!expanded) {
          action.setAttribute("aria-expanded","true");
          box.replaceChildren(node("h3",a.title),details(a),anchor("관련 공지와 변경 이력 →","topics/"+a.topic+"/","hub-more"));
          if (matchMedia("(max-width:680px)").matches) box.scrollIntoView({block:"nearest"});
        }
      });
      action.setAttribute("aria-expanded","false");
      action.setAttribute("aria-controls","action-expanded");
      action.append(node("span","0"+(i+1)),node("strong",a.title),node("b","⌄"));
      group.append(action);
      area.append(group);
    });
    $("action-expanded").hidden=true;
    $("action-expanded").replaceChildren();
  }
  async function start() {
    const res = await fetch(root+"data/desk.json",{cache:"no-cache"});
    if (!res.ok) throw Error("자료 읽기 실패");
    desk = await res.json();
    if (desk.version !== 1 || !Array.isArray(desk.actions) || !Array.isArray(desk.topics) || !Array.isArray(desk.events)) throw Error();
    sync();
    // 변경된 공식 공지와 연결된 조치만 보류한다. 수집 오류만으로 정정·철회를 판정하지 않는다.
    try {
      const checks = await fetch(root+"data/reviews.json",{cache:"no-cache",signal:AbortSignal.timeout(4000)});
      if (!checks.ok) throw Error();
      const data = await checks.json();
      if (data.version !== 1 || !data.reports) throw Error();
      desk.actions = desk.actions.filter(a=>{
        const status = data.reports[a.report];
        return !status || (!status.lawChanged && !status.hold.some(url=>identity(url)===identity(a.source)));
      });
    } catch { /* 대조표를 읽지 못해도 기존 편집 검증과 만료일을 적용한다. */ }
    window.addEventListener("secnews:date",paintActions);
    paintActions();
    if ($("topic-news")) showNews($("topic-news"),desk.topics.filter(t=>t.id===topicId),[],365);
    window.addEventListener("storage",e=>{if(e.key===key || e.key===null){readPrefs();sync();}});
    let lastDay=today();
    function refreshDay(){ if (today()!==lastDay) {lastDay=today();paintActions();} }
    window.addEventListener("pageshow",refreshDay);
    document.addEventListener("visibilitychange",refreshDay);
    setInterval(refreshDay,60000);
  }
  start().catch(()=>{
    if ($("action-panel")) {
      $("action-panel").removeAttribute("aria-busy");
      $("action-panel").hidden = true;
    }
    for (const id of ["favorites","topic-news"]) if ($(id)) $(id).textContent="자료를 불러오지 못했습니다. 잠시 후 다시 시도하세요.";
  });
})();
