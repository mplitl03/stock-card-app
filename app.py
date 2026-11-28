"""종목 결론 카드 + 눌림목 반등 검색기 - Streamlit 모바일 앱.

실행: streamlit run app.py

탭 1(📊 종목 결론 카드): 종목명·티커를 넣으면 결론 카드 PNG를 만든다.
탭 2(🎯 눌림목 반등 검색기): 강한 종목 / 눌린 자리 / 반등 확인 세 조건으로
                       국내·미국·ETF·지수·선물 풀을 지금 훑어 후보를 찾고,
                       거래량 동반·200일선 위·손익비 배지와 선택형 필터를 함께 본다.
"""

from __future__ import annotations

import traceback
from datetime import datetime

import streamlit as st

from card_generator import generate_card, pick_quote_news, suggest_filename
from data_fetcher import DataError, get_stock, search_suggestions
from screener import (
    CONDITION_HELP,
    DISCLAIMER,
    POOLS,
    VOL_RATIO_MIN,
    get_pool,
    pool_labels,
    screen,
)

st.set_page_config(
    page_title="종목 결론 카드",
    page_icon="📈",
    layout="centered",
    initial_sidebar_state="collapsed",
)

EXAMPLES = ["티와이홀딩스", "PKC", "삼성전자", "S&P 500", "나스닥", "AAPL"]
SCREEN_CACHE_SECONDS = 300   # 검색 결과를 이 시간 동안 재사용(같은 풀 반복 클릭 시 즉시)

