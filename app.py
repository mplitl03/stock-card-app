"""종목 분석(결론 카드 + 종목 종합) · 추세 차트 · 눌림목 반등 검색기 · 마이크로 선물 양방향 · 시장 지도 - Streamlit 모바일 앱.

실행: streamlit run app.py

탭 1(📊 종목 분석): 종목명·티커를 한 번 넣으면
    · 종목 헤더 카드(거래소·섹터·현재가·52주 범위)
    · 결론 카드 PNG + 참고 뉴스
    · 알약형 세부 메뉴 5개 — 🧭 개요·점수 / 💎 밸류에이션 / 🎯 목표주가 / 📊 수급·공시 / 📑 실적
    (개요·점수·밸류에이션·목표주가는 company_dashboard 담당)
탭 2(📈 추세 차트): 롱/숏 판정 + 심플 차트.
    기본은 캔들 + 20선(굵은 라임) + 볼린저 상·하단만, 아래 칸 MACD는 막대 위주,
    맨 아래 칸은 RSI(14) + 시그널선 + 골든/데드크로스 화살표(15분봉 지원).
    이평 5·60·120과 일목 전환선(9)·기준선(26)은 '상세 선 켜기'로만 나온다.
    4기준(20선·60선·일목·MACD)을 세어 📈 롱 우위 / 📉 숏 우위 / ⚖ 중립을 판정하고
    주봉·일봉을 나란히 보여 준다. 알약은 주요 지수 6개(코스피·코스닥·코스피200·
    나스닥100·S&P500·다우)만, 개별 종목은 검색창에 이름·티커로(trend_chart 담당).
탭 3(🎯 눌림목 반등 검색기): 강한 종목 / 눌린 자리 / 반등 확인 세 조건으로
                       국내·미국·ETF·지수·선물 풀을 지금 훑어 후보를 찾고,
                       거래량 동반·200일선 위·손익비 배지와 선택형 필터를 함께 본다.
                       각 후보의 📊 상세 분석을 누르면 탭 1과 같은 전체 분석
                       (헤더·52주 게이지·결론 카드·뉴스·알약 5개)이 그 자리에 펼쳐진다.
탭 4(⚖️ 마이크로 선물 양방향): 맨 위에 주요 거시 지표 발표 전후 30분 '진입 금지' 배지와
                       MES 작전판(전일·야간 고저 + ATR OCO 폭), 트레이딩뷰 실시간 차트(CFD·20/60 이평선+RSI · 제목 오른쪽 작은 🔄로 배지·차트만 다시)와 그 위의 20일선 괴리율·RSI 배지(1분마다 저절로 다시 계산 · 미국 본장엔 현물 지수, 장외엔 선물로 자동 전환),
                       MNQ·MES·MYM의 명목가치·변동성·일중폭
                       기준 계약 비율, 스프레드(NQ/YM·ES/YM·ES/NQ) 60거래일 차트·괴리율·RSI와 자리 판정을 본다.
탭 5(🗺️ 시장 지도): 주요 지수 스트립, 섹터·주도주 히트맵, 섹터 RS(상대강도) 지도,
                       지금 강한 주도 섹터와 대표주 요약을 한 화면에 모은다(market_map).
"""

from __future__ import annotations

import json
import time
import traceback
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime

import streamlit as st
import streamlit.components.v1 as components

from card_generator import generate_card, pick_quote_news, suggest_filename
import company_dashboard as cd
from company_dashboard import (
    CD_CACHE_SECONDS,
    CD_CSS,
    VIEWS as COMPANY_VIEWS,
    DashboardError as CompanyError,
    build_snapshot as build_company_snapshot,
)
from data_fetcher import (
    DataError,
    clear_cache as clear_fetch_cache,
    fetch_index_daily,
    get_stock,
    search_suggestions,
)
from html_util import clean_html
from refresh_util import clear_caches, kst_hm, kst_stamp
from dept_meeting import clear_cache as clear_dept_cache, render_dept_meeting_tab
from futures_pair import (
    PAIR_BADGE_CACHE_SECONDS,
    PLAYBOOK_CACHE_SECONDS,
    SESSION_NOTE,
    SPREAD_NOTE,
    compute_mes_playbook,
    compute_pair_badges,
    compute_pair_intraday_badges,
    compute_pair_snapshot,
    event_status,
)
from market_map import (
    QUADRANTS,
    MarketMapError,
    build_heatmap_figure,
    build_rs_map_figure,
    collect_market,
    index_rows,
    leader_cards,
    market_labels,
    metric_labels,
)
from screener import (
    CHANGE_PCT_MAX,
    CHANGE_PCT_MIN,
    CONDITION_HELP,
    CORE_EMPTY_MESSAGE,
    CORE_RR_MIN,
    CORE_TITLE,
    DISCLAIMER,
    POOLS,
    VOL_RATIO_MIN,
    core_candidates,
    get_pool,
    pool_labels,
    screen,
)
from supply_dart import (
    DISC_LIMIT,
    SD_CACHE_SECONDS,
    SUPPLY_SHORT,
    SUPPLY_MID,
    build_finance_figure,
    build_supply_figure,
    collect_dart,
    collect_overseas,
    fetch_supply,
    finance_table_html,
    format_shares,
)
from trend_chart import (
    DISPLAY_BARS,
    INTRADAY_TF,
    SEARCH_PLACEHOLDER,
    SYMBOL_NAMES,
    TIMEFRAMES,
    TrendChartError,
    TrendSymbol,
    build_trend_figure,
    contrast_line,
    find_symbol,
    intraday_name,
    judge_trend,
    legend_items,
    load_bars,
    load_intraday_bars,
    load_timeframes,
    pair_strength_labels,
    pick_timeframe,
    resolve_trend_symbol,
    scan_long_short,
    summarize,
    to_weekly,
)

st.set_page_config(
    page_title="종목 결론 카드",
    page_icon="📈",
    layout="centered",
    initial_sidebar_state="collapsed",
)


def md(html: str) -> None:
    """HTML 조각 전용 st.markdown — 코드 블록 오인을 막고 렌더링한다.

    Markdown 파서는 줄 앞 공백이 4칸 이상인 줄을 들여쓴 코드 블록으로 읽어
    HTML 태그를 글자 그대로 보여 준다(2026-11-29 cd-range 블록 사고).
    그래서 HTML은 반드시 이 함수를 거쳐 들여쓰기를 정리한 뒤 넘긴다.
    """
    st.markdown(clean_html(html), unsafe_allow_html=True)


EXAMPLES = ["삼성전자", "NVDA", "AAPL", "현대차", "S&P 500", "나스닥"]
SCREEN_CACHE_SECONDS = 300   # 검색 결과를 이 시간 동안 재사용(같은 풀 반복 클릭 시 즉시)
PAIR_CACHE_SECONDS = 300     # 마이크로 선물 페어 계산도 5분 재사용

# ---- 차트 위 괴리율·RSI 배지의 자동 갱신 ----
BADGE_REFRESH_SECONDS = 60   # 배지 블록만 다시 계산하는 주기(fragment run_every)
BADGE_CACHE_SECONDS = 55     # 배지 요약 캐시 — 갱신 주기보다 짧아 매번 새 값이 나온다

# ---- 트레이딩뷰 실시간 차트 위젯 ----
TV_EMBED_SRC = "https://s3.tradingview.com/external-embedding/embed-widget-advanced-chart.js"
TV_HEIGHT = 460              # 모바일 사파리에서 스크롤·차트 조작이 편한 높이
TV_DEFAULT = "나스닥100 ↔ 다우 (MNQ)"
# 무료 위젯에서 주중 24시간 실시간으로 도는 Capital.com CFD 심볼만 쓴다.
# (비율 심볼 US100/US30은 위젯에서 분봉이 무시되고 일봉으로 떨어져 따로 표시한다)
TV_CHARTS: dict[str, dict[str, str]] = {
    "나스닥100 ↔ 다우 (MNQ)": {"symbol": "CAPITALCOM:US100", "compare": "CAPITALCOM:US30", "label": "NAS100", "pair": "NQ/YM"},
    "S&P500 ↔ 다우 (MES)": {"symbol": "CAPITALCOM:US500", "compare": "CAPITALCOM:US30", "label": "SPX500", "pair": "ES/YM"},
    "S&P500 ↔ 나스닥100 (ES/NQ)": {"symbol": "CAPITALCOM:US500", "compare": "CAPITALCOM:US100", "label": "SPX500", "pair": "ES/NQ"},
    "다우 단독 (MYM)": {"symbol": "CAPITALCOM:US30", "compare": "", "label": "US30", "pair": ""},
    "나스닥100 단독": {"symbol": "CAPITALCOM:US100", "compare": "", "label": "NAS100", "pair": "NQ/YM"},
    "S&P500 단독": {"symbol": "CAPITALCOM:US500", "compare": "", "label": "SPX500", "pair": "ES/YM"},
    "비율 NAS100/US30 (일봉)": {"symbol": "CAPITALCOM:US100/CAPITALCOM:US30", "compare": "", "label": "NAS100/US30", "pair": "NQ/YM"},
    "비율 SPX500/US30 (일봉)": {"symbol": "CAPITALCOM:US500/CAPITALCOM:US30", "compare": "", "label": "SPX500/US30", "pair": "ES/YM"},
    "비율 SPX500/NAS100 (일봉)": {"symbol": "CAPITALCOM:US500/CAPITALCOM:US100", "compare": "", "label": "SPX500/NAS100", "pair": "ES/NQ"},
}

# ---- 실시간 차트 제목 옆 작은 새로고침 ----
CHART_REFRESH_KEY = "fp_chart_refresh"      # 버튼 위젯 키(좁은 칸에서도 제목과 한 줄)
CHART_RELOAD_KEY = "fp_chart_reload"        # 누를 때마다 +1 → 위젯 HTML이 바뀌어 다시 로드
CHART_REFRESH_HELP = ("괴리율·RSI 배지와 실시간 차트를 지금 값으로 다시 불러옵니다. "
                      "아래에 계산해 둔 계약 비율·스프레드 결과는 그대로 둡니다.")
CHART_LEGEND_BTN_KEY = "fp_chart_legend_btn"   # 🏷️ 버튼 위젯 키
CHART_LEGEND_KEY = "fp_chart_legend"           # 범례 켜짐 상태(버튼 키와 따로 둔다)
CHART_LEGEND_HELP = ("차트 왼쪽 위에 지표 이름과 지금 값(MA 20 · MA 60 · RSI)을 켜고 끕니다. "
                     "트레이딩뷰가 두 이평선 색을 모두 같은 파란색으로 고정해 두어 색만으로는 "
                     "구분이 안 되니, 어느 선이 어느 것인지 확인할 때만 켜 보세요(켜면 캔들 위쪽을 가립니다).")

# --------------------------------------------------------------------------
# 🧩 4분할(태블릿 가로) 모드 — 주소 끝에 ?view=quad 로 연다
# --------------------------------------------------------------------------
# 왼쪽 두 칸은 실시간 차트(트레이딩뷰 + 괴리율·RSI 배지)를 그때그때 고르고, 봉 주기도 칸마다
# 따로 고른다(2026-12-11 — 같은 종목을 위 15분봉·아래 3분봉으로 같이 보도록).
QUAD_VIEW_VALUE = "quad"
QUAD_LIVE_TOP_KEY = "quad_live_top"      # 왼쪽 위 실시간 차트 선택 키
QUAD_LIVE_BOTTOM_KEY = "quad_live_bottom"  # 왼쪽 아래 실시간 차트 선택 키
QUAD_LIVE_TOP_DEFAULT = "S&P500 ↔ 나스닥100 (ES/NQ)"   # 왼쪽 위 기본
QUAD_LIVE_BOTTOM_DEFAULT = "S&P500 단독"               # 왼쪽 아래 기본
# 봉 주기 — 위·아래 칸이 각각 따로 고른다(2026-12-11 사용자 요청: "위 차트는 15분봉,
# 밑에 차트는 3분봉"). 표시 레이블을 짧게 둬 좁은 칸에서도 잘리지 않게 한다.
QUAD_LIVE_TF_TOP_KEY = "quad_live_top_tf"          # 왼쪽 위 봉 주기 선택 키
QUAD_LIVE_TF_BOTTOM_KEY = "quad_live_bottom_tf"    # 왼쪽 아래 봉 주기 선택 키
QUAD_LIVE_TF_OPTIONS: dict[str, str] = {"1분봉": "1", "3분봉": "3", "5분봉": "5",
                                        "15분봉": "15", "1시간": "60", "일봉": "D"}
QUAD_LIVE_TF_TOP_DEFAULT = "15분봉"                 # 위 칸 — 큰 그림
QUAD_LIVE_TF_BOTTOM_DEFAULT = "3분봉"               # 아래 칸 — 단기 타점
# 트레이딩뷰 15분봉은 아래 RSI 패널까지 들어가므로 210px 아래로는 줄이지 않는다
QUAD_LIVE_HEIGHT = 225
# 좌우 열 폭 비율 — 왼쪽(실시간 차트 두 칸) : 오른쪽(판정 카드·시장 지도). 2026-12-05 요청
QUAD_SPLIT_KEY = "quad_split"           # 상단 막대의 좌우 비율 선택 키
QUAD_SPLIT_OPTIONS = {"5:5": (5, 5), "6:4": (6, 4), "7:3": (7, 3)}
QUAD_SPLIT_DEFAULT = "6:4"              # 기본은 차트를 조금 더 크게
# 오른쪽 위 추세 판정 · 오른쪽 아래 시장 지도 기본값(화면에서 칸마다 고른다)
QUAD_TREND_TF_KEY = "quad_trend_tf"     # 오른쪽 위 주기 선택(4대 지수 공통)
QUAD_TREND_TIMEFRAME = "일봉"
# 오른쪽 위 2×2 네모 칸 — 코스피·S&P500·나스닥100·다우를 같은 주기로 나란히
QUAD_TREND_NAMES = ("코스피", "S&P500", "나스닥100", "다우")
# 판정 카드도 화면이 서 있는 동안 스스로 움직인다 — 2026-12-05 사용자 질문
# "여기 있는 추세 판정의 데이터도 실시간으로 변동되는 거지"
QUAD_TREND_REFRESH_SECONDS = 60    # 카드 블록만 다시 계산하는 주기(fragment run_every)
QUAD_TREND_CACHE_SECONDS = 45      # 캐시를 갱신 주기보다 짧게 — 매 분 새 시세로 판정
QUAD_TREND_DRAWN_KEY = "quad_trend_drawn"   # 처음 그릴 때만 spinner(자동 갱신엔 안 띄운다)
QUAD_MARKET_KEY = "quad_map_market"     # 오른쪽 아래 시장 선택
QUAD_METRIC_KEY = "quad_map_metric"     # 오른쪽 아래 기준 선택
QUAD_MARKET_OPTIONS: dict[str, str] = {"미국": "us", "한국": "kr"}
QUAD_MARKET = "us"
QUAD_METRIC = "today"
# 차트 높이(px) — 1280×720 한 화면에 네 칸이 다 들어오게 낮게 잡는다
QUAD_MAP_HEIGHT = 322              # 오른쪽 아래 히트맵 — 추세 칸이 카드만 남아 키웠다
QUAD_MAP_ASSUME_WIDTH = 620             # 히트맵이 글자 폭을 가늠할 때 쓰는 칸 폭(px)
QUAD_MAP_SHOW_RS = False                 # 오른쪽 아래에 RS 지도까지 겹쳐 볼지(세로가 길어진다)
# 히트맵 바탕 — 그림 배경을 투명으로 두면 브라우저의 '웹사이트 강제 어둡게'(삼성 인터넷 등)가
# 그 자리를 밝게 칠해 타일이 뿌옇게(파스텔) 보인다. 앱 테마색으로 못박아 그 여지를 없앤다.
HEATMAP_BG = "#0A0C0B"

