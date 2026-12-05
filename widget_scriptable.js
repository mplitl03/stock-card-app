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
  sub: "#8494A9",
  divider: "#1E293B",
  card: "#141C29",
  up: "#FF5A67",
  upSoft: "#FF8A93",
  down: "#4DA1FF",
  downSoft: "#7AB3FF",
  neutral: "#94A3B8",
  none: "#475569",
  live: "#34D399",
  delayed: "#FBBF24",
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

// 페어 괴리율 캡슐 — 눌림(20일선 아래) 블루 · 과열(위) 레드 · 중립 그레이.
// RSI가 극단(눌림 35 이하 · 과열 65 이상)이면 더 진한 틴트로 한 번 더 강조한다.
const PAIR_TONE = {
  "눌림": { fg: C.downSoft, bg: "#3182F6", a: 0.18, hot: 0.36, border: 0.30 },
  "과열": { fg: C.upSoft, bg: "#F04452", a: 0.18, hot: 0.36, border: 0.30 },
  "중립": { fg: C.neutral, bg: "#334155", a: 0.35, hot: 0.35, border: 0.30 },
};

// 작은 위젯에서 긴 이름을 줄여 세 칸 배지와 나란히 앉힌다.
const SHORT_NAMES = { "나스닥100": "나스닥", "S&P500": "S&P", "코스피200": "K200" };

// 중간 위젯 왼쪽 패널에 세울 네 지수 (JSON 순서와 무관하게 이름으로 고른다).
const MED_NAMES = ["코스피", "S&P500", "나스닥100", "다우"];

// ── 페어 괴리율 (futures_pair.py와 같은 식) ────────────────────────────────
// ratio = 기준 종가 / 상대 종가 · ma20 = 마지막 20개 평균
// gap% = (마지막 ratio / ma20 - 1) * 100 · RSI는 ratio의 Wilder RSI(14)
const MA_WINDOW = 20;
const RSI_PERIOD = 14;
const GAP_LOW = -1.0;      // 20일선 대비 -1% 이하 = 눌림
const GAP_HIGH = 1.0;      // +1% 이상 = 과열
const RSI_LOW = 35;        // 눌림 + RSI 35 이하 = 더 진한 강조
const RSI_HIGH = 65;       // 과열 + RSI 65 이상 = 더 진한 강조

// 본장엔 현물 지수(0~1초), 장외엔 선물(약 10분 지연) — 세 개씩만 병렬 조회한다.
const SPOT_SYMBOLS = [["ES", "^GSPC"], ["NQ", "^NDX"], ["YM", "^DJI"]];
const FUT_SYMBOLS = [["ES", "ES=F"], ["NQ", "NQ=F"], ["YM", "YM=F"]];
// 페어 이름은 왼쪽 지수 표기(S&P·나스·다우)와 맞춘 한글 약칭으로 보여 준다.
const PAIR_ROWS = [
  { base: "ES", quote: "NQ", label: "S&P/나스" },
  { base: "NQ", quote: "YM", label: "나스/다우" },
  { base: "ES", quote: "YM", label: "S&P/다우" },
  { base: "SOX", quote: "NQ", label: "반도/나스" },
];
const SPOT_FRESH_SECONDS = 600;   // regularMarketTime이 10분 안이면 실시간으로 본다
const US_OPEN_MIN = 9 * 60 + 30;  // 09:30 ET
const US_CLOSE_MIN = 16 * 60;     // 16:00 ET