CSS = """
<style>
:root {
  --bg: #0E1117;
  --panel: #151A23;
  --gold: #E5B84B;
  --text: #DCE2EC;
  --muted: #8A94A6;
}
[data-testid="stAppViewContainer"], [data-testid="stHeader"], body {
  background-color: var(--bg) !important;
}
[data-testid="stHeader"] { background: transparent; height: 0; }
[data-testid="stToolbar"], [data-testid="stDecoration"], #MainMenu, footer { display: none !important; }
.block-container { padding-top: 1.1rem; padding-bottom: 2.2rem; max-width: 780px; }
html, body, [class*="css"] { color: var(--text); }
h1, h2, h3 { color: #F0F4F8; letter-spacing: -0.02em; }
.app-title { font-size: 1.55rem; font-weight: 800; margin: 0 0 .25rem 0; }
.app-sub { color: var(--muted); font-size: .92rem; line-height: 1.5; margin-bottom: 1.1rem; }
.app-sub b { color: var(--gold); font-weight: 600; }

/* 탭 */
[data-testid="stTabs"] [data-baseweb="tab-list"] { gap: .3rem; }
[data-testid="stTabs"] [data-baseweb="tab"] {
  padding: .55rem .35rem; font-size: .95rem; font-weight: 700;
  color: #8A94A6; background: transparent;
}
[data-testid="stTabs"] [aria-selected="true"] { color: #F5D98A !important; }
[data-testid="stTabs"] [data-baseweb="tab-highlight"] { background-color: var(--gold); }

/* 입력창 */
[data-testid="stTextInput"] input {
  background: var(--panel) !important;
  color: #F0F4F8 !important;
  border: 1px solid #2A3242 !important;
  border-radius: 12px !important;
  padding: 14px 16px !important;
  font-size: 16px !important;   /* iOS 자동 확대 방지 */
}
[data-testid="stTextInput"] input::placeholder { color: #5C6577 !important; }
[data-testid="stTextInput"] label { display: none; }

/* 기본 버튼(예시 칩) */
div.stButton > button {
  width: 100%;
  background: var(--panel);
  color: #C8D0DE;
  border: 1px solid #2A3242;
  border-radius: 999px;
  padding: .55rem .4rem;
  font-size: .88rem;
  font-weight: 500;
  transition: all .12s ease;
}
div.stButton > button:hover, div.stButton > button:active {
  border-color: var(--gold);
  color: #F5D98A;
  background: #1A2029;
}

/* 기본(primary) 버튼 = 카드 만들기 / 다운로드 */
div.stButton > button[kind="primary"], div.stDownloadButton > button {
  background: linear-gradient(180deg, #E9C463, #D9A93A);
  color: #1A1206;
  border: none;
  border-radius: 12px;
  padding: .8rem 1rem;
  font-size: 1rem;
  font-weight: 800;
}
div.stButton > button[kind="primary"]:hover, div.stDownloadButton > button:hover {
  background: linear-gradient(180deg, #F0D07A, #E2B44A);
  color: #1A1206;
}
div.stDownloadButton > button { width: 100%; }

/* 카드 이미지 */
[data-testid="stImage"] img {
  border-radius: 14px;
  box-shadow: 0 10px 34px rgba(0, 0, 0, .55);
  border: 1px solid #1E2530;
}
.meta {
  font-size: .82rem; color: var(--muted); line-height: 1.55;
  margin: .15rem 0 .9rem 0;
}
.meta b { color: #C8D0DE; font-weight: 600; }
hr.sep { border: none; border-top: 1px solid #1E2530; margin: 1.1rem 0 1rem 0; }
[data-testid="stAlert"] { border-radius: 12px; }
.foot { color: #5C6577; font-size: .72rem; line-height: 1.6; margin-top: 1.4rem; }

/* 참고 뉴스 */
[data-testid="stExpander"] {
  background: var(--panel);
  border: 1px solid #232A36;
  border-radius: 12px;
  overflow: hidden;
}
[data-testid="stExpander"] summary { font-size: .9rem; color: #C8D0DE; }
.news-row { padding: .5rem 0 .6rem 0; border-bottom: 1px solid #1C212B; }
.news-row:last-of-type { border-bottom: none; }
.news-link { color: #E9C463 !important; text-decoration: none; font-size: .92rem; line-height: 1.45; font-weight: 600; }
.news-link:hover { text-decoration: underline; }
.news-badge {
  display: inline-block; margin-right: .4rem; padding: .05rem .4rem;
  border: 1px solid #6B5A22; border-radius: 999px;
  color: #E5B84B; font-size: .66rem; vertical-align: middle;
}
.news-meta { color: #6E7787; font-size: .76rem; margin-top: .2rem; }

/* ---- 눌림목 반등 검색기 ---- */
.scr-chips { line-height: 1.9; }
.chip {
  display: inline-block; margin-right: .3rem; padding: .1rem .45rem;
  border-radius: 999px; border: 1px solid #2A3242;
  font-size: .7rem; font-weight: 700; color: #5C6577; white-space: nowrap;
}
.chip.on { background: rgba(229, 184, 75, .15); border-color: #8A6E27; color: #F0D07A; }
.scr-score {
  display: inline-block; margin-left: .2rem; padding: .1rem .5rem;
  border-radius: 999px; font-size: .72rem; font-weight: 800;
  background: #2A3242; color: #C8D0DE;
}
.scr-score.s3 { background: linear-gradient(180deg, #E9C463, #D9A93A); color: #1A1206; }
.scr-name { font-size: 1.02rem; font-weight: 700; color: #F0F4F8; margin: .28rem 0 .1rem 0; }
.scr-code { color: #6E7787; font-size: .76rem; font-weight: 500; margin-left: .35rem; }
.scr-metrics { font-size: .93rem; line-height: 1.5; }
.scr-price { font-weight: 700; color: #F0F4F8; margin-right: .4rem; }
.scr-dim { color: #8A94A6; font-size: .82rem; margin-left: .15rem; }
.scr-sub { color: #7F8A9C; font-size: .78rem; line-height: 1.45; margin-top: .1rem; }
.up { color: #E8504B; } .down { color: #4A8FE7; } .flat { color: #8A94A6; }
.scr-head { color: #8A94A6; font-size: .82rem; line-height: 1.6; margin: .2rem 0 .5rem 0; }
.scr-head b { color: #DCE2EC; }
/* 보조 지표 배지 (④⑤⑥) */
.scr-badges { line-height: 1.9; margin-top: .18rem; }
.badge {
  display: inline-block; margin-right: .28rem; padding: .08rem .42rem;
  border: 1px solid #2A3242; border-radius: 6px;
  font-size: .7rem; font-weight: 700; color: #5C6577; white-space: nowrap;
}
.badge.on { background: rgba(229, 184, 75, .15); border-color: #8A6E27; color: #F0D07A; }
.badge.off { color: #6E7787; }
.badge.na { color: #4C5666; border-style: dashed; }
[data-testid="stCheckbox"] label { font-size: .84rem !important; color: #C8D0DE !important; }
</style>
"""
st.markdown(CSS, unsafe_allow_html=True)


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


