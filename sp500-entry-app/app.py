"""🎯 S&P 500 선물 타점 — Streamlit 실시간 웹앱.

한 화면에서 지금 결론(100점 만점 방향 판정)부터 실시간 TradingView 차트(3분봉+15분봉),
거시 방어 프레임, 추세 필터, ATR 1:2 OCO 4칸, 시드 2% 포지션 계산기까지 본다.

- 실시간 차트: TradingView tv.js 위젯을 st.iframe(HTML 문자열)에 임베드 — MA(20) ·
  볼린저 밴드(20,2) · RSI(14), 다크 그린(#071410) 배경, 한국식 캔들색(상승 빨강 #ff5a5f ·
  하락 파랑 #4ea8ff). 기본 심볼 OANDA:SPX500USD(24시간 실시간 지수) / CME_MINI:MES1!(10분 지연).
- 자동 갱신: 맨 위 결론(히어로)과 아래 지표 카드만 `@st.fragment(run_every=15)`로 15초마다
  조용히 다시 그린다. 차트 iframe은 fragment 밖에 있어 15초 갱신 때 리로드/깜빡임이 없다.
  상단 `⚡ 15초 자동` / `⏸️ 홀딩` 토글(session_state auto_refresh)로 자동 갱신을 멈추고
  (run_every=None 조각으로 교체) 다시 켤 수 있다. `⟳ 새로고침`은 캐시를 비우고 전체
  rerun으로 위·아래를 한 번에 다시 그리며, 완료 시 토스트와 헤더 `✓ 방금 갱신됨` 배지를 띄운다.
- 데이터: data.py — Yahoo Finance(MES=F → ES=F) · 표준 라이브러리 yahoo-http 우선,
  yfinance 폴백. 거시 5종·일봉/주봉 5분 캐시, 단기(15m·1h·1m→3m 리샘플·환율) 15초 캐시.

이 파일은 공개 저장소에 올라가므로 개인 정보(실제 잔고·계좌·일정 등)를 담지 않는다.
시드 계산기 기본값은 일반 예시값(6,000,000원 / 중단선 2,000,000원)이고 화면에서 수정할 수 있다.
"""

from __future__ import annotations

import html as _html
import json
import os
import sys
from datetime import datetime
from zoneinfo import ZoneInfo

# 이 파일이 있는 폴더를 sys.path 맨 앞에 둔다 — 상위 저장소에 같은 이름의 모듈(data/, html_util.py)이
# 있어도 이 앱의 모듈(sp500_data.py · sp500_html_util.py)을 항상 먼저 찾게 한다.
_APP_DIR = os.path.dirname(os.path.abspath(__file__))
if _APP_DIR not in sys.path:
    sys.path.insert(0, _APP_DIR)

import streamlit as st

import sp500_data as D
from sp500_html_util import clean_html

KST = ZoneInfo("Asia/Seoul")
REFRESH_SEC = 15           # 상단 지표 자동 갱신 주기(초) — @st.fragment(run_every)
CHART_H = 460              # 3m·15m 차트 iframe 높이(px) — 데스크톱(가로 2열)
CHART_H_MOBILE = 292       # 3m·15m 모바일(<768px) 차트 iframe 높이(px) — 두 차트가 390×844 한 화면에
CHART_H_SOLO = 560         # 1h·1D 단독 차트 iframe 높이(px)

DEFAULT_BALANCE = int(D.DEFAULT_SEED["balance"])
DEFAULT_STOPLINE = int(D.DEFAULT_SEED["stopline"])

DEFAULT_SYMBOL = "OANDA:SPX500USD"
SYMBOLS = {
    "OANDA:SPX500USD": {
        "label": "SPX500USD · 실시간",
        "note": "OANDA:SPX500USD — S&P 500 24시간 지수 · 무료 위젯 지연 0초(추천) · MA(20) · 볼린저(20,2) · RSI(14)",
    },
    "CME_MINI:MES1!": {
        "label": "MES1! · 선물",
        "note": "CME_MINI:MES1! — CME E-mini S&P 500 선물 · 무료 위젯 정책상 10분 지연 · 차트가 안 뜨면 SPX500USD를 선택하세요",
    },
}
TF_OPTS = {"3m+15m": "3m·15m", "1h": "1h", "1D": "일봉"}
DEFAULT_TF = "3m+15m"
TF_INTERVAL = {"3m+15m": ("3", "15"), "1h": ("60",), "1D": ("D",)}
TF_TITLE = {"3": "3분봉", "15": "15분봉", "60": "1시간봉", "D": "일봉"}

TONE = {
    "strong_long": "var(--up)", "long_leaning": "#ff8689", "neutral": "var(--amber)",
    "short_leaning": "#78bcff", "strong_short": "var(--down)",
}

