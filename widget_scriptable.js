// Variables used by Scriptable.
// These must be at the very top of the file. Do not edit.
// icon-color: cyan; icon-glyph: chart-line;

const JSON_URL = "https://raw.githubusercontent.com/mplitl03/stock-card-app/main/data/trend_widget.json";
const APP_URL = "https://mplitl03-stock-card-app-app-9xgj9l.streamlit.app";

// 작은 위젯에서는 이름을 줄여 3개 배지(주·일·15)가 한 줄에 들어가게 한다.
const SHORT_NAMES = { "나스닥100": "나스닥", "S&P500": "S&P", "코스피200": "KPI200" };
// 배지 색 — 롱 빨강 · 숏 파랑 · 중립 회색 · 데이터 없음(-) 진회색
const BADGE_BG = { "롱": "#dc2626", "숏": "#2563eb", "중립": "#475569", "-": "#334155" };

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

    addBadge(badges, "주", item.weekly, isSmall);
    addBadge(badges, "일", item.daily, isSmall);
    addBadge(badges, "15", item.m15 || "-", isSmall);

    if (i < maxRows - 1) {
      widget.addSpacer(isSmall ? 2 : 4);
    }
  }

  widget.url = APP_URL;
  widget.refreshAfterDate = new Date(Date.now() + 1000 * 60 * 15);
  return widget;
}

function addBadge(stack, prefix, verdict, isSmall) {
  const badge = stack.addStack();
  badge.setPadding(isSmall ? 1 : 2, isSmall ? 2 : 5, isSmall ? 1 : 2, isSmall ? 2 : 5);
  badge.cornerRadius = 3;
  badge.backgroundColor = new Color(BADGE_BG[verdict] || "#475569");

  // 작은 위젯은 "주 중립" 대신 "주중립"으로 붙여 써서 3개가 한 줄에 다 들어가게 한다.
  const label = isSmall ? prefix + verdict : prefix + " " + verdict;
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