def _pct_class(value: float) -> str:
    if value > 0:
        return "up"
    if value < 0:
        return "down"
    return "flat"


def _row_html(row) -> str:
    """검색 결과 한 줄의 카드형 HTML(버튼은 별도 열)."""
    on = row.conditions
    score_class = "scr-score s3" if row.passed >= 3 else "scr-score"
    chips = "".join(
        f'<span class="chip{" on" if ok else ""}">{label}</span>'
        for ok, label in zip(on, ("① 강한", "② 눌림", "③ 반등"))
    )
    badges = "".join(
        f'<span class="badge {state}">{text}</span>' for text, state in row.aux_badges
    )
    code_line = f'{row.code} · {row.tag}' if row.tag else row.code
    metrics = (
        f'<span class="scr-price">{row.price_text}</span>'
        f'<span class="{_pct_class(row.metrics.change_pct if row.metrics else 0.0)}">'
        f'{row.change_text}</span>'
        f'<span class="scr-dim">고점대비 {row.drawdown_text} · RSI14 {row.rsi_text}</span>'
    )
    return (
        f'<div class="scr-chips">{chips}<span class="{score_class}">{row.passed}/3</span></div>'
        f'<div class="scr-name">{row.name}<span class="scr-code">{code_line}</span></div>'
        f'<div class="scr-metrics">{metrics}</div>'
        f'<div class="scr-sub">{row.ma_text}</div>'
        f'<div class="scr-badges">{badges}</div>'
    )


def _render_rows(rows, key_prefix: str) -> None:
    """검색 결과 카드 목록 + 각 행의 '카드 보기' 버튼."""
    for row in rows:
        with st.container(border=True):
            info_col, btn_col = st.columns([3.1, 1.15], vertical_alignment="center")
            with info_col:
                st.markdown(_row_html(row), unsafe_allow_html=True)
                st.caption(row.detail_text)
            with btn_col:
                if st.button("카드 보기", key=f"{key_prefix}_{row.code}", width="stretch"):
                    st.session_state["scr_card_query"] = row.query
                    st.session_state["scr_card_name"] = f"{row.name} ({row.code})"


def _render_selected_card() -> None:
    """검색 결과에서 고른 종목의 결론 카드를 만든다."""
    query = st.session_state.get("scr_card_query")
    if not query:
        return
    label = st.session_state.get("scr_card_name") or query

    st.markdown('<hr class="sep">', unsafe_allow_html=True)
    head_col, close_col = st.columns([3.2, 1.0], vertical_alignment="center")
    with head_col:
        st.markdown(f"#### 🖼️ {label} 결론 카드")
    with close_col:
        if st.button("닫기", key="scr_card_close", width="stretch"):
            st.session_state.pop("scr_card_query", None)
            st.session_state.pop("scr_card_name", None)
            st.rerun()

    with st.spinner("카드를 만드는 중…"):
        try:
            png, meta = build_card(query)
        except DataError as exc:
            st.error(f"카드를 만들지 못했습니다: {exc}")
            return
        except Exception as exc:  # noqa: BLE001
            st.error(f"카드를 만드는 중 문제가 생겼습니다: {exc}")
            with st.expander("오류 자세히 보기"):
                st.code(traceback.format_exc())
            return

    st.markdown(
        f'<div class="meta"><b>{meta["name"]}</b> · {meta["code"]} · '
        f'{meta["market"]} {meta["kind"]} · {meta["date"]} 종가 기준 · '
        f'출처 {meta["source"]} (일봉 {meta["bars"]}개)</div>',
        unsafe_allow_html=True,
    )
    st.image(png, width="stretch")
    st.download_button(
        "PNG 다운로드",
        data=png,
        file_name=meta["filename"],
        mime="image/png",
        width="stretch",
        key=f"scr_dl_{meta['code']}",
    )
    st.caption("아이폰에서는 이미지를 길게 눌러 '사진에 저장'해도 됩니다.")