# ---------------------------------------------------------------------------
# 스타일 — 다크 그린 글래스 · 한국식 등락색 (상승 빨강 #ff5a5f · 하락 파랑 #4ea8ff)
# ---------------------------------------------------------------------------
CSS = """
@import url('https://cdn.jsdelivr.net/gh/orioncactus/pretendard@v1.3.9/dist/web/variable/pretendardvariable-dynamic-subset.min.css');
@import url('https://fonts.googleapis.com/css2?family=JetBrains+Mono:wght@500;700;800&display=swap');
:root{
--bg:#071410; --bg2:#0a1b14; --bg3:#0d2219;
--glass:linear-gradient(180deg, rgba(20,44,34,.74), rgba(12,28,22,.74));
--glass2:rgba(4,16,12,.58);
--line:rgba(140,255,205,.15); --line2:rgba(255,255,255,.07);
--ink:#EAF4EE; --ink2:#C6D8CF; --muted:#9DB4AA; --dim:#869E94;
--up:#ff5a5f; --up2:#ff8487; --down:#4ea8ff; --down2:#78bcff;
--mint:#8FE9C2; --lime:#E4FBA6; --amber:#FFD166;
--mono:'JetBrains Mono',ui-monospace,'SF Mono',Menlo,monospace;
--r:20px;
--sh:inset 0 1px 0 rgba(255,255,255,.06), 0 16px 36px -22px rgba(0,0,0,.9);
}
/* ---------- Streamlit 껍데기 정리 ---------- */
.stApp{background:
radial-gradient(760px 420px at 0% -10%, rgba(47,224,176,.14), transparent 62%),
radial-gradient(640px 420px at 100% 2%, rgba(143,233,194,.075), transparent 64%),
linear-gradient(180deg,#0b1e17 0%, #071410 48%, var(--bg3) 100%) !important;
background-attachment:fixed !important; color:var(--ink);}
.stApp, .stApp *{font-family:'Pretendard Variable','Pretendard','Apple SD Gothic Neo',-apple-system,BlinkMacSystemFont,system-ui,sans-serif;}
.stApp .mono, .mono{font-family:var(--mono) !important; font-variant-numeric:tabular-nums; letter-spacing:-.03em;}
header[data-testid="stHeader"], [data-testid="stToolbar"], [data-testid="stDecoration"], [data-testid="stStatusWidget"], footer{display:none !important;}
.block-container{padding:0.6rem 0.7rem 2.4rem !important; max-width:1260px;}
@media (min-width:900px){.block-container{padding:0.8rem 1.2rem 2.6rem !important;}}
[data-testid="stVerticalBlock"]{gap:0.55rem;}
[data-testid="stHorizontalBlock"]{gap:0.55rem;}
[data-testid="stMarkdownContainer"]{margin-bottom:0 !important;}
[data-testid="stMarkdownContainer"] p{margin:0;}
iframe[title="st.iframe"]{display:block; border:1px solid var(--line2) !important; border-radius:14px; overflow:hidden; background:#071410;}

/* 위젯 (심볼·봉 전환·시드 입력·새로고침) — 다크 그린에 맞춘 최소 조정 */
[data-testid="stWidgetLabel"] p{font-size:11px !important; font-weight:800; color:var(--muted) !important; margin-bottom:2px;}
[data-testid="stButtonGroup"] button[role="radio"]{min-height:44px; font-weight:800 !important; border-radius:12px !important; padding:0 12px !important;}
[data-testid="stButtonGroup"] button[role="radio"] p{font-size:12.5px !important; font-weight:800 !important;}
.st-key-btn_refresh button{min-height:44px; border-radius:14px !important; border:1px solid var(--line) !important; background:rgba(255,255,255,.04) !important; color:var(--ink) !important; font-weight:800 !important; white-space:nowrap !important;}
.st-key-auto_refresh [data-testid="stButtonGroup"]{gap:4px !important; flex-wrap:nowrap !important;}
.st-key-auto_refresh button[role="radio"]{min-height:44px !important; border-radius:14px !important; border:1px solid var(--line2) !important; background:rgba(255,255,255,.04) !important; color:var(--ink2) !important; padding:0 8px !important; white-space:nowrap !important;}
.st-key-auto_refresh button[role="radio"] p{font-size:11.5px !important; font-weight:800 !important; white-space:nowrap !important;}
.st-key-auto_refresh button[role="radio"][aria-checked="true"]{border-color:rgba(143,233,194,.5) !important; background:rgba(143,233,194,.16) !important;}
.st-key-auto_refresh button[role="radio"][aria-checked="true"] p{color:var(--mint) !important;}
.st-key-auto_refresh [data-testid="stWidgetLabel"]{display:none !important;}
.st-key-seed_reset button{min-height:40px; border-radius:12px !important; border:1px solid var(--line2) !important; background:rgba(255,255,255,.05) !important; color:var(--ink2) !important; font-weight:700 !important; font-size:12px !important;}
[data-testid="stNumberInput"] input{font-family:var(--mono) !important; font-weight:700 !important; font-size:15px !important;}

/* 카드 컨테이너 (Streamlit container key → st-key-*) */
.st-key-chartcard, .st-key-seedcard{background:var(--glass); border:1px solid var(--line); border-radius:var(--r); padding:12px 12px 11px; box-shadow:var(--sh); -webkit-backdrop-filter:blur(14px); backdrop-filter:blur(14px);}

/* ---------- 본문 ---------- */
.up{color:var(--up);} .down{color:var(--down);} .muted{color:var(--muted);} .amber{color:var(--amber);} .mint{color:var(--mint);}
.top{display:flex; flex-wrap:wrap; align-items:center; justify-content:space-between; gap:4px 8px; padding:2px 2px 0;}
.brand{min-width:0;}
.brand h1{margin:0; font-size:19px; font-weight:800; letter-spacing:-.03em; color:#EDF8F1; white-space:nowrap;}
.brand .sub{margin-top:1px; font-size:11px; color:var(--muted); line-height:1.35;}
.top-r{display:flex; align-items:center; gap:4px;}
.mkt{font-size:11px; font-weight:700; padding:4px 8px; border-radius:999px; white-space:nowrap; color:var(--amber); background:rgba(255,209,102,.12); border:1px solid rgba(255,209,102,.32);}
.refreshed{font-size:11px; font-weight:800; padding:4px 9px; border-radius:999px; white-space:nowrap; color:var(--mint); background:rgba(143,233,194,.2); border:1px solid rgba(143,233,194,.55);}
.mkt.open{color:var(--mint); background:rgba(143,233,194,.1); border-color:rgba(143,233,194,.34);}

.card{background:var(--glass); border:1px solid var(--line); border-radius:var(--r); padding:12px 12px 11px; box-shadow:var(--sh); -webkit-backdrop-filter:blur(14px); backdrop-filter:blur(14px); min-width:0;}
.card-h{display:flex; align-items:center; justify-content:space-between; gap:8px; margin-bottom:6px; flex-wrap:wrap;}
.card-h h2{margin:0; font-size:13px; font-weight:800; letter-spacing:-.02em; color:var(--ink2);}
.chip{font-size:10.5px; font-weight:700; color:var(--muted); background:rgba(255,255,255,.05); border:1px solid var(--line2); border-radius:999px; padding:3px 8px; white-space:nowrap;}
.chip.up{color:var(--up2); background:rgba(255,90,95,.1); border-color:rgba(255,90,95,.32);}
.chip.down{color:var(--down2); background:rgba(78,168,255,.1); border-color:rgba(78,168,255,.32);}
.card-f{font-size:10.5px; color:var(--dim); margin-top:7px; line-height:1.45;}

/* 히어로 */
.hero{padding:14px 14px 12px; background:linear-gradient(158deg, rgba(30,66,51,.86), rgba(9,25,19,.9)); border-color:rgba(143,233,194,.24);}
.hero-top{display:flex; align-items:flex-start; justify-content:space-between; gap:10px;}
.eyebrow{font-size:11px; font-weight:700; color:var(--muted);}
.verdict{display:flex; align-items:center; gap:8px; margin-top:1px; font-size:30px; font-weight:800; letter-spacing:-.035em; line-height:1.14;}
.verdict .em{font-size:25px;}
.v-strong_long{color:var(--up);} .v-long_leaning{color:#ff8689;} .v-neutral{color:var(--amber);}
.v-short_leaning{color:#78bcff;} .v-strong_short{color:var(--down);}
.score-box{flex:0 0 auto; text-align:right; background:var(--glass2); border:1px solid var(--line2); border-radius:14px; padding:6px 10px 5px; min-width:76px;}
.score-v{font-size:21px; font-weight:800; line-height:1.1; white-space:nowrap; font-family:var(--mono); font-variant-numeric:tabular-nums; letter-spacing:-.03em;}
.score-v .score-max{font-size:10px; font-weight:700; color:var(--muted); margin-left:2px; letter-spacing:-.02em;}
.score-l{font-size:10.5px; font-weight:800; color:var(--muted); margin-top:1px; white-space:nowrap;}
.score-gauge{margin-top:8px;}
.sg-track{position:relative; height:8px; border-radius:6px; background:linear-gradient(90deg, rgba(78,168,255,.9) 0 20%, rgba(120,188,255,.62) 20% 40%, rgba(255,209,102,.6) 40% 60%, rgba(255,134,137,.68) 60% 80%, rgba(255,90,95,.95) 80% 100%);}
.sg-mark{position:absolute; top:-4px; width:4px; height:16px; border-radius:2px; background:#fff; transform:translateX(-50%); box-shadow:0 0 0 2px rgba(7,20,16,.9), 0 0 10px rgba(255,255,255,.55);}
.sg-ticks{display:flex; justify-content:space-between; font-size:9px; color:var(--dim); margin-top:3px; line-height:1;}
.sg-bands{display:grid; grid-template-columns:repeat(5,minmax(0,1fr)); gap:2px; margin-top:2px;}
.sg-b{font-size:9px; line-height:1.25; text-align:center; color:var(--dim); white-space:nowrap; padding:1px 0; border-radius:6px;}
.sg-b.on{color:var(--ink); font-weight:800; background:rgba(255,255,255,.08);}
.action{margin-top:8px; font-size:15px; font-weight:800; letter-spacing:-.02em; color:#F2FBF5;}
.warn-line{display:flex; align-items:center; gap:6px; margin-top:5px; font-size:11px; color:var(--muted); flex-wrap:wrap;}
.warn-pill{font-size:11px; font-weight:800; color:var(--amber); background:rgba(255,209,102,.13); border:1px solid rgba(255,209,102,.36); border-radius:999px; padding:3px 8px; white-space:nowrap;}
.hero-nums{display:grid; grid-template-columns:repeat(3,minmax(0,1fr)); gap:6px; margin-top:10px;}
.hnum{background:var(--glass2); border:1px solid var(--line2); border-radius:14px; padding:8px 8px 7px; min-width:0;}
.hn-l{font-size:10.5px; font-weight:700; color:var(--muted); white-space:nowrap;}
.hn-v{font-size:17px; font-weight:700; margin-top:1px; white-space:nowrap;}
.hn-s{font-size:10px; color:var(--dim); margin-top:1px; white-space:nowrap; overflow:hidden; text-overflow:ellipsis; line-height:1.5;}
.reasons{display:flex; flex-wrap:wrap; gap:4px; margin-top:9px;}
.rsn{font-size:10.5px; font-weight:600; padding:3px 7px; border-radius:9px; background:rgba(255,255,255,.045); border:1px solid var(--line2); color:var(--ink2); white-space:nowrap;}
.rsn b{font-weight:700; margin-left:3px; font-family:var(--mono); letter-spacing:-.02em;}
.rsn i{font-style:normal; font-weight:800; margin-left:4px; padding-left:4px; border-left:1px solid var(--line2); font-family:var(--mono); letter-spacing:-.02em; color:var(--ink2);}
.rsn.up b{color:var(--up2);} .rsn.down b{color:var(--down2);} .rsn.calm b{color:var(--mint);}
.rsn.warn b{color:var(--amber);} .rsn.alert b{color:var(--up);} .rsn.flat b{color:var(--ink2);}
.rsn.up i{color:var(--up2);} .rsn.down i{color:var(--down2);} .rsn.calm i{color:var(--mint);}
.rsn.warn i{color:var(--amber);} .rsn.alert i{color:var(--up2);} .rsn.flat i{color:var(--dim);}
.hero-foot{display:flex; justify-content:space-between; gap:8px; margin-top:7px; font-size:10.5px; color:var(--dim); flex-wrap:wrap;}

/* 거시 방어 */
.mrow{display:grid; grid-template-columns:50px 70px minmax(0,1fr) 62px; align-items:center; gap:7px; padding:6px 0; border-top:1px solid var(--line2);}
.mrow:first-child{border-top:0; padding-top:2px;}
.m-name b{display:block; font-size:12.5px; font-weight:800; color:var(--ink);}
.m-name span{display:block; font-size:9.5px; color:var(--dim); white-space:nowrap; overflow:hidden; text-overflow:ellipsis; line-height:1.5;}
.m-val{text-align:right; line-height:1.2;}
.m-val b{display:block; font-size:13px; font-weight:700;}
.m-val span{display:block; font-size:9.5px;}
.bar{position:relative; height:7px; border-radius:5px; background:rgba(255,255,255,.08); overflow:visible;}
.bar i{position:absolute; left:0; top:0; bottom:0; border-radius:5px; min-width:3px;}
.bar u{position:absolute; top:-3px; bottom:-3px; width:1px; background:rgba(255,255,255,.35);}
.m-pct{text-align:right; line-height:1.15;}
.m-pct b{display:block; font-size:13px; font-weight:700;}
.m-pct span{display:block; font-size:9.5px; font-weight:700; white-space:nowrap;}
.m-pct em{display:block; font-style:normal; font-size:9.5px; font-weight:800; white-space:nowrap; margin-top:1px;}
.lv-calm{background:var(--down);} .lv-calm-t{color:var(--down2);}
.lv-normal{background:var(--mint);} .lv-normal-t{color:var(--mint);}
.lv-warn{background:var(--amber);} .lv-warn-t{color:var(--amber);}
.lv-alert{background:var(--up);} .lv-alert-t{color:var(--up2);}

/* 추세 필터 */
.trow{display:grid; grid-template-columns:88px minmax(0,1fr) 54px 68px; align-items:center; gap:6px; padding:6px 0; border-top:1px solid var(--line2);}
.trow:first-child{border-top:0; padding-top:2px;}
.t-name b{display:block; font-size:12.5px; font-weight:800;}
.t-name span{display:block; font-size:9.5px; color:var(--dim); white-space:nowrap; overflow:hidden; text-overflow:ellipsis; line-height:1.5;}
.t-val{text-align:right; font-size:13px; font-weight:700;}
.t-diff{text-align:right; font-size:11px; font-weight:700;}
.t-badge{font-size:10.5px; font-weight:800; text-align:center; padding:3px 0; border-radius:8px; white-space:nowrap;}
.t-badge i{font-style:normal; font-family:var(--mono); letter-spacing:-.02em; margin-left:3px;}
.tb-up{color:var(--up2); background:rgba(255,90,95,.12); border:1px solid rgba(255,90,95,.32);}
.tb-down{color:var(--down2); background:rgba(78,168,255,.12); border:1px solid rgba(78,168,255,.32);}
.tb-flat{color:var(--amber); background:rgba(255,209,102,.1); border:1px solid rgba(255,209,102,.3);}

/* OCO 4칸 */
.oco-grid{display:grid; grid-template-columns:repeat(2,minmax(0,1fr)); gap:6px;}
.oco-cell{background:var(--glass2); border:1px solid var(--line2); border-radius:14px; padding:8px 9px 7px;}
.oc-l{font-size:10.5px; font-weight:700; color:var(--muted);}
.oc-v{font-size:20px; font-weight:700; margin-top:1px;}
.oc-s{font-size:10px; color:var(--dim); margin-top:1px; white-space:nowrap; overflow:hidden; text-overflow:ellipsis; line-height:1.5;}

/* 시드 계산기 */
.seed-grid{display:grid; grid-template-columns:repeat(2,minmax(0,1fr)); gap:6px; margin-top:8px;}
.s-cell{background:var(--glass2); border:1px solid var(--line2); border-radius:12px; padding:7px 9px 6px;}
.sc-l{font-size:10px; font-weight:700; color:var(--muted);}
.sc-v{font-size:14.5px; font-weight:700; margin-top:1px;}
.sc-s{font-size:10px; color:var(--dim); line-height:1.5;}
.stopline{margin-top:9px;}
.sl-track{position:relative; height:8px; border-radius:5px; background:rgba(255,255,255,.08);}
.sl-fill{position:absolute; left:0; top:0; bottom:0; border-radius:5px; background:linear-gradient(90deg, rgba(255,209,102,.55), rgba(143,233,194,.75));}
.sl-mark{position:absolute; top:-4px; width:3px; height:16px; border-radius:2px; background:#fff; box-shadow:0 0 0 2px rgba(7,20,16,.8);}
.sl-lbl{display:flex; justify-content:space-between; margin-top:4px; font-size:10px; color:var(--dim); gap:8px;}
.sl-lbl b{color:var(--ink2); font-weight:700;}
.sl-track.danger .sl-fill{background:var(--up);}

/* 차트 라벨·기준 카드 */
.cpanel-h{display:flex; align-items:center; gap:6px; margin:2px 2px 4px; min-width:0;}
.cpanel-t{font-size:12.5px; font-weight:800; color:var(--ink); white-space:nowrap;}
.cpanel-time{flex:1 1 auto; min-width:0; font-size:10.5px; color:var(--muted); white-space:nowrap; overflow:hidden; text-overflow:ellipsis;}
.tv-note{font-size:10.5px; color:var(--dim); line-height:1.4; margin:0 2px 2px;}
.ref-row{font-size:11px; color:var(--muted); line-height:1.5; padding:5px 0; border-top:1px solid var(--line2);}
.ref-row:first-child{border-top:0; padding-top:0;}
.ref-row b{color:var(--ink2); font-weight:800; margin-right:4px;}
.rsi-line{display:flex; flex-wrap:wrap; align-items:center; gap:4px; font-size:10.5px; color:var(--dim); margin-top:6px; padding-top:6px; border-top:1px solid var(--line2);}
.rsi-chip{font-family:var(--mono); font-size:10.5px; font-weight:700; color:var(--ink2); background:rgba(255,255,255,.05); border:1px solid var(--line2); border-radius:8px; padding:2px 6px; white-space:nowrap;}

.foot{font-size:10.5px; color:var(--dim); line-height:1.55; padding:8px 4px 0;}
.foot b{color:var(--muted); font-weight:700;}
.err-card{border:1px solid rgba(255,90,95,.4); background:rgba(255,90,95,.08); border-radius:14px; padding:12px; font-size:12px; color:#ffd6d7; line-height:1.5;}

@media (max-width:420px){
.hero-nums{grid-template-columns:repeat(3,minmax(0,1fr));}
.hn-v{font-size:15px;}
.verdict{font-size:26px;}
.mrow{grid-template-columns:46px 64px minmax(0,1fr) 58px;}
.trow{grid-template-columns:78px minmax(0,1fr) 50px 62px;}
.brand h1{font-size:17px;}
}
"""

