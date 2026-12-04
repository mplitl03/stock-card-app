// Variables used by Scriptable.
// These must be at the very top of the file. Do not edit.
// icon-color: cyan; icon-glyph: chart-line;

const JSON_URL = "https://raw.githubusercontent.com/mplitl03/stock-card-app/main/data/trend_widget.json";
const APP_URL = "https://mplitl03-stock-card-app-app-9xgj9l.streamlit.app";

// 작은 위젯에서는 이름을 줄여 3개 배지(주·일·15)가 한 줄에 들어가게 한다.
const SHORT_NAMES = { "나스닥100": "나스닥", "S&P500": "S&P", "코스피200": "KPI200" };

// 배지 배경 — 강도까지 구분한다(흰 글자 대비가 선명한 색).
//   롱4 진한 빨강 · 롱3 밝은 빨강 · 중립 회색 · 숏3 밝은 파랑 · 숏4 진한 파랑
const STRENGTH_BG = {
  "롱4": "#b91c1c",
  "롱3": "#ef4444",
  "중립": "#475569",
  "숏3": "#3b82f6",
  "숏4": "#1d4ed8",
};
// 점수·강도가 없는 옛 JSON을 위한 fallback(예전 색 그대로).
const BADGE_BG = { "롱": "#dc2626", "숏": "#2563eb", "중립": "#475569", "-": "#334155" };

// 판정(롱/숏/중립) + 점수("3/4") + 미리 계산된 강도("롱3") → 배지 문구·색.
//   점수는 '4개 기준 중 롱 개수'다: 4/4 롱4 · 3/4 롱3 · 2/4 중립 · 1/4 숏3 · 0/4 숏4
function strength(verdict, score, preset) {
  if (preset && STRENGTH_BG[preset]) {
    return { label: preset, bg: STRENGTH_BG[preset] };
  }
  const v = verdict || "-";
  const m = String(score == null ? "" : score).match(/^\s*(\d+)\s*\/\s*(\d+)\s*$/);
  if (!m) {
    return { label: v, bg: BADGE_BG[v] || "#475569" };
  }
  const long = parseInt(m[1], 10);
  const total = parseInt(m[2], 10);
  if (!total || long < 0 || long > total) {
    return { label: v, bg: BADGE_BG[v] || "#475569" };
  }
  let label;
  if (long === total) {
    label = "롱4";
  } else if (long === 0) {
    label = "숏4";
  } else if (long * 2 === total) {
    label = "중립";
  } else if (long * 2 > total) {
    label = "롱3";
  } else {
    label = "숏3";
  }
  return { label: label, bg: STRENGTH_BG[label] };
}

async function createWidget() {
  const widget = new ListWidget();
  widget.backgroundColor = new Color("#0f172a");

  const family = config.widgetFamily || "small";
  const isSmall = family === "small";

  if (isSmall) {
    // 좌우 여백을 10으로 줄여 배지 3개가 들어갈 가로 폭을 조금이라도 넓힌다.
    widget.setPadding(9, 10, 9, 10);
  } else {
    widget.setPadding(12, 14, 12, 14);
  }

  let data = null;
  try {
    const req = new Request(JSON_URL);
    req.timeoutInterval = 5;
    data = await req.loadJSON();
  } catch (e) {}

  // Header
  const header = widget.addStack();
  header.centerAlignContent();
  const title = header.addText(isSmall ? "📈 롱·숏" : "📈 지수 롱·숏 신호등");
  title.font = Font.boldSystemFont(isSmall ? 12 : 13);
  title.textColor = new Color("#f8fafc");

  header.addSpacer();

  const timeText = header.addText(data ? data.updated_at : "--:--");
  timeText.font = Font.systemFont(isSmall ? 9 : 10);
  timeText.textColor = new Color("#94a3b8");

  widget.addSpacer(isSmall ? 3 : 7);

  if (!data || !data.items || data.items.length === 0) {
    const err = widget.addText("데이터 로딩 중...");
    err.font = Font.systemFont(11);
    err.textColor = new Color("#94a3b8");
    return widget;
  }

  const items = data.items;
  // 작은 위젯(정사각형)은 공간에 맞게 핵심 4개만, 중간·큰 위젯은 6개 전부
  const maxRows = isSmall ? 4 : items.length;

  for (let i = 0; i < maxRows; i++) {
    const item = items[i];
    const row = widget.addStack();
    row.centerAlignContent();
    row.spacing = isSmall ? 3 : 6;

    // 지수 이름 — 넘치면 줄바꿈 대신 글자를 살짝 줄인다
    const displayName = isSmall ? (SHORT_NAMES[item.name] || item.name) : item.name;
    const nameTxt = row.addText(displayName);
    nameTxt.font = Font.semiboldSystemFont(isSmall ? 10 : 12);
    nameTxt.textColor = new Color("#e2e8f0");
    nameTxt.lineLimit = 1;
    nameTxt.minimumScaleFactor = 0.7;

    row.addSpacer();

    // 중간/큰 위젯에만 현재가 표시
    if (!isSmall) {
      const prcTxt = row.addText(item.price);
      prcTxt.font = Font.systemFont(11);
      prcTxt.textColor = new Color("#94a3b8");
      prcTxt.lineLimit = 1;
      row.addSpacer(6);
    }

    // 주봉·일봉·15분봉 배지 3개 — 한 스택에 담아 간격을 좁게 고정한다
    const badges = row.addStack();
    badges.centerAlignContent();
    badges.spacing = isSmall ? 2 : 4;

    addBadge(badges, "주", item.weekly, isSmall, item.weekly_score, item.weekly_strength);
    addBadge(badges, "일", item.daily, isSmall, item.daily_score, item.daily_strength);
    addBadge(badges, "15", item.m15 || "-", isSmall, item.m15_score, item.m15_strength);

    if (i < maxRows - 1) {
      widget.addSpacer(isSmall ? 2 : 4);
    }
  }

  widget.url = APP_URL;
  widget.refreshAfterDate = new Date(Date.now() + 1000 * 60 * 15);
  return widget;
}

function addBadge(stack, prefix, verdict, isSmall, score, preset) {
  const s = strength(verdict, score, preset);
  const badge = stack.addStack();
  badge.setPadding(isSmall ? 1 : 2, isSmall ? 2 : 5, isSmall ? 1 : 2, isSmall ? 2 : 5);
  badge.cornerRadius = 3;
  badge.backgroundColor = new Color(s.bg);

  // 작은 위젯은 "주 숏3" 대신 "주숏3"으로 붙여 써서 3개가 한 줄에 다 들어가게 한다.
  const label = isSmall ? prefix + s.label : prefix + " " + s.label;
  const t = badge.addText(label);
  t.font = Font.boldSystemFont(isSmall ? 8.5 : 10);
  t.textColor = new Color("#ffffff");
  t.lineLimit = 1;
  t.minimumScaleFactor = 0.8;
}

const w = await createWidget();
if (config.runsInWidget) {
  Script.setWidget(w);
} else {
  w.presentSmall();
}
Script.complete();