# --------------------------------------------------------------------------
# 탭 1: 종목 결론 카드 (기존 기능)
# --------------------------------------------------------------------------
def render_card_tab() -> None:
    # 예시 칩을 누르면 다음 실행에서 입력창 값을 바꾼다
    if "pending_query" in st.session_state:
        st.session_state["query"] = st.session_state.pop("pending_query")

    st.markdown(
        '<div class="app-sub">종목명이나 티커를 넣으면 <b>오늘 종가 기준 결론 카드</b>와 '
        '<b>최근 주요 뉴스</b>를 만들어 PNG로 저장할 수 있습니다. '
        '예: 티와이홀딩스 · PKC · 삼성전자 · S&amp;P 500 · AAPL</div>',
        unsafe_allow_html=True,
    )

    query = st.text_input(
        "종목명 또는 티커",
        key="query",
        placeholder="종목명 또는 티커 입력 (예: 삼성전자, AAPL)",
    )

    chip_rows = [EXAMPLES[:3], EXAMPLES[3:]]
    for row in chip_rows:
        cols = st.columns(len(row))
        for col, label in zip(cols, row):
            with col:
                if st.button(label, key=f"chip_{label}", width="stretch"):
                    st.session_state["pending_query"] = label
                    st.rerun()

    submitted = st.button("카드 만들기", type="primary", width="stretch", key="card_submit")
    should_generate = bool(query.strip()) and (
        submitted or query != st.session_state.get("shown_query")
    )

    if not should_generate:
        st.info("종목명이나 티커를 입력하고 **카드 만들기**를 누르세요. 위 예시를 눌러도 바로 만들어집니다.")
        return

    st.session_state["shown_query"] = query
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

    st.markdown(
        f'<div class="meta"><b>{meta["name"]}</b> · {meta["code"]} · '
        f'{meta["market"]} {meta["kind"]} · {meta["date"]} 종가 기준 · '
        f'출처 {meta["source"]} (일봉 {meta["bars"]}개)</div>',
        unsafe_allow_html=True,
    )
    st.image(png, width="stretch")
    st.download_button(
        "PNG 다운로드",
        data=png,
        file_name=meta["filename"],
        mime="image/png",
        width="stretch",
    )
    st.caption("아이폰에서는 이미지를 길게 눌러 '사진에 저장'해도 됩니다.")

    # ---- 참고한 최근 주요 뉴스 (카드에 반영된 기사는 '카드 반영' 표시)
    news = meta.get("news") or []
    with st.expander(f"📰 참고한 최근 주요 뉴스 ({len(news)}건)", expanded=False):
        if not news:
            st.caption("최근 시세에 영향을 줄 만한 기사를 찾지 못했습니다. 카드는 지표만으로 만들었습니다.")
        else:
            for item in news:
                badge = (
                    '<span class="news-badge">카드 반영</span>' if item.get("in_card") else ""
                )
                st.markdown(
                    f'<div class="news-row">{badge}'
                    f'<a class="news-link" href="{item["link"]}" target="_blank" '
                    f'rel="noopener noreferrer">{item["title"]}</a>'
                    f'<div class="news-meta">{item["date"]} · {item["source"]}</div></div>',
                    unsafe_allow_html=True,
                )
            feeds = "·".join(meta.get("news_feeds") or [])
            st.caption(f"제목을 누르면 기사로 이동합니다. 출처: {feeds}. 인용은 제목 수준이며 기사 내용을 요약하지 않습니다.")

    st.markdown('<hr class="sep">', unsafe_allow_html=True)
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
# 탭 2: 눌림목 반등 검색기
# --------------------------------------------------------------------------
def render_screener_tab() -> None:
    st.markdown(
        '<div class="app-sub">세 가지 원칙을 <b>지금 일봉 지표</b>로 검사해 후보를 골라 냅니다. '
        '① 강한 종목인지 ② 눌린 자리인지 ③ 반등을 확인했는지 — 셋을 모두 채운 종목을 위에, '
        '둘을 채운 종목을 그 아래에 보여 줍니다. 각 줄에는 보조 지표 배지 '
        '<b>④ 거래량 동반 · ⑤ 200일선 위 · ⑥ 손익비</b>도 함께 붙습니다.</div>',
        unsafe_allow_html=True,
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
            "at": datetime.now().strftime("%H:%M"),
            "results": results,
            "elapsed": elapsed,
        }
        st.session_state["screen_state"] = state
        # 풀이 바뀌면 이전에 열어 둔 카드는 닫는다
        st.session_state.pop("scr_card_query", None)
        st.session_state.pop("scr_card_name", None)

    if state["pool"] != pool_key:
        st.info("풀을 바꾸고 **🔍 지금 조건 검색하기**를 누르면 그 풀을 검색합니다.")
        _render_selected_card()
        _render_condition_help()
        return

    results = state["results"]
    ok_all = [r for r in results if r.ok]
    bad = [r for r in results if not r.ok]

    # 보조 필터 적용 (N/A는 필터를 켜면 제외)
    filters_on = bool(only_volume or only_ma200)
    ok = [r for r in ok_all if r.passes_filters(only_volume, only_ma200)]
    hidden = len(ok_all) - len(ok)

    full = [r for r in ok if r.passed == 3]
    two = [r for r in ok if r.passed == 2]
    one = [r for r in ok if r.passed == 1]
    zero = [r for r in ok if r.passed == 0]
    full_all = [r for r in ok_all if r.passed == 3]
    two_all = [r for r in ok_all if r.passed == 2]
    last_date = max((r.metrics.last_date for r in ok_all), default=None)
    basis = f" · 기준일 {last_date.isoformat()} 종가" if last_date else ""

    st.markdown(
        f'<div class="scr-head"><b>{labels.get(state["pool"], state["pool"])}</b> '
        f'{len(ok_all)}종목 검사 · <b>{state["at"]}</b> 검색{basis} · {state["elapsed"]:.1f}초 · '
        f'🎯 3/3 <b>{len(full_all)}</b> · 2/3 <b>{len(two_all)}</b> · '
        f'1/3 {len([r for r in ok_all if r.passed == 1])} · '
        f'0/3 {len([r for r in ok_all if r.passed == 0])}</div>',
        unsafe_allow_html=True,
    )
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

    if full:
        st.markdown("##### 🎯 세 조건 모두 충족 (3/3)")
        _render_rows(full, f"full_{state['pool']}")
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

    _render_selected_card()
    _render_condition_help()