# ---------- 폰(<768px): 3m·15m 두 차트가 스크롤 없이 한 화면에 ----------
# 차트 iframe은 Streamlit이 정한 px 높이(460)를 그대로 쓰므로, 폰 폭에서는 차트 칸
# (tvpair_3·tvpair_15) 안의 iframe과 그 상자 높이만 CHART_H_MOBILE로 바꿔 끼운다.
# 데스크톱(≥768px)은 460px 그대로다.
CSS += f"""
@media (max-width:767px){{
.st-key-chartcard{{padding:8px 8px 7px !important;}}
.st-key-chartcard [data-testid="stVerticalBlock"]{{gap:.28rem !important;}}
.st-key-chartcard [data-testid="stHorizontalBlock"]{{gap:.28rem !important;}}
.st-key-chartcard .card-h{{margin-bottom:1px;}}
.st-key-chartcard .card-h h2, .st-key-chartcard .card-h > div{{height:auto !important; min-height:0 !important; padding:0 !important; line-height:1.25 !important;}}
.st-key-chartcard [data-testid="stWidgetLabel"]{{display:none !important;}}
.st-key-chartcard [data-testid="stButtonGroup"] button[role="radio"]{{min-height:38px !important;}}
.st-key-chartcard .tv-note{{font-size:9.5px; line-height:1.35;}}
.st-key-tvpair_3, .st-key-tvpair_15{{gap:.1rem !important;}}
.st-key-tvpair_3 .cpanel-h, .st-key-tvpair_15 .cpanel-h{{margin:0 2px 1px;}}
.st-key-tvpair_3 [data-testid="stElementContainer"]:has(> iframe), .st-key-tvpair_15 [data-testid="stElementContainer"]:has(> iframe){{height:{CHART_H_MOBILE}px !important; min-height:{CHART_H_MOBILE}px !important; flex:0 0 {CHART_H_MOBILE}px !important;}}
.st-key-tvpair_3 iframe[title="st.iframe"], .st-key-tvpair_15 iframe[title="st.iframe"]{{height:{CHART_H_MOBILE}px !important; min-height:{CHART_H_MOBILE}px !important;}}
}}
"""


