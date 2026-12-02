// Variables used by Scriptable.
// These must be at the very top of the file. Do not edit.
// icon-color: cyan; icon-glyph: chart-line;

const JSON_URL = "https://raw.githubusercontent.com/mplitl03/stock-card-app/main/data/trend_widget.json";
const APP_URL = "https://mplitl03-stock-card-app-app-9xgj9l.streamlit.app";

async function createWidget() {
  const widget = new ListWidget();
  widget.backgroundColor = new Color("#0f172a");

  const family = config.widgetFamily || "small";
  const isSmall = family === "small";

  if (isSmall) {
    widget.setPadding(10, 12, 10, 12);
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

  widget.addSpacer(isSmall ? 4 : 8);

  if (!data || !data.items || data.items.length === 0) {
    const err = widget.addText("데이터 로딩 중...");
    err.font = Font.systemFont(11);
    err.textColor = new Color("#94a3b8");
    return widget;
  }

  const items = data.items;
  // 작은 위젯(정사각형)은 공간에 맞게 핵심 4개 또는 5개만 깔끔하게
  const maxRows = isSmall ? 4 : items.length;

  for (let i = 0; i < maxRows; i++) {
    const item = items[i];
    const row = widget.addStack();
    row.centerAlignContent();

    // 지수 이름
    const displayName = isSmall && item.name === "코스피200" ? "KPI200" : item.name;
    const nameTxt = row.addText(displayName);
    nameTxt.font = Font.semiboldSystemFont(isSmall ? 11 : 12);
    nameTxt.textColor = new Color("#e2e8f0");

    row.addSpacer();

    // 중간/큰 위젯에만 현재가 표시
    if (!isSmall) {
      const prcTxt = row.addText(item.price);
      prcTxt.font = Font.systemFont(11);
      prcTxt.textColor = new Color("#94a3b8");
      row.addSpacer(6);
    }

    // 주봉 배지
    addBadge(row, (isSmall ? "주 " : "주 ") + item.weekly, item.weekly, isSmall);

    row.addSpacer(isSmall ? 3 : 4);

    // 일봉 배지
    addBadge(row, (isSmall ? "일 " : "일 ") + item.daily, item.daily, isSmall);

    if (i < maxRows - 1) {
      widget.addSpacer(isSmall ? 3 : 4);
    }
  }

  widget.url = APP_URL;
  widget.refreshAfterDate = new Date(Date.now() + 1000 * 60 * 15);
  return widget;
}

function addBadge(stack, text, verdict, isSmall) {
  const badge = stack.addStack();
  badge.setPadding(isSmall ? 1 : 2, isSmall ? 3 : 5, isSmall ? 1 : 2, isSmall ? 3 : 5);
  badge.cornerRadius = 3;

  let bg = new Color("#475569");
  if (verdict === "롱") bg = new Color("#dc2626"); // 빨강
  else if (verdict === "숏") bg = new Color("#2563eb"); // 파랑

  badge.backgroundColor = bg;
  const t = badge.addText(text);
  t.font = Font.boldSystemFont(isSmall ? 9 : 10);
  t.textColor = new Color("#ffffff");
}

const w = await createWidget();
if (config.runsInWidget) {
  Script.setWidget(w);
} else {
  w.presentSmall();
}
Script.complete();