CSS = """
<style>
/* =====================================================================
   디자인 토큰 — 다크 그린 글래스(2026-12-06 사용자 확정)
   그린 블랙 바탕 + 반투명 유리 패널 + 라임 액센트,
   등락은 한국식으로 상승 빨강 / 하락 밝은 파랑으로 갈라 보이게 한다(2026-12-18).
   경고·진입 금지는 주황이라 상승 빨강과 헷갈리지 않는다.
   ===================================================================== */
:root {
  --bg: #0A0C0B;
  --bg-soft: #101413;
  --glow-teal: rgba(47, 224, 176, .10);     /* 왼쪽 위 옅은 틸 환경광 */
  --glow-lime: rgba(198, 242, 78, .055);     /* 오른쪽 아래 옅은 라임 환경광 */
  --glass: rgba(255, 255, 255, .04);
  --glass-2: rgba(255, 255, 255, .06);
  --panel: rgba(255, 255, 255, .042);        /* 유리 카드 바탕 */
  --panel-2: rgba(255, 255, 255, .07);
  --panel-solid: #121715;
  --line: rgba(255, 255, 255, .075);
  --line-soft: rgba(255, 255, 255, .05);
  --accent: #C6F24E;                          /* UI 액센트 — 라임(등락색과 겹치지 않게) */
  --accent-soft: rgba(198, 242, 78, .12);
  --accent-line: rgba(198, 242, 78, .55);
  --gold: var(--accent);                      /* 예전 이름 호환 */
  --gold-soft: var(--accent-soft);
  --orange: #FFB020;                          /* 경고·주의 — 상승 빨강과 구분(2026-12-18) */
  --warn: #FFB020;                            /* 진입 금지·주의 배지 */
  --warn-soft: #FFD166;
  --ok: #34D399;                              /* 정상·통과·본장 실시간(등락색 아님) */
  --text: #EDF4EF;
  --muted: #93A49C;
  --dim: #5E6F67;
  --up: #FF4D4D;                              /* 상승·매수 — 빨강(한국식) */
  --down: #4DA3FF;                            /* 하락·매도 — 밝은 파랑(배경 대비 7.1) */
  --up-soft: #FF9A9A;                         /* 연한 상승 배지 */
  --down-soft: #8CC4FF;                       /* 연한 하락 배지 */
  --flat: #93A49C;
  --radius: 16px;
  --radius-lg: 22px;
  --shadow: 0 1px 0 rgba(255,255,255,.02), 0 10px 26px rgba(0,0,0,.34);
  /* 유리 카드 공통 — 위쪽 1px 하이라이트 + 아래로 떨어지는 부드러운 그림자 */
  --glass-shadow: inset 0 1px 0 rgba(255,255,255,.06), 0 16px 36px rgba(0,0,0,.38);
  /* 이 화면은 이미 어두운 테마 — 브라우저의 '웹사이트 강제 어둡게'가 색을 다시 뒤집지 않게 */
  color-scheme: dark;
}

/* ---- 기본 바탕: 틸·라임 환경광 두 줄기 위에 카드가 떠 있는 느낌 ---- */
[data-testid="stAppViewContainer"], [data-testid="stHeader"], body,
[data-testid="stApp"], .stApp {
  background-color: var(--bg) !important;
}
[data-testid="stAppViewContainer"], .stApp {
  background-image:
    radial-gradient(1080px 620px at 6% -10%, var(--glow-teal), transparent 62%),
    radial-gradient(940px 560px at 104% 110%, var(--glow-lime), transparent 60%),
    linear-gradient(180deg, #0C100E 0%, #0A0C0B 52%, #080B09 100%) !important;
  background-attachment: fixed !important;
  background-repeat: no-repeat !important;
}
[data-testid="stHeader"] { background: transparent; height: 0; }
[data-testid="stToolbar"], [data-testid="stDecoration"], #MainMenu, footer { display: none !important; }
[data-testid="stMainBlockContainer"], .block-container {
  /* 위 여백 — 아이폰 사파리 툴바·상태바 아래로 제목 카드가 잘리지 않게 넉넉히 둔다
     (2026-12-06 사용자 캡처에서 '📈 종목 분석' 카드 윗면이 가려졌다) */
  padding: calc(2.6rem + env(safe-area-inset-top, 0px)) 1.0rem 2.6rem 1.0rem;
  max-width: 820px;
  overflow-x: hidden;
}
html, body, .stApp, [data-testid="stAppViewContainer"], [data-testid="stMainBlockContainer"] {
  /* Pretendard → Inter → 시스템 폰트 순서. 숫자는 tabular-nums 로 자리수를 고정한다 */
  font-family: 'Pretendard', 'Pretendard Variable', 'Inter', -apple-system, BlinkMacSystemFont,
    'Apple SD Gothic Neo', 'Malgun Gothic', system-ui, sans-serif;
  -webkit-font-smoothing: antialiased;
  -moz-osx-font-smoothing: grayscale;
}
html, body, [class*="css"], p, span, div {
  color: var(--text);
  overflow-wrap: anywhere;   /* 긴 티커·ETF 목록이 좁은 화면을 밀지 않게 */
  word-break: keep-all;
}
h1, h2, h3, h4, h5 { color: #EDF4EF; letter-spacing: -0.02em; }
h4 { font-size: 1.02rem; margin: .6rem 0 .35rem 0; }
h5 { font-size: .95rem; margin: .5rem 0 .3rem 0; color: #EDE0EF; }
::selection { background: rgba(198, 242, 78, .28); }

/* ---- 머리: 유리 카드 한 장 ---- */
.app-head {
  display: flex; align-items: center; gap: .5rem; margin: 0;
  padding: .6rem .8rem; border-radius: var(--radius);
  border: 1px solid var(--line);
  background: linear-gradient(180deg, rgba(255,255,255,.07), rgba(255,255,255,.025));
  backdrop-filter: blur(16px); -webkit-backdrop-filter: blur(16px);
  box-shadow: var(--glass-shadow);
  position: relative; overflow: hidden;
}
/* 카드 윗면의 은은한 빛 — 유리 재질감 */
.app-head::after {
  content: ""; position: absolute; left: 10%; right: 10%; top: 0; height: 1px;
  background: linear-gradient(90deg, transparent, rgba(255,255,255,.5), transparent);
}
.app-title {
  font-size: 1.34rem; font-weight: 800; letter-spacing: -0.03em;
  color: #F4FAF6; margin: 0; line-height: 1.2;
}
.app-tag {
  font-size: .58rem; font-weight: 800; letter-spacing: .12em; text-transform: uppercase;
  color: #DCFBA0; background: rgba(198, 242, 78, .10);
  border: 1px solid rgba(198, 242, 78, .34);
  padding: .15rem .46rem; border-radius: 999px;
  box-shadow: 0 0 14px rgba(198, 242, 78, .10);
  margin-left: auto;
}
.app-sub {
  color: var(--muted); font-size: .88rem; line-height: 1.6;
  margin: .3rem 0 1.0rem 0;
}
.app-sub b { color: var(--gold); font-weight: 650; }
/* 탭 첫머리 한 줄 요약 — 긴 설명은 ℹ️ 사용법 안으로 접었다 */
.app-sub.tight {
  font-size: .84rem; line-height: 1.5; margin: .05rem 0 .6rem 0; color: #C0D0C8;
}

/* ---- 1번 탭 첫 화면(시안 B) — 히어로 지수 카드 + 아래 3줄 ---- */
.idx-hero {
  position: relative; overflow: hidden; border-radius: var(--radius-lg);
  padding: .82rem .9rem .55rem .9rem; margin: 0 0 .45rem 0;
  border: 1px solid var(--line);
  background:
    radial-gradient(120% 95% at 8% -25%, rgba(255,255,255,.075), transparent 62%),
    linear-gradient(168deg, rgba(255,255,255,.062), rgba(255,255,255,.016));
  box-shadow: inset 0 1px 0 rgba(255,255,255,.10), 0 20px 44px rgba(0,0,0,.46);
  backdrop-filter: blur(18px); -webkit-backdrop-filter: blur(18px);
}
.idx-hero::after {
  content: ""; position: absolute; left: 8%; right: 8%; top: 0; height: 1px;
  background: linear-gradient(90deg, transparent, rgba(255,255,255,.42), transparent);
}
.idx-hero .h-top { display: flex; align-items: baseline; justify-content: space-between; gap: .5rem; }
.idx-hero .h-label {
  display: block; font-size: .62rem; font-weight: 700; letter-spacing: .13em;
  color: #9CAFA6; text-transform: uppercase;
}
.idx-hero .h-sym { font-size: .56rem; font-weight: 700; letter-spacing: .16em; color: #5E6F67; }
.idx-hero .h-name { display: block; font-size: .78rem; font-weight: 650; color: #B9C9C1; margin-top: .1rem; letter-spacing: -0.01em; }
.idx-hero .h-price {
  display: block; font-size: 2.62rem; line-height: 1.06; font-weight: 800; color: #F6FCF8;
  letter-spacing: -0.045em; margin: .28rem 0 .1rem 0; font-variant-numeric: tabular-nums;
}
.idx-hero .h-chg { display: flex; align-items: baseline; gap: .34rem; font-size: .96rem; font-weight: 750; font-variant-numeric: tabular-nums; }
.idx-hero .h-chg .arw { font-size: .72rem; }
.idx-hero .h-chg .pct { font-size: .88rem; font-weight: 700; opacity: .94; }
.idx-hero .h-chg.up { color: var(--up); }
.idx-hero .h-chg.down { color: var(--down); }
.idx-hero .h-chg.flat { color: var(--flat); }
.idx-hero .h-chart { display: block; width: 100%; height: 128px; margin: .45rem 0 0 0; }
.idx-hero .h-axis {
  display: flex; justify-content: space-between; font-size: .58rem; color: #5E6F67;
  font-variant-numeric: tabular-nums; letter-spacing: .02em; margin: .05rem 0 .45rem 0;
}
.idx-hero .h-foot {
  display: flex; justify-content: space-between; gap: .5rem;
  font-size: .63rem; color: #74857D; letter-spacing: .01em;
}
.idx-hero .h-foot b { color: #BFD2C8; font-weight: 700; }

/* 아래 3줄 — 줄 전체가 눌리는 버튼(투명 버튼을 행 위에 겹친다) */
.idx-row {
  display: flex; align-items: center; gap: .6rem; width: 100%; box-sizing: border-box;
  padding: .6rem .8rem; border-radius: 15px;
  border: 1px solid var(--line-soft);
  background: linear-gradient(180deg, rgba(255,255,255,.035), rgba(255,255,255,.012));
  box-shadow: inset 0 1px 0 rgba(255,255,255,.045);
  transition: border-color .12s ease, background .12s ease, box-shadow .12s ease;
}
.idx-row .r-name { font-size: .8rem; font-weight: 650; color: #B3C4BC; letter-spacing: -0.01em; }
.idx-row .r-vals { margin-left: auto; text-align: right; }
.idx-row .r-price {
  display: block; font-size: .98rem; font-weight: 800; color: #F4FAF6;
  font-variant-numeric: tabular-nums; letter-spacing: -0.02em; line-height: 1.2;
}
.idx-row .r-chg { display: block; font-size: .68rem; font-weight: 750; margin-top: .1rem; font-variant-numeric: tabular-nums; }
.idx-row .r-chg.up { color: var(--up); }
.idx-row .r-chg.down { color: var(--down); }
.idx-row .r-chg.flat { color: var(--flat); }
.idx-row .r-chg .arw { font-size: .6rem; }
.idx-row.na .r-price { color: #6A7B73; }

/* 행 컨테이너 — HTML 행 위에 투명 버튼을 겹쳐 어느 곳을 눌러도 잡힌다 */
div[class*="st-key-idxpick_"] { position: relative; margin: 0 0 .1rem 0; }
div[class*="st-key-idxpick_"] [data-testid="stVerticalBlock"] { gap: 0 !important; }
div[class*="st-key-idxpick_"] [data-testid="stMarkdown"],
div[class*="st-key-idxpick_"] [data-testid="stMarkdownContainer"] { margin: 0 !important; }
div[class*="st-key-idxpick_"] [data-testid="stMarkdownContainer"] p { margin: 0 !important; }
div[class*="st-key-idxpick_"] [data-testid="stElementContainer"],
div[class*="st-key-idxpick_"] [data-testid="stButton"] { margin: 0 !important; padding: 0 !important; }
/* 투명 버튼은 행 전체를 덮도록 — 버튼을 품은 요소 컨테이너만 절대 배치(나머지는 흐름 유지) */
div[class*="st-key-idxpick_"] > div[data-testid="stElementContainer"]:has(button) {
  position: absolute !important; inset: 0 !important; z-index: 3; margin: 0 !important;
}
div[class*="st-key-idxpick_"] [data-testid="stButton"],
div[class*="st-key-idxpick_"] [data-testid="stButton"] > div { height: 100% !important; }
div[class*="st-key-idxpick_"] [data-testid="stButton"] button {
  width: 100% !important; height: 100% !important; min-height: 0 !important;
  opacity: 0 !important; border: 0 !important; padding: 0 !important;
  background: transparent !important; box-shadow: none !important; cursor: pointer !important;
}
div[class*="st-key-idxpick_"]:has(button:hover) .idx-row,
div[class*="st-key-idxpick_"]:has(button:focus-visible) .idx-row {
  border-color: var(--accent-line);
  background: linear-gradient(180deg, rgba(198,242,78,.075), rgba(198,242,78,.02));
  box-shadow: 0 0 0 1px rgba(198,242,78,.22), 0 10px 24px rgba(0,0,0,.34);
}

/* 마이크로 라벨 — 대문자·자간 넓은 작은 회색 글씨 */
.micro {
  display: flex; align-items: baseline; gap: .4rem;
  font-size: .58rem; font-weight: 700; letter-spacing: .18em; color: #7A8C83;
  margin: .95rem 0 .45rem 0; text-transform: uppercase;
}
.micro .s { margin-left: auto; letter-spacing: 0; font-size: .62rem; color: #66776F; font-weight: 500; text-transform: none; }

/* ---- 1번 탭 예시 칩 — 폰에서도 3열×2줄, 가로 스크롤 없게 ---- */
div.st-key-card_chips [data-testid="stHorizontalBlock"] {
  flex-direction: row !important; flex-wrap: nowrap !important;
  gap: .36rem !important; width: 100% !important; align-items: stretch !important;
}
div.st-key-card_chips [data-testid="stColumn"] {
  width: auto !important; min-width: 0 !important; max-width: none !important;
  flex: 1 1 0 !important;
}
div.st-key-card_chips [data-testid="stVerticalBlock"] { gap: .36rem !important; }
div.st-key-card_chips [data-testid="stButton"] { margin: 0 !important; }
div.st-key-card_chips [data-testid="stButton"] button {
  padding: .44rem .1rem !important; font-size: .76rem !important; font-weight: 650 !important;
  border-radius: 999px !important; white-space: nowrap !important; letter-spacing: -0.01em !important;
  background: rgba(198,242,78,.045) !important; color: #DCF3B8 !important;
  border: 1px solid rgba(198,242,78,.26) !important;
}
div.st-key-card_chips [data-testid="stButton"] button:hover {
  background: rgba(198,242,78,.13) !important; color: #F6FFE6 !important;
  border-color: rgba(198,242,78,.62) !important;
}

/* ---- 새로고침: 시각 배지를 작은 유리 알약으로 ---- */
.rf-stamp {
  text-align: right; color: #8C9D95; font-size: .66rem; font-weight: 650;
  letter-spacing: -0.01em; margin: 0; line-height: 1.2;
  font-variant-numeric: tabular-nums;
  padding: .3rem .5rem; border-radius: 999px;
  border: 1px solid var(--line-soft); background: rgba(255,255,255,.03);
}
.rf-stamp b { color: #CFE1A6; font-weight: 800; }
.rf-foot { border-top: 1px solid var(--line-soft); margin: 1.5rem 0 .55rem 0; }

/* ---- 탭: 유리 트랙 안의 알약(segment) ---- */
[data-testid="stTabs"] [data-baseweb="tab-list"] {
  gap: .2rem; border: 1px solid var(--line); border-bottom: 1px solid var(--line);
  border-radius: 14px; padding: .26rem; overflow-x: auto; scrollbar-width: none;
  background: linear-gradient(180deg, rgba(255,255,255,.045), rgba(255,255,255,.015));
  backdrop-filter: blur(14px); -webkit-backdrop-filter: blur(14px);
  box-shadow: inset 0 1px 0 rgba(255,255,255,.05);
}
[data-testid="stTabs"] [data-baseweb="tab-list"]::-webkit-scrollbar { display: none; }
[data-testid="stTabs"] [data-baseweb="tab"] {
  padding: .42rem .62rem; height: auto; min-height: 0;
  font-size: .82rem; font-weight: 700; letter-spacing: -0.015em;
  color: #8FA097; background: transparent; border-radius: 10px;
  white-space: nowrap; transition: background .15s ease, color .15s ease;
}
[data-testid="stTabs"] [data-baseweb="tab"]:hover { color: #DCE9E2; background: rgba(255,255,255,.05); }
/* 이 Streamlit의 탭은 react-aria로 그려져 모서리·표시선을 따로 손봐야 한다 —
   선택 알약은 둥근 유리로, 기본 라임 밑줄(SelectionIndicator)은 알약과 겹치므로 끈다 */
[data-testid="stTabs"] [role="tab"] { border-radius: 11px !important; }
[data-testid="stTabs"] [role="tab"] [class*="SelectionIndicator"] { display: none !important; }
[data-testid="stTabs"] [role="tab"][aria-selected="true"] { position: relative; z-index: 2; }
[data-testid="stTabs"] [aria-selected="true"] {
  color: #E6FFB0 !important;
  background: linear-gradient(180deg, rgba(255,255,255,.085), rgba(255,255,255,.035)) !important;
  backdrop-filter: blur(10px); -webkit-backdrop-filter: blur(10px);
  box-shadow: 0 0 0 1px rgba(198,242,78,.55), 0 0 18px rgba(198,242,78,.16), inset 0 1px 0 rgba(255,255,255,.10) !important;
}
/* 라임 알약 위 글자는 안쪽 p·span·div까지 밝게 — 상속만으로는 아래 기본 규칙
   (`p, span, div { color: var(--text) }`)이 덮어쓴다 */
[data-testid="stTabs"] [role="tab"][aria-selected="true"],
[data-testid="stTabs"] [role="tab"][aria-selected="true"] *,
[data-testid="stTabs"] [role="tab"][aria-selected="true"] p,
[data-testid="stTabs"] [role="tab"][aria-selected="true"] span,
[data-testid="stTabs"] [role="tab"][aria-selected="true"] div,
[data-testid="stTabs"] [data-baseweb="tab"][aria-selected="true"],
[data-testid="stTabs"] [data-baseweb="tab"][aria-selected="true"] * {
  color: #E6FFB0 !important;
}
/* 이 Streamlit은 탭을 react-aria(role="tab")로 그려 data-baseweb 규칙이 닿지 않는 부분이 있다.
   고르지 않은 탭은 한 단계 죽인 회색으로 — 라임 알약과 위계가 서게 */
[data-testid="stTabs"] [role="tab"][aria-selected="false"] { color: #A5B6AE !important; }
[data-testid="stTabs"] [role="tab"][aria-selected="false"]:hover { color: #DCE9E2 !important; }
[data-testid="stTabs"] [data-baseweb="tab-highlight"] { background-color: transparent; }
[data-testid="stTabs"] [data-baseweb="tab-border"] { display: none; }
[data-testid="stTabs"] > div > div[role="tabpanel"] { padding-top: .7rem; }

/* ---- 입력: 유리 필드 ---- */
[data-testid="stTextInput"] input, [data-testid="stNumberInput"] input {
  background: rgba(255,255,255,.045) !important; color: #EDF4EF !important;
  border: 1px solid rgba(255,255,255,.09) !important; border-radius: 12px !important;
  padding: 13px 15px !important; font-size: 16px !important;   /* iOS 자동 확대 방지 */
  box-shadow: inset 0 1px 0 rgba(255,255,255,.05);
}
[data-testid="stTextInput"] input:focus, [data-testid="stNumberInput"] input:focus {
  border-color: #3C4843 !important; box-shadow: 0 0 0 3px rgba(198,242,78,.10) !important;
}
[data-testid="stTextInput"] input::placeholder { color: #66776F !important; }
[data-testid="stTextInput"] label, [data-testid="stNumberInput"] label { display: none; }
[data-testid="stSelectbox"] div[data-baseweb="select"] > div {
  background: rgba(255,255,255,.045) !important; border: 1px solid rgba(255,255,255,.09) !important;
  border-radius: 12px !important; min-height: 44px;
  font-size: .86rem !important; color: var(--text) !important;
  box-shadow: inset 0 1px 0 rgba(255,255,255,.05);
}
[data-testid="stSelectbox"] label { font-size: .78rem !important; color: var(--muted) !important; }
[data-baseweb="popover"] li { font-size: .86rem !important; }

/* ---- 버튼: 유리 알약 ---- */
div.stButton > button, div.stDownloadButton > button {
  width: 100%; background: linear-gradient(180deg, rgba(255,255,255,.06), rgba(255,255,255,.025));
  color: #D3E2DA;
  border: 1px solid var(--line); border-radius: 12px;
  padding: .5rem .4rem; font-size: .86rem; font-weight: 600;
  box-shadow: inset 0 1px 0 rgba(255,255,255,.05);
  transition: border-color .12s ease, color .12s ease, background .12s ease;
}
div.stButton > button:hover, div.stButton > button:active {
  border-color: rgba(198,242,78,.45); color: #F4FAF6;
  background: linear-gradient(180deg, rgba(255,255,255,.09), rgba(255,255,255,.04));
}
div.stButton > button[kind="primary"], div.stDownloadButton > button {
  background: linear-gradient(180deg, #C9EE5F, #A3CE3A);
  color: #0E1404; border: none; border-radius: 12px;
  padding: .74rem 1rem; font-size: .96rem; font-weight: 800;
  box-shadow: 0 6px 18px rgba(167,212,55,.16), inset 0 1px 0 rgba(255,255,255,.32);
}
div.stButton > button[kind="primary"]:hover, div.stDownloadButton > button:hover {
  background: linear-gradient(180deg, #D3F27C, #ADD73F); color: #0E1404;
}
/* 라임 위 글자는 안쪽 p까지 어두운 잉크색 — 기본 `p, span, div` 규칙이 흰색으로 덮는다 */
div.stButton > button[kind="primary"] *, div.stDownloadButton > button * {
  color: #101607 !important; font-weight: 800 !important;
}
[data-testid="stCheckbox"] label { font-size: .83rem !important; color: #D3E2DA !important; }
[data-testid="stCheckbox"] label span { color: #D3E2DA !important; }

/* ---- 공통 유리 카드 (st.container(border=True) · expander) ---- */
[data-testid="stVerticalBlockBorderWrapper"] {
  background: linear-gradient(180deg, rgba(255,255,255,.055), rgba(255,255,255,.022)) !important;
  border: 1px solid var(--line) !important; border-radius: var(--radius) !important;
  box-shadow: var(--glass-shadow) !important;
}
/* 그림(Plotly)도 유리 카드 위에 얹힌 것처럼 모서리를 맞춘다 */
[data-testid="stPlotlyChart"] { border-radius: 14px; overflow: hidden; }
[data-testid="stPlotlyChart"] .main-svg { background: transparent !important; }

/* ---- 공통 카드/텍스트 ---- */
.meta { font-size: .8rem; color: var(--muted); line-height: 1.55; margin: .1rem 0 .8rem 0; }
.meta b { color: #DCE9E2; font-weight: 650; }
hr.sep { border: none; border-top: 1px solid var(--line-soft); margin: 1.2rem 0 1rem 0; }
.foot { color: #66776F; font-size: .71rem; line-height: 1.65; margin-top: 1.5rem; }
[data-testid="stAlert"] { border-radius: 12px; border: 1px solid var(--line); background: var(--panel); }
[data-testid="stImage"] img {
  border-radius: var(--radius); border: 1px solid var(--line);
  box-shadow: 0 12px 36px rgba(0, 0, 0, .5);
}
[data-testid="stExpander"] {
  background: rgba(255,255,255,.035); border: 1px solid var(--line);
  border-radius: var(--radius); overflow: hidden;
}
[data-testid="stExpander"] summary { font-size: .86rem; color: #D3E2DA; }
[data-testid="stExpander"] summary:hover { color: #F4FAF6; }
[data-testid="stCaptionContainer"], .stCaption { color: #6A7B73 !important; font-size: .76rem !important; }
[data-testid="stVerticalBlockBorderWrapper"] > div { padding: .15rem .2rem; }

/* ---- 참고 뉴스 ---- */
.news-row { padding: .55rem 0 .6rem 0; border-bottom: 1px solid var(--line-soft); }
.news-row:last-of-type { border-bottom: none; }
.news-link { color: #D9F87C !important; text-decoration: none; font-size: .9rem; line-height: 1.45; font-weight: 600; }
.news-link:hover { text-decoration: underline; }
.news-badge {
  display: inline-block; margin-right: .4rem; padding: .05rem .4rem;
  border: 1px solid #546E28; border-radius: 999px;
  color: var(--gold); font-size: .64rem; vertical-align: middle;
}
.news-meta { color: #74857D; font-size: .74rem; margin-top: .22rem; }

/* ---- 눌림목 반등 검색기 ---- */
.scr-chips { line-height: 1.9; }
.chip {
  display: inline-block; margin-right: .28rem; padding: .08rem .44rem;
  border-radius: 999px; border: 1px solid var(--line);
  font-size: .68rem; font-weight: 700; color: #586A61; white-space: nowrap;
}
.chip.on { background: var(--gold-soft); border-color: #5F7A2C; color: #E4FBA6; }
.scr-score {
  display: inline-block; margin-left: .2rem; padding: .1rem .5rem;
  border-radius: 999px; font-size: .7rem; font-weight: 800;
  background: #171E1B; color: #C2D1C9;
}
.scr-score.s3 { background: linear-gradient(180deg, #D9F87C, #A7D437); color: #0E1404; }
.scr-name { font-size: 1.0rem; font-weight: 750; color: #EDF4EF; margin: .3rem 0 .1rem 0; letter-spacing: -0.01em; }
.scr-code { color: #74857D; font-size: .74rem; font-weight: 500; margin-left: .35rem; }
.scr-metrics { font-size: .92rem; line-height: 1.5; }
.scr-price { font-weight: 700; color: #EDF4EF; margin-right: .38rem; }
.scr-dim { color: var(--muted); font-size: .8rem; margin-left: .15rem; }
.scr-sub { color: #85968E; font-size: .77rem; line-height: 1.45; margin-top: .12rem; }
.up { color: var(--up); } .down { color: var(--down); } .flat { color: var(--flat); }
.scr-head { color: var(--muted); font-size: .8rem; line-height: 1.65; margin: .1rem 0 .5rem 0; }
.scr-head b { color: #DCE9E2; }
/* 보조 지표 배지 */
.scr-badges { line-height: 1.95; margin-top: .2rem; }
.badge {
  display: inline-block; margin-right: .26rem; padding: .07rem .42rem;
  border: 1px solid var(--line); border-radius: 7px;
  font-size: .68rem; font-weight: 700; color: #586A61; white-space: nowrap;
}
.badge.on { background: var(--gold-soft); border-color: #5F7A2C; color: #E4FBA6; }
.badge.off { color: #85968E; }
.badge.na { color: #4E6058; border-style: dashed; }
.scr-score.core {
  background: linear-gradient(180deg, #EEFCC8, #C6F24E); color: #0E1404;
  box-shadow: 0 0 0 1px #EEFCC8;
}

/* ⭐ 핵심 조건 모두 충족 박스 */
.st-key-scr_core_box {
  border: 1px solid #5F7A2C;
  background: linear-gradient(180deg, rgba(198, 242, 78, .11), rgba(198, 242, 78, .03));
  border-radius: var(--radius);
  padding: .65rem .55rem .3rem .55rem;
  margin: .3rem 0 .8rem 0;
}
.st-key-scr_core_box [data-testid="stVerticalBlockBorderWrapper"] {
  border-color: #4A6126 !important;
  background: rgba(10, 12, 11, .6) !important;
  box-shadow: none;
}
.scr-core-head { display: flex; align-items: center; gap: .45rem; flex-wrap: wrap; margin: .1rem 0 .15rem 0; }
.scr-core-title { font-size: 1.0rem; font-weight: 800; color: #EEFCC8; letter-spacing: -0.01em; }
.scr-core-count {
  padding: .08rem .5rem; border-radius: 999px; font-size: .72rem; font-weight: 800;
  background: linear-gradient(180deg, #D9F87C, #A7D437); color: #0E1404;
}
.scr-core-note { color: #A9B99C; font-size: .73rem; line-height: 1.5; margin-bottom: .45rem; }

/* 검색 결과 카드 아래에 펼치는 상세 분석 패널 */
.scr-detail-head {
  display: flex; align-items: baseline; gap: .4rem; flex-wrap: wrap;
  margin: .1rem 0 .5rem 0; font-size: .95rem; font-weight: 800;
  color: #EEFCC8; letter-spacing: -0.01em;
}
.scr-detail-sub { font-size: .69rem; font-weight: 600; color: #A9B99C; }

/* ---- 마이크로 선물 양방향 ---- */
.fp-asof { color: var(--muted); font-size: .78rem; line-height: 1.55; margin: .1rem 0 .5rem 0; }
.fp-asof b { color: #DCE9E2; }
.fp-inst { padding: .4rem 0 .44rem 0; border-bottom: 1px solid var(--line-soft); }
.fp-inst:last-of-type { border-bottom: none; }
.fp-inst-name { font-size: .92rem; color: #EDF4EF; font-weight: 700; }
.fp-inst-name .fp-dim { color: #74857D; font-weight: 500; font-size: .74rem; margin-left: .3rem; }
.fp-inst-metrics { font-size: .83rem; color: #D3E2DA; margin-top: .12rem; }
.fp-inst-sub { font-size: .75rem; color: #85968E; margin-top: .06rem; }
.fp-grid { display: flex; gap: .4rem; margin: .15rem 0 .1rem 0; }
.fp-box {
  flex: 1; background: var(--panel); border: 1px solid var(--line);
  border-radius: 12px; padding: .5rem .35rem; text-align: center;
}
.fp-box .k { color: var(--muted); font-size: .66rem; font-weight: 650; }
.fp-box .v { color: #E4FBA6; font-size: 1.02rem; font-weight: 800; margin: .12rem 0 .06rem 0; white-space: nowrap; }
.fp-box .s { color: #74857D; font-size: .62rem; line-height: 1.3; }
.fp-swing {
  background: var(--panel); border: 1px solid var(--line); border-radius: 12px;
  padding: .5rem .62rem; margin: .4rem 0 .2rem 0;
  font-size: .79rem; color: #D3E2DA; line-height: 1.55;
}
.fp-swing b { color: #E4FBA6; }
.fp-stats { color: var(--muted); font-size: .79rem; line-height: 1.55; margin: .1rem 0 .45rem 0; }
.fp-stats b { color: #DCE9E2; }
.fp-verdict { border-radius: 12px; padding: .7rem .82rem; margin: .3rem 0 .2rem 0; border: 1px solid var(--line); background: var(--panel); }
.fp-verdict .t { font-weight: 800; font-size: .96rem; color: #D3E2DA; }
.fp-verdict .a { font-size: .84rem; margin-top: .22rem; color: #D3E2DA; }
.fp-verdict .n { font-size: .73rem; margin-top: .26rem; color: #74857D; }
.fp-verdict.low { border-color: #2A4C7A; background: rgba(77, 163, 255, .10); }
.fp-verdict.low .t { color: var(--down-soft); }
.fp-verdict.high { border-color: #4A2323; background: rgba(255, 77, 77, .10); }
.fp-verdict.high .t { color: var(--up-soft); }
.fp-note { color: #74857D; font-size: .75rem; line-height: 1.6; margin-top: .3rem; }
.fp-note b { color: #93A49C; }
/* 실시간 차트 위젯 */
.tv-head { display: flex; align-items: center; gap: .4rem; margin: .2rem 0 .1rem 0; }
.tv-head .tv-title { font-size: .93rem; font-weight: 800; color: #EDF4EF; }
.tv-head .tv-live {
  padding: .04rem .42rem; border-radius: 999px; font-size: .62rem; font-weight: 800;
  background: rgba(198, 242, 78, .14); border: 1px solid #4A6126; color: #DCFBA0;
}
.tv-note { color: #74857D; font-size: .73rem; line-height: 1.55; margin: .25rem 0 .9rem 0; }
.tv-note b { color: #A9B99C; }
/* 트레이딩뷰 위젯 바로 위 한 줄 — 위젯 색은 임베드 제약으로 못 바꾼다(2026-12-18 합의) */
.tv-color-note { display: flex; align-items: center; gap: .22rem; font-size: .58rem;
  font-weight: 650; color: #8A9A92; margin: .06rem 0 .14rem 0; line-height: 1.25;
  font-variant-numeric: tabular-nums; }
/* 실시간 차트 헤더 — 좁은 폰에서도 제목은 왼쪽, 🔄·🏷️는 오른쪽 끝에 작게 나란히(한 줄 고정).
   Streamlit은 폰 폭에서 st.columns를 세로로 쌓으므로, 이 헤더 줄만 골라
   (컨테이너 키 fp_chart_head) 다시 가로 한 줄로 되돌린다. */
div.st-key-fp_chart_refresh, div.st-key-fp_chart_legend_btn { display: flex; justify-content: flex-end; }
div.st-key-fp_chart_head [data-testid="stHorizontalBlock"] {
  flex-direction: row !important; flex-wrap: nowrap !important;
  align-items: center !important; gap: .35rem !important; width: 100% !important;
}
/* Streamlit은 폰 폭에서 칸마다 min-width: calc(100% - 24px) 를 넣어 쌓는다 — 여기서만 풀어 준다 */
div.st-key-fp_chart_head [data-testid="stColumn"] {
  width: auto !important; min-width: 0 !important; max-width: none !important;
  flex: 0 0 auto !important;
}
div.st-key-fp_chart_head [data-testid="stColumn"]:first-child { flex: 1 1 auto !important; }
div.st-key-fp_chart_head [data-testid="stVerticalBlock"] { gap: 0 !important; }
div.st-key-fp_chart_head .tv-head { margin: 0 !important; }
div.st-key-fp_chart_head [data-testid="stButton"] { margin: 0 !important; }
div.st-key-fp_chart_head [data-testid="stButton"] button {
  width: 2rem !important; height: 2rem !important; min-height: 2rem !important;
  padding: 0 !important; border-radius: 9px !important;
  font-size: .95rem !important; line-height: 1 !important;
  display: flex !important; align-items: center !important; justify-content: center !important;
  color: #C2D1C9;
}
/* 차트 위 20일선 괴리율·RSI 배지 */
.fp-gap { display: flex; flex-wrap: wrap; gap: .36rem; margin: .4rem 0 .38rem 0; }
.fp-gap .g {
  display: inline-flex; flex-wrap: wrap; align-items: center; gap: .34rem;
  padding: .3rem .58rem; border-radius: 11px; font-size: .76rem; line-height: 1.3;
  border: 1px solid var(--line); background: var(--panel-2); color: #C2D1C9;
}
.fp-gap .g .t { font-size: .72rem; font-weight: 800; color: #B6C6BE; letter-spacing: .01em; }
.fp-gap .g b { font-weight: 800; color: #EDF4EF; font-variant-numeric: tabular-nums; letter-spacing: -0.01em; }
.fp-gap .g .st {
  font-size: .66rem; font-weight: 800; padding: .02rem .32rem; border-radius: 999px;
  border: 1px solid var(--line); color: #93A49C;
}
.fp-gap .g.low { border-color: #2A4C7A; background: rgba(77, 163, 255, .12); }
.fp-gap .g.low b { color: var(--down-soft); }
.fp-gap .g.low .st { border-color: #2A4C7A; background: rgba(77, 163, 255, .16); color: var(--down-soft); }
.fp-gap .g.high { border-color: #4A2323; background: rgba(255, 77, 77, .12); }
.fp-gap .g.high b { color: var(--up-soft); }
.fp-gap .g.high .st { border-color: #4A2323; background: rgba(255, 77, 77, .16); color: var(--up-soft); }
.fp-gap .g.on { border-color: rgba(198, 242, 78, .55); box-shadow: inset 3px 0 0 var(--gold); background: rgba(255,255,255,.07); }
.fp-gap .g.off { background: rgba(255,255,255,.025); }
.fp-gap .g.off .t { color: #8FA097; }
.fp-gap .g.off b { color: #CADAD2; }
.fp-gap-note { color: #74857D; font-size: .7rem; line-height: 1.5; margin: 0 0 .55rem 0; }
.fp-gap-note b { color: #A9B99C; }
/* ---- 주요 지표 '진입 금지' 배지 + 📋 MES 작전판 (4번 탭·4분할 상단) ---- */
.mes-ev {
  display: flex; align-items: center; gap: .4rem; flex-wrap: wrap;
  padding: .38rem .6rem; margin: .1rem 0 .42rem 0; border-radius: 11px;
  font-size: .79rem; font-weight: 750; line-height: 1.35;
  border: 1px solid var(--line); background: var(--panel); color: #C2D1C9;
}
.mes-ev.block { color: #FFC061; border-color: rgba(255, 176, 32, .60); background: rgba(255, 176, 32, .16); }
.mes-ev.today { color: #FFD166; border-color: rgba(255, 176, 32, .34); background: rgba(255, 176, 32, .10); }
.mes-ev.clear { color: #34D399; border-color: rgba(52, 211, 153, .38); background: rgba(52, 211, 153, .09); }
.mes-ev .s { color: #93A49C; font-size: .7rem; font-weight: 600; }
.quad-pb {
  display: flex; flex-direction: column; gap: .14rem;
  padding: .28rem .58rem; margin: -.15rem 0 .42rem 0; border-radius: 10px;
  font-size: .68rem; font-weight: 650; line-height: 1.32;
  border: 1px solid var(--line); background: var(--panel); color: #BFD0C7;
}
.quad-pb .ln { display: flex; align-items: center; gap: .32rem; flex-wrap: wrap; }
.quad-pb b { color: #E4FBA6; font-variant-numeric: tabular-nums; }
.quad-pb .rr-ok { color: #34D399; font-weight: 800; }
.quad-pb .rr-no { color: #FFC061; font-weight: 750; }
.quad-pb .s { color: #74857D; font-size: .63rem; font-weight: 600; }
.quad-pb .pairs {
  display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: .25rem;
  margin-top: .08rem; padding-top: .18rem; border-top: 1px solid rgba(255,255,255,.06);
}
.quad-pb .pair-c {
  display: flex; align-items: center; justify-content: space-between; gap: .18rem;
  padding: .12rem .34rem; border-radius: 6px; font-size: .63rem;
  background: rgba(255,255,255,.03); border: 1px solid rgba(255,255,255,.06);
  white-space: nowrap; overflow: hidden;
}
.quad-pb .pair-c.low { border-color: rgba(77, 163, 255, .45); background: rgba(77, 163, 255, .08); }
.quad-pb .pair-c.high { border-color: rgba(255, 77, 77, .45); background: rgba(255, 77, 77, .08); }
.quad-pb .pair-c .pk { color: #D3E2DA; font-weight: 750; }
.quad-pb .pair-c .pv { font-variant-numeric: tabular-nums; font-weight: 700; color: #C2D1C9; }
.quad-pb .pair-c.low .pv { color: var(--down-soft); }
.quad-pb .pair-c.high .pv { color: var(--up-soft); }
.quad-pb .pair-c .ps { font-size: .58rem; font-weight: 750; color: #93A49C; }
.quad-pb .pair-c.low .ps { color: var(--down-soft); }
.quad-pb .pair-c.high .ps { color: var(--up-soft); }
.mes-board {
  border: 1px solid var(--line); border-radius: 12px; background: var(--panel);
  padding: .42rem .62rem .46rem .62rem; margin: .05rem 0 .55rem 0;
}
.mes-board .h { display: flex; align-items: baseline; gap: .4rem; flex-wrap: wrap; margin-bottom: .16rem; }
.mes-board .h .t { font-size: .85rem; font-weight: 800; color: #E4FBA6; }
.mes-board .h .s { font-size: .64rem; color: #74857D; font-weight: 600; }
.mes-board .row {
  display: flex; gap: .45rem; padding: .1rem 0; align-items: baseline;
  font-size: .78rem; color: #D3E2DA; line-height: 1.45;
}
.mes-board .row .k { flex: 0 0 4.5rem; color: #93A49C; font-size: .7rem; font-weight: 750; }
.mes-board .row .v { flex: 1 1 auto; min-width: 0; }
.mes-board .row b { color: #E4FBA6; font-variant-numeric: tabular-nums; letter-spacing: -0.01em; }
.mes-board .row .s { color: #74857D; font-size: .68rem; font-weight: 600; }
.mes-board .row .err { color: #FFC7A1; }

/* =====================================================================
   🗺️ 시장 지도
   ===================================================================== */
.mm-sec { display: flex; align-items: baseline; gap: .5rem; margin: 1.15rem 0 .5rem 0; }
.mm-sec .bar { width: 3px; height: .95rem; border-radius: 2px; background: var(--gold); transform: translateY(1px); }
.mm-sec .t { font-size: .98rem; font-weight: 800; color: #EDF4EF; letter-spacing: -0.01em; }
.mm-sec .s { font-size: .72rem; color: #74857D; }

/* 섹션 A — 지수 스트립 */
.mm-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(140px, 1fr)); gap: .45rem; }
.mm-idx {
  background: linear-gradient(180deg, rgba(255,255,255,.06), rgba(255,255,255,.018));
  border: 1px solid var(--line); border-radius: 14px;
  padding: .58rem .62rem .5rem .62rem;
  box-shadow: inset 0 1px 0 rgba(255,255,255,.06), 0 10px 24px rgba(0,0,0,.3);
  min-width: 0;
}
.mm-idx-top { display: flex; align-items: center; justify-content: space-between; gap: .3rem; }
.mm-idx-name { font-size: .78rem; font-weight: 700; color: #D3E2DA; letter-spacing: -0.01em; }
.mm-badge { font-size: .6rem; font-weight: 800; padding: .06rem .36rem; border-radius: 999px; white-space: nowrap; }
.mm-badge.up { color: var(--up-soft); background: rgba(255, 77, 77, .14); }
.mm-badge.down { color: var(--down-soft); background: rgba(77, 163, 255, .14); }
.mm-badge.flat { color: #B4C3BB; background: rgba(160, 178, 168, .14); }
.mm-idx-price { font-size: 1.06rem; font-weight: 800; color: #F4FAF6; margin-top: .3rem; letter-spacing: -0.02em; }
.mm-idx-pct { font-size: .9rem; font-weight: 800; }
.mm-idx-note { font-size: .64rem; color: #5E6F67; margin-top: .16rem; line-height: 1.4; }

/* 섹션 C — 사분면 범례 */
.mm-legend { display: grid; grid-template-columns: 1fr 1fr; gap: .35rem; margin: .15rem 0 .6rem 0; }
.mm-legend .q {
  border: 1px solid var(--line); border-radius: 11px; background: var(--panel);
  padding: .4rem .5rem; font-size: .72rem; line-height: 1.45; color: #96A7A0;
}
.mm-legend .q b { display: block; font-size: .78rem; color: #EAF2EC; margin-bottom: .1rem; }
.mm-legend .q.leader b { color: #C6F24E; }
.mm-legend .q.rising b { color: #F5C86A; }
.mm-legend .q.rebound b { color: #7FB6E8; }
.mm-legend .q.weak b { color: #96A7A0; }

/* 섹션 D — 주도 섹터 카드 */
.mm-lead {
  background: linear-gradient(180deg, rgba(255,255,255,.06), rgba(255,255,255,.018));
  border: 1px solid var(--line); border-radius: 14px;
  padding: .6rem .68rem .55rem .68rem; margin-bottom: .45rem;
  box-shadow: inset 0 1px 0 rgba(255,255,255,.06), 0 10px 24px rgba(0,0,0,.3);
}
.mm-lead-top { display: flex; align-items: center; gap: .45rem; min-width: 0; }
.mm-lead-rank {
  width: 1.22rem; height: 1.22rem; border-radius: 8px; flex: none;
  display: flex; align-items: center; justify-content: center;
  font-size: .7rem; font-weight: 800; color: #0E1404;
  background: linear-gradient(180deg, #D9F87C, #A7D437);
}
.mm-lead-name {
  font-size: .93rem; font-weight: 800; color: #EDF4EF; letter-spacing: -0.01em;
  flex: 1 1 auto; min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap;
}
.mm-lead-q { flex: none; font-size: .66rem; font-weight: 800; padding: .08rem .42rem; border-radius: 999px; white-space: nowrap; }
.mm-lead-q.leader { color: #DCFBA0; background: rgba(198, 242, 78, .12); }
.mm-lead-q.rising { color: #F5C86A; background: rgba(245, 200, 106, .12); }
.mm-lead-q.rebound { color: #7FB6E8; background: rgba(127, 182, 232, .14); }
.mm-lead-q.weak { color: #B4C3BB; background: rgba(160, 178, 168, .14); }
.mm-lead-rs { font-size: .72rem; color: #85968E; margin: .24rem 0 .3rem 0; }
.mm-lead-rs b { color: #DCE9E2; font-weight: 700; }
.mm-lead-row {
  display: flex; align-items: center; justify-content: space-between;
  padding: .27rem 0; border-top: 1px solid var(--line-soft); font-size: .82rem;
}
.mm-lead-row:first-of-type { border-top: none; }
.mm-lead-row .n { color: #D8E6DF; }
.mm-lead-row .v { font-weight: 800; font-variant-numeric: tabular-nums; }
.mm-hint { color: #5E6F67; font-size: .71rem; line-height: 1.55; margin: .35rem 0 .1rem 0; }
.mm-warn { color: #A9B99C; font-size: .73rem; line-height: 1.5; margin: .3rem 0 0 0; }
.mm-plotset [data-testid="stPlotlyChart"] { margin-bottom: -.2rem; }

/* =====================================================================
   📊 외국인·기관 수급 · 📑 DART 공시·실적
   ===================================================================== */
.sd-sec { display: flex; align-items: baseline; gap: .5rem; margin: 1.15rem 0 .5rem 0; }
.sd-sec .bar { width: 3px; height: .95rem; border-radius: 2px; background: var(--gold); transform: translateY(1px); }
.sd-sec .t { font-size: .98rem; font-weight: 800; color: #EDF4EF; letter-spacing: -0.01em; }
.sd-sec .s { font-size: .72rem; color: #74857D; }
.sd-badges { display: grid; grid-template-columns: 1fr 1fr; gap: .35rem; margin: .15rem 0 .3rem 0; }
.sd-badge {
  background: linear-gradient(180deg, rgba(255,255,255,.06), rgba(255,255,255,.018));
  border: 1px solid var(--line); border-radius: 12px;
  padding: .4rem .5rem; min-width: 0;
}
.sd-badge .k { display: block; color: var(--muted); font-size: .65rem; font-weight: 650; letter-spacing: -0.01em; }
.sd-badge .v {
  display: block; font-size: .95rem; font-weight: 800; margin: .1rem 0 .05rem 0;
  font-variant-numeric: tabular-nums; white-space: nowrap; letter-spacing: -0.02em;
}
.sd-badge .s { display: block; color: #74857D; font-size: .61rem; }
.sd-sub {
  display: flex; align-items: baseline; justify-content: space-between; gap: .5rem;
  margin: .95rem 0 .35rem 0; font-size: .84rem; font-weight: 750; color: #DCE9E2;
}
.sd-sub span { font-size: .66rem; font-weight: 500; color: #74857D; text-align: right; }
.sd-table-wrap { overflow-x: auto; border: 1px solid var(--line); border-radius: 12px; background: var(--panel); }
table.sd-table { width: 100%; border-collapse: collapse; font-size: .75rem; }
table.sd-table th {
  color: var(--muted); font-weight: 700; text-align: right;
  padding: .42rem .42rem; border-bottom: 1px solid var(--line); white-space: nowrap;
}
table.sd-table th:first-child, table.sd-table td:first-child { text-align: left; }
table.sd-table td {
  padding: .4rem .42rem; text-align: right; border-bottom: 1px solid var(--line-soft);
  color: #DCE9E2; white-space: nowrap; font-variant-numeric: tabular-nums;
}
table.sd-table tr:last-child td { border-bottom: none; }
table.sd-table td.sd-per { color: #B5C5BD; font-weight: 650; }
table.sd-table td.dim { color: #5E6F67; }
table.sd-table td.down { color: var(--down); }
.sd-disc-row { padding: .5rem 0 .52rem 0; border-bottom: 1px solid var(--line-soft); }
.sd-disc-row:last-of-type { border-bottom: none; }
.sd-disc-title { font-size: .85rem; line-height: 1.45; }
a.sd-disc-link { color: #D9F87C !important; text-decoration: none; font-weight: 600; }
a.sd-disc-link:hover { text-decoration: underline; }
.sd-disc-meta { color: #74857D; font-size: .71rem; margin-top: .16rem; }
.sd-tag {
  display: inline-block; margin-right: .35rem; padding: .03rem .38rem;
  border: 1px solid #546E28; border-radius: 999px;
  color: var(--gold); font-size: .61rem; vertical-align: middle; font-weight: 700;
}
.sd-note { color: #74857D; font-size: .71rem; line-height: 1.55; margin: .35rem 0 .1rem 0; }
.sd-note b { color: #A9B99C; }
.sd-empty { color: #85968E; font-size: .78rem; line-height: 1.6; margin: .2rem 0 .5rem 0; }

/* =====================================================================
   📈 추세 차트 — 롱/숏 판정 카드 + 심플 차트(20선·볼린저·MACD)
   ===================================================================== */
.tc-head { display: flex; align-items: flex-end; justify-content: space-between; gap: .5rem; margin: .15rem 0 .1rem 0; }
.tc-head > div { min-width: 0; }
.tc-name { font-size: 1.04rem; font-weight: 800; color: #EDF4EF; letter-spacing: -0.02em; line-height: 1.2; }
.tc-name .mk { font-size: .62rem; font-weight: 700; color: #74857D; margin-left: .35rem; letter-spacing: 0; }
.tc-price { font-size: 1.06rem; font-weight: 800; text-align: right; white-space: nowrap; font-variant-numeric: tabular-nums; letter-spacing: -0.02em; }
.tc-price .chg { font-size: .72rem; font-weight: 700; margin-left: .28rem; }
.tc-price .chg.up { color: var(--up); }
.tc-price .chg.down { color: var(--down); }
.tc-price .chg.flat { color: var(--flat); }
.tc-meta { color: #74857D; font-size: .69rem; line-height: 1.5; margin: .3rem 0 .05rem 0; }
.tc-meta b { color: #B3C39A; font-weight: 700; }
.tc-note { color: #5E6F67; font-size: .69rem; line-height: 1.55; margin: .1rem 0 .1rem 0; }
.tc-note b { color: #A9B99C; }
.tc-lg-row { display: flex; flex-wrap: wrap; gap: .28rem .6rem; margin: .4rem 0 .15rem 0; }
.tc-lg { display: inline-flex; align-items: center; gap: .22rem; font-size: .63rem; font-weight: 650; color: #93A49C; white-space: nowrap; }
.tc-lg i { width: .62rem; height: .17rem; border-radius: 2px; display: inline-block; }

/* 롱/숏 판정 카드 */
.tc-verdict { border: 1px solid var(--line); border-radius: 16px; padding: .7rem .8rem .62rem .8rem; margin: .42rem 0 .3rem 0;
  background: linear-gradient(180deg, rgba(255,255,255,.055), rgba(255,255,255,.018));
  box-shadow: inset 0 1px 0 rgba(255,255,255,.06), 0 12px 26px rgba(0,0,0,.28); }
.tc-verdict.long { border-color: #4A2323; background: linear-gradient(180deg, rgba(255, 77, 77, .10), rgba(255, 77, 77, .015)); }
.tc-verdict.short { border-color: #22364D; background: linear-gradient(180deg, rgba(77, 163, 255, .10), rgba(77, 163, 255, .015)); }
.tc-verdict.neutral { border-color: #333E39; background: linear-gradient(180deg, rgba(196, 211, 203, .09), rgba(196, 211, 203, .02)); }
.tc-vd-title { font-size: 1.16rem; font-weight: 850; letter-spacing: -0.02em; line-height: 1.25; }
.tc-vd-title.long { color: #FF8A8A; }
.tc-vd-title.short { color: var(--down-soft); }
.tc-vd-title.neutral { color: #D6E2DA; }
/* 강도 4(강한 롱·강한 숏)는 진하고 번지게, 3은 밝게 — 한눈에 구분된다 */
.tc-vd-title.long.s4 { color: #FF3B3B; font-weight: 900; text-shadow: 0 0 14px rgba(255, 77, 77, .42); }
.tc-vd-title.short.s4 { color: var(--down); font-weight: 900; text-shadow: 0 0 14px rgba(77, 163, 255, .42); }
.tc-verdict.long.s4 { border-color: #8A2F2F; background: linear-gradient(180deg, rgba(255, 77, 77, .17), rgba(255, 77, 77, .022)); }
.tc-verdict.short.s4 { border-color: #2A4C7A; background: linear-gradient(180deg, rgba(77, 163, 255, .17), rgba(77, 163, 255, .022)); }
.tc-pips { display: inline-flex; gap: 2px; margin-left: .34rem; vertical-align: middle; }
.tc-pips i { width: .42rem; height: .42rem; border-radius: 2px; display: inline-block; }
.tc-vd-score { font-size: .7rem; font-weight: 700; color: #93A49C; margin: .18rem 0 .34rem 0; font-variant-numeric: tabular-nums; }
.tc-vd-score b.long { color: var(--up-soft); }
.tc-vd-score b.short { color: var(--down-soft); }
.tc-crit { display: flex; align-items: baseline; gap: .38rem; padding: .27rem 0; border-top: 1px solid #1A211E; font-size: .74rem; }
.tc-crit .k { flex: 0 0 4.9rem; color: #93A49C; font-weight: 700; }
.tc-crit .v { flex: 1 1 auto; color: #DCE9E2; font-weight: 700; }
.tc-crit .d { flex: 0 0 auto; color: #85968E; font-size: .68rem; font-variant-numeric: tabular-nums; }
.tc-crit.long .v { color: var(--up-soft); }
.tc-crit.short .v { color: var(--down-soft); }
.tc-crit.neutral .v { color: #C4D3CB; }
.tc-band { font-size: .69rem; color: #93A49C; margin-top: .34rem; }
.tc-band b { color: #D2E0D9; }
.tc-band b.warn { color: var(--warn); }
.tc-rsi { font-size: .7rem; color: #93A49C; margin-top: .34rem; display: flex; flex-wrap: wrap; align-items: baseline; gap: .3rem; font-variant-numeric: tabular-nums; }
.tc-rsi b { font-size: .78rem; font-weight: 850; color: #C9B6FF; }
.tc-rsi .x { font-weight: 800; color: #B4C3BB; }
.tc-rsi.up .x { color: var(--up); }
.tc-rsi.down .x { color: var(--down-soft); }
.tc-rsi .s { color: #B3C39A; }
.tc-vd-action { margin-top: .46rem; font-size: .76rem; font-weight: 750; color: #EDF4EF; background: rgba(255, 255, 255, .055); border-radius: 9px; padding: .42rem .55rem; line-height: 1.45; }
.tc-tf-pair { display: flex; flex-wrap: wrap; gap: .3rem; margin-top: .45rem; }
.tc-tf-chip { font-size: .68rem; font-weight: 800; padding: .2rem .5rem; border-radius: 999px; border: 1px solid var(--line); color: #D2E0D9; background: rgba(255,255,255,.05); }
.tc-tf-chip.long { color: var(--up-soft); border-color: #4A2323; background: rgba(255, 77, 77, .10); }
.tc-tf-chip.short { color: var(--down-soft); border-color: #22364D; background: rgba(77, 163, 255, .10); }
.tc-tf-chip.neutral { color: #D6E2DA; border-color: #333E39; background: rgba(196, 211, 203, .08); }
.tc-tf-chip.long.s4 { color: #FFD6D6; border-color: #8A2F2F; background: rgba(255, 77, 77, .30); }
.tc-tf-chip.short.s4 { color: #D6E9FF; border-color: #2A4C7A; background: rgba(77, 163, 255, .30); }
.tc-contrast { font-size: .69rem; color: #96A7A0; margin-top: .3rem; line-height: 1.45; }
.tc-contrast.long { color: #FFB3B3; }
.tc-contrast.short { color: #9DBBE0; }

/* 롱/숏 스캔표 (주요 지수) */
.tc-scan { width: 100%; border-collapse: collapse; margin: .3rem 0 .2rem 0; }
.tc-scan th { font-size: .64rem; font-weight: 700; color: #85968E; text-align: left; padding: .26rem .3rem; border-bottom: 1px solid #1F2724; }
.tc-scan td { font-size: .73rem; padding: .34rem .3rem; border-bottom: 1px solid #101614; vertical-align: middle; }
.tc-scan td.n { font-weight: 800; color: #EDF4EF; white-space: nowrap; }
.tc-scan .b { font-weight: 800; white-space: nowrap; }
.tc-scan .b.long { color: #FF8A8A; }
.tc-scan .b.short { color: var(--down-soft); }
.tc-scan .b.neutral { color: #D6E2DA; }
.tc-scan .b.long.s4 { color: #FF3B3B; }
.tc-scan .b.short.s4 { color: var(--down); }
.tc-scan .s { color: #85968E; font-size: .64rem; font-weight: 600; margin-left: .18rem; }
.tc-scan .err { color: #FFC061; font-size: .66rem; }
.tc-scan-sec { color: #74857D; font-size: .66rem; line-height: 1.5; margin-top: .2rem; }

@media (min-width: 700px) {
  /* 태블릿·넓은 화면에서는 히어로 차트를 조금 더 크게 */
  .idx-hero .h-chart { height: 168px; }
  .idx-hero .h-price { font-size: 3rem; }
}

@media (max-width: 430px) {
  [data-testid="stMainBlockContainer"], .block-container {
    padding: calc(2.5rem + env(safe-area-inset-top, 0px)) .78rem 2.4rem .78rem;
  }
  .app-head { padding: .5rem .62rem; }
  .app-title { font-size: 1.18rem; }
  .app-tag { font-size: .52rem; padding: .13rem .36rem; }
  .rf-stamp { font-size: .6rem; padding: .24rem .4rem; line-height: 1.25; }
  .app-sub.tight { font-size: .8rem; margin: .02rem 0 .55rem 0; }
  .dash-head .s { font-size: .62rem; }
  .dash-kpi { padding: .52rem .56rem .46rem .56rem; }
  .dash-kpi .k-price { font-size: .96rem; }
  .dash-kpi .k-spark { width: 54px; height: 20px; }
  .dash-kpi .k-sub { font-size: .59rem; }
  [data-testid="stTabs"] [data-baseweb="tab-list"] { padding: .2rem; border-radius: 12px; }
  /* 머리 줄만은 폰에서도 한 줄 — 새로고침·4분할·갱신 시각 */
  .st-key-app_head_row [data-testid="stHorizontalBlock"] { flex-wrap: nowrap !important; }
  .st-key-app_head_row [data-testid="stColumn"] { min-width: 0 !important; }
  .st-key-app_head_row button { padding-left: .3rem !important; padding-right: .3rem !important;
    font-size: .78rem !important; }
  [data-testid="stTabs"] [data-baseweb="tab"] { font-size: .78rem; padding: .4rem .5rem; }
  .mm-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  /* 괴리율 배지 — 폰에서는 한 줄에 하나씩, 이름은 왼쪽 · 값과 판정은 오른쪽 끝으로
     맞춰 줄 끝이 들쭉날쭉하지 않게 한다 */
  .fp-gap { flex-direction: column; gap: .3rem; }
  .fp-gap .g {
    display: flex; width: 100%; box-sizing: border-box; align-items: center; justify-content: space-between;
    gap: .5rem; font-size: .78rem; padding: .34rem .62rem; border-radius: 11px;
  }
  .fp-gap .g .t { flex: 1 1 auto; min-width: 0; font-size: .74rem; }
  .fp-gap .g .st { flex: 0 0 auto; }
  .mm-idx-price { font-size: 1rem; }
  .tc-name { font-size: .96rem; }
  .tc-price { font-size: 1rem; }
}
</style>
"""
md(CSS)
md(CD_CSS)