// 위젯 크기별 레이아웃 — 칸 폭을 고정해 표처럼 세로 정렬한다.
//   small 158×158 · medium 338×158 · large 338×354 기준으로 세로 합계를 맞췄다.
// 중간(338×158)은 아래 buildMedium()이 2단 대시보드로 따로 그린다.
function layoutFor(family) {
  if (family === "small") {
    return {
      pad: [8, 8, 8, 8],
      title: 12.5, time: 9.5,
      headFont: 10, headH: 12, headGapBefore: 3, headGapAfter: 3,
      rowH: 23, rowGap: 3, name: 12.5, nameW: 34,
      cellW: 31, cellGap: 2, badgeW: 29, badgeH: 21, badgeFont: 11, badgeRadius: 5,
      showPrice: false, divider: false, maxRows: 4,
      priceW: 0, chgW: 0, price: 10, chg: 10,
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

// 중간 위젯 왼쪽 패널(지수 추세) — 두 패널로 나뉘어 칸을 조금 좁혔다.
const MED_LEFT = {
  title: 13, time: 8.5,
  headFont: 9.5, headH: 11, headGapBefore: 5, headGapAfter: 3,
  rowH: 25, rowGap: 1.5, name: 11, nameW: 36,
  cellW: 25, cellGap: 1.5, badgeW: 25, badgeH: 17, badgeFont: 8.5, badgeRadius: 5,
};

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

function addHeadCell(row, label, L, w) {
  const cell = centeredCell(row, w || L.cellW, L.headH);
  const t = cell.addText(label);
  t.font = Font.mediumSystemFont(L.headFont);
  t.textColor = new Color(C.faint);
  t.lineLimit = 1;
  closeCell(cell);
}

// 왼쪽 이름 칸 — 폭을 고정해 아래 배지 칸(주·일·15)의 시작 위치를 모든 줄에서 같게 맞춘다.
function addNameCell(row, label, L) {
  const cell = row.addStack();
  cell.size = new Size(L.nameW, L.rowH);
  cell.centerAlignContent();
  const t = cell.addText(label);
  t.font = Font.semiboldSystemFont(L.name);
  t.textColor = new Color(C.text);
  t.lineLimit = 1;
  t.minimumScaleFactor = 0.7;
  t.leftAlignText();
}

function addBadgeCell(row, verdict, score, preset, L) {
  const tk = tone(verdict, score, preset);
  const cell = centeredCell(row, L.cellW, L.rowH);
  cell.spacing = 0;
  const badge = cell.addStack();
  badge.size = new Size(L.badgeW, L.badgeH);
  badge.cornerRadius = L.badgeRadius;
  badge.backgroundColor = new Color(tk.bg, tk.a);
  badge.borderWidth = 0.5;
  badge.borderColor = new Color(tk.fg, 0.28);
  badge.centerAlignContent();
  badge.spacing = 0;
  // 스페이서 없이 글자가 캡슐 폭을 그대로 쓴다 — 스페이서가 폭을 먹어 글자가 잘리는 일을 막는다
  const t = badge.addText(tk.label);
  t.font = Font.semiboldMonospacedSystemFont(L.badgeFont);
  t.textColor = new Color(tk.fg);
  t.lineLimit = 1;
  t.minimumScaleFactor = 0.75;
  t.centerAlignText();
  closeCell(cell);
}

// ── 야후 차트 조회 · 계산 ────────────────────────────────────────────────
function chartUrl(symbol) {
  return "https://query1.finance.yahoo.com/v8/finance/chart/" +
    encodeURIComponent(symbol) + "?range=3mo&interval=1d";
}

async function fetchChart(symbol) {
  const req = new Request(chartUrl(symbol));
  req.timeoutInterval = 6;
  req.headers = { "User-Agent": "Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X)" };
  const body = await req.loadJSON();
  const res = body && body.chart && body.chart.result && body.chart.result[0];
  if (!res || !res.timestamp || !res.timestamp.length) throw new Error("차트 없음 " + symbol);
  return res;
}

// 미국 동부시간 판정 — 서머타임(3월 둘째 일요일 07:00 UTC ~ 11월 첫 일요일 06:00 UTC)
function nthSunday(year, month, n) {
  const firstDow = new Date(Date.UTC(year, month, 1)).getUTCDay();
  return 1 + ((7 - firstDow) % 7) + (n - 1) * 7;
}

function etOffsetHours(ms) {
  const y = new Date(ms).getUTCFullYear();
  const dstStart = Date.UTC(y, 2, nthSunday(y, 2, 2), 7, 0, 0);
  const dstEnd = Date.UTC(y, 10, nthSunday(y, 10, 1), 6, 0, 0);
  return ms >= dstStart && ms < dstEnd ? -4 : -5;
}

function usRegularSession(ms) {
  const t = new Date(ms + etOffsetHours(ms) * 3600000);
  const wd = t.getUTCDay();
  const mins = t.getUTCHours() * 60 + t.getUTCMinutes();
  return wd >= 1 && wd <= 5 && mins >= US_OPEN_MIN && mins < US_CLOSE_MIN;
}

function metaOf(res) {
  return (res && res.meta) || {};
}

// 현물 지수 세 개가 모두 '지금'의 정규장 시세인지 — 하나라도 낡았으면 선물로 돌아간다.
function spotFresh(results, nowMs) {
  for (let i = 0; i < results.length; i++) {
    const m = metaOf(results[i]);
    const rmt = Number(m.regularMarketTime || 0) * 1000;
    if (!rmt) return false;
    const age = (nowMs - rmt) / 1000;
    if (age > SPOT_FRESH_SECONDS || age < -300) return false;
    const period = (m.currentTradingPeriod || {}).regular;
    if (period && period.start && period.end) {
      const nowSec = nowMs / 1000;
      if (nowSec < period.start || nowSec >= period.end) return false;
    }
  }
  return true;
}

function pad2(n) {
  return (n < 10 ? "0" : "") + n;
}

function dayKey(epochSec) {
  const d = new Date(epochSec * 1000);
  return d.getUTCFullYear() + "-" + pad2(d.getUTCMonth() + 1) + "-" + pad2(d.getUTCDate());
}

// 차트 응답 → [[거래일, 종가], …] (빈 봉은 버린다)
function closesOf(res) {
  const ts = res.timestamp || [];
  const quote = (((res.indicators || {}).quote || [])[0]) || {};
  const close = quote.close || [];
  const out = [];
  for (let i = 0; i < ts.length; i++) {
    const c = close[i];
    if (c == null || !isFinite(c) || c <= 0) continue;
    out.push([dayKey(ts[i]), c]);
  }
  return out;
}

// Wilder RSI(14) — futures_pair._rsi_wilder와 같은 식
function rsiWilder(values, period) {
  if (values.length < period + 1) return null;
  let gain = 0;
  let loss = 0;
  for (let i = 1; i <= period; i++) {
    const diff = values[i] - values[i - 1];
    if (diff > 0) gain += diff;
    else loss -= diff;
  }
  let avgGain = gain / period;
  let avgLoss = loss / period;
  for (let i = period + 1; i < values.length; i++) {
    const diff = values[i] - values[i - 1];
    avgGain = (avgGain * (period - 1) + Math.max(diff, 0)) / period;
    avgLoss = (avgLoss * (period - 1) + Math.max(-diff, 0)) / period;
  }
  if (avgLoss <= 0) return avgGain > 0 ? 100 : 50;
  return 100 - 100 / (1 + avgGain / avgLoss);
}

// 페어 하나 — 공통 거래일의 비율 시계열로 20일선 괴리율·RSI
function pairStat(baseSeries, quoteSeries) {
  const quoteByDay = {};
  for (let i = 0; i < quoteSeries.length; i++) quoteByDay[quoteSeries[i][0]] = quoteSeries[i][1];
  const ratios = [];
  for (let i = 0; i < baseSeries.length; i++) {
    const other = quoteByDay[baseSeries[i][0]];
    if (other) ratios.push(baseSeries[i][1] / other);
  }
  if (ratios.length < MA_WINDOW + RSI_PERIOD) return null;
  const tail = ratios.slice(-MA_WINDOW);
  const ma20 = tail.reduce(function (a, b) { return a + b; }, 0) / tail.length;
  if (!ma20) return null;
  const gap = (ratios[ratios.length - 1] / ma20 - 1) * 100;
  const rsi = rsiWilder(ratios, RSI_PERIOD);
  if (rsi == null || !isFinite(gap) || !isFinite(rsi)) return null;
  return { gap: gap, rsi: rsi };
}

function pairState(gap) {
  if (gap <= GAP_LOW) return "눌림";
  if (gap >= GAP_HIGH) return "과열";
  return "중립";
}

function fmtPct(v) {
  return (v >= 0 ? "+" : "") + v.toFixed(2) + "%";
}

function padHM(ms) {
  const d = new Date(ms);
  return pad2(d.getHours()) + ":" + pad2(d.getMinutes());
}

// 본장이면 현물 세 개, 아니면 선물 세 개를 병렬로 받아 세 페어를 계산한다.
async function loadPairs() {
  const nowMs = Date.now();
  const inSession = usRegularSession(nowMs);
  const primary = inSession ? SPOT_SYMBOLS : FUT_SYMBOLS;
  let mode = inSession ? "spot" : "futures";
  let symbols = null;
  let results = null;

  try {
    results = await Promise.all(primary.map(function (p) { return fetchChart(p[1]); }));
    if (inSession && !spotFresh(results, nowMs)) throw new Error("현물 시세가 낡음");
    symbols = primary;
  } catch (e) {
    // 현물이 실패·지연이면 선물로 한 번 더 (장외엔 선물이 유일한 길이라 그대로 실패)
    if (!inSession) return null;
    results = await Promise.all(FUT_SYMBOLS.map(function (p) { return fetchChart(p[1]); }));
    symbols = FUT_SYMBOLS;
    mode = "futures";
  }

  const byCode = {};
  for (let i = 0; i < symbols.length; i++) {
    byCode[symbols[i][0]] = { series: closesOf(results[i]), meta: metaOf(results[i]) };
  }

  // 반도체지수(^SOX)는 따로 받는다 — 실시간 판정(현물 신선도)에는 끼우지 않는다
  try {
    const soxRes = await fetchChart("^SOX");
    byCode["SOX"] = { series: closesOf(soxRes), meta: metaOf(soxRes) };
  } catch (e) {
    byCode["SOX"] = { series: [], meta: null };
  }

  const rows = [];
  for (let i = 0; i < PAIR_ROWS.length; i++) {
    const base = PAIR_ROWS[i].base;
    const quote = PAIR_ROWS[i].quote;
    const label = PAIR_ROWS[i].label;
    const stat = pairStat(byCode[base].series, byCode[quote].series);
    if (!stat) {
      rows.push({ label: label, gap: null, rsi: null, state: null, hot: false });
      continue;
    }
    const state = pairState(stat.gap);
    rows.push({
      label: label,
      gap: stat.gap,
      rsi: stat.rsi,
      state: state,
      hot: (state === "눌림" && stat.rsi <= RSI_LOW) || (state === "과열" && stat.rsi >= RSI_HIGH),
    });
  }

  let latest = 0;
  for (let i = 0; i < symbols.length; i++) {
    const rmt = Number(byCode[symbols[i][0]].meta.regularMarketTime || 0) * 1000;
    if (rmt > latest) latest = rmt;
  }
  return { mode: mode, time: latest ? padHM(latest) : "", rows: rows };
}

// ── 위젯 그리기 ──────────────────────────────────────────────────────────
function paintBackground(widget) {
  const grad = new LinearGradient();
  grad.colors = [new Color(C.bgTop), new Color(C.bgBottom)];
  grad.locations = [0, 1];
  widget.backgroundGradient = grad;
}

async function loadJson() {
  try {
    const req = new Request(JSON_URL);
    req.timeoutInterval = 5;
    return await req.loadJSON();
  } catch (e) {
    return null;
  }
}

// 작은·큰 위젯 — 기존 리스트 레이아웃 그대로
async function buildList(widget, family, data) {
  const L = layoutFor(family);
  const isSmall = family === "small";
  widget.setPadding(L.pad[0], L.pad[1], L.pad[2], L.pad[3]);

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
  cols.spacing = 0;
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
    return;
  }

  const items = data.items;
  // 작은 위젯은 정사각형에 맞춰 핵심 4개만, 큰 위젯은 6개 전부 + 현재가
  const rows = Math.min(L.maxRows, items.length);

  for (let i = 0; i < rows; i++) {
    const item = items[i];
    const row = widget.addStack();
    row.spacing = 0;
    row.centerAlignContent();

    if (isSmall) {
      addNameCell(row, SHORT_NAMES[item.name] || item.name, L);
      row.addSpacer();
    } else {
      const name = row.addText(item.name);
      name.font = Font.semiboldSystemFont(L.name);
      name.textColor = new Color(C.text);
      name.lineLimit = 1;
      name.minimumScaleFactor = 0.75;
      row.addSpacer();
    }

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
      row.addSpacer();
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
}

// 중간 위젯 왼쪽 패널 — 지수 추세 4줄 + 주·일·15 캡슐
// ── 중간 위젯 ─────────────────────────────────────────────────────────
// 왼쪽(지수 추세)과 오른쪽(페어 괴리율)을 같은 줄 위에 한 줄씩 같이 그린다.
// 줄 높이를 양쪽이 공유하므로 글꼴이 조금 달라도 위아래가 어긋나지 않는다.
const MED_ROW_H = 25;
const MED_LEFT_W = 128;
const MED_RIGHT_W = 158;
const MED_DIV = 13;   // 6 + 1pt 선 + 6
const MED_NAME_W = 34;
const MED_CELL_W = 25;
const MED_CELL_GAP = 1.5;

// 고정 폭 칸 — 기기에서 늘거나 줄지 않게 폭을 못박는다
function medCell(row, w, h) {
  const c = row.addStack();
  c.size = new Size(w, h);
  c.centerAlignContent();
  c.spacing = 0;
  return c;
}

function medRow(widget) {
  const row = widget.addStack();
  row.centerAlignContent();
  row.spacing = 0;
  return row;
}

function medDivider(row, h) {
  row.addSpacer(6);
  const line = row.addStack();
  line.size = new Size(1, h);
  line.backgroundColor = new Color(C.divider, 0.9);
  row.addSpacer(6);
}

function medHeadCells(cols, L) {
  addHeadCell(cols, "주", L);
  cols.addSpacer(L.cellGap);
  addHeadCell(cols, "일", L);
  cols.addSpacer(L.cellGap);
  addHeadCell(cols, "15", L, 29);   // 두 자리 숫자가 잘리지 않게 조금 넓게
}

// 오른쪽 페어 한 줄 — 모든 칸이 고정 폭이라 어느 기기에서도 눌리지 않는다
function medPairCard(holder, pr) {
  const card = holder.addStack();
  card.size = new Size(MED_RIGHT_W, MED_ROW_H);
  card.cornerRadius = 7;
  card.backgroundColor = new Color(C.card, 0.55);
  card.borderWidth = 0.5;
  card.borderColor = new Color(C.divider, 0.9);
  card.centerAlignContent();
  card.spacing = 0;
  card.setPadding(0, 5, 0, 5);

  const nameCell = medCell(card, 43, MED_ROW_H - 4);
  const name = nameCell.addText(pr.label);
  name.font = Font.semiboldSystemFont(11);
  name.textColor = new Color(C.text);
  name.lineLimit = 1;
  name.minimumScaleFactor = 0.75;
  name.leftAlignText();

  card.addSpacer(2);

  const rsiCell = medCell(card, 24, MED_ROW_H - 4);
  const rsi = rsiCell.addText(pr.rsi == null ? "—" : pr.rsi.toFixed(1));
  rsi.font = Font.mediumMonospacedSystemFont(8);
  rsi.textColor = new Color(C.sub);
  rsi.lineLimit = 1;
  rsi.leftAlignText();

  const gapCell = medCell(card, 45, MED_ROW_H - 4);
  const gap = gapCell.addText(pr.gap == null ? "—" : fmtPct(pr.gap));
  gap.font = Font.boldMonospacedSystemFont(12.5);
  gap.textColor = new Color(
    pr.gap == null ? C.none : pr.gap > 0 ? C.up : pr.gap < 0 ? C.down : C.neutral
  );
  gap.lineLimit = 1;
  gap.minimumScaleFactor = 0.7;
  gap.rightAlignText();

  card.addSpacer(3);

  const tk = PAIR_TONE[pr.state] || PAIR_TONE["중립"];
  const badge = card.addStack();
  badge.size = new Size(26, 17);
  badge.cornerRadius = 5;
  badge.backgroundColor = new Color(tk.bg, pr.hot ? tk.hot : tk.a);
  badge.borderWidth = 0.5;
  badge.borderColor = new Color(tk.fg, pr.hot ? 0.55 : tk.border);
  badge.centerAlignContent();
  badge.spacing = 0;
  const label = badge.addText(pr.state || "—");
  label.font = Font.semiboldSystemFont(8);
  label.textColor = new Color(pr.state ? tk.fg : C.none);
  label.lineLimit = 1;
  label.minimumScaleFactor = 0.7;
  label.centerAlignText();
}

async function buildMedium(widget, data) {
  widget.setPadding(6, 10, 6, 10);

  let pairs = null;
  try {
    pairs = await loadPairs();
  } catch (e) {
    pairs = null;
  }

  const L = MED_LEFT;
  const items = [];
  if (data && data.items) {
    for (let i = 0; i < MED_NAMES.length; i++) {
      for (let k = 0; k < data.items.length; k++) {
        if (data.items[k].name === MED_NAMES[i]) {
          items.push(data.items[k]);
          break;
        }
      }
    }
  }
  const pairRows = pairs && pairs.rows ? pairs.rows : [];

  // ── 첫 줄: 제목 + 시각 ──
  const head = medRow(widget);
  const hLeft = medCell(head, MED_LEFT_W, 16);
  const titleCell = medCell(hLeft, 78, 16);
  const title = titleCell.addText("지수 추세");
  title.font = Font.boldSystemFont(L.title);
  title.textColor = new Color(C.text);
  title.lineLimit = 1;
  title.leftAlignText();
  const stampCell = medCell(hLeft, MED_LEFT_W - 78, 16);
  const stamp = stampCell.addText(data && data.updated_at ? data.updated_at : "--:--");
  stamp.font = Font.mediumMonospacedSystemFont(L.time);
  stamp.textColor = new Color(C.faint);
  stamp.lineLimit = 1;
  stamp.minimumScaleFactor = 0.8;
  stamp.rightAlignText();

  medDivider(head, 16);

  const hRight = medCell(head, MED_RIGHT_W, 16);
  const ptitleCell = medCell(hRight, 84, 16);
  const ptitle = ptitleCell.addText("페어 괴리율");
  ptitle.font = Font.boldSystemFont(L.title);
  ptitle.textColor = new Color(C.text);
  ptitle.lineLimit = 1;
  ptitle.minimumScaleFactor = 0.8;
  ptitle.leftAlignText();
  const statusCell = medCell(hRight, MED_RIGHT_W - 84, 16);
  if (pairs) {
    const live = pairs.mode === "spot";
    const status = statusCell.addText((live ? "● 실시간 " : "● 선물 ") + pairs.time);
    status.font = Font.mediumMonospacedSystemFont(L.time);
    status.textColor = new Color(live ? C.live : C.delayed);
    status.lineLimit = 1;
    status.minimumScaleFactor = 0.8;
    status.rightAlignText();
  }

  widget.addSpacer(L.headGapBefore);

  // ── 둘째 줄: 칸 머리글 ──
  const sub = medRow(widget);
  const sLeft = medCell(sub, MED_LEFT_W, L.headH);
  sLeft.addSpacer(MED_NAME_W + 4);
  medHeadCells(sLeft, L);
  sLeft.addSpacer(8);

  medDivider(sub, L.headH);

  const sRight = medCell(sub, MED_RIGHT_W, L.headH);
  const subLabel = sRight.addText(pairs ? "괴리율 · RSI" : "시세 대기");
  subLabel.font = Font.mediumSystemFont(L.headFont);
  subLabel.textColor = new Color(C.faint);
  subLabel.lineLimit = 1;
  subLabel.rightAlignText();

  widget.addSpacer(L.headGapAfter);

  // ── 자료 줄 4개 ──
  for (let i = 0; i < 4; i++) {
    const row = medRow(widget);
    const left = medCell(row, MED_LEFT_W, MED_ROW_H);

    const item = items[i];
    if (!items.length && i === 0) {
      const err = left.addText("데이터 없음 · 잠시 뒤 자동 갱신");
      err.font = Font.mediumSystemFont(9.5);
      err.textColor = new Color(C.faint);
      err.lineLimit = 1;
      err.minimumScaleFactor = 0.7;
    }
    if (item) {
      const nameCell = medCell(left, MED_NAME_W, MED_ROW_H);
      const nm = nameCell.addText(SHORT_NAMES[item.name] || item.name);
      nm.font = Font.semiboldSystemFont(L.name);
      nm.textColor = new Color(C.text);
      nm.lineLimit = 1;
      nm.minimumScaleFactor = 0.7;
      nm.leftAlignText();

      left.addSpacer(4);
      addBadgeCell(left, item.weekly, item.weekly_score, item.weekly_strength, L);
      left.addSpacer(L.cellGap);
      addBadgeCell(left, item.daily, item.daily_score, item.daily_strength, L);
      left.addSpacer(L.cellGap);
      addBadgeCell(left, item.m15 || "-", item.m15_score, item.m15_strength, L);
      left.addSpacer(12);
    }

    medDivider(row, MED_ROW_H);

    const holder = medCell(row, MED_RIGHT_W, MED_ROW_H);
    const pr = pairRows[i];
    if (pr) {
      medPairCard(holder, pr);
    }
  }
}

async function createWidget(family) {
  const widget = new ListWidget();
  paintBackground(widget);

  const data = await loadJson();

  if (family === "medium") {
    await buildMedium(widget, data);
  } else {
    await buildList(widget, family, data);
  }

  widget.url = APP_URL;
  widget.refreshAfterDate = new Date(Date.now() + 1000 * 60 * 15);
  return widget;
}

const family = !config.runsInWidget ? "medium" : (config.widgetFamily || "small");
const w = await createWidget(family);
if (config.runsInWidget) {
  Script.setWidget(w);
} else {
  await w.presentMedium();
}
Script.complete();
