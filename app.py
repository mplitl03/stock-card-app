"""종목 결론 카드 - Streamlit 모바일 앱.

실행: streamlit run app.py
"""

from __future__ import annotations

import traceback

import streamlit as st

from card_generator import generate_card, pick_quote_news, suggest_filename
from data_fetcher import DataError, get_stock, search_suggestions

st.set_page_config(
    page_title="종목 결론 카드",
    page_icon="📈",
    layout="centered",
    initial_sidebar_state="collapsed",
)

EXAMPLES = ["티와이홀딩스", "PKC", "삼성전자", "S&P 500", "나스닥", "AAPL"]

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
</style>
"""
st.markdown(CSS, unsafe_allow_html=True)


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


# ---- 상태 처리: 예시 칩을 누르면 다음 실행에서 입력창 값을 바꾼다
if "pending_query" in st.session_state:
    st.session_state["query"] = st.session_state.pop("pending_query")

st.markdown('<div class="app-title">📈 종목 결론 카드</div>', unsafe_allow_html=True)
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

# 예시 칩
chip_rows = [EXAMPLES[:3], EXAMPLES[3:]]
for row in chip_rows:
    cols = st.columns(len(row))
    for col, label in zip(cols, row):
        with col:
            if st.button(label, key=f"chip_{label}", width="stretch"):
                st.session_state["pending_query"] = label
                st.rerun()

submitted = st.button("카드 만들기", type="primary", width="stretch")

should_generate = bool(query.strip()) and (submitted or query != st.session_state.get("shown_query"))

if should_generate:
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
            st.stop()
        except Exception as exc:  # noqa: BLE001
            st.error(f"카드를 만드는 중 문제가 생겼습니다: {exc}")
            with st.expander("오류 자세히 보기"):
                st.code(traceback.format_exc())
            st.stop()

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
else:
    st.info("종목명이나 티커를 입력하고 **카드 만들기**를 누르세요. 위 예시를 눌러도 바로 만들어집니다.")

st.markdown(
    '<div class="foot">국내 주식은 네이버 금융, 해외 주식·지수는 Yahoo Finance 일봉을 사용하고, '
    '뉴스는 Google News·네이버 금융·Yahoo Finance에서 가져옵니다. '
    '데이터가 지연되거나 휴장일 수 있으며, 이 카드는 투자 판단을 돕기 위한 참고 자료일 뿐 '
    '매수·매도 권유가 아닙니다.</div>',
    unsafe_allow_html=True,
)
