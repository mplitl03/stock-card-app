"""📈 추세 차트 — 알상무 세팅(볼린저 + 이평 + 일목 전환·기준선 + MACD).

2026-12-02 사용자가 알상무 유튜브(지표추적자)의 "차트 세팅 팁"을 보내며
"우리 앱에 차트 하나 추가해 주면 좋을 것 같아"라고 해 만든 모듈이다.
영상의 세팅은 네 가지였다.

  · 캔들스틱 (한국식 상승 빨강 / 하락 파랑)
  · 볼린저밴드 (20, 2)
  · 이동평균선 (5·20·60·120)
  · 일목균형표는 **전환선(9)·기준선(26)만** — 후행스팬·구름대(선행스팬)는 제거
  · MACD (12, 26, 9)를 아래 칸에
  · 주봉을 기본으로, 일봉으로도 전환

계산은 전부 여기서 하고(네트워크는 data_fetcher), app.py는 화면만 그린다.
주봉은 네이버·Yahoo 어느 쪽이든 일봉을 받아 월~금을 한 봉으로 묶는다
(마지막 봉은 이번 주 진행 중 값). 그래야 두 시장의 주봉 기준이 같다.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List, Optional, Sequence, Tuple

import plotly.graph_objects as go
from plotly.subplots import make_subplots

from data_fetcher import Bar, fetch_kr_daily, fetch_yahoo_daily

# ---- 지표 파라미터 (영상 세팅 그대로) ----
BOLL_N = 20
BOLL_K = 2.0
MA_PERIODS: Tuple[int, ...] = (5, 20, 60, 120)
TENKAN = 9
KIJUN = 26
MACD_FAST = 12
MACD_SLOW = 26
MACD_SIGNAL = 9

DISPLAY_BARS = 120          # 화면에 그리는 봉 수(지표는 그 앞 데이터까지 써서 계산)
WEEKLY_DAILY_COUNT = 1300   # 주봉 120개 + 120주선을 채우려면 5년치 일봉이 필요하다
YAHOO_RANGE = "5y"
MIN_TREND_BARS = 60

# ---- 색 (앱 다크 테마) ----
UP = "#EF4444"              # 상승 빨강
DOWN = "#3B82F6"            # 하락 파랑
GRID = "#1B2432"
MA_COLORS: Dict[int, str] = {5: "#FBBF24", 20: "#38BDF8", 60: "#C084FC", 120: "#34D399"}
BB_COLOR = "#6B7C93"
TENKAN_COLOR = "#FB923C"
KIJUN_COLOR = "#F472B6"
MACD_COLOR = "#60A5FA"
SIGNAL_COLOR = "#FBBF24"


class TrendChartError(Exception):
    """차트를 그릴 만큼 일봉을 확보하지 못했을 때 사용자에게 보여줄 오류."""


@dataclass(frozen=True)
class TrendSymbol:
    """차트에서 원클릭으로 고르는 지수·대표주 한 개."""

    name: str
    market: str             # 국내 지수 / 해외 지수 / 국내 / 해외
    naver: str = ""         # 네이버 금융 fchart 코드 (국내만)
    yahoo: str = ""         # Yahoo Finance 심볼 (해외, 국내는 대체 경로)


# 사용자가 좋아하는 순서: 지수 4 → 국내 대표주 → 미국 대표주
TREND_SYMBOLS: Tuple[TrendSymbol, ...] = (
    TrendSymbol("코스피", "국내 지수", naver="KOSPI", yahoo="^KS11"),
    TrendSymbol("코스닥", "국내 지수", naver="KOSDAQ", yahoo="^KQ11"),
    TrendSymbol("나스닥100", "해외 지수", yahoo="^NDX"),
    TrendSymbol("S&P500", "해외 지수", yahoo="^GSPC"),
    TrendSymbol("삼성전자", "국내", naver="005930", yahoo="005930.KS"),
    TrendSymbol("SK하이닉스", "국내", naver="000660", yahoo="000660.KS"),
    TrendSymbol("현대차", "국내", naver="005380", yahoo="005380.KS"),
    TrendSymbol("NVDA", "해외", yahoo="NVDA"),
    TrendSymbol("AAPL", "해외", yahoo="AAPL"),
)
SYMBOL_NAMES: Tuple[str, ...] = tuple(s.name for s in TREND_SYMBOLS)
TIMEFRAMES: Tuple[str, ...] = ("주봉", "일봉")


def find_symbol(name: str) -> TrendSymbol:
    for sym in TREND_SYMBOLS:
        if sym.name == name:
            return sym
    return TREND_SYMBOLS[0]


# --------------------------------------------------------------------------
# 일봉 → 주봉
# --------------------------------------------------------------------------
def to_weekly(bars: Sequence[Bar]) -> List[Bar]:
    """일봉을 월~금 한 봉(주봉)으로 묶는다.

    시가=주 첫날 시가, 고가=주 최고, 저가=주 최저, 종가=주 마지막 종가,
    거래량=주 합계. 봉의 date는 그 주 마지막 거래일이라 마지막 봉이 금요일이
    아니면 이번 주가 아직 진행 중이라는 뜻이다(화면에는 그대로 그린다).
    """
    weekly: List[Bar] = []
    cur: Optional[Bar] = None
    key: Optional[Tuple[int, int]] = None
    for bar in bars:
        iso = bar.date.isocalendar()
        week = (iso[0], iso[1])
        if week != key:
            if cur is not None:
                weekly.append(cur)
            cur = Bar(bar.date, bar.open, bar.high, bar.low, bar.close, bar.volume)
            key = week
        else:
            assert cur is not None
            cur = Bar(
                bar.date,
                cur.open,
                max(cur.high, bar.high),
                min(cur.low, bar.low),
                bar.close,
                cur.volume + bar.volume,
            )
    if cur is not None:
        weekly.append(cur)
    return weekly


def is_partial_week(bars: Sequence[Bar]) -> bool:
    """마지막 주봉이 아직 끝나지 않은 주(금요일 전)인지."""
    if not bars:
        return False
    return bars[-1].date.weekday() != 4


# --------------------------------------------------------------------------
# 지표 (전부 '봉 개수' 기준이라 주봉이면 주 단위로 계산된다)
# --------------------------------------------------------------------------
def sma(values: Sequence[float], n: int) -> List[Optional[float]]:
    """단순이동평균. 앞 n-1개는 값이 모자라 None."""
    out: List[Optional[float]] = [None] * len(values)
    if n <= 0:
        return out
    for i in range(n - 1, len(values)):
        out[i] = sum(values[i - n + 1:i + 1]) / n
    return out


def ema(values: Sequence[float], n: int) -> List[Optional[float]]:
    """지수이동평균 — 첫 값은 앞 n개 단순평균으로 씨를 뿌린다(표준 방식)."""
    out: List[Optional[float]] = [None] * len(values)
    if n <= 0 or len(values) < n:
        return out
    seed = sum(values[:n]) / n
    out[n - 1] = seed
    k = 2 / (n + 1)
    prev = seed
    for i in range(n, len(values)):
        prev = values[i] * k + prev * (1 - k)
        out[i] = prev
    return out


def _ema_sparse(values: Sequence[Optional[float]], n: int) -> List[Optional[float]]:
    """None으로 시작하는 계열(예: MACD선)의 EMA — 값이 있는 곳부터 n개로 씨를 뿌린다."""
    out: List[Optional[float]] = [None] * len(values)
    idx = [i for i, v in enumerate(values) if v is not None]
    if len(idx) < n:
        return out
    seed = sum(float(values[i]) for i in idx[:n]) / n
    out[idx[n - 1]] = seed
    k = 2 / (n + 1)
    prev = seed
    for i in idx[n:]:
        prev = float(values[i]) * k + prev * (1 - k)
        out[i] = prev
    return out


def bollinger(closes: Sequence[float], n: int = BOLL_N,
              k: float = BOLL_K) -> Tuple[List[Optional[float]], ...]:
    """볼린저밴드 (20, 2) — 중심선·상단·하단. 표준편차는 모집단(n) 기준."""
    mid = sma(closes, n)
    upper: List[Optional[float]] = [None] * len(closes)
    lower: List[Optional[float]] = [None] * len(closes)
    for i in range(n - 1, len(closes)):
        m = mid[i]
        if m is None:
            continue
        window = closes[i - n + 1:i + 1]
        sd = (sum((x - m) ** 2 for x in window) / n) ** 0.5
        upper[i] = m + k * sd
        lower[i] = m - k * sd
    return mid, upper, lower


def ichimoku(bars: Sequence[Bar], tenkan: int = TENKAN,
             kijun: int = KIJUN) -> Tuple[List[Optional[float]], List[Optional[float]]]:
    """일목균형표의 전환선(9)·기준선(26)만.

    영상의 핵심 팁대로 후행스팬(Chikou)과 구름대(선행스팬 A·B)는 계산하지도,
    그리지도 않는다. 두 선 모두 현재 봉 위치에 그린다.
    """
    highs = [b.high for b in bars]
    lows = [b.low for b in bars]

    def line(n: int) -> List[Optional[float]]:
        out: List[Optional[float]] = [None] * len(bars)
        for i in range(n - 1, len(bars)):
            out[i] = (max(highs[i - n + 1:i + 1]) + min(lows[i - n + 1:i + 1])) / 2
        return out

    return line(tenkan), line(kijun)


def macd(closes: Sequence[float], fast: int = MACD_FAST, slow: int = MACD_SLOW,
         signal: int = MACD_SIGNAL) -> Tuple[List[Optional[float]], ...]:
    """MACD (12, 26, 9) — MACD선·시그널선·오실레이터(히스토그램)."""
    fast_line = ema(closes, fast)
    slow_line = ema(closes, slow)
    line: List[Optional[float]] = [
        None if (a is None or b is None) else a - b for a, b in zip(fast_line, slow_line)
    ]
    sig = _ema_sparse(line, signal)
    hist: List[Optional[float]] = [
        None if (m is None or s is None) else m - s for m, s in zip(line, sig)
    ]
    return line, sig, hist


def compute_indicators(bars: Sequence[Bar]) -> Dict[str, List[Optional[float]]]:
    """봉 전체에 대한 지표 계열 묶음(봉과 같은 길이). 화면은 뒤쪽만 잘라 쓴다."""
    closes = [b.close for b in bars]
    mid, upper, lower = bollinger(closes)
    tenkan, kijun = ichimoku(bars)
    macd_line, signal, hist = macd(closes)
    out: Dict[str, List[Optional[float]]] = {
        "close": closes,
        "bb_mid": mid,
        "bb_upper": upper,
        "bb_lower": lower,
        "tenkan": tenkan,
        "kijun": kijun,
        "macd": macd_line,
        "signal": signal,
        "hist": hist,
    }
    for n in MA_PERIODS:
        out[f"ma{n}"] = sma(closes, n)
    return out


def legend_items() -> List[Tuple[str, str]]:
    """차트 범례 (라벨, 색) — app.py가 작은 색점 줄로 그린다(폰에서 높이를 아끼려고)."""
    items: List[Tuple[str, str]] = [(f"MA{n}", MA_COLORS[n]) for n in MA_PERIODS]
    items += [
        (f"볼린저({BOLL_N},{BOLL_K:g})", BB_COLOR),
        (f"전환선({TENKAN})", TENKAN_COLOR),
        (f"기준선({KIJUN})", KIJUN_COLOR),
        (f"MACD({MACD_FAST},{MACD_SLOW},{MACD_SIGNAL})", MACD_COLOR),
        ("시그널", SIGNAL_COLOR),
    ]
    return items


# --------------------------------------------------------------------------
# 요약 배지 — 종목을 훑을 때 한눈에 보는 상태
# --------------------------------------------------------------------------
def summarize(bars: Sequence[Bar], timeframe: str = "주봉") -> Dict[str, object]:
    """마지막 봉 기준 가격·등락률과 지표 상태(배지 문구)를 만든다."""
    if not bars:
        raise TrendChartError("봉이 없습니다.")
    ind = compute_indicators(bars)
    i = len(bars) - 1
    last = bars[i]

    def at(key: str) -> Optional[float]:
        value = ind[key][i]
        return None if value is None else float(value)

    prev_close = bars[i - 1].close if i > 0 else None
    change = None if not prev_close else (last.close / prev_close - 1) * 100
    unit = "주" if timeframe == "주봉" else "일"

    ma20 = at("ma20")
    ma_state = None
    if ma20:
        tone = "up" if last.close >= ma20 else "down"
        ma_state = (f"20{unit}선 {'위' if tone == 'up' else '아래'}", tone,
                    f"{(last.close / ma20 - 1) * 100:+.1f}%")

    hist = at("hist")
    macd_state = None
    if hist is not None:
        tone = "up" if hist >= 0 else "down"
        macd_state = (f"MACD {'양전' if tone == 'up' else '음전'}", tone, f"{hist:+.2f}")

    tenkan, kijun = at("tenkan"), at("kijun")
    ichi_state = None
    if tenkan is not None and kijun is not None:
        tone = "up" if tenkan >= kijun else "down"
        ichi_state = (f"전환선 {'>' if tone == 'up' else '<'} 기준선", tone,
                      f"{tenkan:,.2f} / {kijun:,.2f}")

    upper, lower, mid = at("bb_upper"), at("bb_lower"), at("bb_mid")
    bb_state = None
    if upper is not None and lower is not None and upper > lower:
        pct_b = (last.close - lower) / (upper - lower)
        if pct_b > 1:
            bb_state = ("볼린저 상단 돌파", "up", f"%b {pct_b:.0%}")
        elif pct_b < 0:
            bb_state = ("볼린저 하단 이탈", "down", f"%b {pct_b:.0%}")
        elif pct_b >= 0.8:
            bb_state = ("볼린저 상단 근접", "up", f"%b {pct_b:.0%}")
        elif pct_b <= 0.2:
            bb_state = ("볼린저 하단 근접", "down", f"%b {pct_b:.0%}")
        else:
            bb_state = ("볼린저 중앙", "flat", f"%b {pct_b:.0%}")

    return {
        "date": last.date,
        "close": last.close,
        "change": change,
        "ma20": ma20,
        "ma_state": ma_state,
        "macd_state": macd_state,
        "ichimoku_state": ichi_state,
        "bb_state": bb_state,
        "bars": len(bars),
        "partial": timeframe == "주봉" and is_partial_week(bars),
    }


def pick_timeframe(label: Optional[str]) -> str:
    """세그먼트 컨트롤이 비었을 때도 기본값(주봉)으로 돌아간다."""
    return label if label in TIMEFRAMES else TIMEFRAMES[0]


# --------------------------------------------------------------------------
# 데이터
# --------------------------------------------------------------------------
def load_bars(sym: TrendSymbol, count: int = WEEKLY_DAILY_COUNT) -> Tuple[List[Bar], str]:
    """지수·종목의 일봉. 국내는 네이버 금융 우선, 안 되면 Yahoo로 되돌아간다."""
    attempts: List[str] = []

    if sym.naver:
        try:
            bars = fetch_kr_daily(sym.naver, count=count)
            if len(bars) >= MIN_TREND_BARS:
                return bars, "네이버 금융"
            attempts.append(f"네이버 일봉 {len(bars)}개")
        except Exception as exc:  # noqa: BLE001
            attempts.append(f"네이버 실패({exc.__class__.__name__})")

    if sym.yahoo:
        try:
            bars = fetch_yahoo_daily(sym.yahoo, YAHOO_RANGE)
            if len(bars) >= MIN_TREND_BARS:
                return bars, "Yahoo Finance"
            attempts.append(f"Yahoo 일봉 {len(bars)}개")
        except Exception as exc:  # noqa: BLE001
            attempts.append(f"Yahoo 실패({exc.__class__.__name__})")

    raise TrendChartError(
        f"{sym.name} 일봉을 충분히 가져오지 못했습니다. "
        f"시도: {', '.join(attempts) if attempts else '없음'}"
    )


def prepared_bars(sym: TrendSymbol, timeframe: str) -> Tuple[List[Bar], str, str]:
    """고른 주기로 변환한 봉과 출처. 반환: (봉, 출처, 실제 주기)."""
    tf = pick_timeframe(timeframe)
    daily, source = load_bars(sym)
    if tf == "주봉":
        return to_weekly(daily), source, tf
    return list(daily), source, tf


# --------------------------------------------------------------------------
# 그림
# --------------------------------------------------------------------------
def _num(value: Optional[float], digits: int = 2) -> Optional[float]:
    return None if value is None else round(float(value), digits)


def build_trend_figure(bars: Sequence[Bar], name: str = "",
                       timeframe: str = "주봉", display: int = DISPLAY_BARS) -> go.Figure:
    """캔들 + 볼린저·이평·일목(전환·기준) 위, MACD 아래 — 2행 차트."""
    if not bars:
        raise TrendChartError("차트로 그릴 봉이 없습니다.")
    ind = compute_indicators(bars)
    start = max(0, len(bars) - display)
    view = list(bars)[start:]
    x = [b.date for b in view]
    tf = pick_timeframe(timeframe)
    is_weekly = tf == "주봉"

    fig = make_subplots(
        rows=2, cols=1, shared_xaxes=True,
        row_heights=[0.75, 0.25], vertical_spacing=0.05,
    )

    # ---- 위 칸: 캔들 ----
    fig.add_trace(
        go.Candlestick(
            x=x,
            open=[b.open for b in view],
            high=[b.high for b in view],
            low=[b.low for b in view],
            close=[b.close for b in view],
            name="캔들",
            showlegend=False,
            increasing_line_color=UP, increasing_fillcolor=UP,
            decreasing_line_color=DOWN, decreasing_fillcolor=DOWN,
            line=dict(width=0.8),
            whiskerwidth=0.35,
        ),
        row=1, col=1,
    )

    # ---- 볼린저 (20, 2) — 은은한 반투명 영역 ----
    fig.add_trace(
        go.Scatter(
            x=x, y=[_num(v) for v in ind["bb_lower"][start:]],
            name="볼린저", legendgroup="bb", showlegend=False,
            line=dict(color=BB_COLOR, width=1, dash="dot"),
            hoverinfo="skip",
        ),
        row=1, col=1,
    )
    fig.add_trace(
        go.Scatter(
            x=x, y=[_num(v) for v in ind["bb_upper"][start:]],
            name=f"볼린저({BOLL_N},{BOLL_K:g})", legendgroup="bb", showlegend=False,
            line=dict(color=BB_COLOR, width=1, dash="dot"),
            fill="tonexty", fillcolor="rgba(107,124,147,0.055)",
            hovertemplate="볼린저 상단 %{y:,.2f}<extra></extra>",
        ),
        row=1, col=1,
    )

    # ---- 이동평균선 5·20·60·120 ----
    for n in MA_PERIODS:
        fig.add_trace(
            go.Scatter(
                x=x, y=[_num(v) for v in ind[f"ma{n}"][start:]],
                name=f"MA{n}", legendgroup=f"ma{n}",
                line=dict(color=MA_COLORS[n], width=1.2),
                hovertemplate=f"MA{n} %{{y:,.2f}}<extra></extra>",
            ),
            row=1, col=1,
        )

    # ---- 일목균형표: 전환선·기준선만 (후행스팬·구름대 없음) ----
    fig.add_trace(
        go.Scatter(
            x=x, y=[_num(v) for v in ind["tenkan"][start:]],
            name=f"전환선({TENKAN})", legendgroup="tenkan",
            line=dict(color=TENKAN_COLOR, width=1.2),
            hovertemplate="전환선 %{y:,.2f}<extra></extra>",
        ),
        row=1, col=1,
    )
    fig.add_trace(
        go.Scatter(
            x=x, y=[_num(v) for v in ind["kijun"][start:]],
            name=f"기준선({KIJUN})", legendgroup="kijun",
            line=dict(color=KIJUN_COLOR, width=1.2),
            hovertemplate="기준선 %{y:,.2f}<extra></extra>",
        ),
        row=1, col=1,
    )

    # ---- 아래 칸: MACD ----
    hist = [_num(v) for v in ind["hist"][start:]]
    fig.add_trace(
        go.Bar(
            x=x, y=hist, name="MACD 히스토그램",
            marker_color=[UP if (v or 0) >= 0 else DOWN for v in hist],
            marker_line_width=0, opacity=0.55,
            hovertemplate="히스토그램 %{y:,.2f}<extra></extra>",
        ),
        row=2, col=1,
    )
    fig.add_trace(
        go.Scatter(
            x=x, y=[_num(v) for v in ind["macd"][start:]],
            name="MACD", legendgroup="macd",
            line=dict(color=MACD_COLOR, width=1.2),
            hovertemplate="MACD %{y:,.2f}<extra></extra>",
        ),
        row=2, col=1,
    )
    fig.add_trace(
        go.Scatter(
            x=x, y=[_num(v) for v in ind["signal"][start:]],
            name="시그널", legendgroup="signal",
            line=dict(color=SIGNAL_COLOR, width=1.2),
            hovertemplate="시그널 %{y:,.2f}<extra></extra>",
        ),
        row=2, col=1,
    )
    fig.add_hline(y=0, line_width=1, line_color="#2A3547", row=2, col=1)

    # ---- 축·레이아웃 ----
    top = max((b.high for b in view), default=1)
    digits = 2 if top < 1000 else 0
    fig.update_yaxes(
        row=1, col=1, gridcolor=GRID, zeroline=False,
        tickfont=dict(size=9), tickformat=f",.{digits}f", side="right",
    )
    fig.update_yaxes(
        row=2, col=1, gridcolor=GRID, zeroline=False,
        tickfont=dict(size=8), nticks=4, side="right",
    )
    fig.update_xaxes(showgrid=True, gridcolor=GRID, zeroline=False, ticks="",
                     tickfont=dict(size=9), nticks=5, tickformat="%y.%m",
                     hoverformat="%Y-%m-%d")
    # 일봉은 주말 빈 칸을 지운다(주봉은 봉 간격이 원래 7일이라 그대로 둔다)
    fig.update_xaxes(rangebreaks=[dict(bounds=["sat", "mon"])] if not is_weekly else None,
                     rangeslider_visible=False)
    fig.update_layout(
        height=600,
        margin=dict(l=2, r=2, t=8, b=2),
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        font=dict(color="#C9D3E2", size=10),
        hovermode="x unified",
        dragmode="pan",
        showlegend=False,      # 범례는 app.py의 작은 색점 줄(_tc_legend_html)로 대신한다
        bargap=0.1,
    )
    return fig