# ---------------------------------------------------------------------------
# 표시 도우미
# ---------------------------------------------------------------------------
def esc(s) -> str:
    return _html.escape("" if s is None else str(s), quote=True)


def fmt(n, d: int = 2) -> str:
    if n is None:
        return "—"
    try:
        return f"{float(n):,.{d}f}"
    except Exception:
        return "—"


def signed(n, d: int = 2) -> str:
    if n is None:
        return "—"
    try:
        v = float(n)
    except Exception:
        return "—"
    return ("+" if v > 0 else "") + f"{v:,.{d}f}"


def man_text(n) -> str:
    """원 → '12.3만 원' 식 짧은 표기."""
    if n is None:
        return "—"
    v = float(n)
    if abs(v) >= 1e6:
        return f"{int(round(v / 1e4)):,d}만 원"
    return f"{v / 1e4:.1f}만 원"


def dir_class(n) -> str:
    try:
        v = float(n)
    except Exception:
        return "muted"
    return "up" if v > 0 else ("down" if v < 0 else "muted")


def score_text(n) -> str:
    if n is None:
        return "—"
    r = round(float(n) * 10) / 10
    return str(int(round(r))) if abs(r - round(r)) < 1e-9 else f"{r:.1f}"


def pts_txt(n) -> str:
    if n is None:
        return "0점"
    v = round(float(n) * 10) / 10
    a = abs(v)
    s = str(int(round(a))) if abs(a - round(a)) < 1e-9 else f"{a:.1f}"
    return ("+" if v > 0 else ("−" if v < 0 else "")) + s + "점"


# ---------------------------------------------------------------------------
# 데이터 캐시 — 거시·일봉 5분(300초), 단기 15초
# ---------------------------------------------------------------------------
@st.cache_data(ttl=300, show_spinner=False)
def cached_slow() -> dict:
    return D.fetch_slow()


@st.cache_data(ttl=REFRESH_SEC, show_spinner=False)
def cached_live(src: str) -> dict:
    return D.fetch_live(src)


def get_payload(balance: float, stopline: float) -> dict:
    slow = cached_slow()
    if not slow.get("ok"):
        return {"ok": False, "errors": list(slow.get("errors") or ["거시·장기 데이터를 불러오지 못했습니다"])}
    live = cached_live(slow.get("src") or "MES=F")
    if not live.get("ok"):
        return {"ok": False, "errors": list(live.get("errors") or ["단기 데이터를 불러오지 못했습니다"])}
    errs = list(slow.get("errors") or []) + list(live.get("errors") or [])
    fx = live.get("fx") if live.get("fx") is not None else slow.get("fx")
    return D.compute_payload(
        live["src"], live["bars15"], live["bars1h"], slow["bars1d"], slow["bars1w"],
        live["bars3"], live["note_3m"], slow["macro"], slow["macro_pct"],
        slow.get("spx_spot"), slow.get("spx_chg"), fx, errs,
        live.get("engine") or slow.get("engine"),
        {"balance": balance, "stopline": stopline},
    )


def current_payload() -> dict:
    bal = float(st.session_state.get("seed_bal", DEFAULT_BALANCE))
    stop = float(st.session_state.get("seed_stop", DEFAULT_STOPLINE))
    return get_payload(bal, stop)


