// Variables used by Scriptable.
// These must be at the very top of the file. Do not edit.
// icon-color: cyan; icon-glyph: chart-line;

const JSON_URL = "https://raw.githubusercontent.com/mplitl03/stock-card-app/main/data/trend_widget.json";
const APP_URL = "https://mplitl03-stock-card-app-app-9xgj9l.streamlit.app";

// ── 팔레트 · 애플·토스 다크 ────────────────────────────────────────────────
const C = {
  bgTop: "#0A0E17",
  bgBottom: "#121926",
  text: "#F1F5F9",
  price: "#CBD5E1",
  faint: "#64748B",
  divider: "#1E293B",
  up: "#FF5A67",
  upSoft: "#FF8A93",
  down: "#4DA1FF",
  downSoft: "#7AB3FF",
  neutral: "#94A3B8",
  none: "#475569",
};

// 강도 → 캡슐(기호 + 강도 숫자). 배경은 같은 색의 반투명 틴트, 글씨는 선명한 톤.
//   롱4 ▲4 진한 레드 틴트 · 롱3 ▲3 연한 레드 틴트 · 중립 — 그레이 틴트
//   숏3 ▼3 연한 블루 틴트 · 숏4 ▼4 진한 블루 틴트 · 데이터 없음 -
const TONE = {
  "롱4": { label: "▲4", fg: C.up, bg: "#F04452", a: 0.26 },
  "롱3": { label: "▲3", fg: C.upSoft, bg: "#F04452", a: 0.14 },
  "중립": { label: "—", fg: C.neutral, bg: "#334155", a: 0.45 },
  "숏3": { label: "▼3", fg: C.downSoft, bg: "#3182F6", a: 0.14 },
  "숏4": { label: "▼4", fg: C.down, bg: "#3182F6", a: 0.28 },
  "-": { label: "-", fg: C.none, bg: "#1E293B", a: 0.55 },
};

// 작은 위젯에서 긴 이름을 줄여 세 칸 배지와 나란히 앉힌다.
const SHORT_NAMES = { "나스닥100": "나스닥", "S&P500": "S&P", "코스피200": "K200" };

// 위젯 크기별 레이아웃 — 칸 폭을 고정해 표처럼 세로 정렬한다.
//   small 158×158 · medium 338×158 · large 338×354 기준으로 세로 합계를 맞췄다.
function layoutFor(family) {
  if (family === "small") {
    return {
      pad: [11, 13, 11, 13],
      title: 11.5, time: 8.5,
      headFont: 9, headH: 10, headGapBefore: 5, headGapAfter: 4,
      rowH: 20, rowGap: 3, name: 11,
      cellW: 30, cellGap: 2, badgeW: 28, badgeH: 18, badgeFont: 8.5, badgeRadius: 5,
      showPrice: false, divider: false, maxRows: 4,
      priceW: 0, chgW: 0, price: 10, chg: 10,
    };
  }
  if (family === "medium") {
    return {
      pad: [9, 15, 9, 15],
      title: 12, time: 9,
      headFont: 8.5, headH: 11, headGapBefore: 3, headGapAfter: 2,
      rowH: 16, rowGap: 1.5, name: 11,
      cellW: 33, cellGap: 2.5, badgeW: 30, badgeH: 14, badgeFont: 8, badgeRadius: 4,
      showPrice: true, divider: false, maxRows: 6,
      priceW: 62, chgW: 44, price: 10.5, chg: 10.5,
    };
  }
  // large — 행 사이 얇은 구분선으로 표 느낌
  return {
    pad: [16, 18, 16, 18],
    title: 14, time: 10,
    headFont: 9.5, headH: 12, headGapBefore: 6, headGapAfter: 5,
    rowH: 38, rowGap: 4, name: 12.5,
    cellW: 38, cellGap: 4, badgeW: 36, badgeH: 24, badgeFont: 10.5, badgeRadius: 6,
    showPrice: true, divider: true, maxRows: 6,
    priceW: 68, chgW: 42, price: 11.5, chg: 11.5,
  };
}