# --------------------------------------------------------------------------
# 데이터 준비
# --------------------------------------------------------------------------
@st.cache_data(ttl=600, show_spinner=False)
def build_card(query: str):
    """검색어 -> (PNG 바이트, 메타 정보). 10분 동안 캐시."""
    data = get_stock(query)
    png = generate_card(data)
    news = list(getattr(data, "news", None) or [])
    # 카드 결론 문단에 실제로 인용된 기사는 '카드 반영'으로 표시한다
    quoted = {id(item) for item in pick_quote_news(news, 2)}
    meta = {
        "name": data.name,
        "code": data.code,
        "symbol": data.symbol,
        "market": data.market_label,
        "kind": "지수" if data.kind == "index" else "종목",
        "source": data.source,
        "date": data.last.date.isoformat(),
        "bars": len(data.bars),
        "filename": suggest_filename(data),
        "price": float(data.last.close),
        "news": [n.as_dict(in_card=id(n) in quoted) for n in news],
        "news_feeds": sorted({n.feed for n in news if n.feed}),
    }
    return png, meta


@st.cache_data(ttl=SCREEN_CACHE_SECONDS, show_spinner=False)
def run_screen(pool_key: str):
    """풀 하나를 병렬 조회·판정한다. 결과는 SCREEN_CACHE_SECONDS 동안 재사용."""
    return screen(pool_key)


@st.cache_data(ttl=PAIR_CACHE_SECONDS, show_spinner=False)
def load_pair_snapshot():
    """마이크로 선물 페어(MNQ·MES·MYM) 분석 묶음. PAIR_CACHE_SECONDS 동안 재사용."""
    return compute_pair_snapshot()


@st.cache_data(ttl=BADGE_CACHE_SECONDS, show_spinner=False)
def load_pair_badges():
    """차트 위 배지용 — 세 페어(NQ/YM·ES/YM·ES/NQ)의 20일선 괴리율·RSI만 계산한다.

    1분마다 fragment가 다시 부르므로 결과는 BADGE_CACHE_SECONDS(55초)만 재사용하고,
    일봉도 PAIR_BADGE_CACHE_SECONDS(50초) 안에 받아 둔 것만 믿는다 — 그래야 1분마다
    실제로 새 시세로 다시 계산한다(동시에 여러 세션이 불러도 조회는 한 번만 나간다).
    """
    return compute_pair_badges(max_age=PAIR_BADGE_CACHE_SECONDS)


@st.cache_data(ttl=BADGE_CACHE_SECONDS, show_spinner=False)
def load_pair_intraday_badges():
    """4분할 상단 바용 — 세 페어의 15분봉 20선 괴리율·RSI14(55초 캐시)."""
    return compute_pair_intraday_badges(max_age=PAIR_BADGE_CACHE_SECONDS)


@st.cache_data(ttl=SD_CACHE_SECONDS, max_entries=80, show_spinner=False)
def load_supply_snapshot(code: str):
    """국내 종목 최근 30거래일 외국인·기관 순매수. SD_CACHE_SECONDS 동안 재사용."""
    return fetch_supply(code)


@st.cache_data(ttl=SD_CACHE_SECONDS, max_entries=80, show_spinner=False)
def load_dart_snapshot(code: str, name: str, api_key: str = ""):
    """국내 종목 DART 공시 목록 + 분기/연간 실적. 키가 바뀌면 따로 캐시한다."""
    return collect_dart(code, name, api_key)


@st.cache_data(ttl=SD_CACHE_SECONDS, max_entries=80, show_spinner=False)
def load_overseas_snapshot(symbol: str):
    """미국 종목 Yahoo Finance 분기·연간 실적."""
    return collect_overseas(symbol)


def _pct_class(value: float) -> str:
    if value > 0:
        return "up"
    if value < 0:
        return "down"
    return "flat"


def _row_html(row, core: bool = False) -> str:
    """검색 결과 한 줄의 카드형 HTML(버튼은 별도 열)."""
    on = row.conditions
    score_class = "scr-score s3" if row.passed >= 3 else "scr-score"
    if core:
        score_class += " core"
    chips = "".join(
        f'<span class="chip{" on" if ok else ""}">{label}</span>'
        for ok, label in zip(on, ("① 강한", "② 눌림", "③ 반등"))
    )
    badges = "".join(
        f'<span class="badge {state}">{text}</span>' for text, state in row.all_badges
    )
    code_line = f'{row.code} · {row.tag}' if row.tag else row.code
    metrics = (
        f'<span class="scr-price">{row.price_text}</span>'
        f'<span class="{_pct_class(row.metrics.change_pct if row.metrics else 0.0)}">'
        f'{row.change_text}</span>'
        f'<span class="scr-dim">고점대비 {row.drawdown_text} · RSI14 {row.rsi_text}</span>'
    )
    mark = "⭐ " if core else ""
    return (
        f'<div class="scr-chips">{chips}<span class="{score_class}">{mark}{row.passed}/3</span></div>'
        f'<div class="scr-name">{row.name}<span class="scr-code">{code_line}</span></div>'
        f'<div class="scr-metrics">{metrics}</div>'
        f'<div class="scr-sub">{row.ma_text}</div>'
        f'<div class="scr-badges">{badges}</div>'
    )


def _detail_open(row) -> bool:
    """이 검색 결과의 상세 분석 패널이 열려 있는지."""
    return st.session_state.get("scr_card_query") == row.query


def _render_rows(rows, key_prefix: str, core: bool = False) -> None:
    """검색 결과 카드 목록 + 각 행의 '📊 상세 분석' 버튼.

    버튼을 누르면 그 카드 바로 아래에 1번 탭과 같은 전체 분석 화면이 펼쳐지고,
    다시 누르면 접힌다. 선택한 종목은 session_state에 남겨 두어 알약형 세부
    보기를 바꿔도 화면이 풀리지 않는다.
    """
    for row in rows:
        opened = _detail_open(row)
        with st.container(border=True):
            info_col, btn_col = st.columns([3.0, 1.35], vertical_alignment="center")
            with info_col:
                md(_row_html(row, core=core))
                st.caption(row.detail_text)
            with btn_col:
                if st.button("📕 상세 접기" if opened else "📊 상세 분석",
                             key=f"{key_prefix}_{row.code}", width="stretch"):
                    if opened:
                        st.session_state.pop("scr_card_query", None)
                        st.session_state.pop("scr_card_name", None)
                    else:
                        st.session_state["scr_card_query"] = row.query
                        st.session_state["scr_card_name"] = f"{row.name} ({row.code})"
        if _detail_open(row):
            _render_detail_panel(row)


def _core_head_html(count: int) -> str:
    """⭐ 섹션 머리(제목 + 종목 수 + 기준 요약)."""
    note = (
        f"3/3 + 거래량 1.2x↑ + 200일선 위 + 손익비 {CORE_RR_MIN:.1f}↑ + "
        f"추격 방지({CHANGE_PCT_MIN:+.1f}~{CHANGE_PCT_MAX:+.1f}%) + 확인된 수급·흑자 모두 통과 "
        "(N/A는 결격 아님)"
    )
    count_html = f'<span class="scr-core-count">{count}종목</span>' if count else ""
    return (
        f'<div class="scr-core-head"><span class="scr-core-title">{CORE_TITLE}</span>'
        f'{count_html}</div>'
        f'<div class="scr-core-note">{note}</div>'
    )


def _render_core_section(core, pool_key: str, near=None) -> None:
    """검색 결과 최상단의 ⭐ 핵심 조건 모두 충족 섹션."""
    with st.container(key="scr_core_box"):
        md(_core_head_html(len(core)))
        if core:
            _render_rows(core, f"core_{pool_key}", core=True)
        else:
            st.info(CORE_EMPTY_MESSAGE)
            if near is not None:
                misses = ", ".join(near.core_misses)
                st.caption(f"3/3 중 가장 가까운 후보는 {near.name}({near.code}) — 걸린 항목: {misses}")


def _nearest_core(rows):
    """3/3 중 핵심 조건에서 가장 적게 걸린 종목(0개일 때만 안내용)."""
    cands = [r for r in rows if r.ok and r.passed == 3 and not r.core_ok]
    if not cands:
        return None
    return min(cands, key=lambda r: len(r.core_misses))


def _render_detail_panel(row) -> None:
    """검색 결과 카드 바로 아래에 1번 탭과 똑같은 전체 분석 화면을 펼친다.

    카드 PNG + 다운로드 + 참고 뉴스 + 알약형 세부 보기 5개(헤더·52주 게이지 포함)를
    모두 render_stock_detail() 한 곳에서 그리므로 1번 탭과 구성이 같다.
    위젯 키는 key_ns="scr"로 나눠 1번 탭이 같은 종목을 띄워도 부딪히지 않는다.
    """
    label = st.session_state.get("scr_card_name") or f"{row.name} ({row.code})"
    with st.container(border=True):
        md(
            f'<div class="scr-detail-head">📊 {label} 상세 분석'
            '<span class="scr-detail-sub">1번 탭과 같은 전체 분석</span></div>')

        with st.spinner("결론 카드를 만드는 중…"):
            try:
                png, meta = build_card(row.query)
            except DataError as exc:
                st.error(f"상세 분석을 만들지 못했습니다: {exc}")
                return
            except Exception as exc:  # noqa: BLE001
                st.error(f"상세 분석을 만드는 중 문제가 생겼습니다: {exc}")
                with st.expander("오류 자세히 보기"):
                    st.code(traceback.format_exc())
                return

        company = _company_snapshot(meta)
        render_stock_detail(meta, png, company, key_ns="scr")


# --------------------------------------------------------------------------
# 탭 1 보조 섹션: 📊 외국인·기관 수급 · 📑 DART 공시·실적
# --------------------------------------------------------------------------
def _sd_sec_html(title: str, sub: str = "") -> str:
    sub_html = f'<span class="s">{sub}</span>' if sub else ""
    return (f'<div class="sd-sec"><span class="bar"></span>'
            f'<span class="t">{title}</span>{sub_html}</div>')


def _sd_sub_html(title: str, note: str = "") -> str:
    note_html = f"<span>{note}</span>" if note else ""
    return f'<div class="sd-sub">{title}{note_html}</div>'


def _sd_badge_html(label: str, value: str, note: str, tone: str = "") -> str:
    cls = f"v {tone}" if tone else "v"
    return (f'<div class="sd-badge"><span class="k">{label}</span>'
            f'<span class="{cls}">{value}</span><span class="s">{note}</span></div>')


def _tone(value: float) -> str:
    return "up" if value > 0 else ("down" if value < 0 else "flat")


def _sd_disclosures_html(items) -> str:
    rows = ""
    for item in items:
        tag = '<span class="sd-tag">정기보고서</span>' if item.periodic else ""
        rows += (
            f'<div class="sd-disc-row"><div class="sd-disc-title">{tag}'
            f'<a class="sd-disc-link" href="{item.url}" target="_blank" '
            f'rel="noopener noreferrer">{item.title}</a></div>'
            f'<div class="sd-disc-meta">{item.date_text} · 제출 {item.submitter or "-"}</div></div>'
        )
    return rows


def _dart_api_key(key_ns: str = "cd") -> str:
    """Open DART 인증키 — st.secrets 또는 화면 입력값.

    탭 1과 탭 2 상세 분석이 같은 화면을 함께 그릴 수 있으므로 위젯 키에
    화면 이름(key_ns)을 붙여 서로 부딪히지 않게 한다.
    """
    try:
        default = str(st.secrets.get("OPEN_DART_API_KEY", "") or "")
    except Exception:  # secrets 파일이 없을 수 있다
        default = ""
    with st.expander("🔑 Open DART 공식 API 키 (선택)", expanded=False):
        st.caption(
            "키를 넣으면 공시 목록과 재무계정을 **Open DART 공식 API**로 조회합니다. "
            "비워 두어도 아래 자료는 DART 공개 검색·네이버 금융으로 그대로 나옵니다."
        )
        entered = st.text_input(
            "Open DART 인증키",
            value=default,
            type="password",
            key=f"{key_ns}_dart_key",
            label_visibility="collapsed",
            placeholder="Open DART 인증키(40자리)",
        )
    return (entered or "").strip()


def _render_supply_section(meta: dict, key_ns: str = "cd") -> None:
    """📊 외국인·기관 수급 — 최근 30거래일 일별·누적 차트와 5·20일 요약 배지."""
    md(_sd_sec_html("📊 외국인·기관 수급", "최근 30거래일 · 순매수(만주)"))
    try:
        with st.spinner("수급을 받는 중…"):
            supply = load_supply_snapshot(meta["code"])
    except Exception as exc:  # noqa: BLE001
        md(f'<div class="sd-empty">수급 자료를 받지 못했습니다 ({exc})</div>')
        return

    short_n = min(SUPPLY_SHORT, supply.count)
    mid_n = min(SUPPLY_MID, supply.count)
    badges = "".join([
        _sd_badge_html(f"외국인 {short_n}일",
                       format_shares(supply.total("foreign", short_n)),
                       f"{short_n}일 중 {supply.buy_days('foreign', short_n)}일 순매수",
                       _tone(supply.total("foreign", short_n))),
        _sd_badge_html(f"기관 {short_n}일",
                       format_shares(supply.total("organ", short_n)),
                       f"{short_n}일 중 {supply.buy_days('organ', short_n)}일 순매수",
                       _tone(supply.total("organ", short_n))),
        _sd_badge_html(f"외국인 {mid_n}일",
                       format_shares(supply.total("foreign", mid_n)),
                       f"{mid_n}일 중 {supply.buy_days('foreign', mid_n)}일 순매수",
                       _tone(supply.total("foreign", mid_n))),
        _sd_badge_html(f"기관 {mid_n}일",
                       format_shares(supply.total("organ", mid_n)),
                       f"{mid_n}일 중 {supply.buy_days('organ', mid_n)}일 순매수",
                       _tone(supply.total("organ", mid_n))),
    ])
    md(f'<div class="sd-badges">{badges}</div>')

    try:
        _mm_plot(build_supply_figure(supply), f"{key_ns}_supply_{meta['code']}")
    except Exception as exc:  # noqa: BLE001
        st.warning(f"수급 차트를 그리지 못했습니다: {exc}")

    first = supply.days[0].day.isoformat()
    last = supply.asof.isoformat() if supply.asof else "-"
    md(
        f'<div class="sd-note">위 막대는 일별 순매수, 아래 선은 기간 누적입니다. '
        f'<b>{first}~{last}</b> · {supply.count}거래일 · 출처 {supply.source} '
        '(개인 순매수는 표시하지 않음)</div>')


def _render_disclosures_section(meta: dict, key_ns: str = "cd") -> None:
    """📑 DART 공시 목록만."""
    md(_sd_sec_html("📑 주요 공시", "DART 원문 링크"))
    api_key = _dart_api_key(key_ns)
    try:
        with st.spinner("공시를 받는 중…"):
            snap = load_dart_snapshot(meta["code"], meta["name"], api_key)
    except Exception as exc:  # noqa: BLE001
        md(f'<div class="sd-empty">공시를 받지 못했습니다 ({exc})</div>')
        return

    if snap.etf:
        md(
            '<div class="sd-empty">ETF는 개별 기업 공시 대상이 아니어서 수급만 보여 줍니다.</div>')
        return

    items = snap.main_disclosures(DISC_LIMIT)
    routine = snap.routine_count()
    source = "Open DART 공식 API" if snap.official else "DART 공개 검색"
    md(
        _sd_sub_html("최근 공시", f"{source} · 임원·지분 보고 {routine}건 접음" if routine else source))
    if items:
        md(_sd_disclosures_html(items))
        md(
            '<div class="sd-note">제목을 누르면 DART 원문이 열립니다. 최근 순서로 최대 '
            f'{DISC_LIMIT}건입니다.</div>')
    else:
        md('<div class="sd-empty">최근 공시를 찾지 못했습니다.</div>')
    if snap.warnings:
        st.caption(" · ".join(snap.warnings))


def _render_earnings_section(meta: dict, snap=None, key_ns: str = "cd") -> None:
    """📑 국내 종목 실적 — 분기/연간 실적 표·차트 + 연간 요약."""
    if snap is not None:
        md(cd.earnings_cards_html(snap))
        table = cd.year_table_html(snap)
        if table:
            md(_sd_sub_html("연간 실적·배당",
                                     "단위 " + ("원" if snap.currency == "KRW" else "USD")))
            md(table)

    md(_sd_sec_html("📈 분기·연간 손익", "매출 · 영업이익 · 영업이익률"))
    try:
        with st.spinner("실적을 받는 중…"):
            dart = load_dart_snapshot(meta["code"], meta["name"], "")
    except Exception as exc:  # noqa: BLE001
        md(f'<div class="sd-empty">실적을 받지 못했습니다 ({exc})</div>')
        return
    fin = dart.finance
    if fin is not None and not fin.empty:
        md(finance_table_html(fin))
        try:
            _mm_plot(build_finance_figure(fin), f"{key_ns}_fin_{meta['code']}")
        except Exception as exc:  # noqa: BLE001
            st.warning(f"실적 차트를 그리지 못했습니다: {exc}")
        md(
            f'<div class="sd-note">위에서부터 매출 · 영업이익 · 영업이익률입니다. '
            f'단위 {fin.unit}, 최근 {len(fin.quarters)}분기 · {len(fin.annuals)}개년. '
            '컨센서스(추정) 값은 표에서 뺐습니다.</div>')
    else:
        note = fin.note if fin is not None and fin.note else "실적 자료가 없습니다."
        md(f'<div class="sd-empty">분기·연간 실적을 표시하지 못했습니다. {note}</div>')
    if dart.warnings:
        st.caption(" · ".join(dart.warnings))


def _render_overseas_earnings(meta: dict, snap=None, key_ns: str = "cd") -> None:
    """미국 종목 — Yahoo Finance 분기 실적. 없으면 한 줄 안내."""
    if snap is not None:
        md(cd.earnings_cards_html(snap))
        md(cd.dividend_html(snap))
    md(_sd_sec_html("📈 분기·연간 실적", "Yahoo Finance · 억 달러"))
    try:
        with st.spinner("실적을 받는 중…"):
            snap = load_overseas_snapshot(meta["code"])
    except Exception as exc:  # noqa: BLE001
        md(f'<div class="sd-empty">실적을 받지 못했습니다 ({exc})</div>')
        return
    fin = snap.finance
    if fin is None or fin.empty:
        md(
            '<div class="sd-empty">Yahoo Finance에 이 종목의 분기 실적이 없습니다. '
            '외국인·기관 수급과 DART 공시는 국내 종목 전용 기능입니다.</div>')
        return
    md(finance_table_html(fin))
    try:
        _mm_plot(build_finance_figure(fin), f"{key_ns}_fin_us_{meta['code']}")
    except Exception as exc:  # noqa: BLE001
        st.warning(f"실적 차트를 그리지 못했습니다: {exc}")
    md(
        '<div class="sd-note">위에서부터 매출 · 순이익 · 순이익률입니다. '
        f'단위 {fin.unit}, 최근 {len(fin.quarters)}분기 · {len(fin.annuals)}개년 · 출처 Yahoo Finance. '
        '외국인·기관 수급과 DART 공시는 국내 종목 전용 기능입니다.</div>')
    if snap.warnings:
        st.caption(" · ".join(snap.warnings))


# --------------------------------------------------------------------------
# 탭 1: 종목 분석 — 헤더 + 결론 카드 + 종합 분석(개요·밸류에이션·목표주가·수급·실적)
# --------------------------------------------------------------------------
@st.cache_data(ttl=CD_CACHE_SECONDS, max_entries=60, show_spinner=False)
def load_company_snapshot(market: str, code: str, name: str, symbol: str):
    """종목 종합 스냅샷 — 실패하면 화면에 보여 줄 오류 문구(str)를 준다."""
    try:
        return build_company_snapshot({
            "market": market, "code": code, "name": name,
            "symbol": symbol, "kind": "종목",
        })
    except CompanyError as exc:
        return str(exc)
    except Exception as exc:  # noqa: BLE001
        return f"종합 분석 자료를 받지 못했습니다 ({exc.__class__.__name__})"


def _company_snapshot(meta: dict):
    """지수는 대상이 아니다. 실패하면 None."""
    if meta.get("kind") == "지수":
        return None
    with st.spinner("재무·밸류에이션을 받는 중…"):
        return load_company_snapshot(
            str(meta.get("market") or ""), str(meta.get("code") or ""),
            str(meta.get("name") or ""), str(meta.get("symbol") or meta.get("code") or ""),
        )


def _render_company_panel(meta: dict, company, key_ns: str = "cd") -> None:
    """알약형 세부 메뉴 5개 — 한 종목을 한 번만 검색해 나눠 본다."""
    md('<hr class="sep">')
    if meta.get("kind") == "지수":
        md(
            '<div class="cd-empty">지수는 기업 재무제표가 없어 종목 종합 분석을 제공하지 않습니다. '
            '개별 종목을 넣어 보세요.</div>')
        return
    if not isinstance(company, cd.CompanySnapshot):
        md(
            f'<div class="cd-empty">🏢 종목 종합 분석을 띄우지 못했습니다: {company}</div>')
        return

    view = st.radio(
        "세부 보기", COMPANY_VIEWS, horizontal=True, key=f"{key_ns}_view",
        label_visibility="collapsed",
    )
    _render_company_view(meta, company, view, key_ns)
    if company.warnings:
        st.caption(" · ".join(company.warnings))


