/* 공통 상단 바 — 데일리·KISA 주간·법령·제도 분석 본문 페이지 맨 위에 붙는 바로가기.
   각 페이지 <head>에 아래 한 줄이 있으면 동작 (tools/build_manifest.py가 빠진 페이지에 자동으로 넣음)
     <script src="../assets/site-nav.js" defer data-site-nav></script>
   - Shadow DOM 안에 그려서 페이지 자체 CSS와 서로 간섭하지 않음 (본문 디자인은 그대로)
   - 페이지 배경이 어두우면 어두운 색, 인쇄할 때는 숨김
   - 이 바를 빼고 싶은 페이지: <head>에 <meta name="portal-nav" content="off">
   - 사이트 이름을 바꾸면 SITE_NAME도 같이 바꿀 것
   - 데일리 호(daily/YYYY-MM-DD.html, daily/)에는 발행일 이동 줄(‹ 이전 호 · 발행일 선택 · 다음 호 ›)을
     머리말 아래와 푸터 바로 위에 하나씩 붙임. 발행 목록은 data/archive.json(build.py가 매일 갱신)을
     열 때마다 읽으므로 지난 호 HTML은 다시 만들 필요 없음. 목록을 못 읽으면 이 줄만 빠짐 */
(function () {
  "use strict";

  var SITE_NAME = "SecNews";
  var SECTIONS = [
    ["", "홈"],
    ["daily", "데일리 브리핑"],
    ["kisa-cert", "KISA 주간"],
    ["law", "법령·제도"],
    ["topics", "주제별 보기"]
  ];

  var me = document.currentScript;
  var body = document.body;
  if (!me || !body || !body.attachShadow || document.querySelector("site-nav-bar")) return;
  var off = document.querySelector('meta[name="portal-nav"]');
  if (off && /^\s*off\s*$/i.test(off.getAttribute("content") || "")) return;

  var root;
  try { root = new URL("../", me.src); } catch (e) { return; }  // assets/의 한 단계 위 = 사이트 루트
  var path = location.pathname;
  var rel = path.indexOf(root.pathname) === 0 ? path.slice(root.pathname.length) : "";  // 예: daily/2026-10-02.html
  var current = rel.split("/")[0];
  if (!document.querySelector('link[rel~="icon"]')) {
    var favicon = document.createElement("link");
    favicon.rel = "icon";
    favicon.href = new URL("assets/mark.svg", root).href;
    document.head.appendChild(favicon);
  }

  // 상단 바와 발행일 이동 줄이 함께 쓰는 글꼴·색
  var FONT = "400 14px/1.45 \"SecNews Sans\",\"Pretendard\",\"Apple SD Gothic Neo\",\"Malgun Gothic\",\"맑은 고딕\"," +
    "\"Noto Sans KR\",\"Noto Sans CJK KR\",system-ui,sans-serif";
  var TONES =
    ".light{--ink:#142239;--ink2:#43526a;--rule:#e1e7ef;--accent:#2563eb;--card:#fff}" +
    ".dark{--ink:#eef3fc;--ink2:#c1cde1;--rule:#2a3952;--accent:#8bb4ff;--card:#172237}";

  var css = `
    :host {display:block}
    @media print {:host {display:none!important}}
    .bar {
      font:${FONT}; color:var(--ink2); background:var(--card);
      box-shadow:0 1px var(--rule); -webkit-text-size-adjust:100%; text-size-adjust:100%;
      word-break:keep-all; text-align:left; letter-spacing:-.02em;
      padding:env(safe-area-inset-top,0px) calc(24px + env(safe-area-inset-right,0px))
              0 calc(24px + env(safe-area-inset-left,0px));
    }
    .in {max-width:1200px; margin:auto; display:flex; align-items:center; gap:52px}
    a {color:inherit; text-decoration:none; display:flex; align-items:center}
    a:hover {color:var(--accent)}
    a:focus-visible {outline:2px solid var(--accent); outline-offset:2px}
    .home {font-size:24px; font-weight:820; color:var(--ink); letter-spacing:-.05em}
    .home img {margin-right:9px}
    .home span {color:var(--accent)}
    .links {display:flex; gap:32px; flex-wrap:wrap}
    .links a {min-height:76px; font-size:16px; font-weight:620}
    .links a[aria-current=page] {color:var(--accent); font-weight:720; box-shadow:inset 0 -3px}
    .review {font: ${FONT};background:var(--card);color:var(--ink2);border-top:1px solid var(--rule);
      border-bottom:1px solid var(--rule);padding:10px 24px;word-break:keep-all;overflow-wrap:anywhere;text-align:left}
    .review .in {gap:4px 16px;flex-wrap:wrap}
    .review strong {color:var(--ink);font-weight:700}
    .review a {margin-left:auto;color:var(--accent);font-weight:650}
    .review a:hover {text-decoration:underline}
    .review .caution {color:#9e3d0e;font-weight:700}
    .review.dark .caution {color:#ffb690}
    .rss {gap:7px; margin-left:auto; font-weight:620; min-height:40px}
    .rss svg {color:var(--accent)}
    @media (max-width:799px) {
      .bar {padding-left:calc(16px + env(safe-area-inset-left,0px));padding-right:calc(16px + env(safe-area-inset-right,0px))}
      .in {gap:0; flex-wrap:wrap}
      .home {min-height:58px; font-size:22px}
      .home img {width:27px; height:auto; margin-right:7px}
      .links {order:1; width:100%; justify-content:space-between; gap:0 8px}
      .links a {min-height:44px; font-size:clamp(12px,3.35vw,16px)}
    }
  ` + TONES;

  var host = document.createElement("site-nav-bar");
  var shadow = host.attachShadow({ mode: "open" });
  var style = document.createElement("style");
  style.textContent = css;
  shadow.appendChild(style);

  var nav = document.createElement("nav");
  nav.setAttribute("aria-label", SITE_NAME + " 바로가기");
  var inner = document.createElement("div");
  inner.className = "in";
  var home = document.createElement("a");
  home.className = "home";
  home.href = root.href;
  home.setAttribute("aria-label", SITE_NAME + " 홈");
  var mark = document.createElement("img");
  mark.src = new URL("assets/mark.svg", root).href;
  mark.width = 32;
  mark.height = 36;
  mark.alt = "";
  home.append(mark, "Sec", make("span", "", "News"));
  var links = document.createElement("span");
  links.className = "links";
  SECTIONS.forEach(function (s) {
    var a = document.createElement("a");
    a.href = s[0] ? new URL(s[0] + "/", root).href : root.href;
    a.textContent = s[1];
    if (s[0] === current) a.setAttribute("aria-current", "page");
    links.appendChild(a);
  });
  inner.appendChild(home);
  inner.appendChild(links);
  var rss = make("a", "rss", "RSS 구독");
  rss.href = new URL("rss.xml", root).href;
  var icon = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  icon.setAttribute("viewBox", "0 0 20 20");
  icon.setAttribute("width", "18");
  icon.setAttribute("height", "18");
  icon.setAttribute("aria-hidden", "true");
  var waves = document.createElementNS(icon.namespaceURI, "path");
  waves.setAttribute("d", "M3 3a14 14 0 0 1 14 14M3 9a8 8 0 0 1 8 8M4 16h.1");
  waves.setAttribute("fill", "none");
  waves.setAttribute("stroke", "currentColor");
  waves.setAttribute("stroke-width", "2.5");
  waves.setAttribute("stroke-linecap", "round");
  icon.appendChild(waves);
  rss.prepend(icon);
  inner.appendChild(rss);
  nav.appendChild(inner);
  shadow.appendChild(nav);
  body.insertBefore(host, body.firstChild);

  // 기존 고유주소에서도 동일한 사건의 정정과 철회를 표시한다.
  var review;
  function overdue(day) {
    var korea = new Date(Date.now() + 9 * 3600000).toISOString().slice(0, 10);
    return Date.parse(korea) - Date.parse(day) > 2 * 86400000;
  }
  if (rel === "reviews/" || rel === "reviews/index.html") {
    var stamp = document.getElementById("as-of");
    if (stamp && overdue(stamp.textContent)) {
      stamp.parentNode.appendChild(make("p", "warn", "점검이 지연되고 있습니다. 최신 정보는 각 공식 링크에서 확인하세요."));
    }
    function reveal() {
      if (!/^#r-[0-9a-f]{12}$/.test(location.hash)) return;
      var details = document.querySelector(location.hash + " details");
      if (details) details.open = true;
    }
    reveal();
    window.addEventListener("hashchange", reveal);
  }
  if (window.fetch && /^(kisa-cert|law)\/.+\.html$/.test(rel)) {
    fetch(new URL("data/reviews.json", root).href, {cache:"no-cache"})
      .then(function(r){ return r.ok ? r.json() : null; })
      .then(function(data){
        var info = data && data.version === 1 && data.reports && data.reports[rel];
        if (!info || !/^r-[0-9a-f]{12}$/.test(info.id) || !/^\d{4}-\d\d-\d\d$/.test(data.date)) return;
        review = make("aside", "review " + (isDark() ? "dark" : "light"));
        review.setAttribute("aria-label", "발행 후 공식 자료 대조");
        var line = make("div", "in");
        line.append(make("strong", "", "자동 대조 · " + data.date), make("span", "", info.fact));
        if (info.warning) line.appendChild(make("span", "caution", info.warning));
        if (overdue(data.date)) line.appendChild(make("span", "caution", "점검 지연"));
        var detail = make("a", "", "공식 근거 보기 →");
        detail.href = new URL("reviews/#" + info.id, root).href;
        line.appendChild(detail);
        review.appendChild(line);
        shadow.appendChild(review);
      }).catch(function(){ /* 접속 실패 시 기존 글과 정정 안내를 유지한다. */ });
    fetch(new URL("data/desk.json", root).href, {cache:"no-cache"})
      .then(function(r){ return r.ok ? r.json() : null; })
      .then(function(data){
        if (!data || !Array.isArray(data.events)) return;
        var related = new Set(data.events.filter(function(e){
          return new URL(e.link).pathname === path && new URL(e.link).hostname === "danny-secnews.github.io";
        }).map(function(e){ return e.case_id; }));
        var changes = data.events.filter(function(e){
          return related.has(e.case_id) && (e.type === "correction" || e.type === "withdrawal");
        });
        changes.reverse().forEach(function(e){
          if (!/^[a-z0-9-]+$/.test(e.topic)) return;
          var info = document.createElement("a");
          info.href = new URL("topics/" + e.topic + "/", root).href;
          info.textContent = (e.type==="withdrawal"?"철회":"정정")+" · "+e.date+" · "+e.note+"  → 변경 이력";
          info.style.cssText = "display:block;padding:12px 20px;background:#fff0db;color:#803500;font:600 15px/1.55 sans-serif;";
          shadow.append(info);
        });
      }).catch(function(){ /* 원문은 자체적으로 읽을 수 있다. */ });
  }

  // 페이지 배경 밝기에 맞춰 색 선택 (본문이 다크 모드를 지원하지 않으면 바도 밝게 유지)
  function luminance(color) {
    var m = /rgba?\(\s*([\d.]+)[\s,]+([\d.]+)[\s,]+([\d.]+)(?:[\s,\/]+([\d.]+)(%)?)?/.exec(color || "");
    if (!m) return null;
    var alpha = m[4] === undefined ? 1 : parseFloat(m[4]) / (m[5] ? 100 : 1);
    if (alpha < 0.5) return null;
    return (0.2126 * m[1] + 0.7152 * m[2] + 0.0722 * m[3]) / 255;
  }
  function isDark() {
    var els = [body, document.documentElement];
    for (var i = 0; i < els.length; i++) {
      var l = luminance(getComputedStyle(els[i]).backgroundColor);
      if (l !== null) return l < 0.45;
    }
    var cs = getComputedStyle(document.documentElement).colorScheme;
    var meta = document.querySelector('meta[name="color-scheme"]');
    var scheme = cs && cs !== "normal" ? cs : (meta && meta.getAttribute("content")) || "";
    return /dark/.test(scheme) && !!window.matchMedia &&
      window.matchMedia("(prefers-color-scheme: dark)").matches;
  }
  var dateBars = [];  // 발행일 이동 줄(데일리 호에만 생김)도 상단 바와 같은 색으로 칠함
  function paint() {
    var tone = isDark() ? "dark" : "light";
    nav.className = "bar " + tone;
    if (review) review.className = "review " + tone;
    dateBars.forEach(function (n) { n.className = "dn " + tone; });
  }
  function applyTheme() {
    // 예전 리포트 본문의 독립된 색상 설정은 유지한다.
    if (document.querySelector('link[href$="/assets/style.css"]')) {
      var theme;
      try { theme = localStorage.getItem("secnews:theme"); } catch (e) { /* 로컬 저장소 차단 */ }
      if (theme === "light" || theme === "dark") document.documentElement.dataset.theme = theme;
      else document.documentElement.removeAttribute("data-theme");
    }
    paint();
  }
  applyTheme();
  window.addEventListener("pageshow", applyTheme);
  window.addEventListener("storage", function (e) {
    if (!e.key || e.key === "secnews:theme") applyTheme();
  });
  if (window.matchMedia) {
    var mq = window.matchMedia("(prefers-color-scheme: dark)");
    if (mq.addEventListener) mq.addEventListener("change", paint);
    else if (mq.addListener) mq.addListener(paint);
  }

  // ── 데일리 호: 발행일 이동 줄 ──────────────────────────────────────────────
  //   ‹ 10. 1.(목)      [ 10. 2.(금) · 37건 ⌄ ]      10. 5.(월) ›
  // - 이전·다음은 archive.json에 있는 호끼리만 이어짐(발행 없는 날은 자연히 건너뜀), 끝에서는 '첫 호'·'최신 호'
  // - 목록을 기다리는 동안 위쪽 줄 자리를 잡아 둬서 본문이 밀리지 않게 하고, 못 읽으면 그 자리를 걷어 냄
  var DOW = ["일", "월", "화", "수", "목", "금", "토"];
  var DATE_CSS =
    ":host{display:block}" +
    ":host([data-pos=top]){margin:-6px 0 20px}" +
    ":host([data-pos=bottom]){margin:32px 0 0}" +
    "@media print{:host{display:none!important}}" +
    ".dn{font:" + FONT + ";color:var(--ink2);-webkit-text-size-adjust:100%;text-size-adjust:100%;" +
    "word-break:keep-all;text-align:left;letter-spacing:normal;min-height:36px;display:grid;" +
    // 양옆은 글자 폭 아래로 줄지 않고(줄바꿈 없음), 모자라면 가운데 목록이 줄어듦
    // (달 묶음 때문에 목록 칸에 20px쯤 여유가 있어 글자는 가려지지 않음)
    "grid-template-columns:minmax(max-content,1fr) auto minmax(max-content,1fr);align-items:center;gap:8px}" +
    ".light{--mute:#63728a;color-scheme:light}.dark{--mute:#a4b4cd;color-scheme:dark}" +
    "a{color:inherit;text-decoration:none}" +
    "a:hover{color:var(--accent)}" +
    "a:focus-visible,select:focus-visible{outline:2px solid var(--accent);outline-offset:2px}" +
    ".prev,.next{padding:10px 0;white-space:nowrap;font-weight:600}" +
    ".prev{justify-self:start}" +
    ".next{justify-self:end;text-align:right}" +
    ".end{color:var(--mute)}" +
    ".pick{position:relative;display:flex;min-width:0}" +
    "select{font:inherit;font-weight:650;color:var(--ink);background:var(--card);margin:0;" +
    "min-width:0;max-width:100%;border:1px solid var(--rule);border-radius:10px;" +
    "padding:9px 30px 9px 14px;cursor:pointer;-webkit-appearance:none;-moz-appearance:none;appearance:none}" +
    "select:hover{border-color:var(--ink2)}" +
    "option{font-weight:400}option,optgroup{color:CanvasText;background:Canvas}" +
    ".pick::after{content:\"\";position:absolute;top:50%;right:14px;width:5px;height:5px;margin-top:-4px;" +
    "border:solid var(--ink2);border-width:0 1.5px 1.5px 0;transform:rotate(45deg);pointer-events:none}" +
    "@media (pointer:coarse){select{font-size:16px}}" +  // iOS: 16px보다 작으면 고를 때 화면이 확대됨
    "@media (max-width:379px){.wd{display:none}}" +      // 폭 380px 미만 휴대폰: 이전·다음의 요일만 숨김(목록·aria-label엔 있음)
    "@media (max-width:349px){.dn{gap:6px}select{padding-left:11px;padding-right:25px}.pick::after{right:11px}}" +
    TONES;

  function day(s) {  // "2026-10-02" → {key, y, m, d, w}, 형식이 틀리거나 없는 날짜면 null
    var m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(s || "");
    if (!m) return null;
    var t = new Date(Date.UTC(+m[1], m[2] - 1, +m[3]));  // UTC로 계산해 보는 사람 시간대와 무관하게 요일 고정
    if (t.getUTCMonth() !== m[2] - 1 || t.getUTCDate() !== +m[3]) return null;
    return { key: s, y: +m[1], m: +m[2], d: +m[3], w: DOW[t.getUTCDay()] };
  }
  function full(p) { return p.y + "년 " + p.m + "월 " + p.d + "일 (" + p.w + ")"; }  // build.py kdate()와 같은 꼴
  function pad(n) { return (+n < 10 ? "0" : "") + +n; }
  function issueUrl(key) { return new URL("daily/" + key + ".html", root).href; }
  function make(tag, cls, text) {
    var n = document.createElement(tag);
    if (cls) n.className = cls;
    if (text) n.textContent = text;
    return n;
  }
  function sideLink(dir, p) {  // dir: "prev"(이전 호, 왼쪽) | "next"(다음 호, 오른쪽)
    var a = make("a", dir);
    a.href = issueUrl(p.key);
    a.title = full(p);
    if (dir === "prev") a.appendChild(document.createTextNode("‹ "));
    a.appendChild(document.createTextNode(p.m + ". " + p.d + "."));
    a.appendChild(make("span", "wd", "(" + p.w + ")"));  // 좁은 화면에서는 숨김
    if (dir === "next") a.appendChild(document.createTextNode(" ›"));
    a.setAttribute("aria-label", (dir === "prev" ? "이전 호 " : "다음 호 ") + a.textContent);
    return a;
  }
  function picker(list, cur) {  // 전체 발행일, 최신 → 과거, 달마다 묶음
    var sel = make("select"), group = null, month = "";
    sel.setAttribute("aria-label", "발행일 선택");
    sel.setAttribute("autocomplete", "off");  // 뒤로 가기 때 브라우저가 고른 값을 되살리지 않게
    list.forEach(function (it) {
      var p = it.p, n = it.total;
      if (p.y + "-" + p.m !== month) {
        month = p.y + "-" + p.m;
        group = make("optgroup");
        group.label = p.y + "년 " + p.m + "월";
        sel.appendChild(group);
      }
      var o = make("option", "", p.m + ". " + p.d + ".(" + p.w + ")" +
        (typeof n === "number" && n >= 0 && n % 1 === 0 ? " · " + n + "건" : ""));
      o.value = p.key;
      group.appendChild(o);
    });
    sel.value = cur;
    return sel;
  }
  function shownDay() {  // daily/(최신호)가 실제로 보여 주는 호 — 제목의 'YYYY년 M월 D일'
    var re = /(\d{4})년\s*(\d{1,2})월\s*(\d{1,2})일/;
    var h1 = document.querySelector("h1");
    var m = re.exec(h1 ? h1.textContent : "") || re.exec(document.title);
    return m ? m[1] + "-" + pad(m[2]) + "-" + pad(m[3]) : "";
  }

  var issue = /^daily\/(?:(\d{4}-\d{2}-\d{2})(?:\.html)?|(?:index\.html)?)$/.exec(rel);
  if (!issue || !window.fetch || (issue[1] && !day(issue[1]))) return;  // 데일리 호가 아니면 여기까지

  // 기존 발행본은 다시 만들지 않고 날짜 전용 자료의 수집 마감 시각을 화면에서 뺀다.
  document.querySelectorAll(".items .sub").forEach(function (node) {
    if (/^(KISA 보안공지|KISA 보고서·가이드|개인정보보호위원회 보도자료) · \d\d\/\d\d 23:59$/.test(node.textContent)) {
      node.textContent = node.textContent.slice(0, -6);
    }
  });

  function mount(pos, label, parent, before) {
    var h = document.createElement("site-date-nav");
    h.setAttribute("data-pos", pos);
    var sh = h.attachShadow({ mode: "open" });
    var st = document.createElement("style");
    st.textContent = DATE_CSS;
    var n = document.createElement("nav");
    n.setAttribute("aria-label", label);
    sh.appendChild(st);
    sh.appendChild(n);
    parent.insertBefore(h, before);
    dateBars.push(n);
    return h;
  }
  var head = document.querySelector("header.site");
  var foot = document.querySelector("footer.site");
  var spots = [
    mount("top", "발행일 이동", head ? head.parentNode : body, head ? head.nextSibling : host.nextSibling),
    mount("bottom", "발행일 이동(아래)", foot ? foot.parentNode : body, foot)
  ];
  paint();

  function fill(raw) {
    var seen = {}, list = [];
    (Array.isArray(raw) ? raw : []).forEach(function (a) {
      var p = day(a && a.date);
      if (p && !seen[p.key]) { seen[p.key] = true; list.push({ p: p, total: a.total }); }
    });
    if (!list.length) throw new Error("발행 목록이 비어 있음");
    function newestFirst(a, b) { return a.p.key < b.p.key ? 1 : a.p.key > b.p.key ? -1 : 0; }
    list.sort(newestFirst);

    var cur = issue[1] || shownDay();
    if (!day(cur)) cur = list[0].p.key;
    if (!seen[cur]) { list.push({ p: day(cur) }); list.sort(newestFirst); }  // 목록 갱신이 이 페이지보다 늦은 경우
    var at = 0;
    while (list[at].p.key !== cur) at++;
    var newer = at > 0 ? list[at - 1].p : null;
    var older = at + 1 < list.length ? list[at + 1].p : null;

    var leaving = false;
    function go(key) {
      if (!key || key === cur) return;
      leaving = true;
      location.href = issueUrl(key);
    }
    var selects = dateBars.map(function (n) {
      var sel = picker(list, cur), keyed = false;
      sel.addEventListener("keydown", function (e) {
        if (e.key === "Enter") {
          if (sel.value !== cur) { e.preventDefault(); go(sel.value); }
          return;
        }
        // 닫힌 목록에서 화살표·글자 키로 값을 바꾸면 Windows 브라우저는 한 칸마다 change를 냄
        // → 이때는 바로 이동하지 않고 Enter를 기다림 (마우스·터치로 고르면 바로 이동)
        keyed = true;
        setTimeout(function () { keyed = false; }, 0);
      });
      sel.addEventListener("change", function () { if (!keyed) go(sel.value); });
      sel.addEventListener("blur", function () { if (!leaving) sel.value = cur; });  // 이동 없이 벗어나면 원래 날짜로
      var box = make("span", "pick");
      box.appendChild(sel);
      n.appendChild(older ? sideLink("prev", older) : make("span", "prev end", "첫 호"));
      n.appendChild(box);
      n.appendChild(newer ? sideLink("next", newer) : make("span", "next end", "최신 호"));
      return sel;
    });
    window.addEventListener("pageshow", function (e) {  // 뒤로 가기(bfcache)로 돌아오면 고른 값을 되돌림
      if (!e.persisted) return;
      leaving = false;
      selects.forEach(function (s) { s.value = cur; });
    });
  }

  fetch(new URL("data/archive.json", root).href, { cache: "no-cache" })
    .then(function (r) {
      if (!r.ok) throw new Error("HTTP " + r.status);
      return r.json();
    })
    .then(fill)
    .catch(function (err) {
      spots.forEach(function (h) { if (h.parentNode) h.parentNode.removeChild(h); });
      dateBars.length = 0;
      if (window.console) console.warn("site-nav: 발행 목록(archive.json)을 읽지 못해 날짜 이동 줄을 생략", err);
    });
})();
