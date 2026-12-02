// Variables used by Scriptable.
// These must be at the very top of the file. Do not edit.
// icon-color: cyan; icon-glyph: chart-line;

const JSON_URL = "https://raw.githubusercontent.com/mplitl03/stock-card-app/main/data/trend_widget.json";
const APP_URL = "https://mplitl03-stock-card-app-app-9xgj9l.streamlit.app";

async function createWidget() {
  const widget = new ListWidget();
  widget.backgroundColor = new Color("#0f172a");
  widget.setPadding(12, 14, 12, 14);

  let data = null;
  try {
    const req = new Request(JSON_URL);
    req.timeoutInterval = 5;
    data = await req.loadJSON();
  } catch (e) {
    console.log("Fetch error: " + e);
  }

  // Header
  const header = widget.addStack();
  header.centerAlignContent();
  const title = header.addText("📈 지수 롱·숏 신호등");
  title.font = Font.boldSystemFont(13);
  title.textColor = new Color("#f8fafc");

  header.addSpacer();

  const timeText = header.addText(data ? data.updated_at : "--:--");
  timeText.font = Font.systemFont(10);
  timeText.textColor = new Color("#94a3b8");

  widget.addSpacer(8);

  if (!data || !data.items || data.items.length === 0) {
    const err = widget.addText("데이터를 불러오는 중...");
    err.font = Font.systemFont(12);
    err.textColor = new Color("#94a3b8");
    return widget;
  }

  // Items table (6 indices)
  const items = data.items;
  for (let i = 0; i < items.length; i++) {
    const item = items[i];
    const row = widget.addStack();
    row.centerAlignContent();

    // Name
    const nameTxt = row.addText(item.name);
    nameTxt.font = Font.semiboldSystemFont(12);
    nameTxt.textColor = new Color("#e2e8f0");

    row.addSpacer();

    // Price & Change
    const prcTxt = row.addText(item.price);
    prcTxt.font = Font.systemFont(11);
    prcTxt.textColor = new Color("#94a3b8");

    row.addSpacer(6);

    // Weekly badge
    addBadge(row, "주 " + item.weekly, item.weekly);

    row.addSpacer(4);

    // Daily badge
    addBadge(row, "일 " + item.daily, item.daily);

    if (i < items.length - 1) {
      widget.addSpacer(4);
    }
  }

  widget.url = APP_URL;
  return widget;
}

function addBadge(stack, text, verdict) {
  const badge = stack.addStack();
  badge.setPadding(2, 5, 2, 5);
  badge.cornerRadius = 4;

  let bg = new Color("#334155");
  let fg = new Color("#f8fafc");

  if (verdict === "롱") {
    bg = new Color("#dc2626"); // 빨강
    fg = new Color("#ffffff");
  } else if (verdict === "숏") {
    bg = new Color("#2563eb"); // 파랑
    fg = new Color("#ffffff");
  } else {
    bg = new Color("#475569"); // 회색
    fg = new Color("#cbd5e1");
  }

  badge.backgroundColor = bg;
  const t = badge.addText(text);
  t.font = Font.boldSystemFont(10);
  t.textColor = fg;
}

const w = await createWidget();
if (config.runsInWidget) {
  Scriptable.setWidget(w);
} else {
  w.presentMedium();
}
Scriptable.complete();