def _render_condition_help() -> None:
    st.markdown('<hr class="sep">', unsafe_allow_html=True)
    with st.expander("조건 기준 자세히 보기"):
        for title, text in CONDITION_HELP:
            st.markdown(f"**{title}**  \n{text}")
        st.markdown(
            "**정렬**  \n3/3을 먼저, 같은 개수 안에서는 20일 고점 대비 조정 폭이 -9%에 가깝고 "
            "60일 추세가 강하며 반등 신호가 겹친 종목을 위로 올립니다."
        )
        st.markdown(
            "**보조 지표(④⑤⑥)**  \n점수(3/3)에는 넣지 않고 판단을 돕는 배지로만 붙입니다. "
            "배지가 켜진 항목은 금색, 꺼진 항목은 회색, 판정할 수 없는 경우(거래량 0인 지수, "
            "200봉 미만)는 점선 **N/A**로 표시합니다."
        )
        st.caption(DISCLAIMER)


# --------------------------------------------------------------------------
# 화면
# --------------------------------------------------------------------------
st.markdown('<div class="app-title">📈 종목 결론 카드</div>', unsafe_allow_html=True)

tab_card, tab_screener = st.tabs(["📊 종목 결론 카드", "🎯 눌림목 반등 검색기"])
with tab_card:
    render_card_tab()
with tab_screener:
    render_screener_tab()

st.markdown(
    '<div class="foot">국내 주식·ETF는 네이버 금융, 해외 주식·지수는 Yahoo Finance 일봉을 사용하고, '
    '뉴스는 Google News·네이버 금융·Yahoo Finance에서 가져옵니다. '
    '데이터가 지연되거나 휴장일 수 있으며, 이 카드와 검색 결과는 투자 판단을 돕기 위한 참고 자료일 뿐 '
    '매수·매도 권유가 아닙니다.</div>',
    unsafe_allow_html=True,
)