def _render_company_view(meta: dict, snap, view: str, key_ns: str = "cd") -> None:
    """세부 메뉴 하나를 그린다."""
    if view == COMPANY_VIEWS[0]:          # 🧭 개요·점수
        md(cd.score_html(snap))
        md(cd.metric_cards_html(snap))
        md(
            '<div class="cd-note">점수는 공개 재무제표 지표(ROE·영업이익률·성장률·부채비율·'
            '유동비율·배당)를 0~100으로 환산한 참고값입니다. 투자 권유가 아닙니다.</div>')
        return

    if view == COMPANY_VIEWS[1]:          # 💎 밸류에이션
        md(cd.valuation_cards_html(snap))
        md(cd.position_rows_html(snap))
        fig = cd.build_pe_history_figure(snap)
        if fig is not None:
            _mm_plot(fig, f"{key_ns}_pe_{snap.code}")
            md(
                '<div class="cd-note">과거 PER은 Yahoo가 계산한 시점별 TTM PER입니다. '
                '업종 중앙값은 공개된 대표 종목들의 PER 중간값입니다. '
                '낮음·적정·높음은 전체 구간에서의 백분위(33%·67% 기준)입니다.</div>')
        else:
            md(
                '<div class="cd-note">과거 PER 시계열이 짧아 차트는 생략했습니다.</div>')
        return

    if view == COMPANY_VIEWS[2]:          # 🎯 목표주가
        md(cd.target_html(snap))
        fig = cd.build_target_band_figure(snap)
        if fig is not None:
            _mm_plot(fig, f"{key_ns}_tb_{snap.code}")
        md(
            '<div class="cd-note">점선이 애널리스트 목표주가(상단·평균·하단), 회색 선이 최근 '
            '12개월 종가입니다. 목표주가는 증권사 의견이지 보장된 가격이 아닙니다.</div>')
        return

    if view == COMPANY_VIEWS[3]:          # 📊 수급·공시
        if meta.get("market") == "한국":
            _render_supply_section(meta, key_ns)
            _render_disclosures_section(meta, key_ns)
        else:
            md(cd.holders_html(snap))
            md(
                '<div class="cd-empty">외국인·기관 수급과 DART 공시는 국내 종목 전용입니다. '
                '미국 종목은 Yahoo Finance의 기관·내부자 보유 비중을 보여 줍니다.</div>')
        return

    # 📑 실적
    if meta.get("market") == "한국":
        _render_earnings_section(meta, snap, key_ns)
    else:
        _render_overseas_earnings(meta, snap, key_ns)


# --------------------------------------------------------------------------
# 종목 하나의 전체 분석 — 탭 1과 탭 2가 함께 쓰는 공용 렌더러
# --------------------------------------------------------------------------
def _render_news(meta: dict) -> None:
    """참고한 최근 주요 뉴스(카드에 반영된 기사는 '카드 반영' 표시)."""
    news = meta.get("news") or []
    with st.expander(f"📰 참고한 최근 주요 뉴스 ({len(news)}건)", expanded=False):
        if not news:
            st.caption("최근 시세에 영향을 줄 만한 기사를 찾지 못했습니다. 카드는 지표만으로 만들었습니다.")
        else:
            for item in news:
                badge = (
                    '<span class="news-badge">카드 반영</span>' if item.get("in_card") else ""
                )
                md(
                    f'<div class="news-row">{badge}'
                    f'<a class="news-link" href="{item["link"]}" target="_blank" '
                    f'rel="noopener noreferrer">{item["title"]}</a>'
                    f'<div class="news-meta">{item["date"]} · {item["source"]}</div></div>')
            feeds = "·".join(meta.get("news_feeds") or [])
            st.caption(f"제목을 누르면 기사로 이동합니다. 출처: {feeds}. 인용은 제목 수준이며 기사 내용을 요약하지 않습니다.")


def render_stock_detail(meta: dict, png: bytes, company, key_ns: str = "cd") -> None:
    """종목 하나의 전체 분석 화면 — 탭 1과 탭 2가 같은 함수를 쓰기 위한 공용 렌더러.

    순서는 메타 라인 → 종목 헤더(거래소·섹터·현재가·52주 게이지) → 결론 카드 PNG +
    다운로드 → 참고 뉴스 → 알약형 세부 보기 5개(개요·점수 / 밸류에이션 / 목표주가 /
    수급·공시 / 실적) → 지표 설명이다.

    Streamlit은 모든 탭의 내용을 한 번에 그리므로, 두 탭이 같은 종목을 동시에
    띄우면 위젯 키가 겹친다. key_ns(화면 이름)를 위젯 키 접두사로 붙여 피한다.
    """
    md(
        f'<div class="meta"><b>{meta["name"]}</b> · {meta["code"]} · '
        f'{meta["market"]} {meta["kind"]} · {meta["date"]} 종가 기준 · '
        f'출처 {meta["source"]} (일봉 {meta["bars"]}개)</div>')

    # ---- 종목 종합 헤더(52주 범위 게이지)
    if isinstance(company, cd.CompanySnapshot):
        md(cd.header_html(company))

    st.image(png, width="stretch")
    st.download_button(
        "PNG 다운로드",
        data=png,
        file_name=meta["filename"],
        mime="image/png",
        width="stretch",
        key=f"{key_ns}_dl_png",
    )
    st.caption("아이폰에서는 이미지를 길게 눌러 '사진에 저장'해도 됩니다.")

    _render_news(meta)

    # ---- 🏢 종목 종합 — 알약형 세부 메뉴 5개
    _render_company_panel(meta, company, key_ns)

    md('<hr class="sep">')
    with st.expander("카드에 담긴 지표 설명"):
        st.markdown(
            "- **20일선(MA20)**: 최근 20거래일 종가 평균. 종가가 위면 단기 상승 우위, 아래면 약세.\n"
            "- **괴리율**: 종가가 20일선에서 얼마나 떨어졌는지(%). +면 위, -면 아래.\n"
            "- **RSI(14, Wilder)**: 0~100 상대강도. 70 이상 과매수, 30 이하 과매도.\n"
            "- **지지·저항**: 최근 20거래일 장중 저점·고점. 가격이 멈추기 쉬운 자리.\n"
            "- **빗각**: 최근 20거래일 안 주요 두 고점(종가)을 이은 추세선. 종가가 위면 상방 우위.\n"
            "- **주간 등락률**: 5거래일 전 종가 대비."
        )


# --------------------------------------------------------------------------
# 탭 1 입력·카드
# --------------------------------------------------------------------------
def _tab_intro(summary: str, detail: str = "", title: str = "ℹ️ 사용법") -> None:
    """탭 첫머리 — 한 줄 핵심 요약 + 접어 둔 자세한 안내.

    2026-12-06 사용자 캡처에서 탭마다 5~7줄짜리 안내 문단이 첫 화면을 차지해
    정작 카드·지표·차트가 아래로 밀렸다. 이제 요약 한 줄만 펴 두고 전문은
    expander 안에 둔다(열어야 보임).
    """
    md(f'<div class="app-sub tight">{summary}</div>')
    if detail:
        with st.expander(title):
            st.markdown(detail)


# ---- 1번 탭 첫 화면 대시보드 — 히어로 지수 + 아래 3줄(시안 B) ----
DASH_INDICES = (
    ("코스피", "^KS11"),
    ("코스닥", "^KQ11"),
    ("S&P 500", "^GSPC"),
    ("나스닥 100", "^NDX"),
)
DASH_KPI_CACHE_SECONDS = 300     # 첫 화면 지수 카드도 시장 지도처럼 5분 재사용
DASH_HERO_KEY = "dash_hero"      # 지금 히어로로 올라와 있는 지수(라벨)
DASH_HERO_DEFAULT = "코스피"
# 화면에 쓰는 이름·약칭 — 아래 3줄과 히어로가 같은 값을 쓴다
DASH_TITLES = {
    "코스피": ("코스피 지수", "KOSPI"),
    "코스닥": ("코스닥 지수", "KOSDAQ"),
    "S&P 500": ("S&P 500", "SPX"),
    "나스닥 100": ("나스닥 100", "NDX"),
}
DASH_UP, DASH_DOWN, DASH_FLAT = "#FF4D4D", "#4DA3FF", "#93A49C"  # 한국식 등락색


def _hero_chart_svg(closes: list[float], dates: list[str], tone: str) -> str:
    """히어로 카드의 큰 라인 차트 — 당일 등락 부호의 색(상승 빨강·하락 파랑)으로
    얇은 선 + 아래로 사라지는 그라디언트 채움. SVG로 직접 그려 첫 화면이 가볍다."""
    values = [float(v) for v in closes][-40:]
    if len(values) < 2:
        return ""
    width, height = 300.0, 122.0
    pad_x, pad_top, pad_bottom = 4.0, 10.0, 8.0
    low, high = min(values), max(values)
    span = (high - low) or 1.0
    step = (width - pad_x * 2) / float(len(values) - 1)
    usable = height - pad_top - pad_bottom
    points = [(pad_x + i * step, pad_top + (high - v) / span * usable)
              for i, v in enumerate(values)]
    line = " ".join(f"{x:.1f},{y:.1f}" for x, y in points)
    area = f"{pad_x:.1f},{height - pad_bottom:.1f} {line} {width - pad_x:.1f},{height - pad_bottom:.1f}"
    color = {"up": DASH_UP, "down": DASH_DOWN}.get(tone, DASH_FLAT)
    grid = "".join(
        f'<line x1="0" y1="{y:.1f}" x2="{width:.0f}" y2="{y:.1f}" '
        f'stroke="rgba(255,255,255,.05)" stroke-width="1" stroke-dasharray="2 5" '
        f'vector-effect="non-scaling-stroke"/>'
        for y in (pad_top + usable * 0.25, pad_top + usable * 0.62, height - pad_bottom))
    last_x, last_y = points[-1]
    return (
        f'<svg class="h-chart" viewBox="0 0 {width:.0f} {height:.0f}" '
        f'preserveAspectRatio="none" aria-hidden="true">'
        f'<defs><linearGradient id="hero-fill" x1="0" y1="0" x2="0" y2="1">'
        f'<stop offset="0%" stop-color="{color}" stop-opacity="0.30"/>'
        f'<stop offset="62%" stop-color="{color}" stop-opacity="0.07"/>'
        f'<stop offset="100%" stop-color="{color}" stop-opacity="0"/>'
        f'</linearGradient></defs>'
        f'{grid}'
        f'<polygon points="{area}" fill="url(#hero-fill)"/>'
        f'<polyline points="{line}" fill="none" stroke="{color}" stroke-width="5.5" '
        f'stroke-opacity="0.16" stroke-linejoin="round" stroke-linecap="round" '
        f'vector-effect="non-scaling-stroke"/>'
        f'<polyline points="{line}" fill="none" stroke="{color}" stroke-width="2" '
        f'stroke-linejoin="round" stroke-linecap="round" vector-effect="non-scaling-stroke"/>'
        f'<circle cx="{last_x:.1f}" cy="{last_y:.1f}" r="2.6" fill="{color}"/>'
        f'</svg>'
        f'<div class="h-axis"><span>{dates[0] if dates else ""}</span>'
        f'<span>{dates[len(dates) // 2] if dates else ""}</span>'
        f'<span>{dates[-1] if dates else ""}</span></div>'
    )

@st.cache_data(ttl=DASH_KPI_CACHE_SECONDS, show_spinner="오늘의 지수 불러오는 중…")
def load_dashboard_indices() -> list[dict]:
    """첫 화면 '오늘의 지수' 4개 요약 — 네 지수를 병렬로 한 번만 받아 5분 재사용.

    data_fetcher가 일봉을 120초 캐시하므로 시장 지도·다른 탭에서 이미 받아 둔
    시세는 네트워크로 다시 나가지 않는다. 한 지수가 실패해도 그 카드만 비우고
    나머지는 그대로 보여 준다(첫 화면이 통째로 막히지 않게).
    히어로 차트가 쓰도록 최근 종가(closes)와 날짜(dates)도 함께 담는다.
    """
    def one(item: tuple[str, str]) -> dict:
        label, symbol = item
        try:
            bars, _source = fetch_index_daily(symbol, "1y", 200)
        except Exception as exc:  # noqa: BLE001 — 카드 하나만 비운다
            return {"label": label, "ok": False, "note": exc.__class__.__name__}
        closes = [float(bar.close) for bar in bars]
        if len(closes) < 2:
            return {"label": label, "ok": False, "note": "일봉 부족"}
        last, prev = closes[-1], closes[-2]
        pct = (last / prev - 1.0) * 100.0 if prev else 0.0
        tone = "up" if pct > 0.0005 else ("down" if pct < -0.0005 else "flat")
        ma20 = sum(closes[-20:]) / float(min(20, len(closes)))
        tail = closes[-40:]
        return {
            "label": label,
            "ok": True,
            "price": last,
            "diff": last - prev,
            "pct": pct,
            "tone": tone,
            "ma20_gap": (last / ma20 - 1.0) * 100.0 if ma20 else 0.0,
            "asof": bars[-1].date,
            "closes": tail,
            "dates": [bar.date.strftime("%m-%d") for bar in bars[-len(tail):]],
        }

    with ThreadPoolExecutor(max_workers=len(DASH_INDICES)) as pool:
        return list(pool.map(one, DASH_INDICES))


def _arrow(tone: str) -> str:
    """등락 화살표 — 색과 늘 함께 붙여 색약 사용자도 방향을 읽을 수 있게."""
    return {"up": "▲", "down": "▼"}.get(tone, "–")


def _hero_html(row: dict) -> str:
    """히어로 유리 패널 — 라벨·큰 숫자·등락·큰 라인 차트·아래 캡션."""
    name, sym = DASH_TITLES.get(row["label"], (row["label"], ""))
    if not row.get("ok"):
        return (
            '<div class="idx-hero">'
            f'<div class="h-top"><span class="h-label">{name}</span><span class="h-sym">{sym}</span></div>'
            '<div class="h-price">—</div>'
            '<div class="h-chg flat">지금 시세를 못 받았습니다</div></div>')
    tone = row["tone"]
    chart = _hero_chart_svg(row.get("closes") or [], row.get("dates") or [], tone)
    return (
        '<div class="idx-hero">'
        f'<div class="h-top"><span class="h-label">{name}</span><span class="h-sym">{sym}</span></div>'
        f'<div class="h-price">{row["price"]:,.2f}</div>'
        f'<div class="h-chg {tone}"><span class="arw">{_arrow(tone)}</span>'
        f'<span>{abs(row["diff"]):,.2f}</span>'
        f'<span class="pct">({row["pct"]:+.2f}%)</span></div>'
        f'{chart}'
        f'<div class="h-foot"><span>20일선 대비 <b>{row["ma20_gap"]:+.2f}%</b></span>'
        f'<span><b>{row["asof"]:%m-%d}</b> 종가</span></div>'
        '</div>')


def _dash_row_html(row: dict) -> str:
    """아래 3줄 중 한 줄 — 왼쪽 이름, 오른쪽 값·등락(두 줄)."""
    name, _sym = DASH_TITLES.get(row["label"], (row["label"], ""))
    if not row.get("ok"):
        return (f'<div class="idx-row na"><span class="r-name">{name}</span>'
                '<div class="r-vals"><span class="r-price">—</span>'
                '<span class="r-chg flat">시세 없음</span></div></div>')
    tone = row["tone"]
    return (
        f'<div class="idx-row {tone}"><span class="r-name">{name}</span>'
        f'<div class="r-vals"><span class="r-price">{row["price"]:,.2f}</span>'
        f'<span class="r-chg {tone}"><span class="arw">{_arrow(tone)}</span> '
        f'{abs(row["diff"]):,.2f} ({row["pct"]:+.2f}%)</span></div></div>')


def _render_index_dashboard() -> None:
    """검색 전 첫 화면(시안 B) — 히어로 지수 한 장 + 나머지 3줄.

    아래 줄을 누르면 그 지수가 히어로로 올라오고, 지금 히어로는 아래로 내려간다.
    선택은 세션에 남겨 두어 다른 탭을 다녀와도 그대로다.
    """
    try:
        rows = load_dashboard_indices()
    except Exception:  # noqa: BLE001 — 카드가 없어도 탭은 그대로 그린다
        rows = []
    if not rows:
        return
    asofs = [row["asof"] for row in rows if row.get("ok")]
    asof = max(asofs).strftime("%m-%d") if asofs else ""
    labels = [row["label"] for row in rows]
    hero_key = st.session_state.get(DASH_HERO_KEY) or DASH_HERO_DEFAULT
    if hero_key not in labels:
        hero_key = labels[0]
    hero = next(row for row in rows if row["label"] == hero_key)
    others = [row for row in rows if row["label"] != hero_key]

    md('<div class="micro">오늘의 지수'
       f'<span class="s">{asof} 종가 · 5분 캐시</span></div>')
    md(_hero_html(hero))
    md('<div class="micro">다른 지수<span class="s">누르면 위로 올라옵니다</span></div>')
    for index, row in enumerate(others):
        with st.container(key=f"idxpick_{index}"):
            md(_dash_row_html(row))
            if st.button(f"{row['label']} 크게 보기", key=f"idxpick_btn_{index}"):
                st.session_state[DASH_HERO_KEY] = row["label"]
                st.rerun()


def render_card_tab() -> None:
    # 예시 칩을 누르면 다음 실행에서 입력창 값을 바꾼다
    if "pending_query" in st.session_state:
        st.session_state["query"] = st.session_state.pop("pending_query")

    # 아직 아무 종목도 분석하지 않은 첫 화면에만 오늘의 지수 히어로를 띄운다.
    # 칩을 눌러 들어온 실행에서는 pending_query→query로 값이 이미 서 있으므로,
    # 그 실행에서도 히어로를 그리지 않고 곧바로 분석 화면으로 넘어간다.
    incoming = (st.session_state.get("query") or "")
    first_screen = not (st.session_state.get("shown_query") or incoming).strip()
    if first_screen:
        _render_index_dashboard()

    query = st.text_input(
        "종목명 또는 티커",
        key="query",
        placeholder="종목명 또는 티커 입력 (예: 삼성전자, AAPL)",
    )

    # 예시 칩 3×2 — 폰에서도 한 줄에 세 칸을 지키도록 CSS(st-key-card_chips)가 받쳐 준다
    with st.container(key="card_chips"):
        chip_rows = [EXAMPLES[:3], EXAMPLES[3:]]
        for row in chip_rows:
            cols = st.columns(len(row))
            for col, label in zip(cols, row):
                with col:
                    if st.button(label, key=f"chip_{label}", width="stretch"):
                        st.session_state["pending_query"] = label
                        st.rerun()

    submitted = st.button("분석하기", type="primary", width="stretch", key="card_submit")

    # 사용법은 접어 두고 검색 버튼 아래에 둔다(첫 화면·분석 화면 모두)
    with st.expander("ℹ️ 사용법"):
        st.markdown(
            "**결론 카드** — 기준일 종가와 등락률, 두 문단 결론, 3줄 요약 지표, 종가 vs 20일선 차트, "
            "최근 5거래일 종가표, RSI(14) 게이지, 최근 뉴스(최대 5건, 그중 2건을 결론에 인용).\n\n"
            "**카드 아래 다섯 알약** — 🧭 개요·점수 / 💎 밸류에이션 / 🎯 목표주가 / 📊 수급·공시 / 📑 실적.\n\n"
            "국내는 네이버 금융, 해외는 Yahoo Finance 공개 지표를 조합한 참고값입니다. "
            "예시 칩(삼성전자·NVDA·AAPL·현대차·S&P 500·나스닥)을 누르면 바로 분석합니다.")

    # 알약 메뉴·DART 키 입력 같은 위젯을 만져도 결과가 사라지지 않게,
    # 한 번 분석한 검색어는 세션에 남겨 두고 같은 종목이면 그대로 다시 그린다.
    shown = st.session_state.get("shown_query")
    if not query.strip():
        st.caption("예시 칩을 누르면 바로 분석합니다.")
        return
    if submitted or shown != query:
        st.session_state["shown_query"] = query
    elif not shown:
        st.caption("예시 칩을 누르면 바로 분석합니다.")
        return

    with st.spinner("일봉 데이터를 받아 카드를 만드는 중…"):
        try:
            png, meta = build_card(query.strip())
        except DataError as exc:
            st.error(str(exc))
            suggestions = search_suggestions(query.strip())
            if suggestions:
                st.caption("혹시 이 종목인가요?")
                st.write(" · ".join(f"{s['name']}({s['code']})" for s in suggestions))
            return
        except Exception as exc:  # noqa: BLE001
            st.error(f"카드를 만드는 중 문제가 생겼습니다: {exc}")
            with st.expander("오류 자세히 보기"):
                st.code(traceback.format_exc())
            return

    # ---- 종목 종합 스냅샷 (개요·밸류에이션·목표주가용)
    company = _company_snapshot(meta)

    # 화면 전체는 탭 2의 상세 분석과 같은 공용 함수로 그린다(100% 동일한 구성)
    render_stock_detail(meta, png, company, key_ns="cd")


# --------------------------------------------------------------------------
# 탭 2: 📈 추세 차트 (알상무 세팅 — 볼린저·이평·일목 전환/기준·MACD, 주봉/일봉)
# --------------------------------------------------------------------------
TREND_STATE_KEY = "tc_state"
WEEKDAYS = "월화수목금토일"


def _tc_price_text(value: float) -> str:
    """가격 표기 — 10,000 이상은 정수, 그 아래는 소수 둘째 자리(꼬리 0은 덜어 냄)."""
    if abs(value) >= 10000:
        return f"{value:,.0f}"
    return f"{value:,.2f}".rstrip("0").rstrip(".")


def _tc_store(sym: TrendSymbol, timeframe: str, pill: str | None = None) -> dict:
    """지금 보고 있는 지수·종목과 주기를 세션에 저장한다(새로고침 토큰 포함).

    `pill`은 그때 화면에 선택돼 있던 지수 알약이다. 이 값과 달라지면(사용자가 다른
    알약을 누르면) 즉시 그 지수로 다시 그린다. 검색으로 들어온 종목은 pill=None으로
    두어, 다음에 어떤 알약을 눌러도 바로 돌아오게 한다.
    """
    state = {
        "symbol": sym.name, "market": sym.market,
        "naver": sym.naver, "yahoo": sym.yahoo,
        "timeframe": timeframe, "token": data_refresh_token(),
        "mode": "index" if sym.name in SYMBOL_NAMES else "search",
        "pill": pill,
    }
    st.session_state[TREND_STATE_KEY] = state
    return state


def _tc_symbol(state: dict) -> TrendSymbol:
    """세션에 저장한 상태를 다시 종목으로 만든다(검색 종목 포함)."""
    return TrendSymbol(
        state.get("symbol", SYMBOL_NAMES[0]), state.get("market", ""),
        naver=state.get("naver", ""), yahoo=state.get("yahoo", ""),
    )


def _tc_legend_html(detail: bool = False) -> str:
    """작은 색점 범례 — 플롯리 기본 범례는 폰에서 차트 높이를 너무 먹는다."""
    items = "".join(
        f'<span class="tc-lg"><i style="background:{color}"></i>{label}</span>'
        for label, color in legend_items(detail)
    )
    return f'<div class="tc-lg-row">{items}</div>'


def _tc_head_html(name: str, sym, summary: dict, source: str, timeframe: str,
                  compact: bool = False) -> str:
    """차트 위 머리 — 이름·현재가·등락률과 기준 시점(배지는 아래 판정 카드로 옮겼다).

    compact=True(4분할 칸)는 맨 아래 '등락률은 직전 봉 종가 대비' 줄을 뺀다.
    """
    change = summary["change"]
    if change is None:
        tone, chg = "flat", "—"
    else:
        tone = "up" if change > 0 else ("down" if change < 0 else "flat")
        chg = f"{change:+.2f}%"
    moment = summary["date"]
    if isinstance(moment, datetime):
        when = f"{moment:%m-%d %H:%M}"
    else:
        when = f"{moment:%Y-%m-%d}({WEEKDAYS[moment.weekday()]})"
    unit = {INTRADAY_TF: "15분"}.get(timeframe, "주" if timeframe == "주봉" else "일")
    partial = f" · 이번 {unit} 진행 중" if summary.get("partial") else ""
    shown = min(DISPLAY_BARS[timeframe], summary["bars"])
    # compact(4분할 칸)는 이름·현재가 한 줄만 — 기준 시점 줄은 칸이 좁아 접는다
    meta = ("" if compact else
            f'<div class="tc-meta">{when} {timeframe} 기준{partial} · 최근 {shown}봉 · '
            f'전체 {summary["bars"]}봉 · 출처 {source}</div>')
    return (
        f'<div class="tc-head">'
        f'<div><div class="tc-name">{name}<span class="mk">{sym.market}</span></div>{meta}</div>'
        f'<div class="tc-price">{_tc_price_text(summary["close"])}'
        f'<span class="chg {tone}">{chg}</span></div></div>'
        + ("" if compact else f'<div class="tc-meta">등락률은 직전 {unit} 봉 종가 대비</div>')
    )


def _tc_rsi_html(verdict) -> str:
    """판정 카드 맨 아래 참고 줄 — RSI(14) 수치와 최근 교차 상태(점수에는 안 넣는다)."""
    snap = getattr(verdict, "rsi", None)
    if snap is None or snap.value is None:
        return ""
    zone = f" · {snap.zone_text}" if snap.zone_text else ""
    sig_html = f'<span class="s">시그널 {snap.signal:.1f}</span>' if snap.signal is not None else ""
    return (
        f'<div class="tc-rsi {snap.tone}">'
        f'<span class="v">RSI(14) <b>{snap.value:.1f}</b>{zone}</span>'
        f'<span class="x">{snap.cross_text}</span>{sig_html}</div>'
    )


def _tc_crit_row(row) -> str:
    return (
        f'<div class="tc-crit {row.tone}">'
        f'<span class="k">{row.label}</span>'
        f'<span class="v">{row.state}</span>'
        f'<span class="d">{row.detail}</span></div>'
    )


def _tc_pair(verdict, timeframe: str, daily, weekly):
    """판정 카드의 큰 주기·작은 주기 짝 — ((큰 판정, 이름), (작은 판정, 이름))."""
    if timeframe == INTRADAY_TF:
        return (daily, "일봉"), (verdict, INTRADAY_TF)
    if timeframe == "일봉":
        return (weekly, "주봉"), (verdict, "일봉")
    return (verdict, "주봉"), (daily, "일봉")


def _tc_pips(strength) -> str:
    """강도 미터 네 칸 — 채워진 칸 수가 강도다(4·3·2). 롱 빨강·숏 파랑·중립 회색."""
    if strength.key == "none":
        return ""
    color = {"long": "#FF4D4D", "short": "#4DA3FF", "neutral": "#333E39"}[strength.tone]
    pips = "".join(
        f'<i style="background:{color};opacity:{1.0 if k < strength.level else 0.16}"></i>'
        for k in range(4)
    )
    return f'<span class="tc-pips {strength.tone}">{pips}</span>'


def _tc_verdict_html(verdict, big, small, compact: bool = False) -> str:
    """롱/숏 종합 판정 카드 — 강도 + 큰 판정 + 점수 + 4기준 + 행동 한 줄 + 대조 + RSI.

    `big`·`small`은 (판정, 주기 이름) 짝이다. 15분봉을 고르면 큰 주기=일봉,
    작은 주기=15분봉이 되어 칩과 해석 문구가 그에 맞게 바뀐다.
    강도(4/4 강한 롱 · 3/4 롱 · 1/4 숏 · 0/4 강한 숏)는 제목·색·미터·칩에 같이 실린다.

    compact=True는 좁은 칸용 — 제목·점수·행동·주기 칩만 남기고 4기준 줄·밴드·RSI·
    대조 문구는 접는다(같은 판정 객체·같은 강도 규칙을 그대로 쓴다).
    """
    big_verdict, big_tf = big
    small_verdict, small_tf = small
    st = verdict.strength
    big_label, small_label = pair_strength_labels(big_verdict, small_verdict)
    chips = (
        f'<span class="tc-tf-chip {big_verdict.verdict} {big_verdict.strength.css}">'
        f'{big_tf} · {big_label}</span>'
        f'<span class="tc-tf-chip {small_verdict.verdict} {small_verdict.strength.css}">'
        f'{small_tf} · {small_label}</span>'
    )
    if compact:
        return (
            f'<div class="tc-verdict {verdict.verdict} {st.css} q-verdict">'
            f'<div class="tc-vd-title {verdict.verdict} {st.css}">{verdict.headline}</div>'
            f'<div class="tc-vd-score">{verdict.timeframe} 기준 · '
            f'<b class="long">롱 {verdict.long}</b> / {verdict.total} · '
            f'<b class="short">숏 {verdict.short}</b> / {verdict.total}{_tc_pips(st)}</div>'
            f'<div class="tc-vd-action">➜ {verdict.action}</div>'
            f'<div class="tc-tf-pair">{chips}</div>'
            f'</div>'
        )
    rows = "".join(_tc_crit_row(r) for r in verdict.rows)
    band = ""
    if verdict.band is not None:
        band = (f'<div class="tc-band">볼린저 밴드 위치 '
                f'<b class="{verdict.band.tone}">{verdict.band.state}</b>'
                f' <span>{verdict.band.detail}</span></div>')
    line, tone = contrast_line(big_verdict, small_verdict, big_tf, small_tf)
    return (
        f'<div class="tc-verdict {verdict.verdict} {st.css}">'
        f'<div class="tc-vd-title {verdict.verdict} {st.css}">{verdict.headline}</div>'
        f'<div class="tc-vd-score">{verdict.timeframe} 기준 4개 중 · '
        f'<b class="long">롱 {verdict.long}</b> / {verdict.total} · '
        f'<b class="short">숏 {verdict.short}</b> / {verdict.total}{_tc_pips(st)}</div>'
        f'<div class="tc-crits">{rows}</div>'
        f'{band}'
        f'{_tc_rsi_html(verdict)}'
        f'<div class="tc-vd-action">➜ {verdict.action}</div>'
        f'<div class="tc-tf-pair">{chips}</div>'
        f'<div class="tc-contrast {tone}">{line}</div>'
        f'</div>'
    )


def _tc_scan_html(rows: list) -> str:
    """주요 지수 6개의 주봉/일봉 롱·숏 스캔표."""
    body = []
    for row in rows:
        weekly, daily = row.get("weekly"), row.get("daily")
        if weekly is None or daily is None:
            body.append(
                f'<tr><td class="n">{row["name"]}</td>'
                f'<td colspan="2" class="err">조회 실패</td></tr>')
            continue
        def cell(v) -> str:
            st = v.strength
            head = {"long": "📈 롱", "short": "📉 숏", "neutral": "⚖ 중립"}[v.verdict]
            return (f'<td><span class="b {v.verdict} {st.css}">{head}</span>'
                    f'<span class="s">{v.long}/{v.total}</span></td>')
        body.append(
            f'<tr><td class="n">{row["name"]}</td>{cell(weekly)}{cell(daily)}</tr>')
    head = ('<tr><th>지수</th><th>주봉</th><th>일봉</th></tr>')
    return (
        '<div class="tc-scan-wrap">'
        f'<table class="tc-scan"><thead>{head}</thead><tbody>{"".join(body)}</tbody></table>'
        '<div class="tc-scan-sec">숫자는 4기준 중 롱 개수입니다 — '
        '4/4 🔥 강한 롱 · 3/4 롱 · 2/4 ⚖ 중립 · 1/4 숏 · 0/4 ❄️ 강한 숏. '
        '개별 종목은 아래 검색창에 이름·티커를 넣어 바로 판정합니다.</div></div>'
    )


@st.cache_data(ttl=300, show_spinner=False)
def load_long_short_scan() -> list:
    """지수 6개의 주봉/일봉 롱·숏 판독 결과(5분 재사용)."""
    return scan_long_short()


def _tc_mark_search() -> None:
    """검색창에서 Enter를 누르면(포커스 이동 포함) 조회 대기 플래그를 세운다."""
    if (st.session_state.get("tc_query") or "").strip():
        st.session_state["tc_search_pending"] = True


def _tc_help() -> None:
    md('<hr class="sep">')
    with st.expander("차트 읽는 법 · 롱/숏 판정"):
        st.markdown(
            "**기본 화면은 캔들 + 20선(굵은 라임) + 볼린저 상·하단만 그립니다.** "
            "선이 많으면 폰에서 캔들이 안 보여서, 이평 5·60·120과 일목 전환·기준선은 "
            "**\"상세 선 켜기\"**를 눌렀을 때만 나옵니다. 아래 칸 MACD는 막대 위주라 "
            "빨강이면 양전(상승 힘), 파랑이면 음전(힘 약함)으로 바로 읽습니다."
        )
        st.markdown(
            "**롱/숏 판정은 네 가지를 세는 방식이고, 개수만큼 강도도 다릅니다.** "
            "① 현재가가 20선 위인지 ② 60선 위인지 ③ 일목 전환선이 기준선 위인지 "
            "④ MACD가 양전인지 — **4/4면 📈🔥 강한 롱, 3/4면 📈 롱, 2/4면 ⚖ 중립, "
            "1/4면 📉 숏, 0/4면 📉❄️ 강한 숏**입니다(판정 카드 제목 색과 미터 네 칸이 강도를 보여 줍니다). "
            "같은 기준으로 **주봉(큰 흐름)과 일봉(단기), 15분봉(타점)**을 함께 보여 주므로, "
            "주봉 롱 · 일봉 숏이면 \"상승 추세 속 눌림\"처럼 읽습니다."
        )
        st.markdown(
            "- **20선**: 20봉 단순이동평균(볼린저 중심선과 같은 값). 주봉이면 20주선. "
            "위에 있으면 상승 우위, 아래면 돌파가 필요합니다. "
            "- **60선**: 중기 추세 기준. "
            "- **일목 전환(9)·기준(26)**: 전환선이 기준선 위면 매수세 우위, 아래면 조정 압력입니다. "
            "영상 팁대로 후행스팬과 구름대는 쓰지 않습니다. "
            "- **MACD(12, 26, 9)**: 히스토그램이 0 위(빨강)면 상승 힘, 아래(파랑)면 힘 약함. "
            "- **볼린저 밴드 위치**: 상단 근처면 과열 주의, 중단이면 안착, 하단이면 반등 시도로 읽습니다."
        )
        st.markdown(
            "**맨 아래 RSI(14) 칸**은 트레이딩뷰 기본값(Wilder)으로 계산한 RSI와 그 14기간 "
            "단순이동평균인 **노란 시그널선**입니다. 30·70 점선 사이가 보통 구간이고, "
            "**RSI가 시그널선을 위로 뚫는 봉에 빨강 ▲(골든크로스), 아래로 뚫는 봉에 파랑 ▼(데드크로스)** "
            "를 찍습니다. ▲는 매수 힘이 돌아서는 자리, ▼는 식는 자리로 보고, "
            "특히 RSI가 30 근처에서 올라오는 ▲는 반등 타점으로 더 씩 봅니다."
        )
        st.markdown(
            "**15분봉**은 최근 5거래일을 15분 한 봉으로 그립니다(96봉 = 24시간 분량). "
            "S&P500·나스닥100·다우는 밤사이 흐름이 끊기지 않는 **선물(ES=F·NQ=F·YM=F)**로 그려 "
            "4번 탭 실시간 차트와 같은 흐름을 봅니다. 국내 지수·직접 검색한 종목은 그 종목의 15분봉이고, "
            "가로축은 봉을 고르게 펜쳐 놓아 장 마감 뒤 빈 시간이 화면을 채우지 않습니다(시각은 KST)."
        )
        st.markdown(
            "주봉은 월~금을 한 봉으로 묶습니다(시가=월요일 시가, 종가=금요일 종가). "
            "그래서 마지막 봉은 금요일 전까지 계속 움직입니다. "
            "지표는 종가 기준이라 장중에는 마지막 봉 값이 바뀝니다."
        )