// 점수("3/4")·판정(롱/숏/중립)·미리 계산된 강도(롱3 …) → 캡슐 톤.
// 점수는 '4개 기준 중 롱 개수': 4/4 롱4 · 3/4 롱3 · 2/4 중립 · 1/4 숏3 · 0/4 숏4
function strengthKey(verdict, score) {
  const m = String(score == null ? "" : score).match(/^\s*(\d+)\s*\/\s*(\d+)\s*$/);
  if (m) {
    const long = parseInt(m[1], 10);
    const total = parseInt(m[2], 10);
    if (total && long >= 0 && long <= total) {
      if (long === total) return "롱4";
      if (long === 0) return "숏4";
      if (long * 2 === total) return "중립";
      return long * 2 > total ? "롱3" : "숏3";
    }
  }
  const v = verdict || "-";
  if (v === "롱") return "롱3";
  if (v === "숏") return "숏3";
  if (v === "중립") return "중립";
  return "-";
}

function tone(verdict, score, preset) {
  const key = preset && TONE[preset] ? preset : strengthKey(verdict, score);
  return TONE[key] || TONE["-"];
}

function chgColor(chg) {
  const s = String(chg == null ? "" : chg).trim();
  if (s.indexOf("-") === 0) return C.down;
  if (/^[+]/.test(s) || /^[1-9]/.test(s)) return C.up;
  return C.neutral;
}

// 고정 폭 칸 안에서 내용을 가운데로 — 남는 폭을 좌우 스페이서가 반씩 나눠 갖는다.
function centeredCell(row, width, height) {
  const cell = row.addStack();
  cell.size = new Size(width, height);
  cell.centerAlignContent();
  cell.addSpacer();
  return cell;
}

function closeCell(cell) {
  cell.addSpacer();
}

function addHeadCell(row, label, L) {
  const cell = centeredCell(row, L.cellW, L.headH);
  const t = cell.addText(label);
  t.font = Font.mediumSystemFont(L.headFont);
  t.textColor = new Color(C.faint);
  t.lineLimit = 1;
  closeCell(cell);
}

function addBadgeCell(row, verdict, score, preset, L) {
  const tk = tone(verdict, score, preset);
  const cell = centeredCell(row, L.cellW, L.rowH);
  const badge = cell.addStack();
  badge.size = new Size(L.badgeW, L.badgeH);
  badge.cornerRadius = L.badgeRadius;
  badge.backgroundColor = new Color(tk.bg, tk.a);
  badge.borderWidth = 0.5;
  badge.borderColor = new Color(tk.fg, 0.28);
  badge.centerAlignContent();
  badge.addSpacer();
  const t = badge.addText(tk.label);
  t.font = Font.semiboldMonospacedSystemFont(L.badgeFont);
  t.textColor = new Color(tk.fg);
  t.lineLimit = 1;
  t.minimumScaleFactor = 0.8;
  badge.addSpacer();
  closeCell(cell);
}

