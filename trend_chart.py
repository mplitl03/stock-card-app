"""📈 추세 차트 — 심플 뷰 + 롱/숏 추세 판정.

2026-12-02 사용자가 알상무 유튜브(지표추적자)의 "차트 세팅 팁"을 보내며
"우리 앱에 차트 하나 추가해 주면 좋을 것 같아"라고 해 만든 모듈이다.
처음에는 영상 세팅 그대로 캔들 + 볼린저(3선) + 이평(4선) + 일목(2선)을
한 화면에 겹쳐 그렸는데, 같은 날 사용자가 **"너무 복잡하고 보기가 어렵다.
요약만 정리해서 좀 단순하게"** 라고 했고, 이어 **"추세가 롱인지 숏인지
알려주는 기능"** 을 더 달라고 했다. 그래서 두 층으로 나눴다.

  · 심플 뷰(기본): 캔들 + 20선(굵은 라임) + 볼린저 상·하단(은은한 점선)만.
    아래 칸 MACD는 히스토그램 막대 위주. 봉 수도 주봉 52개·일봉 90개로 줄여
    캔들이 굵고 시원하게 보인다. 이평 5·60·120과 전환·기준선은
    "상세 선 켜기"(기본 꺼짐)로만 나온다.
  · 롱/숏 판정: 4개 기준(20선 위치 · 60선 추세 · 일목 전환vs기준 · MACD 양/음전)을
    세어 📈 롱 우위 / 📉 숏 우위 / ⚖️ 중립으로 크게 판정하고, 주봉·일봉을 나란히 본다.

2026-12-05: 사용자가 "앱 판정 카드와 위젯에 롱·숏 추세 강도를 보여 달라"고 해
점수(롱/전체)를 강도로도 읽는다 — 4/4 🔥 강한 롱 · 3/4 롱 · 2/4 중립 ·
1/4 숏 · 0/4 ❄️ 강한 숏. 판정 제목·주기 대조 칩·강도 미터·위젯 배지가
같은 `TrendStrength`(trend_chart.strength_of)를 쓴다.

계산은 전부 여기서 하고(네트워크는 data_fetcher), app.py는 화면만 그린다.
주봉은 네이버·Yahoo 어느 쪽이든 일봉을 받아 월~금을 한 봉으로 묶는다
(마지막 봉은 이번 주 진행 중 값). 그래야 두 시장의 주봉 기준이 같다.

2026-12-04: 4번 탭 TradingView 무료 위젯은 RSI·시그널의 골든/데드크로스에
화살표를 그릴 수 없어, 사용자가 "우리 앱 추세 차트에 15분봉과 교차 화살표를
추가해 달라"고 했다. 그래서 세 가지를 더했다.

  · 15분봉 — Yahoo Finance 15m·5d. 미국 3대 지수(S&P500·나스닥100·다우)는
    24시간 흐름이 이어지는 선물(ES=F·NQ=F·YM=F)로 그리고, 국내 지수·직접 검색
    종목은 그 심볼의 15분봉을 그대로 쓴다. 봉 시각은 KST.
  · RSI(14) 패널 — Wilder 방식(트레이딩뷰 기본값)과 시그널선(RSI의 SMA 14).
    30·70 점선 가이드.
  · 교차 화살표 — RSI가 시그널선을 상향 돌파한 봉에 빨강 ▲(골든),
    하향 이탈한 봉에 파랑 ▼(데드).
"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import datetime
from typing import Dict, List, Optional, Sequence, Tuple

import plotly.graph_objects as go
from plotly.subplots import make_subplots

from data_fetcher import Bar, fetch_kr_daily, fetch_yahoo_daily, fetch_yahoo_intraday

# ---- 지표 파라미터 (영상 세팅 그대로) ----
BOLL_N = 20
BOLL_K = 2.0
MA_PERIODS: Tuple[int, ...] = (5, 20, 60, 120)
TENKAN = 9
KIJUN = 26
MACD_FAST = 12
MACD_SLOW = 26
MACD_SIGNAL = 9
# RSI — 트레이딩뷰 기본 세팅(14, 시그널은 RSI의 14기간 단순이동평균)
RSI_N = 14
RSI_SIGNAL_N = 14
RSI_OVERBOUGHT = 70.0
RSI_OVERSOLD = 30.0

# ---- 15분봉 ----
INTRADAY_TF = "15분봉"
INTRADAY_INTERVAL = "15m"
INTRADAY_RANGE = "5d"
INTRADAY_MIN_BARS = 60      # RSI·60선·MACD를 계산하려면 최소 60봉
# 미국 3대 지수는 현물 지수보다 24시간 선물이 흐름이 끊기지 않아 15분봉에 낫다
# (정호님이 4번 탭에서 매매하는 ES=F·NQ=F·YM=F와 같은 심볼).
INTRADAY_FUTURES: Dict[str, Tuple[str, str]] = {
    "S&P500": ("ES=F", "S&P500 선물 (ES=F)"),
    "나스닥100": ("NQ=F", "나스닥100 선물 (NQ=F)"),
    "다우": ("YM=F", "다우 선물 (YM=F)"),
}

# 심플 뷰 봉 수 — 캔들이 굵게 보이도록 최근 1년(주봉 52) · 약 4개월(일봉 90)만 그린다.
# 지표는 그 앞 데이터까지 써서 계산하므로 20선·60선·MACD가 끊기지 않는다.
# 15분봉은 96봉 = 24시간(선물 기준).
DISPLAY_BARS: Dict[str, int] = {"주봉": 52, "일봉": 90, "15분봉": 96}
CHART_HEIGHT = 580          # 가격·MACD·RSI 세 칸을 폰 한 화면에 담는 높이
WEEKLY_DAILY_COUNT = 1300   # 상세 선(120주선)·MACD를 채우려면 5년치 일봉이 필요하다
YAHOO_RANGE = "5y"
MIN_TREND_BARS = 60
MIN_JUDGE_BARS = 60         # 롱/숏 판정에 필요한 최소 봉 수(60선·MACD 계산)

# ---- 색 (앱 다크 테마) ----
UP = "#FF4D4D"              # 상승 = 빨강 (한국식 등락색)
DOWN = "#4DA3FF"            # 하락 = 밝은 파랑 (배경 #0B1512 대비 7.1)
GRID = "rgba(255,255,255,.07)"
# 기본 화면의 주인공은 20선(굵은 라임). 나머지 이평은 상세 선에서만 쓴다.
MA_COLORS: Dict[int, str] = {5: "#9FB2A8", 20: "#C6F24E", 60: "#7E9C8D", 120: "#D6E3DB"}
BB_COLOR = "#6F8378"
TENKAN_COLOR = "#8FB8A5"
KIJUN_COLOR = "#CFE0D6"
MACD_COLOR = "#9FBFB2"
SIGNAL_COLOR = "#C6F24E"
RSI_COLOR = "#9FB2A8"
RSI_GUIDE_COLOR = "#2A3530"
GOLDEN_COLOR = UP              # 골든크로스 ▲ (상승 신호 — 등락색과 같은 빨강)
DEAD_COLOR = DOWN              # 데드크로스 ▼ (매도 신호 — 등락색과 같은 파랑)


class TrendChartError(Exception):
    """차트를 그릴 만큼 일봉을 확보하지 못했을 때 사용자에게 보여줄 오류."""


@dataclass(frozen=True)
class TrendSymbol:
    """차트에서 원클릭으로 고르는 지수·대표주 한 개."""

    name: str
    market: str             # 국내 지수 / 해외 지수 / 국내 / 해외
    naver: str = ""         # 네이버 금융 fchart 코드 (국내만)
    yahoo: str = ""         # Yahoo Finance 심볼 (해외, 국내는 대체 경로)


# 2026-12-02 사용자 요청: 알약에는 **주요 지수만**, 개별 종목은 검색창으로 직접.
# ("주요 지수는 들어가는데, 종목은 내가 검색하게 할 수는 없나? 거기에 띄워 놓지 말고.")
TREND_SYMBOLS: Tuple[TrendSymbol, ...] = (
    TrendSymbol("코스피", "국내 지수", naver="KOSPI", yahoo="^KS11"),
    TrendSymbol("코스닥", "국내 지수", naver="KOSDAQ", yahoo="^KQ11"),
    TrendSymbol("코스피200", "국내 지수", naver="KPI200", yahoo="^KS200"),
    TrendSymbol("나스닥100", "해외 지수", yahoo="^NDX"),
    TrendSymbol("S&P500", "해외 지수", yahoo="^GSPC"),
    TrendSymbol("다우", "해외 지수", yahoo="^DJI"),
)
SYMBOL_NAMES: Tuple[str, ...] = tuple(s.name for s in TREND_SYMBOLS)
TIMEFRAMES: Tuple[str, ...] = ("주봉", "일봉", "15분봉")
SEARCH_PLACEHOLDER = "종목 직접 검색 — 예: 삼성전자, SK하이닉스, NVDA"


def find_symbol(name: str) -> TrendSymbol:
    for sym in TREND_SYMBOLS:
        if sym.name == name:
            return sym
    return TREND_SYMBOLS[0]


def resolve_trend_symbol(query: str) -> TrendSymbol:
    """검색어(종목명·티커·6자리 코드)를 차트용 종목으로 바꾼다.

    지수 이름은 TREND_SYMBOLS에서 바로 찾고, 그 밖의 종목은 data_fetcher.resolve
    (네이버 자동완성)로 해석한다. 일봉 수집은 하지 않으므로 검색 자체는 빠르다.
    """
    raw = (query or "").strip()
    if not raw:
        raise TrendChartError("종목명을 입력해 주세요.")
    low = raw.lower()
    for sym in TREND_SYMBOLS:
        if sym.name.lower() == low:
            return sym

    from data_fetcher import NAVER_INDEX_SYMBOLS, DataError, resolve

    try:
        res = resolve(raw)
    except DataError as exc:
        raise TrendChartError(str(exc)) from exc
    except Exception as exc:  # noqa: BLE001
        raise TrendChartError(f"'{raw}' 종목을 찾지 못했습니다: {exc}") from exc

    if res.kind == "index":
        naver = NAVER_INDEX_SYMBOLS.get(res.symbol, "")
        return TrendSymbol(res.name, "국내 지수" if res.market == "KR" else "해외 지수",
                           naver=naver, yahoo=res.symbol)
    if res.market == "KR":
        return TrendSymbol(res.name, "국내", naver=res.code,
                           yahoo=res.yahoo_symbol or "")
    return TrendSymbol(res.name, "해외", yahoo=res.yahoo_symbol or res.symbol)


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


def _rsi_value(avg_gain: float, avg_loss: float) -> float:
    """평균 상승·하락폭 → RSI(0~100). 하락이 0이면 100(완전 상승)."""
    if avg_loss <= 0:
        return 100.0 if avg_gain > 0 else 50.0
    rs = avg_gain / avg_loss
    return 100.0 - 100.0 / (1.0 + rs)


def rsi(closes: Sequence[float], n: int = RSI_N) -> List[Optional[float]]:
    """Wilder 방식 RSI(14) — 트레이딩뷰 기본값.

    첫 값은 앞 n봉의 상승폭·하락폭 단순평균으로 씨를 뿌리고, 그 뒤로는
    `(이전 평균 × (n-1) + 이번 변화) / n` 으로 평활한다(지수평활 α=1/n).
    앞 n봉은 값이 모자라 None.
    """
    out: List[Optional[float]] = [None] * len(closes)
    if n <= 0 or len(closes) <= n:
        return out
    gains = 0.0
    losses = 0.0
    for i in range(1, n + 1):
        diff = closes[i] - closes[i - 1]
        if diff >= 0:
            gains += diff
        else:
            losses -= diff
    avg_gain = gains / n
    avg_loss = losses / n
    out[n] = _rsi_value(avg_gain, avg_loss)
    for i in range(n + 1, len(closes)):
        diff = closes[i] - closes[i - 1]
        avg_gain = (avg_gain * (n - 1) + (diff if diff > 0 else 0.0)) / n
        avg_loss = (avg_loss * (n - 1) + (-diff if diff < 0 else 0.0)) / n
        out[i] = _rsi_value(avg_gain, avg_loss)
    return out


def _sma_sparse(values: Sequence[Optional[float]], n: int) -> List[Optional[float]]:
    """None으로 시작하는 계열(RSI 등)의 단순이동평균 — 값이 있는 곳부터 n개로 평균."""
    out: List[Optional[float]] = [None] * len(values)
    idx = [i for i, v in enumerate(values) if v is not None]
    for k in range(n - 1, len(idx)):
        window = idx[k - n + 1:k + 1]
        out[idx[k]] = sum(float(values[i]) for i in window) / n
    return out


def rsi_crosses(rsi_line: Sequence[Optional[float]],
                signal_line: Sequence[Optional[float]]) -> Tuple[List[int], List[int]]:
    """RSI와 시그널선의 교차 봉 — (골든크로스 인덱스들, 데드크로스 인덱스들).

    골든: 직전 봉에서 RSI ≤ 시그널이었는데 이번 봉에서 RSI > 시그널.
    데드: 직전 봉에서 RSI ≥ 시그널이었는데 이번 봉에서 RSI < 시그널.
    """
    golden: List[int] = []
    dead: List[int] = []
    for i in range(1, min(len(rsi_line), len(signal_line))):
        a0, b0 = rsi_line[i - 1], signal_line[i - 1]
        a1, b1 = rsi_line[i], signal_line[i]
        if a0 is None or b0 is None or a1 is None or b1 is None:
            continue
        if a0 <= b0 and a1 > b1:
            golden.append(i)
        elif a0 >= b0 and a1 < b1:
            dead.append(i)
    return golden, dead


@dataclass(frozen=True)
class RsiSnapshot:
    """마지막 봉 기준 RSI(14)·시그널·최근 교차 상태."""

    value: Optional[float]
    signal: Optional[float]
    cross: Optional[str]            # "golden" | "dead" | None(교차 없음)
    bars_ago: Optional[int]         # 최근 교차가 몇 봉 전인지(당봉이면 0)
    golden_count: int = 0
    dead_count: int = 0

    @property
    def tone(self) -> str:
        if self.cross == "golden":
            return "up"
        if self.cross == "dead":
            return "down"
        return "flat"

    @property
    def cross_text(self) -> str:
        """예: '▲ 골든크로스 (3봉 전)' — 교차가 없으면 '최근 교차 없음'."""
        if self.cross == "golden":
            mark = "▲ 골든크로스"
        elif self.cross == "dead":
            mark = "▼ 데드크로스"
        else:
            return "최근 교차 없음"
        if self.bars_ago in (0, None):
            return f"{mark} (이번 봉)"
        return f"{mark} ({self.bars_ago}봉 전)"

    @property
    def zone_text(self) -> str:
        """과열·침체 구간 표기."""
        if self.value is None:
            return ""
        if self.value >= RSI_OVERBOUGHT:
            return "과열"
        if self.value <= RSI_OVERSOLD:
            return "침체"
        return "중립"


def rsi_snapshot(ind: Dict[str, List[Optional[float]]]) -> RsiSnapshot:
    """지표 묶음에서 마지막 봉의 RSI 상태를 꺼낸다."""
    rsi_line = ind.get("rsi") or []
    signal_line = ind.get("rsi_signal") or []
    if not rsi_line:
        return RsiSnapshot(None, None, None, None)
    i = len(rsi_line) - 1
    value = rsi_line[i]
    sig = signal_line[i] if i < len(signal_line) else None
    golden, dead = rsi_crosses(rsi_line, signal_line)
    cross: Optional[str] = None
    ago: Optional[int] = None
    last_golden = golden[-1] if golden else -1
    last_dead = dead[-1] if dead else -1
    if last_golden > last_dead:
        cross, ago = "golden", i - last_golden
    elif last_dead > last_golden:
        cross, ago = "dead", i - last_dead
    return RsiSnapshot(
        None if value is None else float(value),
        None if sig is None else float(sig),
        cross, ago, len(golden), len(dead),
    )


def compute_indicators(bars: Sequence[Bar]) -> Dict[str, List[Optional[float]]]:
    """봉 전체에 대한 지표 계열 묶음(봉과 같은 길이). 화면은 뒤쪽만 잘라 쓴다."""
    closes = [b.close for b in bars]
    mid, upper, lower = bollinger(closes)
    tenkan, kijun = ichimoku(bars)
    macd_line, signal, hist = macd(closes)
    rsi_line = rsi(closes)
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
        "rsi": rsi_line,
        "rsi_signal": _sma_sparse(rsi_line, RSI_SIGNAL_N),
    }
    for n in MA_PERIODS:
        out[f"ma{n}"] = sma(closes, n)
    return out


def legend_items(detail: bool = False) -> List[Tuple[str, str]]:
    """차트 범례 (라벨, 색) — app.py가 작은 색점 줄로 그린다(폰에서 높이를 아끼려고).

    심플 뷰는 20선·밴린저 상하단·MACD·RSI만, 상세 선을 켜면 나머지도 함께 보여 준다.
    RSI 화살표 범례는 색이 아니라 모양(▲·▼)이 핵심이라 라벨에 기호를 넣는다.
    """
    rsi_items: List[Tuple[str, str]] = [
        (f"RSI({RSI_N})", RSI_COLOR),
        (f"RSI 시그널(SMA{RSI_SIGNAL_N})", SIGNAL_COLOR),
        ("▲ 골든", GOLDEN_COLOR),
        ("▼ 데드", DEAD_COLOR),
    ]
    items: List[Tuple[str, str]] = [("20선(중심)", MA_COLORS[20]),
                                    (f"볼린저 상·하단({BOLL_N},{BOLL_K:g})", BB_COLOR),
                                    ("MACD 히스토그램", UP)]
    if detail:
        items = [(f"MA{n}", MA_COLORS[n]) for n in MA_PERIODS] + [
            (f"볼린저({BOLL_N},{BOLL_K:g})", BB_COLOR),
            (f"전환선({TENKAN})", TENKAN_COLOR),
            (f"기준선({KIJUN})", KIJUN_COLOR),
            (f"MACD({MACD_FAST},{MACD_SLOW},{MACD_SIGNAL})", MACD_COLOR),
            ("시그널", SIGNAL_COLOR),
        ]
    return items + rsi_items


def tf_unit(timeframe: str) -> str:
    """주기 이름 → 지표 문구에 쓰는 단위(20**주**선·20**일**선·20**봉**선)."""
    tf = pick_timeframe(timeframe)
    return {"주봉": "주", "일봉": "일", INTRADAY_TF: "봉"}[tf]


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
    tf = pick_timeframe(timeframe)
    unit = tf_unit(tf)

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
        "rsi": rsi_snapshot(ind),
        "bars": len(bars),
        "partial": tf == "주봉" and is_partial_week(bars),
    }


def pick_timeframe(label: Optional[str]) -> str:
    """세그먼트 컨트롤이 비었을 때도 기본값(주봉)으로 돌아간다."""
    return label if label in TIMEFRAMES else TIMEFRAMES[0]


# --------------------------------------------------------------------------
# 롱/숏 추세 판정 — 4개 기준 점수 (2026-12-02 사용자 요청)
# --------------------------------------------------------------------------
LONG_EMOJI = "📈"
SHORT_EMOJI = "📉"
NEUTRAL_EMOJI = "⚖"

CRITERIA_LABELS: Tuple[str, ...] = ("20선 위치", "60선 추세", "일목 전환·기준", "MACD")

ACTION_TEXT: Dict[str, str] = {
    "long": "20선 위 흐름 유지 — 눌림에서 분할 매수 우위, 20선 이탈하면 손절",
    "short": "반등은 분할 매도 기회 — 신규 매수는 20선 회복까지 관망",
    "neutral": "방향 미확정 — 20선·MACD가 같은 쪽으로 설 때 대응",
}


# ---- 추세 강도 (2026-12-05 사용자 요청) ----
# 4개 기준 중 롱 개수를 그대로 강도로 쓴다.
#   4/4 → 🔥 강한 롱 (강도 4, 진한 빨강)
#   3/4 → 롱 (강도 3, 빨강)
#   2/4 → ⚖ 중립 (회색)
#   1/4 → 숏 (강도 3, 밝은 파랑)
#   0/4 → ❄️ 강한 숏 (강도 4, 진한 파랑)
# 앱은 글자색·굵기·미터로, 아이폰 위젯은 배지 색으로 같은 강도를 보여 준다.
# `badge`("롱4"·"숏3"·"중립")는 위젯 JSON에 그대로 실려 Scriptable이 읽는다.
@dataclass(frozen=True)
class TrendStrength:
    """판정 강도 — 이름·위젯 배지 문구·단계(4·3·2)·색조·배지 색."""

    key: str        # "strong_long" | "long" | "neutral" | "short" | "strong_short" | "none"
    label: str      # 앱·칩 표기: "강한 롱" | "롱" | "중립" | "숏" | "강한 숏"
    badge: str      # 위젯 배지 표기: "롱4" | "롱3" | "중립" | "숏3" | "숏4"
    level: int      # 강도 단계 — 4(강한 롱/숏) · 3(롱/숏) · 2(중립)
    tone: str       # "long" | "short" | "neutral"
    color: str      # 위젯 배지 배경 — 흰 글자 대비가 선명한 색

    @property
    def css(self) -> str:
        """앱 색 진하기 클래스 — s4(진함) · s3 · s2(중립)."""
        return f"s{self.level}"


STRENGTH_NONE = TrendStrength("none", "-", "-", 2, "neutral", "#28322D")
STRENGTH_STRONG_LONG = TrendStrength("strong_long", "강한 롱", "롱4", 4, "long", "#B3251F")
STRENGTH_LONG = TrendStrength("long", "롱", "롱3", 3, "long", UP)
STRENGTH_NEUTRAL = TrendStrength("neutral", "중립", "중립", 2, "neutral", "#333E39")
STRENGTH_SHORT = TrendStrength("short", "숏", "숏3", 3, "short", DOWN)
STRENGTH_STRONG_SHORT = TrendStrength("strong_short", "강한 숏", "숏4", 4, "short", "#1C5AA6")

STRENGTH_EMOJI: Dict[str, str] = {"strong_long": "🔥", "strong_short": "❄️"}

STRENGTH_TAIL: Dict[str, str] = {
    "strong_long": "상승 추세",
    "long": "상승 우위",
    "neutral": "전환 대기 (관망)",
    "short": "하락 우위",
    "strong_short": "하락 추세",
    "none": "판정할 지표 없음",
}


def headline_for(long: int, total: int) -> str:
    """점수 → 판정 카드 제목.

    예: 4/4 → '📈🔥 강한 롱 (4/4) — 상승 추세',
        3/4 → '📈 롱 (3/4) — 상승 우위', 0/4 → '📉❄️ 강한 숏 (0/4) — 하락 추세'.
    """
    s = strength_of(long, total)
    emoji = {"long": LONG_EMOJI, "short": SHORT_EMOJI,
             "neutral": NEUTRAL_EMOJI}[s.tone]
    spike = STRENGTH_EMOJI.get(s.key, "")
    mark = f"{emoji} {spike}" if spike else emoji
    return f"{mark} {s.label} ({long}/{total}) — {STRENGTH_TAIL[s.key]}"


def strength_of(long: int, total: int) -> TrendStrength:
    """롱 개수·기준 수 → 추세 강도.

    4개 기준이면 4/4 강한 롱 · 3/4 롱 · 2/4 중립 · 1/4 숏 · 0/4 강한 숏이고,
    기준이 4개가 아니어도(지표가 모자라 한두 개가 빠져도) 비율로 같은 규칙을 쓴다.
    """
    try:
        long = int(long)
        total = int(total)
    except (TypeError, ValueError):
        return STRENGTH_NONE
    if total <= 0:
        return STRENGTH_NONE
    long = max(0, min(long, total))
    short = total - long
    if long == total:
        return STRENGTH_STRONG_LONG
    if short == total:
        return STRENGTH_STRONG_SHORT
    if long * 2 == total:
        return STRENGTH_NEUTRAL
    return STRENGTH_LONG if long > short else STRENGTH_SHORT


@dataclass(frozen=True)
class Criterion:
    """판정 기준 한 줄 — 이름·상태 문구·색조(롱/숏)·수치."""

    label: str
    state: str
    tone: str            # "long" | "short" | "neutral" | "warn" | "none"
    detail: str = ""


@dataclass
class TrendVerdict:
    """한 주기의 롱/숏 종합 판정."""

    timeframe: str
    date: object
    close: float
    change: Optional[float]
    rows: List[Criterion]
    long: int
    short: int
    total: int
    verdict: str                                  # "long" | "short" | "neutral"
    headline: str                                 # 예: "📈🔥 강한 롱 (4/4) — 상승 추세"
    action: str
    band: Optional[Criterion] = None
    partial: bool = False
    rsi: Optional[RsiSnapshot] = None              # 참고용 RSI(14)·교차 상태(점수 제외)

    @property
    def score_text(self) -> str:
        return f"롱 {self.long} / {self.total} · 숏 {self.short} / {self.total}"

    @property
    def short_label(self) -> str:
        return {"long": "롱 우위", "short": "숏 우위", "neutral": "중립"}[self.verdict]

    @property
    def strength(self) -> TrendStrength:
        """이 판정의 강도 — 4/4 강한 롱 · 3/4 롱 · 2/4 중립 · 1/4 숏 · 0/4 강한 숏."""
        return strength_of(self.long, self.total)

    @property
    def strength_text(self) -> str:
        """카드·칩에 쓰는 강도 표기 — 예: '강한 롱 (4/4)', '숏 (1/4)'."""
        return f"{self.strength.label} ({self.long}/{self.total})"


def _pct_detail(close: float, line: float) -> str:
    return f"{(close / line - 1) * 100:+.1f}%"


def band_position(pct_b: Optional[float]) -> Optional[Criterion]:
    """볼린저 밴드 안에서의 위치 — 참고용(점수에는 넣지 않는다)."""
    if pct_b is None:
        return None
    if pct_b > 1.0:
        return Criterion("볼린저 밴드", "상단 돌파 · 과열 주의", "warn", f"%b {pct_b:.0%}")
    if pct_b >= 0.8:
        return Criterion("볼린저 밴드", "상단 과열 주의", "warn", f"%b {pct_b:.0%}")
    if pct_b < 0.0:
        return Criterion("볼린저 밴드", "하단 이탈 · 반등 시도", "neutral", f"%b {pct_b:.0%}")
    if pct_b <= 0.2:
        return Criterion("볼린저 밴드", "하단 반등 시도", "neutral", f"%b {pct_b:.0%}")
    return Criterion("볼린저 밴드", "중단 안착", "neutral", f"%b {pct_b:.0%}")


def judge_trend(bars: Sequence[Bar], timeframe: str = "주봉") -> TrendVerdict:
    """4가지 기준(20선·60선·일목·MACD)을 세어 롱/숏과 강도를 판정한다.

      · 롱 4개   → 📈🔥 강한 롱 (4/4)
      · 롱 3개   → 📈 롱 (3/4)
      · 롱 2개   → ⚖ 중립 (2/4) · 전환 대기
      · 롱 1개   → 📉 숏 (1/4)
      · 롱 0개   → 📉❄️ 강한 숏 (0/4)

    점수가 같을 때(2/2)는 "중립"으로 두고, 어느 쪽도 강하게 권하지 않는다.
    """
    if not bars:
        raise TrendChartError("판정할 봉이 없습니다.")
    if len(bars) < MIN_JUDGE_BARS:
        raise TrendChartError(
            f"롱/숏 판정에는 최소 {MIN_JUDGE_BARS}봉이 필요합니다(현재 {len(bars)}봉).")
    tf = pick_timeframe(timeframe)
    ind = compute_indicators(bars)
    i = len(bars) - 1
    last = bars[i]

    def at(key: str) -> Optional[float]:
        value = ind[key][i]
        return None if value is None else float(value)

    close = float(last.close)
    ma20, ma60 = at("ma20"), at("ma60")
    tenkan, kijun = at("tenkan"), at("kijun")
    hist = at("hist")
    unit = tf_unit(tf)

    rows: List[Criterion] = []

    # 1. 큰 추세 — 현재가 vs 20선
    if ma20:
        up = close >= ma20
        rows.append(Criterion(
            "20선 위치",
            f"20{unit}선 {'위 (상승 우위)' if up else '아래 (돌파 필요)'}",
            "long" if up else "short", _pct_detail(close, ma20)))

    # 2. 중기 추세 — 현재가 vs 60선
    if ma60:
        up = close >= ma60
        rows.append(Criterion(
            "60선 추세",
            f"60{unit}선 {'위 (중기 상승)' if up else '아래 (중기 약세)'}",
            "long" if up else "short", _pct_detail(close, ma60)))

    # 3. 단기 힘 — 일목 전환선 vs 기준선
    if tenkan is not None and kijun is not None:
        up = tenkan >= kijun
        rows.append(Criterion(
            "일목 전환·기준",
            "전환선 > 기준선 (매수세 우위)" if up else "전환선 < 기준선 (조정 압력)",
            "long" if up else "short", f"{tenkan:,.1f} / {kijun:,.1f}"))

    # 4. 에너지 — MACD 히스토그램 양전/음전
    if hist is not None:
        up = hist >= 0
        rows.append(Criterion(
            "MACD",
            "빨강 양전 (상승 힘 붙음)" if up else "파랑 음전 (아직 힘 약함)",
            "long" if up else "short", f"{hist:+.2f}"))

    long_n = sum(1 for r in rows if r.tone == "long")
    short_n = sum(1 for r in rows if r.tone == "short")
    total = len(rows)

    if total == 0:
        raise TrendChartError("지표를 계산할 봉이 모자라 롱/숏을 판정하지 못했습니다.")

    # 판정과 강도는 같은 점수에서 나온다 — 3~4 롱이면 롱, 3~4 숏이면 숏, 2/2면 중립.
    strength = strength_of(long_n, total)
    verdict = strength.tone
    headline = headline_for(long_n, total)

    prev_close = bars[i - 1].close if i > 0 else None
    change = None if not prev_close else (close / prev_close - 1) * 100

    pct_b = None
    upper, lower = at("bb_upper"), at("bb_lower")
    if upper is not None and lower is not None and upper > lower:
        pct_b = (close - lower) / (upper - lower)

    return TrendVerdict(
        timeframe=tf,
        date=last.date,
        close=close,
        change=change,
        rows=rows,
        long=long_n,
        short=short_n,
        total=total,
        verdict=verdict,
        headline=headline,
        action=ACTION_TEXT[verdict],
        band=band_position(pct_b),
        partial=tf == "주봉" and is_partial_week(bars),
        rsi=rsi_snapshot(ind),
    )


def contrast_line(weekly: TrendVerdict, daily: TrendVerdict,
                  big_tf: str = "주봉", small_tf: str = "일봉") -> Tuple[str, str]:
    """큰 주기·짧은 주기를 나란히 놓고 한 줄 해석 — (문구, 색조).

    기본은 주봉·일봉이다. 15분봉을 고르면 일봉(큰 흐름)과 15분봉(타점)을
    비교하도록 주기 이름을 바꿔 끼운다.
    """
    w, d = weekly.verdict, daily.verdict
    both = f"{big_tf}·{small_tf} 모두"
    if w == "long" and d == "long":
        return f"{both} 롱 — 추세 추종에 유리한 자리", "long"
    if w == "long" and d == "short":
        return f"{big_tf} 롱 · {small_tf} 숏 — 상승 추세 속 눌림, 20선 지지 확인", "long"
    if w == "short" and d == "long":
        return f"{big_tf} 숏 · {small_tf} 롱 — 단기 반등, 추세 전환은 아직", "neutral"
    if w == "short" and d == "short":
        return f"{both} 숏 — 반등은 매도 기회", "short"
    if w == "neutral" and d == "long":
        return f"{big_tf} 중립 · {small_tf} 롱 — 단기 반등 시도", "neutral"
    if w == "neutral" and d == "short":
        return f"{big_tf} 중립 · {small_tf} 숏 — 단기 조정 압력", "neutral"
    if w == "long" and d == "neutral":
        return f"{big_tf} 롱 · {small_tf} 중립 — 조정 중, 20선 지지 확인", "long"
    if w == "short" and d == "neutral":
        return f"{big_tf} 숏 · {small_tf} 중립 — 반등 힘이 아직 약함", "short"
    return f"{both} 중립 — 방향 확인 대기", "neutral"


def pair_strength_labels(big: TrendVerdict, small: TrendVerdict) -> Tuple[str, str]:
    """대조 칩 문구 — 강도까지 담는다(예: '강한 롱', '단기 숏').

    chip에는 점수 줄과 달리 숫자를 넣지 않고 강도 이름만 쓴다(폰 가로 폭).
    큰 주기와 방향이 엇갈리면 기존 pair_labels처럼 작은 주기에 '단기'를 붙인다.
    """
    bl, sl = big.strength.label, small.strength.label
    if small.verdict != "neutral" and small.verdict != big.verdict:
        sl = f"단기 {sl}"
    return bl, sl


def pair_labels(weekly: TrendVerdict, daily: TrendVerdict) -> Tuple[str, str]:
    """요약 칩 문구 — (주봉 라벨, 일봉 라벨). 반대 방향이면 '단기 반등/조정'으로 쓴다."""
    w, d = weekly.verdict, daily.verdict
    wl = weekly.short_label
    dl = daily.short_label
    if w == "short" and d == "long":
        dl = "단기 롱 반등"
    elif w == "long" and d == "short":
        dl = "단기 숏 조정"
    elif w == "neutral" and d == "long":
        dl = "단기 롱 시도"
    return wl, dl


def scan_long_short(symbols: Optional[Sequence[str]] = None,
                    max_workers: int = 6) -> List[dict]:
    """주요 지수의 주봉·일봉 롱/숏을 한 번에 판독한다(앱에서 버튼을 눌렀을 때만).

    한 종목의 일봉을 한 번만 받아 주봉·일봉 판정을 같이 계산하므로 요청은 지수 수만큼이다.
    개별 종목은 사용자가 검색창에서 직접 골라 차트로 본다(2026-12-02 사용자 요청).
    """
    syms = [find_symbol(n) for n in symbols] if symbols else list(TREND_SYMBOLS)

    def one(sym: TrendSymbol) -> dict:
        try:
            daily, source = load_bars(sym)
            weekly = to_weekly(daily)
            return {
                "name": sym.name,
                "market": sym.market,
                "source": source,
                "weekly": judge_trend(weekly, "주봉"),
                "daily": judge_trend(daily, "일봉"),
                "error": "",
            }
        except Exception as exc:  # noqa: BLE001
            return {"name": sym.name, "market": sym.market, "source": "",
                    "weekly": None, "daily": None, "error": str(exc)}

    with ThreadPoolExecutor(max_workers=max_workers) as pool:
        return list(pool.map(one, syms))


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


def load_timeframes(sym: TrendSymbol) -> Tuple[List[Bar], List[Bar], str]:
    """한 번 받은 일봉으로 일봉·주봉을 함께 돌려준다(주봉·일봉 판정을 같이 보려고).

    반환: (일봉, 주봉, 출처)
    """
    daily, source = load_bars(sym)
    return daily, to_weekly(daily), source


# ---- 15분봉 ----
def intraday_targets(sym: TrendSymbol) -> List[str]:
    """15분봉을 받아 볼 Yahoo 심볼 후보.

    미국 3대 지수는 24시간 선물(ES=F·NQ=F·YM=F)을 먼저 쓴다. 현물 지수(^GSPC 등)는
    정규장 시간에만 봉이 있고 밤사이 흐름이 비지만, 선물은 하루가 끊기지 않아
    정호님이 4번 탭에서 보는 차트와 같은 흐름이 된다. 선물이 안 되면 현물로 되돌아간다.
    """
    out: List[str] = []
    if sym.name in INTRADAY_FUTURES:
        out.append(INTRADAY_FUTURES[sym.name][0])
    if sym.yahoo and sym.yahoo not in out:
        out.append(sym.yahoo)
    # 국내 종목은 Yahoo 심볼을 미리 알 수 없어(네이버 6자리 코드만 있다) .KS·.KQ로 찾아 본다
    if sym.naver and sym.naver.isdigit():
        for suffix in (".KS", ".KQ"):
            candidate = sym.naver + suffix
            if candidate not in out:
                out.append(candidate)
    return out


def intraday_name(sym: TrendSymbol) -> str:
    """15분봉 화면에 보여 줄 이름 — 미국 지수는 선물 심볼을 함께 적는다."""
    if sym.name in INTRADAY_FUTURES:
        return INTRADAY_FUTURES[sym.name][1]
    return sym.name


def load_intraday_bars(sym: TrendSymbol) -> Tuple[List[Bar], str]:
    """15분봉(최근 5거래일, KST 시각) — 반환: (봉, 출처).

    Yahoo는 분봉을 최근 5거래일만 준다. 60봉이 안 되면 판정·RSI를 계산할 수 없어
    TrendChartError로 알리고 일봉을 권한다(주 초반·긴 휴장 뒤에 생긴다).
    """
    attempts: List[str] = []
    for symbol in intraday_targets(sym):
        try:
            bars = fetch_yahoo_intraday(symbol, INTRADAY_INTERVAL, INTRADAY_RANGE)
            if len(bars) >= INTRADAY_MIN_BARS:
                return bars, f"Yahoo Finance · {symbol} {INTRADAY_INTERVAL}"
            attempts.append(f"{symbol} {len(bars)}봉")
        except Exception as exc:  # noqa: BLE001
            attempts.append(f"{symbol} 실패({exc.__class__.__name__})")
    raise TrendChartError(
        f"{sym.name} 15분봉을 충분히 가져오지 못했습니다"
        f"(시도: {', '.join(attempts) if attempts else '없음'}). "
        f"15분봉은 최근 5거래일만 제공되니 주봉·일봉으로 보세요."
    )


def load_bars_for(sym: TrendSymbol, timeframe: str) -> Tuple[List[Bar], str]:
    """고른 주기의 봉만 가져온다(주봉·일봉은 일봉을 받아 주봉으로 묶는다)."""
    tf = pick_timeframe(timeframe)
    if tf == INTRADAY_TF:
        return load_intraday_bars(sym)
    daily, source = load_bars(sym)
    return (to_weekly(daily) if tf == "주봉" else list(daily)), source


def prepared_bars(sym: TrendSymbol, timeframe: str) -> Tuple[List[Bar], str, str]:
    """고른 주기로 변환한 봉과 출처. 반환: (봉, 출처, 실제 주기)."""
    tf = pick_timeframe(timeframe)
    bars, source = load_bars_for(sym, tf)
    return list(bars), source, tf


# --------------------------------------------------------------------------
# 그림
# --------------------------------------------------------------------------
def _num(value: Optional[float], digits: int = 2) -> Optional[float]:
    return None if value is None else round(float(value), digits)


def _axis_x(view: Sequence[Bar], intraday: bool) -> List[object]:
    """x축 값 — 15분봉은 '12-03 10:15' 문자열(막대를 고르게 펼친다).

    15분봉을 datetime 축으로 두면 밤·주말 빈 시간이 그대로 폭을 차지해
    한국 지수는 하루 6시간 반짜리 봉이 화면의 일부만 차지한다. 종목·날짜가
    붙은 문자열(카테고리 축)로 두면 모든 봉이 같은 폭으로 늘어서고,
    시각은 라벨과 호버에 그대로 남는다.
    """
    if intraday:
        return [f"{b.date:%m-%d %H:%M}" for b in view]
    return [b.date for b in view]


def _add_price_panel(fig: go.Figure, row: int, x, ind, start: int,
                     view, detail: bool) -> None:
    """가격 칸 — 캔들 + 볼린저 + 20선(+상세 선). 3칸 차트와 단독 칸이 함께 쓴다."""
    # ---- 위 칸: 캔들 (봉을 굵게 — 라인 두께를 줄이고 whisker를 좁힌다) ----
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
            line=dict(width=0.7),
            whiskerwidth=0.3,
        ),
        row=row, col=1,
    )

    # ---- 볼린저 (20, 2) — 은은한 반투명 영역 + 점선 상·하단 ----
    fig.add_trace(
        go.Scatter(
            x=x, y=[_num(v) for v in ind["bb_lower"][start:]],
            name="볼린저", legendgroup="bb", showlegend=False,
            line=dict(color=BB_COLOR, width=1, dash="dot"),
            hoverinfo="skip",
        ),
        row=row, col=1,
    )
    fig.add_trace(
        go.Scatter(
            x=x, y=[_num(v) for v in ind["bb_upper"][start:]],
            name=f"볼린저({BOLL_N},{BOLL_K:g})", legendgroup="bb", showlegend=False,
            line=dict(color=BB_COLOR, width=1, dash="dot"),
            fill="tonexty", fillcolor="rgba(111,131,120,0.09)",
            hovertemplate="볼린저 상단 %{y:,.2f}<extra></extra>",
        ),
        row=row, col=1,
    )

    # ---- 20선 — 심플 뷰의 주인공(볼린저 중심선과 같은 값이라 하나로 통합) ----
    fig.add_trace(
        go.Scatter(
            x=x, y=[_num(v) for v in ind["ma20"][start:]],
            name="MA20", legendgroup="ma20",
            line=dict(color=MA_COLORS[20], width=2.6),
            hovertemplate="20선 %{y:,.2f}<extra></extra>",
        ),
        row=row, col=1,
    )

    if detail:
        # ---- 상세 선: 나머지 이평과 일목 전환/기준선 ----
        for n in (5, 60, 120):
            fig.add_trace(
                go.Scatter(
                    x=x, y=[_num(v) for v in ind[f"ma{n}"][start:]],
                    name=f"MA{n}", legendgroup=f"ma{n}",
                    line=dict(color=MA_COLORS[n], width=1.2),
                    hovertemplate=f"MA{n} %{{y:,.2f}}<extra></extra>",
                ),
                row=row, col=1,
            )
        fig.add_trace(
            go.Scatter(
                x=x, y=[_num(v) for v in ind["tenkan"][start:]],
                name=f"전환선({TENKAN})", legendgroup="tenkan",
                line=dict(color=TENKAN_COLOR, width=1.2),
                hovertemplate="전환선 %{y:,.2f}<extra></extra>",
            ),
            row=row, col=1,
        )
        fig.add_trace(
            go.Scatter(
                x=x, y=[_num(v) for v in ind["kijun"][start:]],
                name=f"기준선({KIJUN})", legendgroup="kijun",
                line=dict(color=KIJUN_COLOR, width=1.2),
                hovertemplate="기준선 %{y:,.2f}<extra></extra>",
            ),
            row=row, col=1,
        )


def _add_momentum_panels(fig: go.Figure, x, ind, start: int, detail: bool) -> None:
    """아래 두 칸 — MACD 히스토그램(2행)과 RSI(14)·시그널·교차 화살표(3행)."""
    # ---- 아래 칸: MACD — 막대(히스토그램) 위주로 양전/음전만 바로 보이게 ----
    hist = [_num(v) for v in ind["hist"][start:]]
    fig.add_trace(
        go.Bar(
            x=x, y=hist, name="MACD 히스토그램",
            marker_color=[UP if (v or 0) >= 0 else DOWN for v in hist],
            marker_line_width=0, opacity=0.75,
            hovertemplate="히스토그램 %{y:,.2f}<extra></extra>",
        ),
        row=2, col=1,
    )
    fig.add_trace(
        go.Scatter(
            x=x, y=[_num(v) for v in ind["macd"][start:]],
            name="MACD", legendgroup="macd",
            line=dict(color=MACD_COLOR, width=1.3 if detail else 1.0),
            opacity=1.0 if detail else 0.85,
            hovertemplate="MACD %{y:,.2f}<extra></extra>",
        ),
        row=2, col=1,
    )
    if detail:
        fig.add_trace(
            go.Scatter(
                x=x, y=[_num(v) for v in ind["signal"][start:]],
                name="시그널", legendgroup="signal",
                line=dict(color=SIGNAL_COLOR, width=1.2),
                hovertemplate="시그널 %{y:,.2f}<extra></extra>",
            ),
            row=2, col=1,
        )
    fig.add_hline(y=0, line_width=1, line_color="#242D28", row=2, col=1)

    # ---- 맨 아래 칸: RSI(14) + 시그널선(SMA14) + 교차 화살표 ----
    # "앱도 트레이딩뷰처럼 RSI·노란 시그널선의 골든/데드크로스 지점을 화살표로"
    # (2026-12-04 사용자 요청)
    rsi_vals = [_num(v, 1) for v in ind["rsi"][start:]]
    signal_vals = [_num(v, 1) for v in ind["rsi_signal"][start:]]
    fig.add_trace(
        go.Scatter(
            x=x, y=rsi_vals, name=f"RSI({RSI_N})", legendgroup="rsi",
            line=dict(color=RSI_COLOR, width=1.5),
            hovertemplate=f"RSI({RSI_N}) %{{y:.1f}}<extra></extra>",
        ),
        row=3, col=1,
    )
    fig.add_trace(
        go.Scatter(
            x=x, y=signal_vals, name=f"RSI 시그널(SMA{RSI_SIGNAL_N})",
            legendgroup="rsi",
            line=dict(color=SIGNAL_COLOR, width=1.1),
            hovertemplate="시그널 %{y:.1f}<extra></extra>",
        ),
        row=3, col=1,
    )

    golden_idx, dead_idx = rsi_crosses(ind["rsi"], ind["rsi_signal"])
    golden_idx = [i for i in golden_idx if i >= start]
    dead_idx = [i for i in dead_idx if i >= start]

    def _marker_y(index: int, offset: float) -> float:
        """화살표가 선과 겹치지 않게 떼어 놓은 y (패널 0~100 안)."""
        base = float(ind["rsi"][index])  # type: ignore[arg-type]
        return max(4.0, min(96.0, base + offset))

    if golden_idx:
        fig.add_trace(
            go.Scatter(
                x=[x[i - start] for i in golden_idx],
                y=[_marker_y(i, -10) for i in golden_idx],
                name="▲ 골든크로스", legendgroup="rsi-cross", mode="markers",
                marker=dict(symbol="triangle-up", size=9, color=GOLDEN_COLOR,
                            line=dict(width=0)),
                customdata=[[round(float(ind["rsi"][i]), 1),  # type: ignore[arg-type]
                             round(float(ind["rsi_signal"][i]), 1)]  # type: ignore[arg-type]
                            for i in golden_idx],
                hovertemplate="▲ 골든크로스 · RSI %{customdata[0]:.1f} / 시그널 %{customdata[1]:.1f}<extra></extra>",
            ),
            row=3, col=1,
        )
    if dead_idx:
        fig.add_trace(
            go.Scatter(
                x=[x[i - start] for i in dead_idx],
                y=[_marker_y(i, 10) for i in dead_idx],
                name="▼ 데드크로스", legendgroup="rsi-cross", mode="markers",
                marker=dict(symbol="triangle-down", size=9, color=DEAD_COLOR,
                            line=dict(width=0)),
                customdata=[[round(float(ind["rsi"][i]), 1),  # type: ignore[arg-type]
                             round(float(ind["rsi_signal"][i]), 1)]  # type: ignore[arg-type]
                            for i in dead_idx],
                hovertemplate="▼ 데드크로스 · RSI %{customdata[0]:.1f} / 시그널 %{customdata[1]:.1f}<extra></extra>",
            ),
            row=3, col=1,
        )

    # 30·70 가이드 점선 — 과매도·과매수 경계를 흐리게만 보여 준다
    for level in (RSI_OVERSOLD, RSI_OVERBOUGHT):
        fig.add_hline(y=level, line_width=1, line_dash="dot",
                      line_color=RSI_GUIDE_COLOR, row=3, col=1)


def build_trend_figure(bars: Sequence[Bar], name: str = "",
                       timeframe: str = "주봉", detail: bool = False,
                       display: Optional[int] = None,
                       height: Optional[int] = None,
                       compact: bool = False) -> go.Figure:
    """심플 뷰(기본): 캔들 + 20선 + 볼린저, 아래 칸 MACD 히스토그램, 맨 아래 RSI(14).

    detail=True면 예전 알상무 세팅 전체(이평 5·20·60·120 · 전환/기준선 · MACD선·시그널)를
    다시 깔아 준다. 기본 화면은 선 3개(20선·밴드 상·하)만 남겨 모바일에서 캔들이 시원하게 보인다.
    맨 아래 RSI 칸에는 시그널선과 함께 골든크로스(▲)·데드크로스(▼) 화살표를 찍는다.

    compact=True면 가격 칸 하나만 그린다(4분할의 단독 칸·작은 차트용, `height`로 높이 지정).
    조회·지표·색 규칙은 그대로 같은 코드(compute_indicators·_add_price_panel)를 쓴다.
    """
    if not bars:
        raise TrendChartError("차트로 그릴 봉이 없습니다.")
    tf = pick_timeframe(timeframe)
    is_weekly = tf == "주봉"
    is_intraday = tf == INTRADAY_TF
    if display is None:
        display = DISPLAY_BARS[tf]
    ind = compute_indicators(bars)
    start = max(0, len(bars) - display)
    view = list(bars)[start:]
    x = _axis_x(view, is_intraday)

    fig = make_subplots(
        rows=1 if compact else 3, cols=1, shared_xaxes=True,
        row_heights=[1.0] if compact else [0.56, 0.20, 0.24],
        vertical_spacing=0.045,
    )

    _add_price_panel(fig, 1, x, ind, start, view, detail)

    if not compact:
        _add_momentum_panels(fig, x, ind, start, detail)

    # ---- 축·레이아웃 ----
    top = max((b.high for b in view), default=1)
    digits = 2 if top < 1000 else 0
    fig.update_yaxes(
        row=1, col=1, gridcolor=GRID, zeroline=False,
        tickfont=dict(size=9), tickformat=f",.{digits}f", side="right",
    )
    if not compact:
        fig.update_yaxes(
            row=2, col=1, gridcolor=GRID, zeroline=False,
            tickfont=dict(size=8), nticks=3, side="right",
        )
        fig.update_yaxes(
            row=3, col=1, range=[0, 100], gridcolor=GRID, zeroline=False,
            tickfont=dict(size=8), tickvals=[RSI_OVERSOLD, 50, RSI_OVERBOUGHT],
            side="right",
        )
    if is_intraday:
        # 카테고리 축 — 봉을 고르게 펼치고 시각 라벨은 5개 정도만
        step = max(1, len(x) // 5)
        tick_idx = list(range(0, len(x), step))
        fig.update_xaxes(showgrid=True, gridcolor=GRID, zeroline=False, ticks="",
                         tickfont=dict(size=9), type="category",
                         tickmode="array", tickvals=[x[i] for i in tick_idx],
                         ticktext=[str(x[i]) for i in tick_idx],
                         rangeslider_visible=False)
    else:
        fig.update_xaxes(showgrid=True, gridcolor=GRID, zeroline=False, ticks="",
                         tickfont=dict(size=9), nticks=5, tickformat="%y.%m",
                         hoverformat="%Y-%m-%d")
        # 일봉은 주말 빈 칸을 지운다(주봉은 봉 간격이 원래 7일이라 그대로 둔다)
        fig.update_xaxes(rangebreaks=[dict(bounds=["sat", "mon"])] if not is_weekly else None,
                         rangeslider_visible=False)
    fig.update_layout(
        height=height or CHART_HEIGHT,
        margin=dict(l=2, r=34 if not compact else 26, t=6, b=2),   # 오른쪽 축 눈금 숫자가 잘리지 않게
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        font=dict(color="#D2E0D9", size=10),
        hovermode="x unified",
        dragmode="pan",
        showlegend=False,      # 범례는 app.py의 작은 색점 줄(_tc_legend_html)로 대신한다
        bargap=0.25,
    )
    return fig