def render_trend_chart_tab() -> None:
    _tab_intro(
        "지수·종목의 <b>롱/숏 판정</b>과 심플 차트를 한눈에 봅니다.",
        "**판정은 네 가지를 세는 방식입니다** — ① 종가가 20선 위인지 ② 60선 위인지 "
        "③ 일목 전환선이 기준선 위인지 ④ MACD가 양전인지. 4/4면 📈🔥 강한 롱, "
        "3/4면 📈 롱, 2/4면 ⚖ 중립, 1/4면 📉 숏, 0/4면 📉❄️ 강한 숏입니다.\n\n"
        "**기본 차트는 캔들 + 20선(굵은 라임) + 볼린저 상·하단만** 그립니다. "
        "이평 5·60·120과 일목 전환·기준선은 '상세 선 켜기'를 눌렀을 때만 나오고, "
        "아래 칸 MACD는 막대 위주(빨강 양전 · 파랑 음전)입니다.\n\n"
        "**주봉·일봉·15분봉**을 골라 같은 기준으로 볼 수 있고, RSI(14) 칸의 빨강 ▲·파랑 ▼는 "
        "시그널선과의 골든/데드크로스입니다. 해석은 맨 아래 '차트 읽는 법 · 롱/숏 판정'에 모았습니다.",
    )

    picked = st.pills(
        "지수", SYMBOL_NAMES, default=None,
        selection_mode="single", key="tc_pill", label_visibility="collapsed",
    )
    tf = pick_timeframe(st.segmented_control(
        "주기", list(TIMEFRAMES), default=TIMEFRAMES[0],
        key="tc_tf", label_visibility="collapsed",
    ))

    q_col, b_col = st.columns([3.2, 1], vertical_alignment="bottom")
    with q_col:
        st.text_input(
            "종목 직접 검색", key="tc_query", placeholder=SEARCH_PLACEHOLDER,
            label_visibility="collapsed", on_change=_tc_mark_search,
        )
    with b_col:
        search_clicked = st.button("🔎 조회", key="tc_search", width="stretch")

    st.toggle("🔎 지수 롱/숏 한눈에 보기", key="tc_scan_open",
              help="주요 지수 6개의 주봉·일봉 판정을 한 표로 봅니다(5분 캐시).")
    if st.session_state.get("tc_scan_open"):
        with st.spinner("지수 6개의 주봉·일봉을 판독하는 중…"):
            try:
                scan_rows = load_long_short_scan()
            except Exception as exc:  # noqa: BLE001
                scan_rows = []
                st.warning(f"지수 판독을 불러오지 못했습니다: {exc}")
        if scan_rows:
            md(_tc_scan_html(scan_rows))

    draw_clicked = st.button("📈 차트 그리기", type="primary", width="stretch", key="tc_load")

    state = st.session_state.get(TREND_STATE_KEY)
    if state is not None and _stale_state(TREND_STATE_KEY):
        state = None

    pending = bool(st.session_state.pop("tc_search_pending", False)) or search_clicked
    if pending:
        query = (st.session_state.get("tc_query") or "").strip()
        try:
            state = _tc_store(resolve_trend_symbol(query), tf)
        except TrendChartError as exc:
            st.warning(str(exc))
    elif draw_clicked:
        if picked:
            state = _tc_store(find_symbol(picked), tf, pill=picked)
        elif state is not None:
            # 알약을 고르지 않고 다시 누르면 지금 보고 있는 지수·종목을 그대로 다시 그린다
            state = _tc_store(_tc_symbol(state), tf, pill=state.get("pill"))
        else:
            state = _tc_store(find_symbol(SYMBOL_NAMES[0]), tf)
    elif state is not None:
        if state.get("timeframe") != tf:
            # 주기를 바꾸면 같은 지수·종목으로 바로 다시 그린다
            state = _tc_store(_tc_symbol(state), tf, pill=state.get("pill"))
        elif picked and picked != state.get("pill"):
            # 사용자가 다른 지수 알약을 누르면(검색 종목을 보던 중이어도) 즉시 그 지수로
            state = _tc_store(find_symbol(picked), tf, pill=picked)

    if state is None:
        st.info(
            "지수 알약을 고르고 **📈 차트 그리기**를 누르거나, "
            "검색창에 종목명(예: 삼성전자)·티커(예: NVDA)를 넣어 보세요.")
        _tc_help()
        return

    sym = _tc_symbol(state)
    tf = pick_timeframe(state.get("timeframe"))
    render_trend_view(sym, tf)


def render_trend_view(sym, tf, *, compact: bool = False) -> None:
    """한 지수·종목의 판정 카드와 차트 — 2번 탭이 쓴다.

    조회·지표·판정·색 규칙은 이 한 함수 하나뿐이다. compact=True면 좁은 칸에 맞춰
    상세 선 토글·범례·아래 안내·도움말을 빼고 차트 높이만 낮춘다(판정 카드도 요약형).
    """
    tf = pick_timeframe(tf)
    try:
        if tf == INTRADAY_TF:
            with st.spinner("15분봉을 받아 지표를 계산하는 중…"):
                bars, source = load_intraday_bars(sym)
            with st.spinner("일봉으로 큰 흐름을 판정하는 중…"):
                daily, _ = load_bars(sym)
                summary = summarize(bars, tf)
                verdict = judge_trend(bars, tf)
                daily_verdict = judge_trend(daily, "일봉")
                big, small = _tc_pair(verdict, tf, daily_verdict, None)
        else:
            with st.spinner("일봉을 받아 지표를 계산하는 중…"):
                daily, weekly, source = load_timeframes(sym)
                bars = weekly if tf == "주봉" else daily
                summary = summarize(bars, tf)
                verdict = judge_trend(bars, tf)
                if tf == "주봉":
                    weekly_verdict, daily_verdict = verdict, judge_trend(daily, "일봉")
                else:
                    weekly_verdict, daily_verdict = judge_trend(weekly, "주봉"), verdict
                big, small = _tc_pair(verdict, tf, daily_verdict, weekly_verdict)
    except TrendChartError as exc:
        st.error(str(exc))
        return
    except Exception as exc:  # noqa: BLE001
        st.error(f"차트를 그리는 중 문제가 생겼습니다: {exc}")
        if not compact:
            with st.expander("오류 자세히 보기"):
                st.code(traceback.format_exc())
        return

    head_name = intraday_name(sym) if tf == INTRADAY_TF else sym.name
    md(_tc_head_html(head_name, sym, summary, source, tf, compact=compact))
    md(_tc_verdict_html(verdict, big, small, compact=compact))

    if compact:
        detail = False
    else:
        detail = st.toggle("상세 선 켜기 — 이평 5·60·120 · 일목 전환·기준",
                           value=False, key="tc_detail")
    try:
        fig = build_trend_figure(bars, sym.name, tf, detail=detail,
                                 height=QUAD_MAP_HEIGHT if compact else None)
    except Exception as exc:  # noqa: BLE001
        st.error(f"차트를 그리지 못했습니다: {exc}")
        return

    if not compact:
        md(_tc_legend_html(detail))
    _mm_plot(fig, key="quad_tc_plot" if compact else "tc_plot")
    if compact:
        return
    shown = min(DISPLAY_BARS[tf], summary["bars"])
    unit = {INTRADAY_TF: "15분봉(KST, 봉을 고르게 펼쳐 표시)",
            "주봉": "주봉(월~금 한 봉, 마지막 봉은 이번 주 진행 값)"}.get(tf, "일봉")
    tail = "" if tf == INTRADAY_TF else " · 위·아래 칸 모두 손가락으로 끌어 이동·확대할 수 있습니다."
    md(f'<div class="tc-note">{unit} 최근 {shown}봉{tail}</div>')
    _tc_help()


# --------------------------------------------------------------------------
# 탭 3: 눌림목 반등 검색기
# --------------------------------------------------------------------------
def render_screener_tab() -> None:
    _tab_intro(
        "세 원칙을 <b>지금 일봉</b>으로 검사해 후보를 골라 냅니다.",
        "세 원칙을 모두 채운 종목을 위에, 둘을 채운 종목을 그 아래에 보여 줍니다. "
        "맨 위 **⭐ 핵심 조건 모두 충족**에는 ④ 거래량 · ⑤ 200일선 · ⑥ 손익비 · "
        "⑦ 추격 방지 · ⑧ 수급 · ⑨ 흑자까지 모두 걸리지 않고 통과한 종목만 따로 모읍니다.\n\n"
        "각 후보의 **📊 상세 분석**을 누르면 1번 탭과 똑같은 전체 분석(헤더·52주 게이지·"
        "결론 카드·뉴스·5가지 보기)이 그 카드 바로 아래에 펼쳐집니다. 조건별 계산 기준은 "
        "맨 아래 '세 조건 자세히'에 정리해 두었습니다.",
    )

    labels = pool_labels()
    keys = list(labels)
    pool_key = st.selectbox(
        "검색할 풀",
        options=keys,
        format_func=lambda k: f"{labels[k]} ({POOLS[k].size}종목)",
        key="screen_pool",
        label_visibility="collapsed",
    )
    pool = get_pool(pool_key)
    st.caption(f"{pool.note} · 병렬 조회로 보통 몇 초 안에 끝납니다.")

    # 선택형 보조 필터
    filter_col1, filter_col2 = st.columns(2)
    with filter_col1:
        only_volume = st.checkbox(
            "거래량 동반만 보기",
            key="scr_only_volume",
            help=f"최신 거래일 거래량이 20일 평균의 {VOL_RATIO_MIN}배 이상인 종목만 봅니다. "
                 "거래량이 0으로 오는 지수(N/A)는 이 필터를 켜면 빠집니다.",
        )
    with filter_col2:
        only_ma200 = st.checkbox(
            "200일선 위만 보기",
            key="scr_only_ma200",
            help="종가가 200일선(MA200) 위인 종목만 봅니다. "
                 "일봉 200봉이 안 되는 종목(N/A)은 이 필터를 켜면 빠집니다.",
        )

    clicked = st.button("🔍 지금 조건 검색하기", type="primary", width="stretch", key="screen_search")
    clicked = _stale_state("screen_state") or clicked

    state = st.session_state.get("screen_state")
    if not clicked and state is None:
        st.info(
            "풀을 고르고 **🔍 지금 조건 검색하기**를 누르면 그 순간의 일봉으로 세 조건을 검사합니다."
        )
        _render_condition_help()
        return

    if clicked:
        with st.spinner(f"{pool.label} {pool.size}종목 일봉을 받아 조건을 검사하는 중…"):
            try:
                results, elapsed = run_screen(pool_key)
            except Exception as exc:  # noqa: BLE001
                st.error(f"검색 중 문제가 생겼습니다: {exc}")
                with st.expander("오류 자세히 보기"):
                    st.code(traceback.format_exc())
                return
        state = {
            "pool": pool_key,
            "at": kst_hm(),
            "results": results,
            "elapsed": elapsed,
            "token": data_refresh_token(),
        }
        st.session_state["screen_state"] = state
        # 풀이 바뀌면 이전에 열어 둔 상세 분석도 닫는다
        st.session_state.pop("scr_card_query", None)
        st.session_state.pop("scr_card_name", None)

    if state["pool"] != pool_key:
        st.info("풀을 바꾸고 **🔍 지금 조건 검색하기**를 누르면 그 풀을 검색합니다.")
        _render_condition_help()
        return

    results = state["results"]
    ok_all = [r for r in results if r.ok]
    bad = [r for r in results if not r.ok]

    # 보조 필터 적용 (N/A는 필터를 켜면 제외)
    filters_on = bool(only_volume or only_ma200)
    ok = [r for r in ok_all if r.passes_filters(only_volume, only_ma200)]
    hidden = len(ok_all) - len(ok)

    full = [r for r in ok if r.passed == 3 and not r.core_ok]
    two = [r for r in ok if r.passed == 2]
    one = [r for r in ok if r.passed == 1]
    zero = [r for r in ok if r.passed == 0]
    core = core_candidates(ok)
    full_all = [r for r in ok_all if r.passed == 3]
    two_all = [r for r in ok_all if r.passed == 2]
    last_date = max((r.metrics.last_date for r in ok_all), default=None)
    basis = f" · 기준일 {last_date.isoformat()} 종가" if last_date else ""

    md(
        f'<div class="scr-head"><b>{labels.get(state["pool"], state["pool"])}</b> '
        f'{len(ok_all)}종목 검사 · <b>{state["at"]} KST</b> 검색{basis} · {state["elapsed"]:.1f}초 · '
        f'⭐ 핵심 <b>{len(core)}</b> · 🎯 3/3 <b>{len([r for r in ok if r.passed == 3])}</b> · '
        f'2/3 <b>{len(two)}</b> · '
        f'1/3 {len(one)} · '
        f'0/3 {len(zero)}</div>')
    st.caption(
        f"같은 풀을 {SCREEN_CACHE_SECONDS // 60}분 안에 다시 누르면 저장된 결과를 바로 보여 줍니다."
    )
    if filters_on:
        names = [n for n, on in (("거래량 동반", only_volume), ("200일선 위", only_ma200)) if on]
        st.caption(
            f"🔎 필터({' · '.join(names)} 적용) — 조건 충족 {len(ok_all)}종목 중 "
            f"**{len(ok)}종목**만 보여 주고 {hidden}종목은 숨겼습니다. "
            "N/A인 지수·종목도 필터를 켜면 함께 빠집니다."
        )

    # ⭐ 핵심 조건 모두 충족 — 검색 결과 최상단
    _render_core_section(core, state["pool"], near=_nearest_core(ok))

    if full:
        st.markdown("##### 🎯 세 조건 모두 충족 (3/3)")
        if core:
            st.caption("위 ⭐ 핵심 조건까지 함께 통과한 종목은 이 목록에서 뺐습니다.")
        _render_rows(full, f"full_{state['pool']}")
    elif core:
        st.caption(
            "🎯 3/3 후보는 모두 위 ⭐ 핵심 조건까지 함께 통과한 종목입니다."
            + (" 필터로 빠진 3/3 종목은 필터를 풀면 보입니다." if hidden else "")
        )
    else:
        st.info(
            ("필터를 켠 상태에서 세 조건을 모두 채운 종목이 없습니다. 필터를 풀면 "
             f"{len(full_all)}종목이 3/3입니다." if hidden else
             "지금은 세 조건을 모두 채운 종목이 없습니다. 조건이 겹치는 순간을 기다리는 게 이 검색기의 "
             "정상 상태입니다 — 아래 2/3 후보에서 눌림 폭과 반등 강도를 보세요.")
        )

    if two:
        with st.expander(f"2/3 충족 {len(two)}종목 (하나만 더 채우면 후보)", expanded=not full):
            st.caption("어떤 조건이 빠졌는지는 각 종목 아래 ✅/❌ 표시로 확인할 수 있습니다.")
            _render_rows(two, f"two_{state['pool']}")

    if one or zero:
        st.caption(
            f"1/3 {len(one)}종목 · 0/3 {len(zero)}종목은 목록에서 생략했습니다. "
            "조건을 느슨하게 바꾸고 싶으면 알려 주세요."
        )

    if bad:
        with st.expander(f"⚠️ 조회 실패 {len(bad)}종목"):
            for r in bad:
                st.caption(f"{r.name}({r.code}) · {r.error}")

    _render_condition_help()


def _render_condition_help() -> None:
    md('<hr class="sep">')
    with st.expander("조건 기준 자세히 보기"):
        for title, text in CONDITION_HELP:
            st.markdown(f"**{title}**  \n{text}")
        st.markdown(
            "**정렬**  \n3/3을 먼저, 같은 개수 안에서는 20일 고점 대비 조정 폭이 -9%에 가깝고 "
            "60일 추세가 강하며 반등 신호가 겹친 종목을 위로 올립니다."
        )
        st.markdown(
            "**⭐ 핵심 조건 모두 충족**  \n"
            "3/3이면서 ④ 거래량 1.2배 이상 · ⑤ 200일선 위 · ⑥ 손익비 "
            f"{CORE_RR_MIN:.1f} 이상 · ⑦ 추격 방지({CHANGE_PCT_MIN:+.1f}~{CHANGE_PCT_MAX:+.1f}%)를 "
            "모두 통과하고, 확인된 ⑧ 수급 우위·⑨ 흑자도 통과한 종목만 검색 결과 맨 위에 따로 모읍니다. "
            "N/A인 항목(ETF·지수의 PER, 미국 주식의 수급 등)은 결격 사유로 삼지 않지만, "
            "값이 확인된 항목은 하나도 빠짐없이 통과해야 합니다."
        )
        st.markdown(
            "**보조·실전 조건(④~⑨)**  \n점수(3/3)에는 넣지 않고 판단을 돕는 배지로만 붙입니다. "
            "배지가 켜진 항목은 라임, 꺼진 항목은 회색, 판정할 수 없는 경우(거래량 0인 지수, "
            "200봉 미만, ETF·지수의 PER 등)는 점선 **N/A**로 표시합니다."
        )
        st.caption(DISCLAIMER)


# --------------------------------------------------------------------------
# 탭 4: 마이크로 선물 양방향
# --------------------------------------------------------------------------
def _usd(value: float, digits: int = 0) -> str:
    return f"${value:,.{digits}f}"


def tradingview_chart_html(spec: dict[str, str], reload_count: int = 0, show_legend: bool = False,
                           cell: str = "", compact: bool = False, interval: str = "15") -> str:
    """TradingView Advanced Chart 위젯 HTML(다크 테마·한국어·서울 시간·20/60 이평선+RSI(시그널선)).

    `reload_count`는 제목 오른쪽 🔄를 누를 때마다 +1 된다. 값이 HTML에 실려 문서가
    바뀌므로, 위젯 iframe이 새 문서로 다시 뜨면서 최신 시세를 다시 받아온다.
    `show_legend`는 🏷️ 버튼 — 켜면 차트 왼쪽 위에 지표 이름·값이 뜬다(기본 꺼짐: 캔들을 가리지 않게).
    `cell`은 4분할처럼 한 화면에 같은 위젯이 둘 이상일 때의 구분표 — 문서에 실어
    React가 두 iframe을 다른 요소로 유지하게 한다(화면·동작은 같다).
    `compact`는 4분할 칸용 — 좁은 높이에서 캔들과 RSI가 같이 보이도록 위 툴바·아래
    기간 막대를 접는다(차트 자체·지표·색은 그대로). 왼쪽 그리기 도구는 compact와
    무관하게 항상 접는다(`hide_side_toolbar: True`).
    `interval`은 봉 주기 코드("1"·"3"·"5"·"15"·"60"·"D") — 기본 15분봉이라 4번 탭은
    그대로이고, 4분할 칸은 위·아래를 따로 넘겨 같은 종목을 15분봉·3분봉으로 같이 본다
    (2026-12-11 사용자 요청).
    """
    options: dict[str, object] = {
        "autosize": True,
        "symbol": spec["symbol"],
        "interval": interval,            # 봉 주기 — 기본 15분(데이 트레이딩). 4분할 칸은 칸마다 따로 넘긴다
        "timezone": "Asia/Seoul",
        "theme": "dark",
        "style": "1",                    # 1 = 캔들
        "locale": "kr",
        "backgroundColor": "#0A0C0B",
        "gridColor": "rgba(255, 255, 255, 0.07)",
        "allow_symbol_change": True,
        "hide_top_toolbar": compact,     # 4분할 칸은 툴바를 접어 캔들·RSI에 높이를 준다
        "hide_side_toolbar": True,       # 왼쪽 그리기 도구는 항상 접는다 — 4번 탭·4분할 모두(터치 실수 방지)
        "hide_legend": not show_legend,  # 🏷️ 기본은 숨김(심볼명·시고저종·지표 값이 모바일 차트를 가림) — 누르면 켜서 지표 이름 확인
        "hide_volume": True,             # 거래량 막대·'227.05K' 박스 숨김 → 모바일에서 캔들 아래쪽 가림 방지
        "withdateranges": not compact,   # 4분할 칸은 아래 기간 막대도 뺀다
        "allow_symbol_change": not compact,
        # 지표 기본값 — 문자열 id("STD;SMA")로는 기간을 못 바꿔 9이평선에 고정되고,
        # {"id": ..., "inputs": {...}} 개체형만 기간이 먹는다(2026-12-03 위젯 실측).
        # studies_overrides 는 이 위젯에서 지표를 통째로 지워 버려 색·굵기 지정에 못 쓴다.
        # 같은 이유로 지표 배열에 문자열을 하나라도 섞으면 그 뒤 지표가 통째로 빠지므로,
        # RSI도 개체형({"id": "STD;RSI"})으로 넣는다 — 이 개체형만 노란 시그널선(RSI 14 SMA)까지 그린다.
        "studies": [
            {"id": "MASimple@tv-basicstudies", "inputs": {"length": 20}},   # 20이평선(단기 추세·눌림 기준)
            {"id": "MASimple@tv-basicstudies", "inputs": {"length": 60}},   # 60이평선(중기 추세·역배열 저항)
            {"id": "STD;RSI"},                                                # RSI 14 + 노란 시그널선(RSI 14 SMA, 기본값)
        ],
        "support_host": "https://www.tradingview.com",
    }
    if spec.get("compare"):
        options["compareSymbols"] = [{"symbol": spec["compare"], "position": "SameScale"}]
    config = json.dumps(options, ensure_ascii=False)
    # 4분할 칸은 아래 출처 줄을 14px로 줄여 그만큼 캔들·RSI에 높이를 준다(표기는 그대로 남긴다)
    credit = 14 if compact else 32
    credit_css = (".tradingview-widget-copyright{height:14px;line-height:14px;font-size:9px;}"
                  if compact else "")
    return f"""<style>html,body{{height:100%;margin:0;padding:0;background:#0A0C0B;overflow:hidden;}}{credit_css}</style>
<div class="tradingview-widget-container" data-reload="{reload_count}" data-cell="{cell}" style="height:100%;width:100%;">
  <div class="tradingview-widget-container__widget" style="height:calc(100% - {credit}px);width:100%;"></div>
  <div class="tradingview-widget-copyright"><a href="https://kr.tradingview.com/" rel="noopener nofollow" target="_blank"><span class="blue-text">{spec["label"]}</span></a><span class="trademark"> by TradingView</span></div>
  <script type="text/javascript" src="{TV_EMBED_SRC}" async>{config}</script>
</div>"""


def chart_reload_count() -> int:
    """실시간 차트를 다시 로드한 횟수 — 위젯 HTML에 실어 iframe을 새로 띄운다."""
    return int(st.session_state.get(CHART_RELOAD_KEY, 0))


def chart_legend_on() -> bool:
    """🏷️ 지표 이름·값 범례가 켜져 있는지(기본 꺼짐)."""
    return bool(st.session_state.get(CHART_LEGEND_KEY, False))


def refresh_live_chart() -> None:
    """실시간 차트 제목 옆 🔄 — 배지·선물 시세 캐시를 비우고 차트 위젯까지 다시 띄운다.

    배지는 1분마다 저절로 갱신되지만(→ `_render_gap_badge`), 기다리지 않고 지금
    값을 보고 싶을 때 누른다. 배지 요약 캐시와 시세 캐시를 함께 비워 바로 새 값을
    계산하게 하되, 탭에서 이미 계산해 둔 계약 비율·스프레드 결과(`fp_state`)는
    그대로 둔다 — 차트와 그 위 배지만 가볍게 새로 본다. 배지 시세 조회가 실패해
    재시도 쿨다운이 걸렸어도 같이 풀어 준다.
    """
    st.session_state.pop("fp_badge_failed_at", None)
    st.session_state[CHART_RELOAD_KEY] = chart_reload_count() + 1
    st.cache_data.clear()
    load_pair_badges.clear()
    clear_caches(clear_fetch_cache, cd.clear_cache)
    st.session_state[STAMP_KEY] = kst_stamp()
    st.rerun()


def _embed_html(html: str, height: int) -> None:
    """HTML 컴포넌트 임베드 — st.iframe 우선, 없는 버전은 components.html 로 대체."""
    iframe = getattr(st, "iframe", None)
    if callable(iframe):
        try:
            iframe(html, height=height, scrolling=False)
            return
        except Exception:  # noqa: BLE001 — Streamlit 버전에 따라 시그니처가 다르다
            pass
    html_component = getattr(components, "html", None)
    if callable(html_component):
        try:
            html_component(html, height=height, scrolling=False)
            return
        except Exception:  # noqa: BLE001
            pass
    st.iframe(html, height=height)


BADGE_RETRY_SECONDS = 90   # 시세 조회가 실패한 뒤 배지 재시도까지 기다리는 시간


def _pair_badges_safe():
    """배지용 페어 요약 — 실패하면 잠시 재시도하지 않고 None을 돌려준다."""
    failed_at = st.session_state.get("fp_badge_failed_at")
    if failed_at and time.time() - failed_at < BADGE_RETRY_SECONDS:
        return None
    try:
        data = load_pair_badges()
    except Exception:  # noqa: BLE001 — 차트·탭 본문은 그대로 그려야 한다
        st.session_state["fp_badge_failed_at"] = time.time()
        return None
    st.session_state.pop("fp_badge_failed_at", None)
    return data


def _gap_badges_html(data, active: str, only_active: bool = False) -> str:
    """페어별 배지 한 줄 — 지금 차트의 페어를 맨 앞·밝게 보여 준다.

    only_active는 4분할 칸용 — 고른 페어 하나만 남겨 배지 줄을 한 줄로 줄인다
    (단독 차트처럼 맞는 페어가 없을 때는 세 페어를 작게 다 보여 준다).
    """
    # 정렬은 안정적이라(같은 키는 원래 순서 유지) 나머지는 PAIRS 순서대로 남는다.
    badges = sorted(data.badges.values(), key=lambda b: b.label != active)
    if only_active and active:
        badges = [b for b in badges if b.label == active]
    chips = ""
    for badge in badges:
        klass = f"g {badge.key}" + (" on" if badge.label == active else " off")
        chips += (
            f'<span class="{klass}"><span class="t">{badge.label} 일봉</span>'
            f'<span>괴리 <b>{badge.dev_pct:+.2f}%</b></span>'
            f'<span>RSI <b>{badge.rsi:.1f}</b></span>'
            f'<span class="st">{badge.state}</span></span>'
        )
    return f'<div class="fp-gap">{chips}</div>'


@st.fragment(run_every=BADGE_REFRESH_SECONDS)
def _render_gap_badge(active: str, compact: bool = False) -> None:
    """실시간 차트 바로 위의 20일선 괴리율·RSI 배지 — 1분마다 스스로 다시 계산한다.

    fragment로 감싸 두어 자동 갱신 때는 이 블록만 다시 돌고, 아래 트레이딩뷰
    차트 위젯(iframe)과 탭 본문은 다시 그리지 않는다(깜박임 없음). 사용자가
    차트 옆 🔄를 누르면 캐시가 비워져 재계산값이 바로 뜬다.
    미국 본장에는 지연 0~1초 현물 지수(^NDX·^GSPC·^DJI), 장외에는 선물로 계산하며
    지금 어느 쪽인지 배지 아래 안내에 표시한다.
    시세 조회가 실패해도 차트와 탭 본문은 그대로 렌더링한다.
    """
    data = _pair_badges_safe()
    if data is None or not data.badges:
        md(
            '<div class="fp-gap-note">⚠️ 20일선 괴리율·RSI를 지금 불러오지 못했습니다. '
            '실시간 차트는 그대로 보실 수 있고, <b>다음 자동 갱신</b>이나 <b>🔄 새로고침</b>에 다시 시도합니다.</div>')
        return
    book = _mes_playbook_safe()
    fast = getattr(book, "fast", None) if book is not None and getattr(book, "ok", False) else None
    stop_txt = (
        f' · 🛡️ 15m ATR <b>{fast.atr:.1f}p</b> '
        f'(손절 {fast.pts(1.0):.0f}~{fast.pts(1.5):.0f}p / '
        f'${fast.dollars(1.0):.0f}~${fast.dollars(1.5):.0f})'
        if fast is not None else ""
    )
    if compact:
        # 4분할 칸: 고른 페어 배지 하나 + 짧은 기준 시각 안내만(세로를 아끼고 ATR은 상단 통합 줄에 표시)
        mode = ("<span class=\"rt-live\">🟢 본장 실시간</span>" if data.is_realtime_spot
                else "<span class=\"rt-delayed\">🟡 장외 선물</span>")
        md(
            f'<div class="q-live">{_gap_badges_html(data, active, only_active=True)}'
            f'<div class="q-live-note">{mode} · {BADGE_REFRESH_SECONDS // 60}분 자동 · '
            f'일봉 {data.asof:%m-%d}</div></div>')
        return
    hint = ("차트에 맞는 페어를 맨 앞·밝게 표시" if active
            else "다우 단독 차트라 세 페어를 참고로만 표시")
    # 어느 시세로 계산 중인지 — 본장 현물이면 초록, 장외 선물이면 노랑
    if data.is_realtime_spot:
        mode_note = '<span class="rt-live">🟢 미국 본장 실시간(현물 지수)</span>'
        asof_word = "현재가"
    else:
        mode_note = '<span class="rt-delayed">🟡 장외 선물(약 10분 지연)</span>'
        asof_word = "종가"
    md(
        _gap_badges_html(data, active)
        + f'<div class="fp-gap-note">{mode_note} · {BADGE_REFRESH_SECONDS // 60}분마다 자동 갱신 · '
        f'일봉 {data.asof:%m-%d} {asof_word} 기준 · '
        f'20일선 대비 괴리와 Wilder RSI(14) · {hint}{stop_txt}</div>')


MES_BOARD_RETRY_SECONDS = 90   # 작전판 조회가 실패한 뒤 다시 시도하기까지


@st.cache_data(ttl=PLAYBOOK_CACHE_SECONDS, show_spinner=False)
def load_mes_playbook():
    """MES 작전판 — 전일·야간 고저 + ATR OCO 폭(PLAYBOOK_CACHE_SECONDS 동안 재사용)."""
    return compute_mes_playbook()


def _mes_playbook_safe():
    """작전판 계산 — 실패해도 탭 본문은 그대로 그린다(잠시 재시도도 미룬다)."""
    failed_at = st.session_state.get("fp_board_failed_at")
    if failed_at and time.time() - failed_at < MES_BOARD_RETRY_SECONDS:
        return None
    try:
        data = load_mes_playbook()
    except Exception:  # noqa: BLE001 — 차트·다른 배지는 그대로 보여야 한다
        st.session_state["fp_board_failed_at"] = time.time()
        return None
    st.session_state.pop("fp_board_failed_at", None)
    return data


@st.fragment(run_every=BADGE_REFRESH_SECONDS)
def _render_event_badge() -> None:
    """주요 거시 지표 발표 전후 30분 '진입 금지' 배지 — 1분마다 스스로 다시 판정한다.

    시각만 보는 계산이라 시세 조회가 없다. 4번 탭과 4분할 상단에 같은 줄로 뜬다.
    """
    status = event_status()
    md(f'<div class="mes-ev {status.tone}">{status.line}'
       f'<span class="s">KST · 발표 전후 30분은 진입 금지</span></div>')