# ---------------------------------------------------------------------------
# TradingView 실시간 차트 (tv.js 위젯)
# ---------------------------------------------------------------------------
TV_OVERRIDES = {
    "paneProperties.background": "#071410",
    "paneProperties.backgroundType": "solid",
    "chartProperties.paneProperties.background": "#071410",
    "paneProperties.vertGridProperties.color": "rgba(255,255,255,0.05)",
    "paneProperties.horzGridProperties.color": "rgba(255,255,255,0.05)",
    "scalesProperties.textColor": "#9fb8ae",
    # 한국식 등락색 — 상승 빨강 · 하락 파랑
    "mainSeriesProperties.candleStyle.upColor": "#ff5a5f",
    "mainSeriesProperties.candleStyle.downColor": "#4ea8ff",
    "mainSeriesProperties.candleStyle.borderUpColor": "#ff5a5f",
    "mainSeriesProperties.candleStyle.borderDownColor": "#4ea8ff",
    "mainSeriesProperties.candleStyle.wickUpColor": "#ff5a5f",
    "mainSeriesProperties.candleStyle.wickDownColor": "#4ea8ff",
}
TV_STUDIES = [
    {"id": "MASimple@tv-basicstudies", "inputs": {"length": 20}},   # MA(20)
    {"id": "BB@tv-basicstudies", "inputs": {"length": 20, "mult": 2}},  # 볼린저 밴드(20, 2)
    {"id": "STD;RSI"},                                                # RSI(14) + 노란 시그널선(RSI SMA)
]
TV_STUDIES_OVERRIDES = {
    "moving average.ma.color": "#ffd166",
    "moving average.ma.linewidth": 2,
    "bollinger bands.upper.color": "#3f7a68",
    "bollinger bands.lower.color": "#3f7a68",
}


def tv_chart_html(symbol: str, interval: str, cid: str, compact: bool = False) -> str:
    """TradingView tv.js 위젯 한 개를 담은 iframe 문서.

    compact=True(3m·15m 동시 보기): 위 봉 툴바·범례·거래량·아래 기간 막대를 접어
    좁은 폰 화면(292px)에서도 캔들 + MA/BB + RSI가 모두 보이게 한다.
    봉은 3분봉·15분봉 고정이라 상단 봉 선택 바가 필요 없고, 범례는 캔들을 가린다.
    compact=False(1h·일봉 단독): 기존처럼 툴바·기간 막대를 둔다.
    """
    widget = {
        "container_id": cid,
        "autosize": True,
        "symbol": symbol,
        "interval": interval,
        "timezone": "Asia/Seoul",
        "theme": "dark",
        "style": "1",
        "locale": "kr",
        "hide_side_toolbar": True,
        "allow_symbol_change": False,
        "hide_top_toolbar": compact,
        "hide_legend": compact,
        "hide_volume": compact,
        "withdateranges": not compact,
        "details": False,
        "enable_publishing": False,
        "toolbar_bg": "#071410",
        "studies": TV_STUDIES,
        "studies_overrides": TV_STUDIES_OVERRIDES,
        "overrides": TV_OVERRIDES,
    }
    return (
        '<!doctype html><html lang="ko"><head><meta charset="utf-8">'
        "<style>html,body{margin:0;padding:0;background:#071410;overflow:hidden}"
        f"#{cid}{{width:100vw;height:100vh}}</style></head><body>"
        f'<div id="{cid}"></div>'
        '<script src="https://s3.tradingview.com/tv.js"></script>'
        f"<script>new TradingView.widget({json.dumps(widget, ensure_ascii=False)});</script>"
        "</body></html>"
    )


# ---------------------------------------------------------------------------
# HTML 렌더러
# ---------------------------------------------------------------------------
def header_html(p: dict, auto: bool = True, just_ts: str | None = None) -> str:
    mode_txt = "⚡ 15초 자동 갱신" if auto else "⏸️ 자동 갱신 홀딩"
    badge = f'<span class="refreshed">✓ 방금 갱신됨 ({esc(just_ts)})</span>' if just_ts else ""
    if not p.get("ok"):
        return (
            '<div class="top"><div class="brand"><h1>S&amp;P500 선물 타점</h1>'
            f'<div class="sub">데이터 없음 — 잠시 뒤 ⟳ 새로고침 · {mode_txt}</div></div>'
            f'<div class="top-r">{badge}<span class="mkt">데이터 없음</span></div></div>'
        )
    s = p["symbol"]
    ms = p["market_status"]
    now_txt = just_ts or datetime.now(KST).strftime("%H:%M:%S")
    mkt_cls = "mkt open" if ms["is_open"] else "mkt"
    return (
        '<div class="top"><div class="brand"><h1>S&amp;P500 선물 타점</h1>'
        f'<div class="sub">{esc(s["name"])}({esc(s["code"])}) · {esc(p["as_of_label"])} 기준 · '
        f'{mode_txt} · 화면 갱신 {now_txt} KST</div></div>'
        f'<div class="top-r">{badge}<span class="{mkt_cls}">{esc(ms["label"])}</span></div></div>'
    )


def hero_html(p: dict) -> str:
    if not p.get("ok"):
        msg = " · ".join(str(e) for e in (p.get("errors") or ["데이터를 불러오지 못했습니다."]))
        return (
            '<section class="card hero" id="hero-card"><div class="err-card"><b>시세를 불러오지 못했습니다.</b><br>'
            f'{esc(msg)}<br><span style="opacity:.8">잠시 뒤 ⟳ 새로고침을 눌러 주세요.</span></div></section>'
        )
    h = p["hero"]
    tone = TONE.get(h["verdict_key"], "var(--ink)")
    g = max(0.0, min(100.0, float(h["score"] or 0)))
    bands = "".join(
        f'<span class="sg-b{" on" if b["key"] == h["verdict_key"] else ""}">{esc(b["range"])} {esc(b["label"])}</span>'
        for b in h["score_bands"]
    )
    reasons = "".join(
        f'<span class="rsn {esc(r.get("tone") or "flat")}">{esc(r["label"])}<b>{esc(r["value"])}</b>'
        + (f'<i>{esc(pts_txt(r.get("pts")))}</i>' if r.get("pts") is not None else "")
        + "</span>"
        for r in h["reasons"]
    )
    chg = h["price_chg_pct"] or 0
    chg_txt = ("▲ +" if chg > 0 else ("▼ " if chg < 0 else "– ")) + f"{abs(chg):.2f}%"
    stop20 = h.get("stop20")
    stop_cls = "down" if (stop20 is not None and h["price"] >= stop20) else "up"
    stop_sub = "1h MA20 " + signed(h.get("stop20_gap_p"), 1).replace("-", "−") + "p"
    basis = (
        f"기본 50점 · 추세 {pts_txt(h['score_trend'])} · 거시 {pts_txt(h['score_macro'])} = "
        f"{score_text(h['score'])} / 100점 · {esc(p['as_of_date'])} 마감"
    )
    return (
        '<section class="card hero" id="hero-card" aria-label="지금 결론">'
        '<div class="hero-top"><div style="min-width:0">'
        '<div class="eyebrow">지금 결론 · 100점 만점 방향 판정</div>'
        f'<div class="verdict v-{esc(h["verdict_key"])}"><span class="em">{esc(h["emoji"])}</span>'
        f'<span>{esc(h["verdict"])}</span></div></div>'
        '<div class="score-box" title="100점 만점 방향 점수">'
        f'<div class="score-v"><span style="color:{tone}">{score_text(h["score"])}</span>'
        '<span class="score-max">/ 100점</span></div>'
        f'<div class="score-l">{esc(h["score_band"])}</div></div></div>'
        '<div class="score-gauge" role="img" aria-label="100점 만점 방향 점수 막대">'
        f'<div class="sg-track"><b class="sg-mark" style="left:{g:.1f}%"></b></div>'
        '<div class="sg-ticks mono"><span>0</span><span>20</span><span>40</span><span>60</span><span>80</span><span>100</span></div>'
        f'<div class="sg-bands">{bands}</div></div>'
        f'<div class="action">{esc(h["action"])}</div>'
        f'<div class="warn-line"><span class="warn-pill">⚠ 물타기 금지</span><span>{esc(h["warning"])}</span></div>'
        '<div class="hero-nums">'
        f'<div class="hnum"><div class="hn-l">현재가</div><div class="hn-v mono {dir_class(chg)}">{fmt(h["price"], 2)}</div>'
        f'<div class="hn-s mono {dir_class(chg)}" title="전일 종가 대비">{chg_txt}</div></div>'
        f'<div class="hnum"><div class="hn-l">20선 손절가</div><div class="hn-v mono {stop_cls}">{fmt(stop20, 2)}</div>'
        f'<div class="hn-s mono" title="1h 20선(MA20) 손절 기준선">{stop_sub}</div></div>'
        f'<div class="hnum"><div class="hn-l">1:2 OCO 익절가</div><div class="hn-v mono up">{fmt(h["tp_oco"], 2)}</div>'
        f'<div class="hn-s mono up" title="1:2 OCO 2차 익절가">+{float(h["tp_p"]):.0f}p · {float(h["sl_p"]):.0f}p×2</div></div>'
        "</div>"
        f'<div class="reasons">{reasons}</div>'
        f'<div class="hero-foot"><span>{esc(p["market_status"]["detail"])}</span><span>{esc(basis)}</span></div>'
        "</section>"
    )