async function createWidget() {
  const family = config.widgetFamily || "small";
  const L = layoutFor(family);
  const isSmall = family === "small";

  const widget = new ListWidget();
  const grad = new LinearGradient();
  grad.colors = [new Color(C.bgTop), new Color(C.bgBottom)];
  grad.locations = [0, 1];
  widget.backgroundGradient = grad;
  widget.setPadding(L.pad[0], L.pad[1], L.pad[2], L.pad[3]);

  let data = null;
  try {
    const req = new Request(JSON_URL);
    req.timeoutInterval = 5;
    data = await req.loadJSON();
  } catch (e) {}

  // 헤더 — 왼쪽 작은 제목, 오른쪽 갱신 시각
  const head = widget.addStack();
  head.centerAlignContent();
  const title = head.addText("지수 추세");
  title.font = Font.boldSystemFont(L.title);
  title.textColor = new Color(C.text);
  title.lineLimit = 1;
  head.addSpacer();
  const stamp = head.addText(data && data.updated_at ? data.updated_at : "--:--");
  stamp.font = Font.mediumMonospacedSystemFont(L.time);
  stamp.textColor = new Color(C.faint);
  stamp.lineLimit = 1;

  widget.addSpacer(L.headGapBefore);

  // 컬럼 헤더 — 주 · 일 · 15 (배지와 같은 고정 폭)
  const cols = widget.addStack();
  cols.centerAlignContent();
  cols.addSpacer();
  addHeadCell(cols, "주", L);
  cols.addSpacer(L.cellGap);
  addHeadCell(cols, "일", L);
  cols.addSpacer(L.cellGap);
  addHeadCell(cols, "15", L);

  widget.addSpacer(L.headGapAfter);

  if (!data || !data.items || data.items.length === 0) {
    const err = widget.addText("데이터 없음 · 잠시 뒤 자동 갱신");
    err.font = Font.mediumSystemFont(isSmall ? 9 : 11);
    err.textColor = new Color(C.faint);
    err.lineLimit = 2;
    widget.url = APP_URL;
    widget.refreshAfterDate = new Date(Date.now() + 1000 * 60 * 15);
    return widget;
  }

  const items = data.items;
  // 작은 위젯은 정사각형에 맞춰 핵심 4개만, 중간·큰 위젯은 6개 전부 + 현재가
  const rows = Math.min(L.maxRows, items.length);

  for (let i = 0; i < rows; i++) {
    const item = items[i];
    const row = widget.addStack();
    row.centerAlignContent();

    const name = row.addText(isSmall ? (SHORT_NAMES[item.name] || item.name) : item.name);
    name.font = Font.semiboldSystemFont(L.name);
    name.textColor = new Color(C.text);
    name.lineLimit = 1;
    name.minimumScaleFactor = 0.75;

    row.addSpacer();

    if (L.showPrice) {
      // 현재가는 오른쪽 정렬 — 앞 스페이서가 남는 폭을 모두 가져간다
      const priceCell = centeredCell(row, L.priceW, L.rowH);
      const p = priceCell.addText(item.price || "-");
      p.font = Font.mediumMonospacedSystemFont(L.price);
      p.textColor = new Color(C.price);
      p.lineLimit = 1;
      p.minimumScaleFactor = 0.8;

      row.addSpacer(6);

      const chgCell = centeredCell(row, L.chgW, L.rowH);
      const c = chgCell.addText(item.chg || "-");
      c.font = Font.mediumMonospacedSystemFont(L.chg);
      c.textColor = new Color(chgColor(item.chg));
      c.lineLimit = 1;
      c.minimumScaleFactor = 0.8;

      row.addSpacer(10);
    } else {
      row.addSpacer(2);
    }

    addBadgeCell(row, item.weekly, item.weekly_score, item.weekly_strength, L);
    row.addSpacer(L.cellGap);
    addBadgeCell(row, item.daily, item.daily_score, item.daily_strength, L);
    row.addSpacer(L.cellGap);
    addBadgeCell(row, item.m15 || "-", item.m15_score, item.m15_strength, L);

    if (i < rows - 1) {
      if (L.divider) {
        widget.addSpacer(L.rowGap);
        const line = widget.addStack();
        line.size = new Size(0, 1);
        line.backgroundColor = new Color(C.divider, 0.9);
        widget.addSpacer(L.rowGap);
      } else {
        widget.addSpacer(L.rowGap);
      }
    }
  }

  widget.url = APP_URL;
  widget.refreshAfterDate = new Date(Date.now() + 1000 * 60 * 15);
  return widget;
}

const w = await createWidget();
if (config.runsInWidget) {
  Script.setWidget(w);
} else {
  w.presentSmall();
}
Script.complete();
