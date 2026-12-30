/* 최근 데일리 발행분에서 뽑은 원문과 별도로 작성한 자료 목록을 분리한다. */
(function () {
  "use strict";

  const { root, page } = document.documentElement.dataset;
  const byId = id => document.getElementById(id);
  const notice = byId("notice");
  const archive = byId("archive");
  const fullDate = new Intl.DateTimeFormat("ko-KR", { dateStyle: "full", timeZone: "UTC" });

  function element(tag, text) {
    const node = document.createElement(tag);
    if (text) node.textContent = text;
    return node;
  }

  function dateLabel(date) {
    if (!/^\d{4}-\d\d-\d\d$/.test(date) || !Number.isFinite(Date.parse(date))) {
      return element("span", "날짜 미상");
    }
    const time = element("time", date.slice(5).replace("-", "."));
    time.dateTime = date;
    time.title = fullDate.format(new Date(date));
    return time;
  }

  function entry(item, external) {
    const row = element("li");
    const link = element("a");
    const title = element("span");
    const date = external ? item.published.slice(0, 10) : item.date;
    const detail = external ? item.source : item.desc;
    if (external) {
      // readWeek에서 HTTP(S) 원문만 통과한다.
      link.href = item.link;
      link.target = "_blank";
      link.rel = "noopener noreferrer";
    } else {
      link.href = root + item.url;
    }
    const text = item.source === "개인정보보호위원회 보도자료" ? item.title.replace(/\s+N$/, "") : item.title;
    title.append(element("strong", text));
    if (detail) {
      const desc = element("span", detail);
      desc.className = "sub";
      title.append(desc);
    }
    link.append(dateLabel(date), title);
    row.append(link);
    return row;
  }

  function renderArchive(items) {
    if (!items.length) {
      notice.textContent = "아직 게시된 분석 자료가 없습니다.";
      return;
    }
    byId("total").textContent = items.length;
    let month, list;
    for (const item of items) {
      const key = (item.date || "").slice(0, 7);
      if (month !== key) {
        month = key;
        const [year, number] = month.split("-");
        list = element("ul");
        archive.append(element("h3", number ? year + "년 " + Number(number) + "월" : "날짜 미상"), list);
      }
      list.append(entry(item, false));
    }
    notice.textContent = "";
    byId("collection").hidden = false;
  }

  function relevant(item) {
    if (page === "kisa-cert") return item.cat === "kisa";
    if (!["privacy", "domestic"].includes(item.cat)) return false;
    return /개인정보보호위원회|PIPC|보안뉴스 공공·정책/i.test(item.source)
      || /개인정보위|개인정보보호위원회|과징금|과태료|시정명령|행정처분|법안|법령|개정|시행령|시행규칙|의무화|가이드라인|금감원|금융위원회|과기정통부/.test(item.title);
  }

  async function renderWeek(dates) {
    const latest = dates.values().next().value;
    if (!latest) return;
    const status = byId("week-status");
    byId("week").hidden = false;
    status.textContent = "최근 발행분을 불러오는 중입니다.";
    try {
      const { keys, weekly, incomplete } = await window.Briefings.readWeek(latest, dates);
      byId("period").textContent = [keys[0], keys[6]].map(key => key.replaceAll("-", ".")).join(" – ");
      const rows = weekly.filter(relevant).map(item => entry(item, true));
      if (incomplete.length) {
        status.textContent = incomplete.map(key => key.slice(5).replace("-", ".")).join(", ") +
          " 발행분을 불러오지 못했습니다.";
      } else {
        status.textContent = rows.length ? "" : "이 기간에 수집한 관련 자료가 없습니다.";
      }
      if (!rows.length && incomplete.length) return;
      byId("week-count").textContent = rows.length;
      byId("weekly").replaceChildren(...rows);
      const extra = rows.slice(5);
      if (!extra.length) return;
      const button = byId("week-more");
      function expand(open) {
        for (const row of extra) row.hidden = !open;
        button.setAttribute("aria-expanded", String(open));
        button.textContent = open ? "접기" : extra.length + "건 더 보기";
        if (open) extra[0].querySelector("a").focus();
      }
      expand(false);
      button.hidden = false;
      button.onclick = () => expand(extra[0].hidden);
    } catch (error) {
      console.error("week", error);
      status.textContent = "최근 발행분을 불러오지 못했습니다. 잠시 후 새로고침해 주세요.";
    }
  }

  notice.textContent = "발행 목록을 불러오는 중입니다.";
  fetch(root + "data/manifest.json", { cache: "no-cache" })
    .then(response => {
      if (!response.ok) throw new Error("HTTP " + response.status);
      return response.json();
    })
    .then(manifest => {
      // manifest는 발행일 내림차순이다. 주간 기사 조회가 실패해도 분석 자료는 유지한다.
      renderArchive(manifest.items.filter(item => item.cat === page));
      const daily = manifest.items.filter(item => item.cat === "daily" && /^\d{4}-\d\d-\d\d$/.test(item.date));
      renderWeek(new Set(daily.map(item => item.date)));
    })
    .catch(error => {
      console.error("manifest", error);
      notice.textContent = "발행 목록을 불러오지 못했습니다. 잠시 후 새로고침해 주세요.";
    });
})();