def macro_html(p: dict) -> str:
    rows = []
    for m in p.get("macro") or []:
        chg = m["change_pct"]
        chg_txt = ("▲ " if chg > 0 else ("▼ " if chg < 0 else "– ")) + f"{abs(chg):.2f}%"
        val_txt = fmt(m["value"], 2) + ("%" if m["unit"] == "pct" else "")
        pct = max(0.0, min(100.0, m["pct"]))
        pts = m.get("pts", 0.0)
        rows.append(
            '<div class="mrow">'
            f'<div class="m-name"><b>{esc(m["name"])}</b><span>{esc(m["note"])}</span></div>'
            f'<div class="m-val"><b class="mono">{val_txt}</b><span class="mono {dir_class(chg)}">{chg_txt}</span></div>'
            f'<div class="bar" role="img" aria-label="1년 백분위 {pct:.0f}%"><i class="lv-{esc(m["level"])}" style="width:{pct:.1f}%"></i>'
            '<u style="left:80%"></u></div>'
            f'<div class="m-pct"><b class="mono lv-{esc(m["level"])}-t">{pct:.0f}%</b>'
            f'<span class="lv-{esc(m["level"])}-t">{esc(m["tag"])}</span>'
            f'<em class="m-pts mono {dir_class(pts)}">{esc(pts_txt(pts))}</em></div></div>'
        )
    body = "".join(rows) or '<div class="card-f">거시 데이터를 불러오지 못했습니다.</div>'
    return (
        '<section class="card" id="macro-card" aria-label="거시 방어 프레임">'
        '<div class="card-h"><h2>거시 방어 프레임</h2><span class="chip">지난 1년 백분위</span></div>'
        f"{body}"
        '<div class="card-f">막대 끝 흰 선 = 80%p 경계 · ≥80%p면 감점(VIX는 ≤20%p가 안정 +5)</div>'
        "</section>"
    )


def trend_html(p: dict) -> str:
    t = p.get("trend") or {}
    rows = []
    for it in t.get("items") or []:
        if it["key"] == "ma20h":
            diff_txt = signed(it.get("diff_p"), 1) + "p"
            diff_cls = dir_class(it.get("diff_p"))
            if it.get("gate") == "LONG_ONLY":
                badge, bcls = "매수만", "tb-up"
            elif it.get("gate") == "SHORT_ONLY":
                badge, bcls = "매도만", "tb-down"
            else:
                badge, bcls = "관망", "tb-flat"
        else:
            diff_txt = signed(it.get("diff_pct"), 2) + "%"
            diff_cls = dir_class(it.get("diff_pct"))
            badge, bcls = ("위", "tb-up") if it.get("above") else ("아래", "tb-down")
        pts = it.get("pts")
        rows.append(
            f'<div class="trow" title="{esc(it["name"])} {esc(pts_txt(pts))} (100점 만점 기준)">'
            f'<div class="t-name"><b>{esc(it["name"])}</b><span>{esc(it.get("note") or "")}</span></div>'
            f'<div class="t-val mono">{fmt(it.get("value"), 2)}</div>'
            f'<div class="t-diff mono {diff_cls}">{diff_txt}</div>'
            f'<div class="t-badge {bcls}">{badge}' + (f"<i>{esc(pts_txt(pts).replace('점', ''))}</i>" if pts is not None else "") + "</div>"
            "</div>"
        )
    al = t.get("alignment") or {}
    chip_cls = "chip" + (" up" if al.get("tone") == "up" else (" down" if al.get("tone") == "down" else ""))
    spot = ""
    if t.get("spx_spot") is not None:
        spot = "S&P500 현물 " + fmt(t["spx_spot"], 2)
        if t.get("spx_chg_pct") is not None:
            spot += f" ({signed(t['spx_chg_pct'], 2)}%)"
    foot = (al.get("detail") or "") + ((" · " + spot) if spot else "")
    return (
        '<section class="card" id="trend-card" aria-label="S&P500 추세 필터">'
        f'<div class="card-h"><h2>S&amp;P500 추세 필터</h2><span class="{chip_cls}">{esc(al.get("label") or "—")}</span></div>'
        + "".join(rows)
        + f'<div class="card-f">{esc(foot)}</div></section>'
    )


def oco_html(p: dict) -> str:
    o = p.get("oco") or {}
    sgn = -1 if o.get("side") == "SHORT" else 1
    atr14 = float(o.get("atr14") or 0)
    atr_used = float(o.get("atr_used") or 0)
    sl_p = float(o.get("sl_p") or 0)
    tp_p = float(o.get("tp_p") or 0)
    return (
        '<section class="card" id="oco-card" aria-label="가격 안전장치 1:2 OCO">'
        f'<div class="card-h"><h2>가격 안전장치 · 1:2 OCO</h2><span class="chip">15m ATR {atr14:.1f}p → {atr_used:.1f}p 적용</span></div>'
        '<div class="oco-grid">'
        '<div class="oco-cell"><div class="oc-l">진입 기준가</div>'
        f'<div class="oc-v mono">{fmt(o.get("entry"), 2)}</div>'
        f'<div class="oc-s">현재가 · {esc(o.get("side_label") or "")}</div></div>'
        '<div class="oco-cell"><div class="oc-l">손절가</div>'
        f'<div class="oc-v mono {"down" if sgn > 0 else "up"}">{fmt(o.get("stop"), 2)}</div>'
        f'<div class="oc-s mono">{"−" if sgn > 0 else "+"}{sl_p:.1f}p · 20선 {fmt(o.get("stop20"), 2)}</div></div>'
        '<div class="oco-cell"><div class="oc-l">1차 익절 1:1</div>'
        f'<div class="oc-v mono {"up" if sgn > 0 else "down"}">{fmt(o.get("tp1"), 2)}</div>'
        f'<div class="oc-s mono">{"+" if sgn > 0 else "−"}{sl_p:.1f}p (1:1)</div></div>'
        '<div class="oco-cell"><div class="oc-l">2차 익절 1:2</div>'
        f'<div class="oc-v mono {"up" if sgn > 0 else "down"}">{fmt(o.get("tp2"), 2)}</div>'
        f'<div class="oc-s mono">{"+" if sgn > 0 else "−"}{tp_p:.1f}p (1:2)</div></div>'
        "</div>"
        '<div class="card-f">손절 = 15m ATR(14) 1배(10~14p 제한) · 익절 2배 · 본전 이동 없음 · '
        f'20선({fmt(o.get("stop20"), 2)}) 이탈 시 추세 무효</div></section>'
    )