@st.fragment(run_every=BADGE_REFRESH_SECONDS)
def _render_quad_playbook_strip() -> None:
    """4분할 상단 거시지표 줄 바로 아래 2줄 요약 — ATR·VWAP·손익비(10분지연) / 전일·야간 고저."""
    book = _mes_playbook_safe()
    if book is None or not getattr(book, "ok", False):
        return
    line1: list[str] = []
    fast = getattr(book, "fast", None)
    if fast is not None:
        line1.append(
            f'<span>🛡️ 15m ATR <b>{fast.atr:.1f}p</b> '
            f'(손절 {fast.pts(1.0):.0f}~{fast.pts(1.5):.0f}p · '
            f'${fast.dollars(1.0):.0f}~${fast.dollars(1.5):.0f})</span>'
        )
    vwap_val = getattr(book, "vwap", None)
    vwap_diff = getattr(book, "vwap_diff", None)
    if vwap_val is not None and vwap_diff is not None:
        pos = "위" if vwap_diff >= 0 else "아래"
        line1.append(f'<span>VWAP <b>{vwap_val:,.1f}</b> ({vwap_diff:+.1f}p {pos})</span>')
    long_rr = getattr(book, "long_rr", None)
    short_rr = getattr(book, "short_rr", None)
    long_tgt = getattr(book, "long_target", None)
    short_tgt = getattr(book, "short_target", None)
    if long_rr is not None or short_rr is not None:
        rr_bits: list[str] = []
        if long_rr is not None:
            cls = "rr-ok" if long_rr >= 2.0 else "rr-no"
            t_txt = f'<span class="s">({long_tgt:,.0f})</span>' if long_tgt is not None else ""
            rr_bits.append(f'롱 <span class="{cls}">{long_rr:.1f}:1</span>{t_txt}')
        if short_rr is not None:
            cls = "rr-ok" if short_rr >= 2.0 else "rr-no"
            t_txt = f'<span class="s">({short_tgt:,.0f})</span>' if short_tgt is not None else ""
            rr_bits.append(f'숏 <span class="{cls}">{short_rr:.1f}:1</span>{t_txt}')
        line1.append(f'<span>손익비<span class="s">(10분지연)</span> {" / ".join(rr_bits)}</span>')

    line2: list[str] = []
    prev = getattr(book, "prev", None)
    if prev is not None:
        line2.append(f'<span>전일 <b>{prev.low:,.0f}~{prev.high:,.0f}</b> (종 {prev.close:,.0f})</span>')
    night = getattr(book, "night", None)
    if night is not None:
        tag = "야간(진행)" if night.live else "야간"
        line2.append(f'<span>{tag} <b>{night.low:,.0f}~{night.high:,.0f}</b></span>')
    daily = getattr(book, "daily", None)
    if daily is not None:
        line2.append(f'<span>일봉 ATR <b>{daily.atr:.0f}p</b></span>')
    if fast is not None and fast.dollars(1.0) > 0:
        q1 = max(1, int(200.0 // fast.dollars(1.0)))
        q2 = max(1, int(200.0 // fast.dollars(1.5))) if fast.dollars(1.5) > 0 else q1
        p1, p2 = fast.pts(1.0), fast.pts(1.5)
        line2.append(
            f'<span>권장 <b>{q1}계약</b><span class="s">(±{p1:.0f}p)</span> · '
            f'<b>{q2}계약</b><span class="s">(±{p2:.0f}p)</span></span>'
        )

    rows = [f'<div class="ln">{" · ".join(ln)}</div>' for ln in (line1, line2) if ln]
    try:
        badges = load_pair_intraday_badges() or {}
    except Exception:  # noqa: BLE001
        badges = {}
    pair_cells: list[str] = []
    for lbl in ("ES/NQ", "NQ/YM", "ES/YM"):
        b = badges.get(lbl)
        if b is None:
            continue
        cls = b.key if b.key in ("low", "high") else ""
        pair_cells.append(
            f'<div class="pair-c {cls}">'
            f'<span class="pk">{b.label}</span>'
            f'<span class="pv">{b.dev_pct:+.2f}% · {b.rsi:.1f}</span>'
            f'<span class="ps">{b.state}</span>'
            f'</div>'
        )
    if pair_cells:
        rows.append(f'<div class="pairs">{"".join(pair_cells)}</div>')
    if not rows:
        return
    md(f'<div class="quad-pb">{"".join(rows)}</div>')


def _mes_board_html(book) -> str:
    """📋 MES 작전판 — 15분 20선 없이 전일·야간 고저와 ATR OCO 폭만."""
    head = ('<div class="h"><span class="t">📋 MES 작전판</span>'
            '<span class="s">ES=F · 약 10분 지연 · MES 1계약 = 1p당 $5</span></div>')
    if book is None or not getattr(book, "ok", False):
        note = getattr(book, "note", "") or "시세를 불러오지 못했습니다"
        return (f'<div class="mes-board">{head}'
                f'<div class="row"><div class="k">안내</div>'
                f'<div class="v err">⚠️ {note} — 실시간 차트는 그대로 보실 수 있습니다.</div></div></div>')

    rows = []
    if book.prev is not None:
        prev = book.prev
        rows.append(("전일 고저",
                     f'고 <b>{prev.high:,.2f}</b> · 저 <b>{prev.low:,.2f}</b> · '
                     f'종 <b>{prev.close:,.2f}</b>'
                     f'<span class="s"> {prev.date:%m-%d} 세션</span>'))
    if book.night is not None:
        night = book.night
        tag = "진행 중" if night.live else "완료"
        rows.append(("야간 고저",
                     f'고 <b>{night.high:,.2f}</b> · 저 <b>{night.low:,.2f}</b>'
                     f'<span class="s"> {night.window_text} KST · {tag}</span>'))
    for plan in (book.fast, book.daily):
        if plan is None:
            continue
        cells = f'손절 1.0× <b>{plan.pts(1.0):.1f}p/${plan.dollars(1.0):,.0f}</b> · ' \
                f'1.5× <b>{plan.pts(1.5):.1f}p/${plan.dollars(1.5):,.0f}</b> · ' \
                f'익절 3.0× <b>{plan.pts(3.0):.1f}p/${plan.dollars(3.0):,.0f}</b>'
        rows.append((f"{plan.label}", f'<b>{plan.atr:.1f}p</b> · {cells}'))
    body = "".join(f'<div class="row"><div class="k">{k}</div><div class="v">{v}</div></div>'
                   for k, v in rows)
    note = f'<div class="row"><div class="k"></div><div class="v s">{book.note}</div></div>' \
        if book.note else ""
    return f'<div class="mes-board">{head}{body}{note}</div>'


def _render_live_chart() -> None:
    """⚖️ 탭 맨 위의 트레이딩뷰 실시간 차트 — 셀렉트박스로 심볼을 바꾸고, 제목 오른쪽 🔄로 배지·차트를,
    🏷️로 지표 이름·값 범례를 켜고 끕니다."""
    with st.container(key="fp_chart_head"):
        head_col, reload_col, legend_col = st.columns([3.0, 0.85, 0.85], vertical_alignment="center")
        with head_col:
            md(
                '<div class="tv-head"><span class="tv-title">📈 실시간 차트</span>'
                '<span class="tv-live">LIVE CFD</span></div>')
        with reload_col:
            if st.button("🔄", key=CHART_REFRESH_KEY, help=CHART_REFRESH_HELP):
                refresh_live_chart()
        with legend_col:
            if st.button("🏷️", key=CHART_LEGEND_BTN_KEY, help=CHART_LEGEND_HELP):
                st.session_state[CHART_LEGEND_KEY] = not chart_legend_on()
                st.rerun()
    choice = st.selectbox(
        "실시간 차트 심볼",
        options=list(TV_CHARTS),
        index=list(TV_CHARTS).index(TV_DEFAULT),
        key="fp_chart_symbol",
        label_visibility="collapsed",
        help="무료 트레이딩뷰 CFD 차트는 주중 24시간 실시간입니다. '나스닥100 ↔ 다우'·"
             "'S&P500 ↔ 나스닥100'은 앞 지수 차트에 뒤 지수를 비교선(같은 %축)으로 겹쳤고, "
             "'비율'은 두 지수의 비율(스프레드) 차트라 일봉만 열립니다.",
    )
    _embed_live_chart(choice)
    md(
        '<div class="tv-note">실시간 CFD 참고 차트 (무료 · 주중 24시간 실시간 · 20·60 이평선 + RSI 14(노란 시그널선 포함) 기본 적용). '
        '두 이평선은 트레이딩뷰가 색을 모두 파란색 계열로 고정해 두어 색만으로는 구분이 안 됩니다 — '
        '제목 오른쪽 <b>🏷️</b>를 누르면 차트 왼쪽 위에 <b>MA 20 · MA 60 · RSI</b> 이름과 지금 값이 떠서 어느 선인지 확인할 수 있습니다. '
        '트레이딩뷰 앱에서 직접 비율 차트를 보시려면 검색창에 <b>US100/US30</b> · '
        '<b>US500/US30</b> · <b>US500/US100</b>을 입력하세요.</div>')


def _ratio_boxes(pair) -> str:
    """금액 · 변동성 · ATR 중립 계약 비율 3칸."""
    boxes = ""
    for title, plan, hint in (
        ("금액 중립", pair.money, "명목가치 균형"),
        ("변동성 중립", pair.vol, "20일 수익률 σ"),
        ("ATR 중립", pair.atr, "20일 일중폭"),
    ):
        boxes += (
            f'<div class="fp-box"><div class="k">{title}</div>'
            f'<div class="v">{plan.base_n} : {plan.quote_n}</div>'
            f'<div class="s">{hint} · 차이 {plan.mismatch_pct:+.1f}%</div></div>'
        )
    return f'<div class="fp-grid">{boxes}</div>'


def _pair_stats_html(pair) -> str:
    """스프레드 숫자 한 줄 — 탭·4분할 공용."""
    return (
        f'<div class="fp-stats">현재 <b>{pair.spread_now:.4f}</b> · '
        f'20일선 {pair.spread_ma20:.4f} · 괴리 <b>{pair.spread_dev_pct:+.2f}%</b> · '
        f'RSI14 <b>{pair.spread_rsi:.1f}</b> · '
        f'{pair.spread_points}일 범위 {pair.spread_min:.4f} ~ {pair.spread_max:.4f}</div>')


def _pair_verdict_html(pair) -> str:
    """스프레드 자리 판정 상자."""
    note = f'<div class="n">{pair.verdict_note}</div>'
    return (
        f'<div class="fp-verdict {pair.verdict_key}">'
        f'<div class="t">{pair.verdict_title}</div>'
        f'<div class="a">{pair.verdict_action}</div>{note}</div>')


def _render_pair(pair) -> None:
    """페어 한 쌈 — 비율 3종 · 계약 입력기 · 스프레드 차트 · 자리 판정."""
    md(
        f'<div class="app-sub">{pair.base_name}({pair.base}) ↔ {pair.quote_name}({pair.quote}) · '
        f'스프레드 <b>{pair.spread_label}</b> 기준</div>')
    md(_ratio_boxes(pair))

    # 계약 수 입력기 (기준 다리에 넣을 계약 수 -> 상대 다리 계약 수)
    n_col, res_col = st.columns([1.05, 2.95], vertical_alignment="center")
    with n_col:
        count = st.number_input(
            f"{pair.base} 계약 수",
            min_value=1, max_value=50, value=1, step=1,
            # 기준 코드는 MES가 두 페어에서 겹치므로 페어 라벨로 키를 나눈다
            key=f"fp_n_{pair.spread_label.replace('/', '_')}",
            help=f"{pair.base}에 넣으려는 계약 수를 바꾸면 {pair.quote} 쪽 권장 계약 수가 같이 바뀝니다.",
        )
    plans = (
        ("금액 중립", pair.money),
        ("변동성 중립", pair.vol),
        ("ATR 중립", pair.atr),
    )
    with res_col:
        for name, plan in plans:
            raw = plan.quote_contracts(count)
            md(
                f"**{name}** · {pair.base} {count} → {pair.quote} **{max(1, round(raw))}계약** "
                f"<span class='scr-dim'>(계산값 {raw:.2f})</span>")

    # 하루 예상 흔들림 (ATR 중립 비율의 상대 계약 수 기준)
    atr_q = max(1, round(pair.atr.quote_contracts(count)))
    base_swing = pair.base_dollar_atr * count
    quote_swing = pair.quote_dollar_atr * atr_q
    gap = (quote_swing - base_swing) / base_swing * 100 if base_swing else 0.0
    md(
        f'<div class="fp-swing">🕯️ <b>하루 예상 흔들림</b>(1계약 하루 평균) — '
        f'{pair.base} {count}계약 <b>{_usd(base_swing)}</b> · '
        f'{pair.quote} {atr_q}계약 <b>{_usd(quote_swing)}</b> '
        f'(차이 {gap:+.1f}%)</div>')

    # 스프레드(상대 강도) 차트 + 지표
    st.image(pair.chart_png, width="stretch")
    md(_pair_stats_html(pair))
    md(_pair_verdict_html(pair))


def _render_pair_help() -> None:
    """계산 기준·판정 기준 안내."""
    with st.expander("계산 기준 자세히 보기"):
        st.markdown(
            "**1계약 명목가치**  \n"
            "종가 × 계약 승수. MNQ = `NQ=F` × $2, MES = `ES=F` × $5, MYM = `YM=F` × $0.5.\n\n"
            "**금액 중립**  \n"
            "두 다리의 명목가치가 같아지는 가장 가까운 정수비(기준 1~3계약 대 상대 1~8계약). "
            "차이는 기준 다리 기준 %입니다.\n\n"
            "**변동성 중립**  \n"
            "최근 20거래일 일간 수익률 표준편차(σ) × 명목가치 = 1계약 하루 달러 변동. 이 값이 같아지는 비율.\n\n"
            "**ATR 중립(일중폭)**  \n"
            "최근 20거래일 `(고가-저가)/종가` 평균 × 명목가치가 같아지는 비율. 고전 ATR(True Range)이 아니라 "
            "갭을 빼고 그날 안에서 움직인 폭만 봅니다 — 하루 안에 끝내는 운용에 맞춘 값입니다.\n\n"
            "**하루 예상 흔들림**  \n"
            "명목가치 × 일중 평균 변동폭(%). 두 다리 값이 비슷하면 하루 안에서 양쪽 손익이 상쇄되기 쉽습니다.\n\n"
            "**스프레드**  \n"
            "기준/상대 종가 비율(예: NQ/YM · ES/NQ). 20일선 대비 괴리율(%)과 Wilder RSI(14)로 자리를 봅니다.\n\n"
            "**배지와 아래 계산값의 시세**  \n"
            "차트 바로 위 배지는 미국 본장에 현물 지수(`^NDX`·`^GSPC`·`^DJI`, 지연 0~1초), "
            "장외에 선물(`ES=F`·`NQ=F`·`YM=F`, 약 10분 지연)로 자동 바뀝니다. "
            "아래 계약 비율·스프레드 표와 차트는 선물 일봉 기준이라, 본장 중에는 배지 숫자와 "
            "소수점 아래에서 조금 다를 수 있습니다."
        )
        st.markdown(
            "**📋 MES 작전판**  \n"
            "· **전일 고저**: 직전에 끝난 ES=F 일봉의 고가·저가·종가(오늘이 아직 장중이면 그 앞 봉).  \n"
            "· **야간 고저**: 전일 미국장 마감(16:00 ET)부터 당일 개장(09:30 ET)까지 — 아시아장이 "
            "포함되고, 개장 전이면 지금까지로 늘어납니다.  \n"
            "· **ATR OCO 폭**: Wilder ATR(14) × 1.0·1.5(손절) / 3.0(익절)을 포인트와 "
            "MES 1계약 달러($5 × pt)로 표시합니다. 15분 ATR이 실제 진입 폭이고, "
            "일봉 ATR은 하루 단위로 넓게 볼 때의 폭입니다. **15분 20선은 넣지 않았습니다**(차트에서 "
            "보는 값과 겹치지 않게).  \n"
            "· 시세를 못 받으면 그 칸만 안내를 띄우고 앱은 그대로 돌아갑니다."
        )
        st.markdown(
            "**🚫 지표 발표 전후 30분**  \n"
            "FOMC·CPI·NFP·PPI처럼 호가가 비는 지표는 발표 30분 전부터 30분 뒤까지 **진입 금지**로 "
            "표시합니다(이미 든 포지션 청산은 별개). 오늘 예정된 지표가 있으면 몇 시간·몇 분 뒤인지, "
            "없으면 다음 지표가 언제인지 한 줄로 보여 줍니다. 시각은 전부 KST입니다."
        )
        st.markdown(
            "**판정 기준**(앞 지수 = 기준, 뒤 지수 = 상대)  \n"
            "· 20일선 대비 **-1% 이하** 또는 RSI **42 미만** → 기준 지수가 상대 지수보다 눌린 자리 (기준 롱 + 상대 숏 참고)  \n"
            "· 20일선 대비 **+1% 이상** 그리고 RSI **62 초과** → 기준 지수 단기 과열 (기준 숏 + 상대 롱 참고)  \n"
            "· 그 외 → 중립 구간(추세 추종 또는 관망). 괴리와 RSI가 서로 반대면 '신호 엇갈림'으로 표시합니다."
        )
        st.caption(
            "비율은 지금 시세의 명목가치로 계산한 참고값입니다. 실제 주문 단위·증거금·틱 크기는 "
            "브로커 안내를 확인하고, 스프레드에는 손절선을 먼저 정해 두세요."
        )


def render_futures_pair_tab() -> None:
    # 최상단 — 지표 발표 전후 30분 '진입 금지' 배지와 📋 MES 작전판(전일·야간 고저 + ATR OCO 폭)
    _render_event_badge()
    md(_mes_board_html(_mes_playbook_safe()))

    _tab_intro(
        "마이크로 선물 계약 비율과 스프레드 자리를 보는 판입니다.",
        "같은 미국 지수를 **마이크로 선물**로 나눠 담는 양방향 참고판입니다. 명목가치·변동성·일중폭 "
        "기준 **계약 비율**과 스프레드(NQ/YM · ES/YM · ES/NQ)의 20일선 괴리율·RSI로 "
        "지금이 어느 쪽으로 눌린 자리인지 봅니다.\n\n"
        "맨 위 **실시간 차트**는 트레이딩뷰 CFD(무료 24시간)로 바로 띄우고, 차트 바로 위 배지에 "
        "지금 20일선 괴리율·RSI가 뜨며 **1분마다 저절로** 다시 계산합니다. 미국 본장에는 "
        "지연 0~1초 **현물 지수**, 장외에는 **선물**로 자동 바뀝니다. 계산·판정 기준은 "
        "맨 아래 '계산 기준 자세히 보기'에 정리해 두었습니다.\n\n"
        "맨 위 줄은 **지표 발표 ±30분 진입 금지** 배지이고, 그 아래 **MES 작전판**에 "
        "전일(직전 세션) 고·저·종가와 야간(전일 미국장 마감 → 당일 개장) 고·저, "
        "일봉·15분봉 ATR(14) 기준 OCO 권장 폭이 MES 1계약 달러로 함께 뜨습니다.",
    )

    _render_live_chart()

    clicked = st.button("⚖️ 지금 비율·스프레드 계산", type="primary",
                        width="stretch", key="fp_load")
    clicked = _stale_state("fp_state") or clicked
    state = st.session_state.get("fp_state")
    if not clicked and state is None:
        st.info(
            "버튼을 누르면 MNQ·MES·MYM의 명목가치로 **금액·변동성·ATR 중립 계약 비율**을 내고, "
            "NQ/YM·ES/YM·ES/NQ 스프레드의 20일선 괴리율과 RSI로 **지금 자리**를 판정합니다 "
            f"(하루 단위 운용 기준 · {PAIR_CACHE_SECONDS // 60}분 캐시)."
        )
        _render_pair_help()
        return

    if clicked:
        with st.spinner("마이크로 선물 시세와 스프레드를 계산하는 중…"):
            try:
                snap = load_pair_snapshot()
            except DataError as exc:
                st.error(f"마이크로 선물 데이터를 가져오지 못했습니다: {exc}")
                return
            except Exception as exc:  # noqa: BLE001
                st.error(f"페어 계산 중 문제가 생겼습니다: {exc}")
                with st.expander("오류 자세히 보기"):
                    st.code(traceback.format_exc())
                return
        state = {"snap": snap, "at": kst_hm(),
                 "token": data_refresh_token()}
        st.session_state["fp_state"] = state

    snap = state["snap"]
    md(
        f'<div class="fp-asof">기준일 <b>{snap.asof}</b> 종가 · 출처 {snap.source} · '
        f'<b>{state["at"]} KST</b> 계산 · 계약 승수는 CME 마이크로 기준(MNQ ×2 · MES ×5 · MYM ×0.5)</div>')

    rows = ""
    for inst in snap.instruments.values():
        rows += (
            f'<div class="fp-inst">'
            f'<div class="fp-inst-name">{inst.code} {inst.name}'
            f'<span class="fp-dim">{inst.ticker} · 승수 {inst.multiplier:g}</span></div>'
            f'<div class="fp-inst-metrics">종가 {inst.close:,.2f} · '
            f'명목가치 <b>{_usd(inst.notional)}</b></div>'
            f'<div class="fp-inst-sub">20일 σ {inst.ret_std_pct:.2f}% · '
            f'일중폭 {inst.atr_pct:.2f}% · 1계약 하루 예상 {_usd(inst.dollar_atr)}</div>'
            f'</div>'
        )
    md(rows)
    for warning in snap.warnings:
        st.caption(f"⚠️ {warning}")

    pair_tabs = st.tabs([p.title for p in snap.pairs])
    for tab, pair in zip(pair_tabs, snap.pairs):
        with tab:
            _render_pair(pair)

    md('<hr class="sep">')
    md(
        f'<div class="fp-note">🕒 <b>시간대</b> — {SESSION_NOTE}</div>')
    md(
        f'<div class="fp-note">📌 {SPREAD_NOTE} · 하루 예상 흔들림은 일봉 일중폭 기준이라 갭·야간 변동, '
        '수수료·증거금은 반영하지 않았습니다.</div>')
    _render_pair_help()


# --------------------------------------------------------------------------
# 탭 5: 🗺️ 시장 지도
# --------------------------------------------------------------------------
# 오른쪽 아래 지도 칸도 스스로 다시 그린다(fragment run_every=MM_REFRESH_SECONDS).
# 캐시를 갱신 주기보다 짧게 두어 매번 새 값이 나오고, 같은 값을 다시 그리며 낭비하지 않는다.
MM_REFRESH_SECONDS = 300     # 지도 칸 자동 갱신 주기(5분)
MM_CACHE_SECONDS = 270       # 시장 지도 데이터 재사용(4분 30초) — 갱신 주기보다 짧다
MM_DRAWN_KEY = "quad_map_drawn"   # 지도 칸을 한 번이라도 그렸는지(첫 그림만 spinner)


@st.cache_data(ttl=MM_CACHE_SECONDS, show_spinner=False)
def load_market_map(market: str):
    """시장 하나의 지수·섹터·주도주 묶음. MM_CACHE_SECONDS 동안 재사용."""
    return collect_market(market)


def _mm_sec_html(title: str, sub: str = "") -> str:
    sub_html = f'<span class="s">{sub}</span>' if sub else ""
    return (f'<div class="mm-sec"><span class="bar"></span>'
            f'<span class="t">{title}</span>{sub_html}</div>')


def _mm_index_html(rows) -> str:
    cards = []
    for row in rows:
        cards.append(
            f'<div class="mm-idx">'
            f'<div class="mm-idx-top"><span class="mm-idx-name">{row["label"]}</span>'
            f'<span class="mm-badge {row["trend_key"]}">{row["trend"]}</span></div>'
            f'<div class="mm-idx-price">{row["price"]}</div>'
            f'<div class="mm-idx-pct {row["change_key"]}">{row["change"]}</div>'
            f'<div class="mm-idx-note">{row["note"]} · 20일 {row["ret20"]}</div>'
            f'</div>'
        )
    return f'<div class="mm-grid">{"".join(cards)}</div>'


def _mm_legend_html(snap) -> str:
    parts = []
    for quad in QUADRANTS:
        group = sorted([s for s in snap.sectors if s.quadrant == quad["key"]],
                       key=lambda s: -s.score)
        names = " · ".join(f"{s.short} {s.rel20:+.1f}" for s in group) or "지금은 없음"
        parts.append(f'<div class="q {quad["key"]}"><b>{quad["label"]}</b>{names}</div>')
    return f'<div class="mm-legend">{"".join(parts)}</div>'


def _mm_leader_html(cards) -> str:
    blocks = []
    for rank, card in enumerate(cards, 1):
        rows = "".join(
            f'<div class="mm-lead-row"><span class="n">{name}</span>'
            f'<span class="v {"up" if pct > 0 else ("down" if pct < 0 else "flat")}">'
            f'{pct:+.1f}%</span></div>'
            for name, pct in card.members
        )
        blocks.append(
            f'<div class="mm-lead">'
            f'<div class="mm-lead-top"><span class="mm-lead-rank">{rank}</span>'
            f'<span class="mm-lead-name">{card.name}</span>'
            f'<span class="mm-lead-q {card.quadrant_key}">{card.quadrant_label}</span></div>'
            f'<div class="mm-lead-rs">기준지수 대비 단기 <b>{card.rel20_text}</b> · '
            f'중기 <b>{card.rel60_text}</b> · {card.basis}</div>'
            f'{rows}</div>'
        )
    return "".join(blocks)


def _mm_plot(fig, key: str) -> None:
    """플롯리 차트 — 앱 다크 테마에 맞춰 도구막대 없이 그린다."""
    kwargs = dict(theme=None, config={"displayModeBar": False, "displaylogo": False}, key=key)
    try:
        st.plotly_chart(fig, width="stretch", **kwargs)
    except TypeError:            # 예전 Streamlit 호환
        st.plotly_chart(fig, use_container_width=True, **kwargs)


def _mm_help() -> None:
    md('<hr class="sep">')
    with st.expander("지도 읽는 법 · 계산 기준"):
        st.markdown(
            "**섹션 A · 주요 지수**  \n"
            "지수의 종가·오늘 등락률과 함께 20일선 대비 위치와 20일 흐름으로 "
            "**상승 추세 / 반등 / 횡보 / 조정 / 약세** 배지를 붙입니다."
        )
        st.markdown(
            "**섹션 B · 히트맵**  \n"
            "칸 크기는 시총을 압축한 고정 가중치입니다(가장 큰 칸과 작은 칸의 차이를 7배 안으로 "
            "줄여 작은 대표주 이름도 보이게 했습니다). 색은 고른 기준의 등락률이고 "
            "빨강은 상승, 파랑은 하락, 중립은 다크그레이입니다. "
            "색 범례는 값의 85분위로 잡아 하루 크게 오른 종목 하나가 색을 다 먹지 않게 했습니다. "
            "칸이 작아 이름이 안 보이면 칸을 눌러(탭) 이름·섹터·가격을 확인하세요."
        )
        st.markdown(
            "**섹션 C · RS 지도**  \n"
            "X축은 최근 20거래일, Y축은 최근 60거래일의 **기준지수 대비 초과수익(%p)** 입니다. "
            "0선보다 오른쪽·위면 그 기간에 기준지수보다 강했다는 뜻입니다. "
            "오른쪽 위 **🔥 주도**는 단기·중기 모두 강한 섹터, 왼쪽 위 **🌱 부상**은 중기는 강한데 "
            "단기가 눌린 섹터, 오른쪽 아래 **🔄 단기 반등**은 단기만 튼 섹터, "
            "왼쪽 아래 **❄️ 약세**는 둘 다 약한 섹터입니다. 버블 크기는 섹터 시총 가중치입니다."
        )
        st.markdown(
            "**섹션 D · 주도 섹터**  \n"
            "초과성과(단기 40% + 중기 60%)가 큰 섹터부터 4개를 골라, 그 안에서 오늘 가장 강한 "
            "대표주 3종목의 등락률을 보여 줍니다. 지수를 사는 사람이 '오늘 지수를 끌어올린 쪽'을 "
            "확인하는 용도입니다."
        )
        st.markdown(
            "**데이터**  \n"
            "국내 종목·지수는 네이버 금융, 해외 종목·ETF·지수는 Yahoo Finance 일봉 종가입니다. "
            "섹터 등락은 미국은 대표 ETF(XLK·XLC·XLY·XLF·XLV·XLI·XLE·XLP·XLU·XLB·XLRE), "
            "국내는 섹터 구성 종목의 평균입니다. 휴장일·지연으로 최근 거래일 값일 수 있습니다."
        )
        st.caption(DISCLAIMER)


def render_market_map_tab() -> None:
    _tab_intro(
        "지수·섹터·주도주로 <b>오늘의 주도 섹터</b>를 한눈에 봅니다.",
        "지수는 스트립 카드로, 섹터와 대표주는 **히트맵**과 **RS 지도**(상대강도 사분면)로, "
        "마지막에 **주도 섹터와 대표주**를 요약합니다. 무료 시세 5분 캐시라 5~15분 시차가 "
        "있습니다. 지도 읽는 법과 계산 기준은 맨 아래 '지도 읽는 법 · 계산 기준'에 있습니다.",
    )

    col_market, col_metric = st.columns([1.5, 1.0], vertical_alignment="bottom")
    labels = market_labels()
    with col_market:
        market = st.selectbox(
            "시장", options=list(labels), format_func=lambda k: labels[k],
            key="mm_market", label_visibility="collapsed",
        )
    with col_metric:
        metrics = metric_labels()
        metric = st.selectbox(
            "기준", options=list(metrics), format_func=lambda k: metrics[k],
            key="mm_metric", label_visibility="collapsed",
        )

    clicked = st.button("🗺️ 지금 시장 지도 그리기", type="primary", width="stretch", key="mm_load")
    clicked = _stale_state("mm_state") or clicked

    state = st.session_state.get("mm_state")
    if not clicked and state is None:
        st.info(
            "시장과 기준을 고르고 **🗺️ 지금 시장 지도 그리기**를 누르면, 그 순간의 일봉 종가로 "
            f"지수·섹터·주도주 지도를 그립니다(약 {(MM_CACHE_SECONDS + 59) // 60}분 캐시)."
        )
        _mm_help()
        return

    if clicked:
        with st.spinner("지수·섹터·대표주 일봉을 받아 지도를 그리는 중…"):
            try:
                snap = load_market_map(market)
            except MarketMapError as exc:
                st.error(f"시장 지도를 만들지 못했습니다: {exc}")
                _mm_help()
                return
            except Exception as exc:  # noqa: BLE001
                st.error(f"시장 지도를 만드는 중 문제가 생겼습니다: {exc}")
                with st.expander("오류 자세히 보기"):
                    st.code(traceback.format_exc())
                return
        state = {"market": market, "snap": snap, "at": kst_hm(),
                 "token": data_refresh_token()}
        st.session_state["mm_state"] = state

    snap = state["snap"]
    if state["market"] != market:
        st.info("시장을 바꿨습니다. **🗺️ 지금 시장 지도 그리기**를 누르면 그 시장으로 다시 그립니다.")

    render_market_body(snap, metric, state["at"])


def render_market_body(snap, metric: str, asof_at: str, *, compact: bool = False,
                       assume_width: int | None = None) -> None:
    """시장 지도 본문 — 지수·섹터 히트맵·RS 지도·주도 섹터. 5번 탭과 4분할 칸이 함께 쓴다.

    compact=True는 4분할 오른쪽 아래 칸용 — 지수 스트립·RS 지도·주도 섹터·도움말을 접고
    히트맵(높이 QUAD_MAP_HEIGHT)과 색 안내만 보인다. 지도의 색 규칙·계산은 같은 함수.
    assume_width는 히트맵이 라벨 폭을 가늠할 때 쓰는 칸 폭이다(4분할은 좌우 비율만큼 좁힌다).
    """
    asof = snap.asof.isoformat() if snap.asof else "-"
    metrics = metric_labels()
    if compact:
        pass   # 4분할 칸의 기준일·시각은 제목 칸(render_quad_view)에서 함께 그린다
    else:
        md(
            f'<div class="fp-asof">기준일 <b>{asof}</b> 종가 · {snap.label} '
            f'<b>{snap.ok_count}종목</b> / {len(snap.sectors)}섹터 · '
            f'<b>{asof_at} KST</b> 기준 · {snap.elapsed:.1f}초 · 출처 {snap.source}</div>')

    # ---- 섹션 A: 지수 현황
    if not compact:
        md(_mm_sec_html("주요 지수", "오늘 등락률 · 추세 배지"))
        md(_mm_index_html(index_rows(snap)))

    # ---- 섹션 B: 히트맵 (4분할 칸은 제목 줄을 위에서 합쳤으므로 섹션 제목을 뺀다)
    if not compact:
        md(_mm_sec_html("섹터·주도주 히트맵",
                        f"{metrics[metric]} 기준 · 칸 크기 = 시총 가중치"))
    try:
        heat = build_heatmap_figure(
            snap, metric,
            height=QUAD_MAP_HEIGHT if compact else 560,
            assume_width=(assume_width or QUAD_MAP_ASSUME_WIDTH) if compact else None,
            background=HEATMAP_BG,   # 투명 금지 — 브라우저 강제 다크가 밝게 칠하는 자리
        )
        _mm_plot(heat, "quad_mm_heat" if compact else "mm_heat")
    except Exception as exc:  # noqa: BLE001
        st.warning(f"히트맵을 그리지 못했습니다: {exc}")
    if not compact:
        # 4분할 칸은 히트맵 아래 색 막대(오늘 등락률 -3.3% ~ +3.3%)가 같은 안내를 하므로 뺀다
        md(
            '<div class="mm-hint">빨강 = 상승, 파랑 = 하락, 회색 = 보합 근처. '
            '칸이 작아 이름이 안 보이면 칸을 눌러 확인하세요.</div>')

    if compact:
        if QUAD_MAP_SHOW_RS:
            try:
                rs = build_rs_map_figure(snap, height=QUAD_MAP_HEIGHT)
                _mm_plot(rs, "quad_mm_rs")
            except Exception as exc:  # noqa: BLE001
                st.warning(f"RS 지도를 그리지 못했습니다: {exc}")
        return

    # ---- 섹션 C: RS 지도
    md(_mm_sec_html("섹터 RS 지도", f"{snap.benchmark_name} 대비 초과수익"))
    try:
        rs = build_rs_map_figure(snap)
        _mm_plot(rs, "mm_rs")
    except Exception as exc:  # noqa: BLE001
        st.warning(f"RS 지도를 그리지 못했습니다: {exc}")
    md(_mm_legend_html(snap))

    # ---- 섹션 D: 주도 섹터 요약
    cards = leader_cards(snap, top_n=4)
    md(_mm_sec_html("지금 강한 주도 섹터", "초과성과 상위 · 대표주 오늘 등락률"))
    if cards:
        md(_mm_leader_html(cards))
    else:
        st.info("초과성과를 계산할 섹터가 없습니다.")

    if snap.warnings:
        md(
            '<div class="mm-warn">⚠️ ' + "<br>".join(snap.warnings) + "</div>")
    _mm_help()


# --------------------------------------------------------------------------
# 🧩 4분할 모드 (?view=quad)
#   갤럭시탭을 가로로 눕혀 한 화면에 네 칸 — 왼쪽 위·아래는 페어/단독(그때그때 선택),
#   오른쪽 위는 추세 차트, 오른쪽 아래는 시장 지도. 기존 탭의 렌더 함수를 compact로
#   그대로 불러 쓰므로, 탭을 고치면 4분할도 같이 바뀐다.
# --------------------------------------------------------------------------
QUAD_CSS = """
<style>
/* 이 화면은 이미 어두운 테마 — 삼성 인터넷 같은 브라우저의 '웹사이트 강제 어둡게'가
   페이지를 밝은 문서로 보고 색을 뒤집지 않도록 어두운 스킴임을 먼저 알린다. */
:root { color-scheme: dark; }
/* 히트맵은 그림 안에서도 바탕을 칠하지만, 다시 그려지는 사이에도 밝은 자리가 비치지 않게 상자에도 같은 색 */
.st-key-quad_cell_map [data-testid="stPlotlyChart"],
.st-key-quad_cell_map .js-plotly-plot,
.st-key-quad_cell_map .js-plotly-plot .plot-container { background: #0A0C0B !important; }
/* 4분할은 화면 폭·높이를 꽉 쓴다 — 1280×720 한 화면에 네 칸이 스크롤 없이 들어오게 압축 */
[data-testid="stMainBlockContainer"], .block-container {
  max-width: 100% !important;
  padding: .3rem .6rem .25rem .6rem !important;
}
[data-testid="stHeader"] { height: 0 !important; min-height: 0 !important; }
/* 블록 사이 간격을 촘촘하게 (기본값은 칸 사이가 넓다) */
[data-testid="stMainBlockContainer"] div[data-testid="stVerticalBlock"] { gap: .2rem !important; }
[data-testid="stMainBlockContainer"] div[data-testid="stVerticalBlock"] > * { flex-shrink: 0; }
[data-testid="stMainBlockContainer"] div[data-testid="stHorizontalBlock"] { gap: .4rem !important; }
[data-testid="stMainBlockContainer"] [data-testid="stButton"] { margin: 0; }
/* 위 막대 — 제목 + 탭으로 + 새로고침을 약 30px 한 줄로 */
.q-head { display: flex; align-items: center; gap: .4rem; height: 1.75rem; box-sizing: border-box;
  padding: 0 .5rem; border-radius: 10px; border: 1px solid var(--line);
  background: linear-gradient(180deg, rgba(255,255,255,.06), rgba(255,255,255,.02)); }
.q-head .t { font-size: .95rem; font-weight: 800; color: #EDF4EF; white-space: nowrap; }
.q-head .tag { font-size: .58rem; font-weight: 800; color: #0E1404; border: none;
  background: linear-gradient(180deg, #D9F87C, #A7D437); border-radius: 999px; padding: .04rem .4rem; }
.st-key-quad_to_tabs button, .st-key-quad_refresh button {
  min-height: 1.75rem !important; height: 1.75rem !important;
  padding: 0 .45rem !important; font-size: .72rem !important; line-height: 1 !important;
}
/* 칸 제목 줄 — 한 줄로, 넘치면 말줄임 */
.q-cap { display: flex; align-items: center; gap: .3rem; font-size: .74rem; font-weight: 800;
  color: #EDF4EF; white-space: nowrap; overflow: visible; margin: 0; line-height: 1.2; }
.q-cap .bar { width: 3px; height: .74rem; background: var(--gold); border-radius: 2px; flex: 0 0 auto; }
.q-cap .s { font-size: .6rem; font-weight: 600; color: #74857D; line-height: 1.6; }
/* 두 줄 제목(시장 지도 + 기준일·시각) — 줄 높이를 줘 작은 글씨 위가 잘리지 않게 */
.q-cap-2 { align-items: flex-start; }
.q-cap-2 .t { display: flex; flex-direction: column; line-height: 1.2; }
.q-cap-2 .s { font-size: .55rem; line-height: 1.55; }
/* 실시간 여부 — 본장 현물은 초록(정상), 장외 선물은 라임 */
.rt-live { color: var(--ok); font-weight: 750; }
.rt-delayed { color: var(--gold); font-weight: 750; }
/* 실시간 차트 위 괴리율·RSI 배지 — 한 줄(활성 페어 + 짧은 기준 시각) */
.st-key-quad_badge_quad_top, .st-key-quad_badge_quad_bottom { min-height: 1.35rem; }
.q-live { display: flex; align-items: center; gap: .4rem; white-space: nowrap; overflow: hidden; }
.q-live .fp-gap { margin: 0; flex: 0 0 auto; }
.q-live .fp-gap .g { font-size: .64rem; padding: .1rem .36rem; gap: .22rem; }
.q-live-note { font-size: .58rem; font-weight: 650; color: #74857D; overflow: hidden;
  text-overflow: ellipsis; }
/* 오른쪽 위 — 4대 지수 판정을 얇은 카드 네 장으로 가로 한 줄 (2026-12-05 사용자 요청).
   카드 폭이 열 폭의 1/4이라 글자를 카드 폭에 비례해 줄인다(cqw + clamp).
   브라우저가 컨테이너 쿼리를 몰라도 위의 px 폴백(.n .76rem …)으로 그려진다. */
.q-tc-row { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: .3rem;
  container-type: inline-size; }
.q-tc { border: 1px solid var(--line); border-radius: 11px; padding: .3rem .38rem .28rem .38rem;
  background: linear-gradient(180deg, rgba(255,255,255,.06), rgba(255,255,255,.018));
  box-shadow: inset 0 1px 0 rgba(255,255,255,.06);
  min-width: 0; min-height: 4.3rem; overflow: hidden;
  display: flex; flex-direction: column; justify-content: center; gap: .05rem; }
.q-tc.long { border-color: #4A2323; background: linear-gradient(180deg, rgba(255, 77, 77, .13), rgba(255, 77, 77, .02)); }
.q-tc.short { border-color: #22364D; background: linear-gradient(180deg, rgba(77, 163, 255, .13), rgba(77, 163, 255, .02)); }
.q-tc.neutral { border-color: #333E39; background: linear-gradient(180deg, rgba(196, 211, 203, .09), rgba(196, 211, 203, .02)); }
/* 지수명(왼쪽) + 등락률(오른쪽) — 한 줄, 이름이 길면 말줄임 */
.q-tc .n { display: flex; align-items: baseline; justify-content: space-between; gap: .2rem;
  font-size: .76rem; font-size: clamp(.5rem, 3.1cqw, .76rem);
  font-weight: 800; color: #EDF4EF; white-space: nowrap; overflow: hidden; line-height: 1.25; }
.q-tc .n .full { overflow: hidden; text-overflow: ellipsis; }
.q-tc .n .abbr { display: none; }
.q-tc .n i { font-style: normal; flex: 0 0 auto; font-size: .58rem;
  font-size: clamp(.44rem, 2.3cqw, .58rem); font-weight: 700; }
.q-tc .n i.up { color: var(--up); }
.q-tc .n i.down { color: var(--down); }
.q-tc .n i.flat { color: var(--flat); }
/* 현재가 — 줄바꿈·말줄임 없이 통째로 보이게 카드 폭에 맞춰 줄인다 */
.q-tc .p { font-size: .84rem; font-size: clamp(.52rem, 2.8cqw, .84rem);
  font-weight: 800; color: #D2E0D9; font-variant-numeric: tabular-nums;
  white-space: nowrap; line-height: 1.2; }
/* 판정 — 아이콘 + 롱/숏 + n/4 (+ 강도 미터, 좁으면 컨테이너 쿼리가 감춤) */
.q-tc .v { font-size: .72rem; font-size: clamp(.46rem, 2.6cqw, .72rem); font-weight: 850;
  white-space: nowrap; display: flex; align-items: center; gap: .16rem; line-height: 1.3; }
.q-tc .v .ic { flex: 0 0 auto; }
.q-tc.long .v { color: #FF8A8A; }
.q-tc.short .v { color: var(--down-soft); }
.q-tc.neutral .v { color: #D6E2DA; }
.q-tc.long.s4 .v { color: #FF3B3B; }
.q-tc.short.s4 .v { color: var(--down); }
.q-tc .v .tc-pips { margin-left: .18rem; flex: 0 0 auto; }
.q-tc .v .tc-pips i { width: .28rem; height: .28rem; }
.q-tc .e { font-size: .55rem; color: #FFC061; margin-top: .06rem; white-space: nowrap;
  overflow: hidden; text-overflow: ellipsis; }
/* 좁은 카드 줄 — 지수명을 짧게(S&P·나스닥), 강도 미터는 감춘다(숫자 n/4가 같은 강도를 말한다) */
@container (max-width: 430px) {
  .q-tc { padding: .24rem .3rem .22rem .3rem; gap: .02rem; min-height: 3.9rem; }
  .q-tc .n .full { display: none; }
  .q-tc .n .abbr { display: inline; overflow: hidden; text-overflow: ellipsis; }
  .q-tc .v .tc-pips { display: none; }
  /* 좁은 카드에서는 아이콘을 빼고 글자만 — 8~10px 이모지는 작다 */
  .q-tc .v .ic { display: none; }
}
/* 카드가 60px 아래로 내려가는 극단적 좁은 폭(세로 태블릿 7:3) — 이름과 등락률을 두 줄로 내린다 */
@container (max-width: 300px) {
  .q-tc .n { flex-wrap: wrap; justify-content: flex-start; }
  .q-tc .n .abbr { flex: 0 0 auto; }
}
.q-asof { font-size: .58rem; color: #74857D; margin: 0; line-height: 1.3;
  white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
/* 칸 안에서는 기존 탭의 카드·글자를 한 단계 작게 줄인다(같은 마크업, 크기만 조절) */
[class*="st-key-quad_cell_"] .tc-head { margin: 0; }
[class*="st-key-quad_cell_"] .tc-name { font-size: .82rem; }
[class*="st-key-quad_cell_"] .tc-price { font-size: .88rem; }
[class*="st-key-quad_cell_"] .tc-meta { font-size: .6rem; }
.q-verdict { padding: .3rem .5rem .28rem .5rem !important; margin: .06rem 0 0 0 !important; border-radius: 10px; }
.q-verdict .tc-vd-title { font-size: .8rem; }
.q-verdict .tc-vd-score { font-size: .64rem; margin: .06rem 0 .1rem 0; }
.q-verdict .tc-vd-action { font-size: .68rem; margin-top: .1rem; padding: .18rem .4rem; border-radius: 7px; }
.q-verdict .tc-tf-pair { margin-top: .1rem; gap: .22rem; }
.q-verdict .tc-tf-chip { font-size: .58rem; padding: .08rem .32rem; }
[class*="st-key-quad_cell_"] .mm-hint { font-size: .6rem; margin: .04rem 0 0 0; }
/* 4분할 왼쪽 차트 선택 + 봉 주기 — 좁은 칸에서도 줄바꿈 없이 한 줄(종목 2/3 · 봉 주기 1/3) 고정 */
div.st-key-quad_live_row_top [data-testid="stHorizontalBlock"],
div.st-key-quad_live_row_bottom [data-testid="stHorizontalBlock"] {
  flex-direction: row !important; flex-wrap: nowrap !important;
  align-items: center !important; gap: .32rem !important; width: 100% !important;
}
div.st-key-quad_live_row_top [data-testid="stColumn"],
div.st-key-quad_live_row_bottom [data-testid="stColumn"] {
  width: auto !important; min-width: 0 !important; max-width: none !important;
}
div.st-key-quad_live_row_top [data-testid="stColumn"]:first-child,
div.st-key-quad_live_row_bottom [data-testid="stColumn"]:first-child {
  flex: 2 1 0 !important;
}
div.st-key-quad_live_row_top [data-testid="stColumn"]:last-child,
div.st-key-quad_live_row_bottom [data-testid="stColumn"]:last-child {
  flex: 1 1 0 !important;
}
/* 폰 폭에서는 열이 세로로 쌓이므로 비율 상자를 감촌다(상단 막대가 한 줄 더 늘지 않게) */
@media (max-width: 699px) {
  .st-key-quad_split_pick { display: none !important; }
}
/* 얇은 판정 카드 칸의 아래 여백은 미디어 쿼리에서 0으로 지운다 — 카드 한 줄 아래로
   시장 지도가 바로 이어지게(2026-12-05 네 장 일렬 배치). */
.st-key-quad_cell_trend { padding-bottom: 0; }
/* 칸 제목 옆 선택 상자 — 좁은 칸에서도 글자가 넘치지 않게 낮게(높이 28px) */
[data-testid="stMainBlockContainer"] [data-testid="stSelectbox"] { margin-bottom: 0; }
[data-testid="stMainBlockContainer"] [data-testid="stSelectbox"] div[data-baseweb="select"] { min-height: 1.75rem; }
[data-testid="stMainBlockContainer"] [data-testid="stSelectbox"] div[data-baseweb="select"] * { font-size: .68rem !important; }
[data-testid="stMainBlockContainer"] [data-testid="stSelectbox"] div[data-baseweb="select"] > div { min-height: 1.75rem; padding-top: 0; padding-bottom: 0; }
[data-testid="stMainBlockContainer"] [data-testid="stSelectbox"] svg { width: .85rem; height: .85rem; }
/* 상단 막대의 좌우 비율 상자 — 28px 막대를 늘리지 않게 낮게(react-aria 콤보박스 기준) */
.st-key-quad_split_pick [data-testid="stSelectbox"] label { display: none; }
.st-key-quad_split_pick [data-testid="stSelectbox"],
.st-key-quad_split_pick [data-testid="stSelectbox"] .react-aria-ComboBox,
.st-key-quad_split_pick [data-testid="stSelectbox"] .react-aria-ComboBox > div {
  height: 1.75rem !important; min-height: 1.75rem !important; }
.st-key-quad_split_pick [data-testid="stSelectbox"] input { height: 1.75rem !important;
  min-height: 1.75rem !important; padding-top: 0 !important; padding-bottom: 0 !important;
  font-size: .7rem !important; }
.st-key-quad_split_pick [data-testid="stSelectbox"] button[aria-label="Open"] { height: 1.75rem !important; }
.st-key-quad_split_pick [data-testid="stSelectbox"] button[aria-label="Open"] svg { width: .85rem !important; height: .85rem !important; }

/* ────────────────────────────────────────────────────────────────────────
   화면 꽉 채우기 (태블릿·데스크톱) — 2026-12-05
   4분할 전체를 뷰포트 높이(100dvh)에 묶고, 네 칸이 남는 세로 공간을 나눠 갖는다.
   · 왼쪽 두 칸(실시간 차트)은 절반씩 — iframe이 자기 칸의 남는 높이를 그대로 쓴다
   · 오른쪽 위(판정 카드)는 자연 높이, 오른쪽 아래(히트맵)가 남는 높이 전부
   창 크기가 달라도(가로·세로 태블릿, 데스크톱) 아래 빈 공간이 생기지 않는다.
   폰처럼 좁은 화면은 이 묶음을 풀고 지금처럼 스크롤한다(칸이 너무 작아진다).
   ──────────────────────────────────────────────────────────────────────── */
@media (min-width: 700px) and (min-height: 480px) {
  html, body, [data-testid="stApp"], [data-testid="stAppViewContainer"] {
    height: 100vh !important; height: 100dvh !important;
    max-height: 100dvh !important; overflow: hidden !important;
  }
  [data-testid="stMain"], [data-testid="stMainBlockContainer"] {
    height: 100vh !important; height: 100dvh !important; min-height: 0 !important;
  }
  [data-testid="stMainBlockContainer"] {
    display: flex !important; flex-direction: column !important; box-sizing: border-box !important;
  }
  /* 최상위 세로 블록(머리 줄 + 칸 한 줄)이 남는 높이 전부 */
  [data-testid="stMainBlockContainer"] > [data-testid="stVerticalBlock"] {
    flex: 1 1 auto !important; min-height: 0 !important; height: 100% !important;
    display: flex !important; flex-direction: column !important;
  }
  [data-testid="stMainBlockContainer"] > [data-testid="stVerticalBlock"] > [data-testid="stLayoutWrapper"] {
    flex: 0 0 auto !important; min-height: 0 !important;
  }
  /* 네 칸을 담은 두 열 한 줄 = 남는 높이 전부 (머리 줄은 제 높이만) */
  [data-testid="stMainBlockContainer"] > [data-testid="stVerticalBlock"] > [data-testid="stLayoutWrapper"]:has(> [data-testid="stHorizontalBlock"]):not(:has(.q-head)) {
    flex: 1 1 0 !important; min-height: 0 !important;
  }
  [data-testid="stMainBlockContainer"] > [data-testid="stVerticalBlock"] > [data-testid="stLayoutWrapper"] > [data-testid="stHorizontalBlock"],
  [data-testid="stMainBlockContainer"] > [data-testid="stVerticalBlock"] > [data-testid="stLayoutWrapper"] > [data-testid="stHorizontalBlock"] > [data-testid="stColumn"],
  [data-testid="stMainBlockContainer"] > [data-testid="stVerticalBlock"] > [data-testid="stLayoutWrapper"] > [data-testid="stHorizontalBlock"] > [data-testid="stColumn"] > [data-testid="stVerticalBlock"] {
    height: 100% !important; min-height: 0 !important;
  }
  [data-testid="stMainBlockContainer"] > [data-testid="stVerticalBlock"] > [data-testid="stLayoutWrapper"] > [data-testid="stHorizontalBlock"] > [data-testid="stColumn"] > [data-testid="stVerticalBlock"] {
    display: flex !important; flex-direction: column !important;
  }
  /* 칸 상자 — 왼쪽 두 칸(실시간 차트)은 남는 높이를 반씩, 오른쪽은 위(얇은 판정 카드 한 줄)가
     자연 높이, 아래(시장 지도)가 남는 높이 전부를 갖는다(2026-12-05 사용자 요청: "4개를 일렬로").
     왼쪽 열의 중간선과 오른쪽 열의 구분선은 이제 같은 높이가 아니어도 된다(카드 줄이 얇아졌다). */
  [data-testid="stMainBlockContainer"] [data-testid="stLayoutWrapper"]:has(> .st-key-quad_cell_top),
  [data-testid="stMainBlockContainer"] [data-testid="stLayoutWrapper"]:has(> .st-key-quad_cell_bottom),
  [data-testid="stMainBlockContainer"] [data-testid="stLayoutWrapper"]:has(> .st-key-quad_cell_map) {
    flex: 1 1 0 !important; min-height: 0 !important;
  }
  [data-testid="stMainBlockContainer"] [data-testid="stLayoutWrapper"]:has(> .st-key-quad_cell_trend) {
    flex: 0 0 auto !important; min-height: 0 !important;
  }
  .st-key-quad_cell_top, .st-key-quad_cell_bottom,
  .st-key-quad_cell_map {
    height: 100% !important; min-height: 0 !important;
  }
  /* 얇은 판정 카드 칸 — 제목 줄과 카드 한 줄 모두 제 높이만(카드 줄이 남는 높이를 먹지 않게) */
  .st-key-quad_cell_trend { height: auto !important; min-height: 0 !important;
    padding-bottom: 0 !important; }
  .st-key-quad_cell_trend [data-testid="stMarkdownContainer"]:has(.q-tc-row) {
    margin-bottom: 0 !important;
  }
  /* 왼쪽 칸: 제목·배지는 제 높이, 트레이딩뷰 iframe이 남는 높이 전부 (화면이 크면 캔들·RSI도 커진다) */
  .st-key-quad_cell_top [data-testid="stLayoutWrapper"]:has(> [data-testid="stElementContainer"] iframe),
  .st-key-quad_cell_bottom [data-testid="stLayoutWrapper"]:has(> [data-testid="stElementContainer"] iframe) {
    flex: 1 1 0 !important; min-height: 0 !important;
  }
  .st-key-quad_cell_top [data-testid="stElementContainer"]:has(> iframe),
  .st-key-quad_cell_bottom [data-testid="stElementContainer"]:has(> iframe) {
    flex: 1 1 0 !important; height: 100% !important; min-height: 0 !important;
  }
  .st-key-quad_cell_top iframe, .st-key-quad_cell_bottom iframe {
    height: 100% !important; min-height: 0 !important; display: block !important;
  }
  /* 오른쪽 아래: 히트맵 그림이 남는 높이 전부 */
  .st-key-quad_cell_map [data-testid="stLayoutWrapper"]:has(.js-plotly-plot) {
    flex: 1 1 0 !important; min-height: 0 !important;
  }
  .st-key-quad_cell_map [data-testid="stElementContainer"]:has(.js-plotly-plot) {
    flex: 1 1 0 !important; height: 100% !important; min-height: 0 !important;
  }
  .st-key-quad_cell_map [data-testid="stFullScreenFrame"],
  .st-key-quad_cell_map [data-testid="stPlotlyChart"],
  .st-key-quad_cell_map .js-plotly-plot {
    flex: 1 1 0 !important; height: 100% !important; min-height: 0 !important;
  }
  /* 크기 맞춤용 iframe은 자리를 차지하지 않는다 */
  .st-key-quad_fit, .st-key-quad_fit > [data-testid="stVerticalBlock"] {
    height: 0 !important; min-height: 0 !important; overflow: hidden !important;
  }
  .st-key-quad_fit iframe { height: 0 !important; border: none !important; }
}

/* ────────────────────────────────────────────────────────────────────────
   폰 폭 전용 — 칸 사이 여백·칸 안쪽 여백·칸 높이 (2026-12-06 사용자 요청)
   "핸드폰에서 볼 때 네 개마다 간격이 너무 좁다, 간격과 한 칸의 간격을 조금 더
   넓고 좀 길게" — 갤럭시 탭(가로)은 지금이 딱 좋다고 했으므로 700px 이상은
   이 블록에 닿지 않는다. 폰 폭(699px 이하)에서만 간격·여백·차트 높이를 키운다.
   ──────────────────────────────────────────────────────────────────────── */
@media (max-width: 699px) {
  /* 네 칸 사이 — 왼쪽 열의 위·아래 칸, 그리고 왼쪽 열과 오른쪽 열 사이 */
  [data-testid="stMainBlockContainer"] [data-testid="stColumn"] > [data-testid="stVerticalBlock"]:has(> [data-testid="stLayoutWrapper"] > [class*="st-key-quad_cell_"]) {
    gap: .9rem !important;
  }
  [data-testid="stMainBlockContainer"] [data-testid="stHorizontalBlock"]:has(> [data-testid="stColumn"] [class*="st-key-quad_cell_"]) {
    gap: .9rem !important;
  }
  /* 머리 막대와 첫 칸 사이 — 기본 규칙(`div[data-testid=...]` = 0,2,1)보다
     선택자를 한 단계 세게 써야 이긴다 */
  [data-testid="stMainBlockContainer"] > div[data-testid="stVerticalBlock"] { gap: .6rem !important; }
  /* 칸 하나가 자기 높이를 갖고, 안쪽 여백만큼 내용이 들어앉는다 */
  div[data-testid="stMainBlockContainer"] div[class*="st-key-quad_cell_"] {
    height: auto !important; min-height: 0 !important;
    padding: .5rem .4rem !important; gap: .4rem !important;
  }
  /* 칸 안의 줄(제목·배지·차트·카드)이 눌려 다음 칸을 덮지 않게 — 폰에서 카드 줄이
     제 높이를 못 받아 아래 칸 제목 위로 넘치던 문제도 여기서 풀린다 */
  [class*="st-key-quad_cell_"] [data-testid="stLayoutWrapper"],
  [class*="st-key-quad_cell_"] [data-testid="stVerticalBlock"],
  [class*="st-key-quad_cell_"] [data-testid="stElementContainer"],
  [class*="st-key-quad_cell_"] [data-testid="stMarkdown"] { flex-shrink: 0 !important; }
  /* 칸 제목 줄(제목 + 선택 상자)의 칸이 높이를 0으로 잃어 제목이 잘리지 않게 */
  [class*="st-key-quad_cell_"] [data-testid="stHorizontalBlock"] > [data-testid="stColumn"],
  [class*="st-key-quad_cell_"] [data-testid="stHorizontalBlock"] > [data-testid="stColumn"] > [data-testid="stVerticalBlock"] {
    height: auto !important; min-height: 0 !important; flex: 0 0 auto !important;
  }
  /* 칸 제목(📈 추세 판정·🗺️ 시장 지도)이 한 줄 높이에 묶여 잘리지 않게 — 폰에서만.
     폰에서는 제목이 선택 상자 아래로 내려오는데, 그 자리의 칸 높이가 첫 줄 높이로
     굳어 둘째 줄이 잘리므로 최소 높이를 준다 */
  [class*="st-key-quad_cell_"] [data-testid="stHorizontalBlock"] > [data-testid="stColumn"]:has(.q-cap) {
    min-height: 1.9rem !important;
  }
  [class*="st-key-quad_cell_"] [data-testid="stMarkdown"]:has(.q-cap),
  [class*="st-key-quad_cell_"] [data-testid="stMarkdown"]:has(.q-cap) > div,
  [class*="st-key-quad_cell_"] [data-testid="stElementContainer"]:has(.q-cap) {
    height: auto !important; min-height: 1.9rem !important;
  }
  /* 실시간 차트 두 칸 — 폰에서는 세로로 조금 더 길게(225 → 280px) */
  .st-key-quad_cell_top [data-testid="stElementContainer"]:has(> iframe),
  .st-key-quad_cell_bottom [data-testid="stElementContainer"]:has(> iframe),
  .st-key-quad_cell_top iframe, .st-key-quad_cell_bottom iframe {
    height: 280px !important; min-height: 280px !important;
  }
  /* 시장 지도 칸 — 히트맵도 폰에서 조금 더 길게(322 → 400px). 늘어난 상자에 맞춰
     다시 그리는 일은 아래 quad_fit iframe이 맡는다(태블릿과 같은 방식).
     Streamlit이 그림 상자에 높이를 박아 두므로(322px) 그 부모 칸들까지 같이 늘린다 */
  .st-key-quad_cell_map [data-testid="stElementContainer"]:has(.js-plotly-plot),
  .st-key-quad_cell_map [data-testid="stLayoutWrapper"]:has(.js-plotly-plot),
  .st-key-quad_cell_map [data-testid="stFullScreenFrame"],
  .st-key-quad_cell_map [data-testid="stPlotlyChart"],
  .st-key-quad_cell_map .js-plotly-plot {
    height: 400px !important; min-height: 400px !important;
    flex: 0 0 auto !important;
  }
  /* 폰에서도 맞춤 iframe은 자리를 차지하지 않게(칸 높이가 바뀌면 resize를 보낸다) */
  .st-key-quad_fit, .st-key-quad_fit > [data-testid="stVerticalBlock"] {
    height: 0 !important; min-height: 0 !important; overflow: hidden !important;
  }
  .st-key-quad_fit iframe { height: 0 !important; border: none !important; }
}
</style>
"""


def open_quad_view() -> None:
    """탭 화면 위의 🧩 4분할 — 주소에 view=quad를 붙여 4분할 화면으로 넘어간다."""
    st.query_params["view"] = QUAD_VIEW_VALUE
    st.rerun()


def open_tabs_view() -> None:
    """4분할 위의 📑 탭으로 — 주소에서 view를 빼고 탭 화면으로 돌아간다."""
    try:
        if "view" in st.query_params:
            del st.query_params["view"]
    except Exception:  # noqa: BLE001 — 아주 옛 Streamlit
        pass
    st.rerun()


def quad_requested() -> bool:
    """주소에 ?view=quad 가 있으면 4분할 화면으로 그린다(없으면 지금과 같은 탭 화면)."""
    try:
        value = st.query_params.get("view", "")
    except Exception:  # noqa: BLE001 — 아주 옛 Streamlit
        try:
            value = st.experimental_get_query_params().get("view", [""])[0]
        except Exception:  # noqa: BLE001
            return False
    if isinstance(value, (list, tuple)):
        value = value[0] if value else ""
    return str(value).strip().lower() == QUAD_VIEW_VALUE


@st.cache_data(ttl=QUAD_TREND_CACHE_SECONDS, show_spinner=False)
def load_quad_trend_cards(tf: str) -> list[dict]:
    """4대 지수(코스피·S&P500·나스닥100·다우)의 한 주기 롱/숏 판정 — 3분 캐시.

    4분할 오른쪽 위 2×2 카드용이다. 판정은 추세 차트와 같은 judge_trend·summarize를
    그대로 쓰고(새 계산 없음), 한 지수가 실패해도 그 카드만 오류로 남기고 나머지는 그린다.
    """
    tf = pick_timeframe(tf)

    def one(name: str) -> dict:
        try:
            sym = find_symbol(name) or resolve_trend_symbol(name)
            if tf == INTRADAY_TF:
                bars, _ = load_intraday_bars(sym)
            elif tf == "주봉":
                _, bars, _ = load_timeframes(sym)
            else:
                bars, _, _ = load_timeframes(sym)
            return {"name": name, "summary": summarize(bars, tf),
                    "verdict": judge_trend(bars, tf), "error": ""}
        except Exception as exc:  # noqa: BLE001 — 카드 하나만 실패로 남긴다
            return {"name": name, "summary": None, "verdict": None, "error": str(exc)}

    with ThreadPoolExecutor(max_workers=len(QUAD_TREND_NAMES)) as pool:
        return list(pool.map(one, QUAD_TREND_NAMES))


# 얇은 카드에서 좁은 폭일 때 쓰는 짧은 지수명 — 컨테이너 쿼리가 .full/.abbr를 바꿔 단다
QUAD_CARD_SHORT_NAMES = {"코스피": "코스피", "S&P500": "S&P", "나스닥100": "나스닥", "다우": "다우"}


def _quad_trend_cards_html(rows: list, tf: str) -> str:
    """4대 지수 판정 — 얇은 카드 네 장을 가로 한 줄로 (2026-12-05 사용자 요청: "4개를 일렬로").

    카드 하나 = 지수명 + 등락률 / 현재가 / 판정(롱·숏 n/4 + 강도 미터). 판정 문구·색·강도는
    추세 차트와 같은 규칙(strength.label · strength.css · _tc_pips)이다. 오른쪽 열이 좁아지면
    QUAD_CSS의 컨테이너 쿼리가 지수명을 짧게(S&P·나스닥) 바꾸고 글자를 줄이며 강도 미터를 감춘다
    (`(n/4)`가 같은 강도를 숫자로 보여 주므로 좁은 폭에서도 판정이 읽힌다).
    """
    cards = []
    for row in rows:
        verdict = row.get("verdict")
        if verdict is None:
            short = QUAD_CARD_SHORT_NAMES.get(row["name"], row["name"])
            cards.append(
                f'<div class="q-tc none"><div class="n"><span class="full">{row["name"]}</span>'
                f'<span class="abbr">{short}</span></div>'
                f'<div class="e">불러오지 못했습니다</div></div>')
            continue
        summary = row["summary"] or {}
        close, change = summary.get("close"), summary.get("change")
        price = f"{close:,.2f}" if close is not None else "—"
        if change is None:
            tone, chg = "flat", "—"
        else:
            tone = "up" if change > 0 else ("down" if change < 0 else "flat")
            chg = f"{change:+.2f}%"
        st_ = verdict.strength
        icon = {"long": "📈", "short": "📉", "neutral": "⚖"}[verdict.verdict]
        short = QUAD_CARD_SHORT_NAMES.get(row["name"], row["name"])
        cards.append(
            f'<div class="q-tc {verdict.verdict} {st_.css}">'
            f'<div class="n"><span class="full">{row["name"]}</span>'
            f'<span class="abbr">{short}</span><i class="{tone}">{chg}</i></div>'
            f'<div class="p">{price}</div>'
            f'<div class="v"><span class="ic">{icon}</span> {st_.label} {verdict.long}/{verdict.total}'
            f'{_tc_pips(st_)}</div></div>')
    return f'<div class="q-tc-row">{"".join(cards)}</div>'


def _embed_live_chart(choice: str, *, cell: str = "", compact: bool = False,
                      legend: bool | None = None, interval: str = "15") -> None:
    """괴리율·RSI 배지 + 트레이딩뷰 실시간 차트 — 4번 탭과 4분할 칸이 함께 쓴다.

    배지(`_render_gap_badge`)만 fragment로 1분마다 스스로 갱신하고, iframe은 그
    바깥에서 한 번만 그린다 — fragment 안에 iframe을 넣으면 1분마다 차트가
    깜빡이며 처음 상태로 되돌아간다(2026-12-05 사용자 지적).
    `cell`은 한 화면에 같은 위젯이 둘일 때의 구분표(quad_top/quad_bottom).
    `interval`은 봉 주기 코드 — 4번 탭은 기본 15분봉 그대로, 4분할 칸은 칸마다 다르게 넘긴다.
    """
    shown_legend = chart_legend_on() if legend is None else legend
    if compact:
        # fragment 자리의 높이가 처음 값으로 남아 배지가 차트 밑에 깔리는 것을 막는다 —
        # 배지 자리를 CSS로 최소 높이만큼 잡아 두고 그 안에 fragment를 그린다.
        with st.container(key=f"quad_badge_{cell}"):
            _render_gap_badge(TV_CHARTS[choice].get("pair", ""), compact=True)
    else:
        _render_gap_badge(TV_CHARTS[choice].get("pair", ""))
    # 트레이딩뷰 임베드는 캔들 색을 바꿀 수 없어 앱 등락색(빨강↑·파랑↓)과 반대다 — 한 줄로 알린다
    md('<div class="tv-color-note">🎨 차트 색은 트레이딩뷰 기본(초록 상승·빨강 하락)</div>')
    _embed_html(
        tradingview_chart_html(TV_CHARTS[choice], chart_reload_count(), shown_legend,
                               cell=cell, compact=compact, interval=interval),
        QUAD_LIVE_HEIGHT if compact else TV_HEIGHT)


def _quad_live_cell(side: str, default_label: str) -> None:
    """4분할 왼쪽 칸 — 실시간 차트(TV_CHARTS 9가지)와 봉 주기를 같은 한 줄에서 고른다.

    배지·차트는 4번 탭과 같은 함수(_embed_live_chart)를 쓴다. 선택은
    session_state(quad_live_top/quad_live_bottom · quad_live_top_tf/quad_live_bottom_tf)에
    남아 새로 그려져도 유지된다. 봉 주기를 칸마다 따로 두어 같은 종목을 위는 15분봉
    (큰 그림), 아래는 3분봉(단기 타점)으로 같이 볼 수 있다(2026-12-11 사용자 요청).
    """
    state_key = QUAD_LIVE_TOP_KEY if side == "top" else QUAD_LIVE_BOTTOM_KEY
    if state_key in st.session_state and st.session_state[state_key] not in TV_CHARTS:
        del st.session_state[state_key]

    tf_key = QUAD_LIVE_TF_TOP_KEY if side == "top" else QUAD_LIVE_TF_BOTTOM_KEY
    tf_default = QUAD_LIVE_TF_TOP_DEFAULT if side == "top" else QUAD_LIVE_TF_BOTTOM_DEFAULT
    if st.session_state.get(tf_key) not in QUAD_LIVE_TF_OPTIONS:
        # 옛 세션이나 빈 값이면 기본(위 15분봉·아래 3분봉)으로 되돌린다
        st.session_state[tf_key] = tf_default

    # 칸 앞의 노란 위·아래 배지와 오른쪽 🏷️ 범례 버튼은 없앴다(2026-12-05 사용자 요청 —
    # 4분할은 세로가 모자라 배지·버튼이 한 줄을 통째로 먹었다).
    # 차트 선택과 봉 주기는 한 줄에 나란히 — 줄을 하나 더 쓰면 그만큼 차트 높이가 줄어든다.
    # 범례는 4번 탭에서만 켜고, 4분할 차트는 legend=False(범례 숨김)로 그린다.
    with st.container(key=f"quad_live_row_{side}"):
        ch_col, tf_col = st.columns([2, 1], vertical_alignment="center", gap="small")
        with ch_col:
            choice = st.selectbox(
                "실시간 차트", list(TV_CHARTS), index=list(TV_CHARTS).index(default_label),
                key=state_key, label_visibility="collapsed",
                help="트레이딩뷰 실시간 차트(20·60 이평선 + RSI 14)와 위 괴리율·RSI 배지입니다. "
                     "위·아래 칸을 각각 다르게 고를 수 있습니다.")
        with tf_col:
            tf_label = st.selectbox(
                "봉 주기", list(QUAD_LIVE_TF_OPTIONS), key=tf_key, label_visibility="collapsed",
                help="이 칸의 봉 주기입니다. 위는 15분봉(큰 그림) · 아래는 3분봉(단기 타점)처럼 "
                     "위·아래를 따로 고를 수 있어 같은 종목을 두 주기로 함께 봅니다.")
    _embed_live_chart(choice, cell=f"quad_{side}", compact=True, legend=False,
                      interval=QUAD_LIVE_TF_OPTIONS[tf_label])


QUAD_FITTER_HTML = """<!doctype html><html><head><meta charset="utf-8"><style>html,body{margin:0;padding:0;background:transparent;}</style></head>
<body>
<script>
(function () {
  /* 칸 높이에 맞춰 다시 그리기 — 부모(Streamlit 앱) 창에 resize를 보내면
     플롯리 차트가 자기 상자 크기로 다시 맞춰진다(같은 출처 iframe).
     칸 크기나 그림 크기가 바뀐 뒤에만 보내므로 되돌이(무한 루프)가 없다. */
  var P = window.parent;
  var last = "";
  function signed() {
    try {
      var d = P.document, out = [];
      d.querySelectorAll(".js-plotly-plot").forEach(function (g) {
        var r = g.getBoundingClientRect();
        var s = g.querySelector("svg.main-svg");
        out.push("p" + Math.round(r.width) + "x" + Math.round(r.height) + "/" +
          (s ? Math.round(s.getBoundingClientRect().height) : 0));
      });
      d.querySelectorAll("iframe").forEach(function (f) {
        var r = f.getBoundingClientRect();
        out.push("f" + Math.round(r.width) + "x" + Math.round(r.height));
      });
      return out.join("|");
    } catch (e) { return ""; }
  }
  function fit() {
    var s = signed();
    if (!s || s === last) return;
    last = s;
    try { P.dispatchEvent(new Event("resize")); } catch (e) {}
  }
  setTimeout(fit, 400);          // 첫 그림이 뜬 뒤 한 번
  setInterval(fit, 1200);        // 화면 회전·칸 크기 변화·다시 그리기에 맞춰
})();
</script>
</body></html>"""


def _quad_frame_fitter() -> None:
    """4분할 높이 맞춤용 구이프레임 — 칸 높이가 바뀌면 플롯리 그림을 다시 맞춘다.

    Streamlit의 플롯리 차트는 그림 안에 높이를 박아 두어(compact 지도 322px),
    2×2 칸이 화면 높이를 따라 커져도 그림은 그 높이에 머물러 아래가 빈다.
    이 iframe(높이 0)이 부모 창에 resize를 보내면 플롯리가 제 상자에 맞춰 다시
    그려진다. 트레이딩뷰 iframe은 제 문서가 height:100%라 자체로 따라온다.
    """
    with st.container(key="quad_fit"):
        _embed_html(QUAD_FITTER_HTML, 1)


@st.fragment(run_every=QUAD_TREND_REFRESH_SECONDS)
def _quad_trend_cards() -> None:
    """오른쪽 위 4대 지수 판정 카드 — 1분마다 스스로 다시 계산해 그린다(2026-12-05).

    제목·주기 selectbox는 fragment 바깥(render_quad_view)에 두어 자동 갱신 때
    다시 그려지지 않는다(위젯이 처음 값으로 돌아가지 않는다). 주기는 세션에서 읽는다.
    카드가 한 줄로 서 있는 칸이라, 실패해도 st.error 상자(줄을 밀어낸다) 대신 같은
    카드 네 장에 '불러오지 못했습니다'로 남겨 칸 높이가 흔들리지 않게 한다.
    """
    tf = pick_timeframe(st.session_state.get(QUAD_TREND_TF_KEY) or QUAD_TREND_TIMEFRAME)
    try:
        if st.session_state.get(QUAD_TREND_DRAWN_KEY):
            rows = load_quad_trend_cards(tf)
        else:
            # 첫 그림만 spinner — 자동 갱신마다 띄우면 카드 줄이 밀려 깜빡인다
            with st.spinner("네 지수를 판정하는 중…"):
                rows = load_quad_trend_cards(tf)
    except Exception:  # noqa: BLE001 — 칸 높이를 지키려고 같은 카드 줄로 남긴다
        rows = [{"name": name, "summary": None, "verdict": None, "error": "load"}
                for name in QUAD_TREND_NAMES]
    st.session_state[QUAD_TREND_DRAWN_KEY] = True
    md(_quad_trend_cards_html(rows, tf))


def _quad_market_code() -> str:
    """오른쪽 아래 칸이 그릴 시장 코드 — selectbox가 남긴 세션 값(없으면 기본 미국)."""
    label = st.session_state.get(QUAD_MARKET_KEY) or ""
    return QUAD_MARKET_OPTIONS.get(label, QUAD_MARKET)


@st.fragment(run_every=MM_REFRESH_SECONDS)
def _quad_map_caption() -> None:
    """오른쪽 아래 지도 제목 — 기준일 종가와 지금 시각을 지도와 같은 주기로 다시 쓴다.

    제목을 fragment 바깥에 두면 시각이 페이지를 연 때에 멈춰, 5분마다 새로 그려지는
    지도 옆에 옛 시각이 남는다(휴장일에는 값이 그대로라 더 헷갈린다).
    자료는 지도와 같은 캐시(load_market_map)를 써서 추가 조회가 없다.
    """
    asof = "-"
    try:
        snap = load_market_map(_quad_market_code())
        asof = snap.asof.isoformat() if snap is not None and snap.asof else "-"
    except Exception:  # noqa: BLE001 — 제목만 실패해도 지도 칸은 그대로 그린다
        pass
    md('<div class="q-cap q-cap-2"><span class="bar"></span>'
       f'<span class="t">🗺️ 시장 지도<span class="s">{asof} 종가 · {kst_hm()} KST</span>'
       '</span></div>')


@st.fragment(run_every=MM_REFRESH_SECONDS)
def _quad_map_chart(assume_width: int) -> None:
    """오른쪽 아래 시장 지도 그림 — 5분마다 스스로 다시 그린다(2026-12-05).

    제목·시장/기준 selectbox는 fragment 바깥에 두어 자동 갱신 때 위젯이 초기화되지
    않는다(선택값은 세션에서 읽는다). 시세는 load_market_map 캐시를 그대로 쓰되 TTL을
    갱신 주기보다 짧게 두어 매번 새 값이 나온다.
    자동 갱신 때는 spinner를 띄우지 않는다 — spinner가 지도 자리를 차지했다가 사라지면
    칸 높이가 출렁인다. 첫 그림에만 spinner를 쓰고, 이후에는 이전 그림을 둔 채로
    새 그림으로 바꾼다(Streamlit이 fragment를 다시 도는 동안 이전 화면을 흐리게 둔다).
    """
    metric = st.session_state.get(QUAD_METRIC_KEY) or QUAD_METRIC
    if metric not in metric_labels():
        metric = QUAD_METRIC
    first = not st.session_state.get(MM_DRAWN_KEY)
    try:
        if first:
            with st.spinner("시장 지도를 그리는 중…"):
                snap = load_market_map(_quad_market_code())
        else:
            snap = load_market_map(_quad_market_code())
    except MarketMapError as exc:
        st.error(f"이 칸만 불러오지 못했습니다 — {exc}")
        return
    except Exception as exc:  # noqa: BLE001
        st.error(f"이 칸만 불러오지 못했습니다 — {exc}")
        return
    st.session_state[MM_DRAWN_KEY] = True
    render_market_body(snap, metric, kst_hm(), compact=True, assume_width=assume_width)


def render_quad_view() -> None:
    """?view=quad — 네 칸: 왼쪽 위·아래(실시간 차트 2) · 오른쪽 위(판정 카드) · 오른쪽 아래(시장 지도).

    네 칸 모두 제목 줄의 selectbox로 내용을 바꾼다 — 선택은 session_state에 남는다.
    칸은 화면 높이(100dvh)를 따라 커진다(QUAD_CSS의 미디어 쿼리 참고).
    """
    md(QUAD_CSS)

    # 상단 막대 — 제목 · 좌우 비율 · 탭으로 · 새로고침. 비율은 위젯 키(quad_split)에 남는다.
    split = st.session_state.get(QUAD_SPLIT_KEY)
    if split not in QUAD_SPLIT_OPTIONS:
        split = QUAD_SPLIT_DEFAULT
    head_col, split_col, tabs_col, rf_col = st.columns(
        [6.0, 1.15, 1.0, 0.55], vertical_alignment="center", gap="small")
    with head_col:
        md('<div class="q-head"><span class="t">📈 종목 분석</span>'
           '<span class="tag">4분할</span></div>')
    with split_col:
        with st.container(key="quad_split_pick"):
            split = st.selectbox(
                "좌우 비율", list(QUAD_SPLIT_OPTIONS),
                index=list(QUAD_SPLIT_OPTIONS).index(QUAD_SPLIT_DEFAULT), key=QUAD_SPLIT_KEY,
                label_visibility="collapsed", format_func=lambda k: f"좌우 {k}",
                help="왼쪽(실시간 차트)과 오른쪽(판정 카드·시장 지도) 열의 폭 비율입니다. "
                     "7:3이면 차트가 가장 넓고 오른쪽이 가장 좁습니다. 폰 폭에서는 그대로 세로로 쌓입니다.")
    with tabs_col:
        if st.button("📑 탭으로", key="quad_to_tabs", width="stretch",
                     help="일반 탭 화면(전체 화면)으로 돌아갑니다."):
            open_tabs_view()
    with rf_col:
        # 4분할은 iframe 차트도 있어서 🔄가 배지·시세 캐시와 함께 차트 위젯까지 다시 띄운다
        if st.button("🔄", key="quad_refresh", width="stretch",
                     help="네 칸의 배지·시세·차트를 지금 값으로 다시 불러옵니다."):
            refresh_quad()

    # 상단 — 지표 발표 전후 30분 '진입 금지' 배지 + 그 바로 아래 MES 핵심 수치 한 줄(ATR 손절 폭·전일/야간 고저)
    _render_event_badge()
    _render_quad_playbook_strip()
    _render_quad_contract_calc()

    # 두 열로 한 줄 — 왼쪽 열에 실시간 차트 두 칸, 오른쪽 열에 판정 카드·시장 지도.
    #   열 폭은 고른 비율(5:5·6:4·7:3)을 따른다. 오른쪽은 위(얇은 카드 한 줄)가 자연 높이,
    #   아래(지도)가 남는 높이를 전부 차지한다(화면 꽉 채우기는 QUAD_CSS의 미디어 쿼리가 맡는다).
    left_col, right_col = st.columns(QUAD_SPLIT_OPTIONS[split], gap="small")
    # 오른쪽 열의 실제 폭은 화면 폭에 따라 다르지만, 히트맵 라벨은 비율만큼 줄여 가늠하게 한다
    right_share = QUAD_SPLIT_OPTIONS[split][1] / sum(QUAD_SPLIT_OPTIONS[split])
    map_assume_width = max(300, round(QUAD_MAP_ASSUME_WIDTH * right_share / 0.5))
    with left_col:
        with st.container(key="quad_cell_top"):
            _quad_live_cell("top", QUAD_LIVE_TOP_DEFAULT)
        with st.container(key="quad_cell_bottom"):
            _quad_live_cell("bottom", QUAD_LIVE_BOTTOM_DEFAULT)
    with right_col:
        with st.container(key="quad_cell_trend"):
            # 제목과 주기 선택을 한 줄에(위젯은 fragment 바깥 — 자동 갱신에 초기화되지 않는다).
            # 아래 카드 네 장은 _quad_trend_cards(fragment)가 1분마다 스스로 다시 그린다.
            cap_col, tf_col = st.columns([1.2, 1.0], vertical_alignment="center", gap="small")
            with tf_col:
                st.selectbox(
                    "주기", list(TIMEFRAMES), index=list(TIMEFRAMES).index(QUAD_TREND_TIMEFRAME),
                    key=QUAD_TREND_TF_KEY, label_visibility="collapsed",
                    help="네 지수를 같은 주기(주봉·일봉·15분봉)로 한꺼번에 판정합니다. "
                         f"카드는 {QUAD_TREND_REFRESH_SECONDS // 60}분마다 자동으로 다시 판정합니다.")
            with cap_col:
                md('<div class="q-cap"><span class="bar"></span>📈 추세 판정</div>')
            _quad_trend_cards()

        with st.container(key="quad_cell_map"):
            # 제목과 시장·기준 선택을 한 줄에 — 제목은 기준일·시각을 지도와 함께 새로 쓰고,
            # 선택 상자는 fragment 바깥에 둔다(자동 갱신 때 선택이 초기화되지 않는다).
            metrics = metric_labels()
            cap_col, mkt_col, met_col = st.columns([1.0, 0.85, 1.1],
                                                   vertical_alignment="center", gap="small")
            with cap_col:
                _quad_map_caption()
            with mkt_col:
                st.selectbox(
                    "시장", list(QUAD_MARKET_OPTIONS), key=QUAD_MARKET_KEY,
                    index=list(QUAD_MARKET_OPTIONS.values()).index(QUAD_MARKET),
                    label_visibility="collapsed", help="이 칸에 그릴 시장(미국·한국)을 고릅니다.")
            with met_col:
                st.selectbox(
                    "기준", list(metrics), format_func=lambda k: metrics[k], key=QUAD_METRIC_KEY,
                    index=list(metrics).index(QUAD_METRIC), label_visibility="collapsed",
                    help="등락률 기준(오늘·1개월·3개월)을 고릅니다.")
            _quad_map_chart(map_assume_width)

    # 히트맵(플롯리)은 Streamlit이 높이를 그림에 박아 두므로, 칸 높이가 바뀐 뒤 한 번
    # resize를 보내 다시 맞춘다 — 이 iframe은 높이 0으로 자리를 차지하지 않는다.
    _quad_frame_fitter()


def _render_quad_contract_calc() -> None:
    """4분할 상단 정보 바로 아래 — 15m ATR 연동 MES 계약 수·허용 손절폭 즉시 계산기."""
    book = _mes_playbook_safe()
    fast = getattr(book, "fast", None) if book is not None and getattr(book, "ok", False) else None
    atr15 = float(fast.atr) if fast is not None and getattr(fast, "atr", 0) > 0 else 14.0
    cur_price = getattr(book, "price", None) or getattr(book, "last", None)
    cur_val = f"{float(cur_price):.2f}" if cur_price else ""
    html = f"""<!doctype html><html><head><meta charset="utf-8"><style>
    *{{box-sizing:border-box;margin:0;padding:0;font-family:-apple-system,BlinkMacSystemFont,"Pretendard",sans-serif}}
    body{{background:transparent;color:#E4EDE8;font-size:12px}}
    .box{{background:rgba(15,22,18,.90);border:1px solid rgba(198,242,78,.26);border-radius:10px;padding:8px 10px;display:flex;flex-direction:column;gap:6px}}
    .top{{display:flex;align-items:center;justify-content:space-between;gap:6px;flex-wrap:wrap}}
    .t-left{{display:flex;align-items:center;gap:6px;flex-wrap:wrap}}
    .title{{font-weight:800;font-size:12px;color:#D9F87C;white-space:nowrap}}
    .atr-btn{{background:rgba(198,242,78,.12);border:1px solid rgba(198,242,78,.3);color:#EEFCC8;font-size:10px;font-weight:700;padding:2px 6px;border-radius:5px;cursor:pointer;white-space:nowrap}}
    .atr-btn:active{{background:rgba(198,242,78,.24)}}
    .inputs{{display:grid;grid-template-columns:1.18fr 1.18fr .84fr .8fr;gap:4px}}
    .fld{{display:flex;align-items:center;gap:3px;background:rgba(7,14,11,.92);border:1px solid rgba(198,242,78,.22);border-radius:6px;padding:5px 6px;min-width:0}}
    .fld label{{font-size:10px;color:#8EA398;font-weight:600;white-space:nowrap;flex-shrink:0}}
    .fld input{{width:100%;min-width:0;background:transparent;border:none;color:#E4FBA6;font-size:11.5px;font-weight:700;font-variant-numeric:tabular-nums;text-align:right;outline:none}}
    .fld input::placeholder{{color:rgba(228,251,166,.28);font-weight:500}}
    .fld:focus-within{{border-color:#C6F24E}}
    .badge{{background:rgba(198,242,78,.16);border:1px solid rgba(198,242,78,.45);color:#C6F24E;font-weight:800;font-size:12px;padding:3px 9px;border-radius:7px;font-variant-numeric:tabular-nums;white-space:nowrap}}
    .badge.zero{{background:rgba(255,176,32,.16);border-color:rgba(255,176,32,.5);color:#FFC061}}
    .bot{{display:flex;align-items:center;justify-content:space-between;gap:6px;flex-wrap:nowrap}}
    .btns{{display:flex;align-items:center;gap:4px;flex-shrink:0}}
    .atr-btn{{background:rgba(198,242,78,.12);border:1px solid rgba(198,242,78,.3);color:#EEFCC8;font-size:10px;font-weight:700;padding:3px 7px;border-radius:5px;cursor:pointer;white-space:nowrap}}
    .atr-btn:active{{background:rgba(198,242,78,.24)}}
    .meta{{font-size:10.5px;color:#B7C8BF;font-variant-numeric:tabular-nums;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;text-align:right}}
    .meta b{{color:#E4FBA6}}
    </style></head><body>
    <div class="box">
      <div class="top">
        <div class="title">🧮 MES 계산기</div>
        <div id="res-badge" class="badge">계산 대기</div>
      </div>
      <div class="inputs">
        <div class="fld"><label for="entry">진입</label><input id="entry" type="number" step="0.25" value="{cur_val}" placeholder="7070"></div>
        <div class="fld"><label for="stop">손절</label><input id="stop" type="number" step="0.25" placeholder="7084"></div>
        <div class="fld"><label for="fx">환율</label><input id="fx" type="number" step="10" value="1450"></div>
        <div class="fld"><label for="lim">한도</label><input id="lim" type="number" step="1" value="35"></div>
      </div>
      <div class="bot">
        <div class="btns">
          <button type="button" class="atr-btn" id="btn-1x">1× ±{atr15:.0f}p</button>
          <button type="button" class="atr-btn" id="btn-15x">1.5× ±{atr15*1.5:.0f}p</button>
        </div>
        <div id="res-meta" class="meta"></div>
      </div>
    </div>
    <script>
    (function(){{
      const ATR={atr15:.2f};
      const e=document.getElementById('entry'),s=document.getElementById('stop'),fx=document.getElementById('fx'),lim=document.getElementById('lim');
      const b=document.getElementById('res-badge'),m=document.getElementById('res-meta');
      try{{
        const sfx=localStorage.getItem('q_mes_fx'); if(sfx) fx.value=sfx;
        const slim=localStorage.getItem('q_mes_lim'); if(slim) lim.value=slim;
      }}catch(_){{}}
      function applyAtr(mult){{
        const ev=parseFloat(e.value) || 7070;
        if(!e.value) e.value=ev.toFixed(2);
        s.value=(ev + ATR*mult).toFixed(2);
        calc();
      }}
      document.getElementById('btn-1x').addEventListener('click',()=>applyAtr(1.0));
      document.getElementById('btn-15x').addEventListener('click',()=>applyAtr(1.5));
      function calc(){{
        const ev=parseFloat(e.value), sv=parseFloat(s.value), fxv=parseFloat(fx.value)||1450, lv=(parseFloat(lim.value)||35)*10000;
        try{{ localStorage.setItem('q_mes_fx', String(fxv)); localStorage.setItem('q_mes_lim', String(parseFloat(lim.value)||35)); }}catch(_){{}}
        const p1=Math.floor((lv/fxv)/5), p2=Math.floor(p1/2), p3=Math.floor(p1/3);
        const q1x=Math.floor(lv/(ATR*5*fxv)), q15x=Math.floor(lv/(ATR*1.5*5*fxv));
        const guide=`1계약±${{p1}} · 2계약±${{p2}} · 3계약±${{p3}}p`;
        if(!(ev>0 && sv>0) || ev===sv){{
          b.className='badge'; b.textContent=`1× ${{q1x}}계약 · 1.5× ${{q15x}}계약`;
          m.innerHTML=guide; return;
        }}
        const diff=Math.abs(ev-sv), usd1=diff*5, krw1=usd1*fxv;
        const maxC=Math.floor(lv/krw1);
        if(maxC<1){{
          b.className='badge zero'; b.textContent='0계약 (한도 초과)';
        }}else{{
          b.className='badge'; b.textContent=`최대 ${{maxC}}계약 · 손절 ±${{diff.toFixed(1)}}p`;
        }}
        m.innerHTML=`1계약 <b>$${{usd1.toFixed(0)}}</b>(${{(krw1/10000).toFixed(1)}}만) · ${{guide}}`;
      }}
      [e,s,fx,lim].forEach(el=>el.addEventListener('input',calc));
      calc();
    }})();
    </script></body></html>"""
    components.html(html, height=118)


# --------------------------------------------------------------------------
# 🔄 새로고침 — 어느 탭에서든 한 번에 최신 시세로
# --------------------------------------------------------------------------
REFRESH_LABEL = "🔄 새로고침"
REFRESH_HELP = "모든 탭의 주가·지수·수급·환율 캐시를 비우고 지금 값을 다시 받아옵니다."
REFRESH_TOKEN_KEY = "refresh_token"
STAMP_KEY = "data_stamp"


def data_refresh_token() -> int:
    """새로고침 횟수. 탭에 저장된 결과가 이 값보다 오래되면 다시 계산한다."""
    return int(st.session_state.get(REFRESH_TOKEN_KEY, 0))


def refresh_data() -> None:
    """모든 캐시를 비우고 화면을 새로 그린다.

    비운 뒤에는 각 탭이 세션에 저장해 둔 옛 결과(검색·페어·지도)를 버리고 새로 받는다.
    """
    st.cache_data.clear()
    clear_caches(clear_fetch_cache, cd.clear_cache, clear_dept_cache)
    st.session_state[REFRESH_TOKEN_KEY] = data_refresh_token() + 1
    st.session_state[STAMP_KEY] = kst_stamp()
    st.rerun()


def _refresh_button(key: str, label: str = REFRESH_LABEL) -> None:
    if st.button(label, key=key, width="stretch", help=REFRESH_HELP):
        refresh_data()


def refresh_quad() -> None:
    """4분할의 🔄 — 배지·시세 캐시를 비우고 트레이딩뷰 차트(iframe)도 새 문서로 다시 띄운다."""
    st.session_state[CHART_RELOAD_KEY] = chart_reload_count() + 1
    refresh_data()


def _stale_state(key: str) -> bool:
    """새로고침 뒤에 세션에 남아 있는 옛 결과를 버린다(버렸으면 True).

    토큰이 없는 옛 세션 상태는 이번 실행에서 만든 것으로 본다(토큰 0).
    """
    state = st.session_state.get(key)
    if state is None or state.get("token", 0) == data_refresh_token():
        return False
    st.session_state.pop(key, None)
    return True


def _stamp_html() -> str:
    stamp = st.session_state.get(STAMP_KEY) or kst_stamp()
    return f'<div class="rf-stamp">🕒 마지막 갱신 <b>{stamp}</b> KST</div>'


# --------------------------------------------------------------------------
# 화면
# --------------------------------------------------------------------------
if STAMP_KEY not in st.session_state:
    st.session_state[STAMP_KEY] = kst_stamp()

# ?view=quad 이면 탭을 그리지 않고 4분할 화면만 그린다(평소 주소는 지금과 완전히 같다)
if quad_requested():
    render_quad_view()
    st.stop()

md(
    '<div class="app-head"><span class="app-title">📈 종목 분석</span>'
    '<span class="app-tag">STOCK CARD</span></div>')

# 버튼은 헤더 옆이 아니라 '탭 바로 위' 한 줄에 놓아, 좁은 폰에서 제목이 두 줄로 끊기지 않게 한다
with st.container(key="app_head_row"):
    rf_col, quad_col, stamp_col = st.columns([1.05, 0.95, 1.55], vertical_alignment="center")
    with rf_col:
        _refresh_button("refresh_top")
    with quad_col:
        # 갤럭시탭 4분할로 한 번에 — 누르면 주소가 ?view=quad가 되어 네 칸 화면이 뜬다
        if st.button("🧩 4분할", key="to_quad", width="stretch",
                     help="갤럭시탭을 가로로 눕혀 네 칸(실시간 차트 2 + 추세 판정 + 시장 지도)을 한 화면에 봅니다."):
            open_quad_view()
    with stamp_col:
        md(_stamp_html())

tab_card, tab_trend, tab_screener, tab_pair, tab_map, tab_dept = st.tabs(
    ["📊 종목 분석", "📈 추세 차트", "🎯 눌림목 반등 검색기", "⚖️ 마이크로 선물 양방향", "🗺️ 시장 지도",
     "🏢 6부서 회의"]
)
# 각 탭 아래에도 같은 새로고침을 둔다 — 스크롤이 긴 화면에서 위로 올라가지 않게
with tab_card:
    render_card_tab()
    md('<div class="rf-foot"></div>')
    _refresh_button("refresh_card")
with tab_trend:
    render_trend_chart_tab()
    md('<div class="rf-foot"></div>')
    _refresh_button("refresh_trend")
with tab_screener:
    render_screener_tab()
    md('<div class="rf-foot"></div>')
    _refresh_button("refresh_screener")
with tab_pair:
    render_futures_pair_tab()
    md('<div class="rf-foot"></div>')
    _refresh_button("refresh_pair")
with tab_map:
    render_market_map_tab()
    md('<div class="rf-foot"></div>')
    _refresh_button("refresh_map")
with tab_dept:
    render_dept_meeting_tab(data_refresh_token())
    md('<div class="rf-foot"></div>')
    _refresh_button("refresh_dept")

md(
    '<div class="foot">국내 주식·ETF는 네이버 금융, 해외 주식·지수는 Yahoo Finance 일봉을 사용하고, '
    '종목 종합의 재무 점수·밸류에이션·목표주가는 네이버 금융(국내)과 Yahoo Finance(해외)의 '
    '공개 지표·애널리스트 컨센서스를 조합해 계산한 참고값이며, '
    '수급(외국인·기관 순매수)은 네이버 금융 투자자별 매매 동향, 공시는 DART 공개 검색(dart.fss.or.kr), '
    '국내 실적은 네이버 금융 요약 재무(키를 넣으면 Open DART 정기보고서), 미국 실적은 Yahoo Finance, '
    'PER·EPS는 네이버 금융·Yahoo Finance에서 가져옵니다. 뉴스는 Google News·네이버 금융·Yahoo Finance에서 가져옵니다. '
    '추세 차트의 주봉은 같은 일봉을 월~금으로 묶어 계산하고, 볼린저·이평·일목 전환/기준선·MACD·RSI(14)도 모두 종가·고저 기준으로 직접 계산한 값입니다. '
    '15분봉은 Yahoo Finance 15m·5d(미국 3대 지수는 ES=F·NQ=F·YM=F 선물)이고, RSI 시그널은 RSI의 SMA 14입니다. '
    '데이터가 지연되거나 휴장일 수 있으며, 이 카드와 검색 결과는 투자 판단을 돕기 위한 참고 자료일 뿐 '
    '매수·매도 권유가 아닙니다.</div>')