def seed_head_html(p: dict) -> str:
    return (
        '<div class="card-h"><h2>시드·포지션 계산기</h2><span class="chip">1계약 고정</span></div>'
        '<div class="tv-note">예시 기본값입니다 — 아래에 본인 시드·중단선을 넣으면 이 화면에서 바로 다시 계산합니다. '
        '(1회 손실 2% · 일 3% · 월 −10% 기준)</div>'
    )


def seed_body_html(p: dict) -> str:
    s = p.get("seed") or {}
    bal = float(s.get("balance") or 0)
    stopline = float(s.get("stopline") or 0)
    room = bal - stopline
    r1 = bal * float(s.get("risk_pct") or 0.02)
    day = bal * float(s.get("day_pct") or 0.03)
    mon = bal * float(s.get("month_pct") or 0.10)
    room_cls = "down" if room <= 0 else ("amber" if room < 500000 else "")
    room_s = "중단선 도달 — 거래 중단" if room <= 0 else man_text(room) + " 남음"
    span = max(1.0, bal - stopline) if bal > stopline else max(1.0, abs(bal - stopline))
    pct = max(0.0, min(100.0, (bal - stopline) / span * 100.0)) if bal > stopline else 0.0
    danger = " danger" if bal <= stopline else ""
    right = ("잔고 " + man_text(bal) + " · 중단선 도달") if bal <= stopline else ("잔고 " + man_text(bal) + " · 여유 " + man_text(room))
    risk1c = float(s.get("one_contract_risk") or 0)
    pct_of_bal = (risk1c / bal * 100.0) if bal > 0 else 0.0
    max_c = int(r1 // risk1c) if risk1c > 0 else 0
    fx = float(s.get("fx") or 0)
    sl_p = float(s.get("sl_p") or 10)
    usd_pp = float(s.get("usd_per_point") or 5)
    return (
        '<div class="seed-grid">'
        f'<div class="s-cell"><div class="sc-l">1회 최대 손실 · 2%</div><div class="sc-v mono">{fmt(round(r1), 0)}원</div><div class="sc-s">{man_text(r1)}</div></div>'
        f'<div class="s-cell"><div class="sc-l">일 최대 손실 · 3%</div><div class="sc-v mono">{fmt(round(day), 0)}원</div><div class="sc-s">{man_text(day)}</div></div>'
        f'<div class="s-cell"><div class="sc-l">월 최대 손실 · −10%</div><div class="sc-v mono">{fmt(round(mon), 0)}원</div><div class="sc-s">{man_text(mon)}</div></div>'
        f'<div class="s-cell"><div class="sc-l">영구 중단선 여유</div><div class="sc-v mono {room_cls}">{"−" if room < 0 else ""}{fmt(abs(round(room)), 0)}원</div><div class="sc-s">{esc(room_s)}</div></div>'
        "</div>"
        '<div class="stopline">'
        f'<div class="sl-track{danger}"><div class="sl-fill" style="width:{pct:.1f}%"></div><div class="sl-mark" style="left:calc({pct:.1f}% - 1.5px)"></div></div>'
        f'<div class="sl-lbl"><span>영구 중단선 <b>{man_text(stopline)}</b></span><span>{esc(right)}</span></div></div>'
        '<div class="card-f">'
        f'MES 1계약 = ${usd_pp:.0f}/p → OCO 손절 {sl_p:.0f}p × ${usd_pp:.0f} × {fmt(fx, 0)}원 = '
        f'<b class="mono" style="color:var(--ink2)">{fmt(risk1c, 0)}원</b> ({pct_of_bal:.2f}%) · '
        f'2% 한도 내 <b class="mono" style="color:var(--ink2)">{max_c}계약</b> 가능 → 1단계 <b style="color:var(--mint)">1계약 고정</b></div>'
    )


def ref_html(p: dict) -> str:
    ticker = (p.get("symbol") or {}).get("ticker", "MES=F")
    engine = p.get("engine", "yahoo-http")
    rsi = p.get("rsi") or {}
    chips = "".join(
        f'<span class="rsi-chip">{k} {rsi[k]:.1f}</span>' for k in ("3m", "15m", "1h", "1d") if rsi.get(k) is not None
    )
    rsi_line = ('<div class="rsi-line"><span>RSI(14) 현재값(Yahoo)</span>' + chips + "</div>") if chips else ""
    return (
        '<section class="card" id="ref-card" aria-label="판정 기준과 데이터">'
        '<div class="card-h"><h2>판정 기준 · 데이터</h2><span class="chip">참고용</span></div>'
        '<div class="ref-row"><b>100점 만점</b>기본 50점 + 추세 4항목(주봉 20주선 · 일봉 50/200일선 · 1h 20선 ±5p, 각 ±10점) '
        "+ 거시 방어(VIX ≤20%p +5 · 60~80%p −5 · ≥80%p −10, SKEW·MOVE ≥80%p 각 −2.5, DXY·미10년물 ≥80%p 각 −5) → 0~100 클램프</div>"
        '<div class="ref-row"><b>5구간</b>80↑ 무조건 롱 · 60~79 롱 위주 · 41~59 관망 · 21~40 숏 위주 · 20↓ 무조건 숏</div>'
        '<div class="ref-row"><b>OCO</b>손절 = 15m ATR(14) 1배(10~14p 제한) · 1차 익절 1:1 · 2차 익절 1:2 · 본전 이동 없음</div>'
        f'<div class="ref-row"><b>데이터</b>Yahoo Finance {esc(ticker)} · 엔진 {esc(engine)} · 거시·일봉 5분 캐시 · 단기 15초 캐시</div>'
        '<div class="ref-row"><b>차트</b>TradingView 실시간 위젯 — 기본 OANDA:SPX500USD(24시간 지수, 지연 0초) · '
        "CME_MINI:MES1!(선물, 무료 위젯 10분 지연)</div>"
        f"{rsi_line}</section>"
    )


def foot_html(p: dict, auto: bool = True) -> str:
    if not p.get("ok"):
        return ""
    errs = p.get("errors") or []
    err_note = (" · 일부 누락: " + " / ".join(str(e) for e in errs)) if errs else ""
    auto_txt = "상단 15초 자동 갱신" if auto else "상단 자동 갱신 홀딩"
    return (
        '<footer class="foot">'
        f'<b>데이터 기준</b> {esc(p.get("as_of_label") or "—")} ({esc(p.get("as_of_date") or "")} 마감 · 15분봉 마지막 봉 종료 기준) · '
        f'출처 Yahoo Finance ({esc((p.get("symbol") or {}).get("ticker", "MES=F"))}) · 거시·일봉 5분 캐시 · '
        + auto_txt + "(⟳ 전체 새로고침 · ⚡/⏸️ 전환)" + esc(err_note)
        + "<br>본 화면은 참고용이며 투자 판단과 책임은 본인에게 있습니다."
        + "</footer>"
    )


# ---------------------------------------------------------------------------
# 조각(fragment) — 15초 자동 갱신. 차트 iframe은 여기 밖에 있어 리로드되지 않는다.
#
# @st.fragment(run_every=...)의 인자는 런타임에 바뀌지 않으므로, 전체 렌더링은
# _render_top() / _render_info() 일반 함수로 두고 자동/홀딩 두 쌍의 조각으로 나눠 부른다.
# ⚡ 15초 자동 = run_every=15 · ⏸️ 홀딩 = run_every=None (자동 갱신 완전 정지).
# ---------------------------------------------------------------------------
def _render_top(auto: bool) -> None:
    # ⟳ 새로고침 직후의 전체 rerun에서만 1회 — 토스트 + 헤더 초록 배지
    just_ts = st.session_state.pop("just_refreshed_at", None)
    if just_ts:
        st.toast(f"전체 시세·판정 갱신 완료 ({just_ts} KST)", icon="✅")
    p = current_payload()
    c1, c2 = st.columns([4.3, 2.1], vertical_alignment="center")
    with c1:
        st.markdown(clean_html(header_html(p, auto=auto, just_ts=just_ts)), unsafe_allow_html=True)
    with c2:
        with st.container(horizontal=True, vertical_alignment="center", gap="small", key="topctrl"):
            if st.button("⟳ 새로고침", key="btn_refresh", width="stretch",
                         help="위·아래 전체(시세·판정·지표)를 지금 바로 새로 받아옵니다"):
                st.cache_data.clear()
                st.session_state["just_refreshed_at"] = datetime.now(KST).strftime("%H:%M:%S")
                st.rerun()  # 전체 rerun — top·info 조각 모두 즉시 갱신
            auto_now = st.segmented_control(
                "자동 갱신", [True, False], key="auto_refresh",
                format_func=lambda v: "⚡ 15초 자동" if v else "⏸️ 홀딩",
                selection_mode="single", required=True, width="stretch",
                label_visibility="collapsed",
                help="⚡ 15초 자동 = 15초마다 위·아래 갱신 · ⏸️ 홀딩 = 자동 갱신 정지",
            )
    if auto_now is not None and bool(auto_now) != bool(auto):
        # 토글을 누르면 조각 종류가 바뀌어야 하므로 앱 전체를 다시 그린다
        st.rerun()
    st.markdown(clean_html(hero_html(p)), unsafe_allow_html=True)


@st.fragment(run_every=REFRESH_SEC)
def top_fragment_auto() -> None:
    _render_top(True)


@st.fragment(run_every=None)
def top_fragment_hold() -> None:
    _render_top(False)


@st.fragment(run_every=REFRESH_SEC)
def info_fragment_auto() -> None:
    _render_info(True)


@st.fragment(run_every=None)
def info_fragment_hold() -> None:
    _render_info(False)


def _render_info(auto: bool) -> None:
    p = current_payload()

    c1, c2, c3 = st.columns(3)
    with c1:
        st.markdown(clean_html(macro_html(p)), unsafe_allow_html=True)
    with c2:
        st.markdown(clean_html(trend_html(p)), unsafe_allow_html=True)
    with c3:
        st.markdown(clean_html(oco_html(p)), unsafe_allow_html=True)

    c4, c5 = st.columns([1.6, 1.0])
    with c4:
        with st.container(key="seedcard"):
            st.markdown(clean_html(seed_head_html(p)), unsafe_allow_html=True)
            i1, i2 = st.columns(2)
            with i1:
                st.number_input("시드(잔고) · 원", min_value=100_000, max_value=1_000_000_000,
                                step=100_000, format="%d", key="seed_bal",
                                help="예시 기본값 6,000,000원 — 자유롭게 수정하세요")
            with i2:
                st.number_input("영구 중단선 · 원", min_value=0, max_value=1_000_000_000,
                                step=100_000, format="%d", key="seed_stop",
                                help="예시 기본값 2,000,000원 — 이 아래로 내려가면 거래 중단")
            st.markdown(clean_html(seed_body_html(p)), unsafe_allow_html=True)
            st.button("기본값으로", key="seed_reset", on_click=_reset_seed)
    with c5:
        st.markdown(clean_html(ref_html(p)), unsafe_allow_html=True)

    st.markdown(clean_html(foot_html(p, auto=auto)), unsafe_allow_html=True)


def _reset_seed() -> None:
    st.session_state["seed_bal"] = DEFAULT_BALANCE
    st.session_state["seed_stop"] = DEFAULT_STOPLINE


# ---------------------------------------------------------------------------
# 실시간 TradingView 차트 (fragment 밖 — 15초 자동 갱신 때 리로드되지 않는다)
# ---------------------------------------------------------------------------
def chart_section() -> None:
    with st.container(key="chartcard"):
        st.markdown(
            clean_html('<div class="card-h"><h2>실시간 TradingView 차트</h2>'
                       '<span class="chip">MA(20) · 볼린저(20,2) · RSI(14)</span></div>'),
            unsafe_allow_html=True,
        )
        c1, c2 = st.columns([1.45, 1.0], vertical_alignment="bottom")
        with c1:
            sym = st.segmented_control(
                "심볼", list(SYMBOLS.keys()), default=DEFAULT_SYMBOL,
                format_func=lambda k: SYMBOLS[k]["label"], key="tv_symbol",
                selection_mode="single", required=True,
            )
        with c2:
            tf = st.segmented_control(
                "봉 전환", list(TF_OPTS.keys()), default=DEFAULT_TF,
                format_func=lambda k: TF_OPTS[k], key="tv_tf",
                selection_mode="single", required=True,
            )
        sym = sym or DEFAULT_SYMBOL
        tf = tf or DEFAULT_TF
        st.markdown(clean_html(f'<div class="tv-note">{esc(SYMBOLS[sym]["note"])}</div>'), unsafe_allow_html=True)

        intervals = TF_INTERVAL[tf]
        if len(intervals) == 2:
            a, b = st.columns(2)
            for col, iv, cid in ((a, intervals[0], "tv_3m"), (b, intervals[1], "tv_15m")):
                with col:
                    # 칸 키(tvpair_3·tvpair_15) — 폰 폭 미디어쿼리가 이 칸의 iframe 높이만 바꾼다
                    with st.container(key=f"tvpair_{iv}"):
                        st.markdown(
                            clean_html(f'<div class="cpanel-h"><b class="cpanel-t">{TF_TITLE[iv]}</b>'
                                       f'<span class="cpanel-time">TradingView 실시간 · {esc(sym)} · MA(20) · 볼린저(20,2) · RSI(14)</span></div>'),
                            unsafe_allow_html=True,
                        )
                        st.iframe(tv_chart_html(sym, iv, cid, compact=True), width="stretch", height=CHART_H)
        else:
            iv = intervals[0]
            st.markdown(
                clean_html(f'<div class="cpanel-h"><b class="cpanel-t">{TF_TITLE[iv]}</b>'
                           f'<span class="cpanel-time">TradingView 실시간 · {esc(sym)} · MA(20) · 볼린저(20,2) · RSI(14)</span></div>'),
                unsafe_allow_html=True,
            )
            st.iframe(tv_chart_html(sym, iv, "tv_solo"), width="stretch", height=CHART_H_SOLO)


# ---------------------------------------------------------------------------
def main() -> None:
    st.set_page_config(
        page_title="S&P500 선물 타점",
        page_icon="🎯",
        layout="wide",
        initial_sidebar_state="collapsed",
    )
    st.markdown(f"<style>{CSS}</style>", unsafe_allow_html=True)

    if "seed_bal" not in st.session_state:
        st.session_state["seed_bal"] = DEFAULT_BALANCE
    if "seed_stop" not in st.session_state:
        st.session_state["seed_stop"] = DEFAULT_STOPLINE
    st.session_state.setdefault("auto_refresh", True)   # ⚡ 15초 자동(True) / ⏸️ 홀딩(False)

    auto = bool(st.session_state.get("auto_refresh", True))
    if auto:
        top_fragment_auto()
    else:
        top_fragment_hold()
    chart_section()
    if auto:
        info_fragment_auto()
    else:
        info_fragment_hold()


main()
