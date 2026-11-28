"""눌림목 반등 검색기(스크리너).

세 가지 원칙을 일봉 지표로 정량화해 종목을 걸러 낸다.

  ① 강한 종목  : 60일선(MA60) 기울기 > 0 이거나 최근 60거래일 수익률 > 0
  ② 눌린 자리  : 20거래일 고점 대비 -4% ~ -20% 조정,
                 또는 MA20 괴리율 -5% ~ +2% 이면서 RSI14가 35 ~ 58(과열 해소)
  ③ 반등 확인  : 최신 거래일 상승 마감(양봉) 또는 5일선 회복 또는 하락 빗각 상향 돌파

세 조건을 모두 채운 종목(3/3)을 먼저, 그다음 2/3을 보여 준다.
국내·미국·ETF 풀은 ThreadPoolExecutor로 병렬 조회한다.

CLI 점검:  python screener.py            # 세 풀 모두
          python screener.py kr us etf   # 원하는 풀만
"""

from __future__ import annotations

import math
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from datetime import date
from typing import Callable, Dict, List, Optional, Sequence, Tuple

import numpy as np

from data_fetcher import Bar, DataError, fetch_kr_daily, fetch_yahoo_daily

# --------------------------------------------------------------------------
# 조건 임계값 (여기만 고치면 검색 기준이 바뀐다)
# --------------------------------------------------------------------------
PULLBACK_DD_MIN = -20.0      # 20일 고점 대비 조정 하한(%)
PULLBACK_DD_MAX = -4.0       # 20일 고점 대비 조정 상한(%)
MA20_GAP_MIN = -5.0          # MA20 괴리율 하한(%)
MA20_GAP_MAX = 2.0           # MA20 괴리율 상한(%)
RSI_MIN = 35.0               # 과열 해소 구간 하한
RSI_MAX = 58.0               # 과열 해소 구간 상한
SLOPE_BARS = 5               # MA60 기울기를 재는 구간(거래일)
MIN_BARS = 65                # MA60 + 60거래일 수익률을 계산할 최소 일봉 수
BAR_COUNT_KR = 150
BAR_COUNT_US = "1y"

CONDITION_HELP: List[Tuple[str, str]] = [
    (
        "① 강한 종목",
        f"60일선(MA60)이 최근 {SLOPE_BARS}거래일 동안 위로 향했거나(기울기 > 0), "
        "최근 60거래일 수익률이 플러스면 통과. 중기 상승 추세가 살아 있는지만 봅니다.",
    ),
    (
        "② 눌린 자리",
        f"20거래일 고점 대비 {PULLBACK_DD_MAX:.0f}% ~ {PULLBACK_DD_MIN:.0f}% 조정됐거나, "
        f"MA20 괴리율이 {MA20_GAP_MIN:+.0f}% ~ {MA20_GAP_MAX:+.0f}% 이면서 "
        f"RSI14가 {RSI_MIN:.0f} ~ {RSI_MAX:.0f}(과열이 풀린 구간)이면 통과. "
        "너무 안 눌렸거나(고점 근처) 너무 무너진 자리(과매도 붕괴)는 걸러 냅니다.",
    ),
    (
        "③ 반등 확인",
        "최신 거래일이 상승 마감(양봉)이거나, 최근 2거래일 안에 5일선을 되찾았거나, "
        "최근 20거래일 하락 빗각(두 고점 연결선)을 상향 돌파했으면 통과. "
        "눌린 자리에서 방향이 실제로 돌아섰는지 봅니다.",
    ),
]

DISCLAIMER = (
    "일봉 종가 기준 기계적 조건 검색입니다. 데이터가 지연되거나 휴장일 수 있고, "
    "결과는 투자 판단 참고용이며 매수·매도 권유가 아닙니다."
)


# --------------------------------------------------------------------------
# 종목 풀
# --------------------------------------------------------------------------
@dataclass(frozen=True)
class Candidate:
    """검색 풀의 종목 한 개."""

    name: str
    symbol: str          # 국내 6자리 코드 또는 Yahoo 티커
    market: str          # "KR" | "US"
    tag: str = ""        # 화면에 같이 보여 줄 짧은 분류


@dataclass(frozen=True)
class Pool:
    key: str
    label: str
    note: str
    members: Tuple[Candidate, ...]

    @property
    def size(self) -> int:
        return len(self.members)


_KR_MAIN: Tuple[Candidate, ...] = (
    Candidate("삼성전자", "005930", "KR", "반도체"),
    Candidate("SK하이닉스", "000660", "KR", "반도체"),
    Candidate("한미반도체", "042700", "KR", "반도체 장비"),
    Candidate("리노공업", "058470", "KR", "반도체 부품"),
    Candidate("이오테크닉스", "039030", "KR", "반도체 장비"),
    Candidate("LG에너지솔루션", "373220", "KR", "2차전지"),
    Candidate("삼성SDI", "006400", "KR", "2차전지"),
    Candidate("에코프로비엠", "247540", "KR", "2차전지 소재"),
    Candidate("에코프로", "086520", "KR", "2차전지 지주"),
    Candidate("POSCO홀딩스", "005490", "KR", "철강·소재"),
    Candidate("LG화학", "051910", "KR", "화학"),
    Candidate("삼성바이오로직스", "207940", "KR", "바이오"),
    Candidate("셀트리온", "068270", "KR", "바이오"),
    Candidate("알테오젠", "196170", "KR", "바이오"),
    Candidate("HLB", "028300", "KR", "바이오"),
    Candidate("현대차", "005380", "KR", "자동차"),
    Candidate("기아", "000270", "KR", "자동차"),
    Candidate("현대모비스", "012330", "KR", "자동차 부품"),
    Candidate("NAVER", "035420", "KR", "인터넷"),
    Candidate("카카오", "035720", "KR", "인터넷"),
    Candidate("KB금융", "105560", "KR", "금융"),
    Candidate("신한지주", "055550", "KR", "금융"),
    Candidate("하나금융지주", "086790", "KR", "금융"),
    Candidate("메리츠금융지주", "138040", "KR", "금융"),
    Candidate("삼성물산", "028260", "KR", "지주·건설"),
    Candidate("SK", "034730", "KR", "지주"),
    Candidate("LG전자", "066570", "KR", "가전"),
    Candidate("두산에너빌리티", "034020", "KR", "기계·에너지"),
)

_US_MAIN: Tuple[Candidate, ...] = (
    Candidate("NVIDIA", "NVDA", "US", "반도체"),
    Candidate("Apple", "AAPL", "US", "하드웨어"),
    Candidate("Microsoft", "MSFT", "US", "소프트웨어"),
    Candidate("Alphabet", "GOOGL", "US", "인터넷"),
    Candidate("Amazon", "AMZN", "US", "이커머스"),
    Candidate("Meta", "META", "US", "인터넷"),
    Candidate("Broadcom", "AVGO", "US", "반도체"),
    Candidate("AMD", "AMD", "US", "반도체"),
    Candidate("TSMC", "TSM", "US", "반도체"),
    Candidate("Tesla", "TSLA", "US", "자동차"),
    Candidate("Berkshire B", "BRK-B", "US", "지주"),
    Candidate("JPMorgan", "JPM", "US", "금융"),
    Candidate("Visa", "V", "US", "금융"),
    Candidate("Mastercard", "MA", "US", "금융"),
    Candidate("UnitedHealth", "UNH", "US", "헬스케어"),
    Candidate("Eli Lilly", "LLY", "US", "제약"),
    Candidate("Johnson & Johnson", "JNJ", "US", "제약"),
    Candidate("ExxonMobil", "XOM", "US", "에너지"),
    Candidate("Walmart", "WMT", "US", "유통"),
    Candidate("Costco", "COST", "US", "유통"),
    Candidate("Procter & Gamble", "PG", "US", "생활용품"),
    Candidate("Home Depot", "HD", "US", "유통"),
    Candidate("Oracle", "ORCL", "US", "소프트웨어"),
    Candidate("Netflix", "NFLX", "US", "미디어"),
    Candidate("Salesforce", "CRM", "US", "소프트웨어"),
)

_ETF_ISA: Tuple[Candidate, ...] = (
    Candidate("TIGER 미국S&P500", "360750", "KR", "S&P500"),
    Candidate("KODEX 미국S&P500", "379800", "KR", "S&P500"),
    Candidate("KODEX 미국나스닥100", "379810", "KR", "나스닥100"),
    Candidate("TIGER 미국나스닥100", "133690", "KR", "나스닥100"),
    Candidate("ACE 미국빅테크TOP7 Plus", "465580", "KR", "빅테크"),
    Candidate("SOL 미국테크TOP10", "481190", "KR", "미국 테크"),
    Candidate("TIGER 반도체TOP10", "396500", "KR", "반도체"),
    Candidate("TIGER 미국배당다우존스", "458730", "KR", "미국 배당"),
    Candidate("KODEX TDF2050액티브", "434060", "KR", "TDF 2050"),
    Candidate("KODEX 200", "069500", "KR", "코스피200"),
)

POOLS: Dict[str, Pool] = {
    "kr": Pool("kr", "국내 주요 종목", "코스피·코스닥 시총 상위와 대표 유동성 종목", _KR_MAIN),
    "us": Pool("us", "미국 주요 종목", "S&P500·나스닥 대표 대형주", _US_MAIN),
    "etf": Pool("etf", "내 관심 ETF (ISA·연금용)", "ISA·연금 계좌에서 보는 미국 지수·테마 ETF", _ETF_ISA),
}

DEFAULT_POOL = "kr"


def pool_labels() -> Dict[str, str]:
    """{pool key: 화면용 라벨}"""
    return {key: pool.label for key, pool in POOLS.items()}


def get_pool(key: str) -> Pool:
    return POOLS.get(key) or POOLS[DEFAULT_POOL]


# --------------------------------------------------------------------------
# 지표 계산
# --------------------------------------------------------------------------
def _sma(values: np.ndarray, window: int) -> np.ndarray:
    out = np.full(len(values), np.nan)
    if len(values) < window:
        return out
    kernel = np.ones(window) / window
    out[window - 1:] = np.convolve(values, kernel, mode="valid")
    return out


def _rsi_wilder(closes: np.ndarray, period: int = 14) -> np.ndarray:
    out = np.full(len(closes), np.nan)
    if len(closes) <= period:
        return out
    deltas = np.diff(closes)
    gains = np.where(deltas > 0, deltas, 0.0)
    losses = np.where(deltas < 0, -deltas, 0.0)
    avg_gain = gains[:period].mean()
    avg_loss = losses[:period].mean()
    out[period] = 100.0 - (100.0 / (1.0 + (avg_gain / avg_loss if avg_loss else math.inf)))
    for i in range(period + 1, len(closes)):
        avg_gain = (avg_gain * (period - 1) + gains[i - 1]) / period
        avg_loss = (avg_loss * (period - 1) + losses[i - 1]) / period
        rs = avg_gain / avg_loss if avg_loss else math.inf
        out[i] = 100.0 - (100.0 / (1.0 + rs))
    return out


def _wedges(closes: np.ndarray, window: int = 20) -> Optional[Tuple[float, int]]:
    """최근 window 안 주요 두 고점(종가)을 잇는 선의 (기울기, 둘째 점 인덱스)."""
    n = len(closes)
    if n < 5:
        return None
    start = max(1, n - window)
    peaks = [
        i for i in range(start, n - 1)
        if closes[i] >= closes[i - 1] and closes[i] >= closes[i + 1] and i <= n - 3
    ]
    if len(peaks) >= 2:
        i2 = peaks[-1]
        earlier = [i for i in peaks[:-1] if i2 - i >= 2]
        if earlier:
            i1 = max(earlier, key=lambda i: closes[i])
            return float((closes[i2] - closes[i1]) / (i2 - i1)), i2
    return None


def _wedge_value(wedge: Tuple[float, int], x: int, closes: np.ndarray) -> float:
    slope, i2 = wedge
    return float(closes[i2] + slope * (x - i2))


@dataclass
class Metrics:
    """한 종목의 지표 묶음(숫자만)."""

    last_date: date
    close: float
    prev_close: float
    change_pct: float
    high20: float
    drawdown20: float
    ma20: float
    disparity20: float
    ma60: float
    ma60_slope_pct: float
    ret60_pct: float
    rsi: float
    ma5: float
    ma5_gap: float
    ma5_reclaim: bool
    wedge_dir: str
    wedge_gap: float
    wedge_breakout: bool
    bullish: bool
    up: bool
    volume_ratio: float


def analyze_bars(bars: Sequence[Bar]) -> Metrics:
    """일봉 -> 지표. 일봉이 부족하면 ValueError."""
    if len(bars) < MIN_BARS:
        raise ValueError(f"일봉이 {len(bars)}개뿐이라 지표를 계산할 수 없습니다(최소 {MIN_BARS}개).")

    closes = np.array([b.close for b in bars], dtype=float)
    opens = np.array([b.open for b in bars], dtype=float)
    highs = np.array([b.high for b in bars], dtype=float)
    volumes = np.array([b.volume for b in bars], dtype=float)

    ma5_series = _sma(closes, 5)
    ma20_series = _sma(closes, 20)
    ma60_series = _sma(closes, 60)

    close = float(closes[-1])
    prev_close = float(closes[-2])
    change_pct = (close / prev_close - 1.0) * 100.0 if prev_close else 0.0

    high20 = float(highs[-20:].max())
    drawdown20 = (close / high20 - 1.0) * 100.0 if high20 else 0.0

    ma20 = float(ma20_series[-1])
    ma60 = float(ma60_series[-1])
    ma5 = float(ma5_series[-1])
    disparity20 = (close / ma20 - 1.0) * 100.0 if ma20 else 0.0

    base60 = float(ma60_series[-1 - SLOPE_BARS]) if not np.isnan(ma60_series[-1 - SLOPE_BARS]) else ma60
    ma60_slope_pct = (ma60 / base60 - 1.0) * 100.0 if base60 else 0.0
    ret60_pct = (close / float(closes[-61]) - 1.0) * 100.0 if closes[-61] else 0.0

    rsi = float(_rsi_wilder(closes[-80:], 14)[-1])
    ma5_gap = (close / ma5 - 1.0) * 100.0 if ma5 else 0.0

    # 최근 2거래일 안에 5일선 회복 (오늘 종가가 5일선 위, 그 전에는 아래)
    ma5_reclaim = False
    for k in (1, 2):
        if len(closes) > k + 1:
            if closes[-k] > ma5_series[-k] and closes[-k - 1] <= ma5_series[-k - 1]:
                ma5_reclaim = True
                break

    wedge = _wedges(closes)
    wedge_dir = "하락"
    wedge_gap = 0.0
    wedge_breakout = False
    if wedge:
        slope, i2 = wedge
        wedge_dir = "상승" if slope > 0 else "하락"
        line_now = _wedge_value(wedge, len(closes) - 1, closes)
        wedge_gap = (close / line_now - 1.0) * 100.0 if line_now else 0.0
        if slope < 0:  # 하락 빗각만 돌파로 본다
            for k in (1, 2):
                if len(closes) > k + 1:
                    now_above = closes[-k] > _wedge_value(wedge, len(closes) - k, closes)
                    before_below = closes[-k - 1] <= _wedge_value(wedge, len(closes) - k - 1, closes)
                    if now_above and before_below:
                        wedge_breakout = True
                        break

    avg_volume20 = float(volumes[-20:].mean()) if len(volumes) >= 20 else float(volumes.mean())
    volume_ratio = float(volumes[-1] / avg_volume20) if avg_volume20 else 0.0

    return Metrics(
        last_date=bars[-1].date,
        close=close,
        prev_close=prev_close,
        change_pct=change_pct,
        high20=high20,
        drawdown20=drawdown20,
        ma20=ma20,
        disparity20=disparity20,
        ma60=ma60,
        ma60_slope_pct=ma60_slope_pct,
        ret60_pct=ret60_pct,
        rsi=rsi,
        ma5=ma5,
        ma5_gap=ma5_gap,
        ma5_reclaim=ma5_reclaim,
        wedge_dir=wedge_dir,
        wedge_gap=wedge_gap,
        wedge_breakout=wedge_breakout,
        bullish=bool(opens[-1] < close),
        up=bool(close > prev_close),
        volume_ratio=volume_ratio,
    )


# --------------------------------------------------------------------------
# 조건 판정
# --------------------------------------------------------------------------
def check_conditions(m: Metrics) -> Tuple[bool, bool, bool]:
    """(강한 추세, 눌린 자리, 반등 확인) 충족 여부."""
    strong = bool(m.ma60_slope_pct > 0 or m.ret60_pct > 0)
    pullback = bool(
        (PULLBACK_DD_MIN <= m.drawdown20 <= PULLBACK_DD_MAX)
        or (MA20_GAP_MIN <= m.disparity20 <= MA20_GAP_MAX and RSI_MIN <= m.rsi <= RSI_MAX)
    )
    rebound = bool(m.up or m.bullish or m.ma5_reclaim or m.wedge_breakout)
    return strong, pullback, rebound


def _quality(m: Metrics) -> float:
    """같은 개수 충족 안에서 줄 세울 품질 점수(0~1)."""
    trend_q = min(1.0, max(0.0, (m.ma60_slope_pct / 2.0 + m.ret60_pct / 20.0) / 2.0))
    pull_q = 1.0 - min(1.0, abs(m.drawdown20 + 9.0) / 11.0)
    hits = sum((m.up or m.bullish, m.ma5_reclaim, m.wedge_breakout))
    reb_q = min(1.0, hits / 2.0 * 0.8 + min(1.0, m.volume_ratio / 1.5) * 0.2)
    return round(0.35 * trend_q + 0.35 * pull_q + 0.30 * reb_q, 4)


@dataclass
class ScreenResult:
    """검색 결과 한 줄."""

    name: str
    code: str
    query: str
    market: str
    tag: str
    metrics: Optional[Metrics] = None
    conditions: Tuple[bool, bool, bool] = (False, False, False)
    passed: int = 0
    quality: float = 0.0
    error: str = ""

    # --- 화면 표시용 ---
    @property
    def ok(self) -> bool:
        return self.metrics is not None and not self.error

    @property
    def price_text(self) -> str:
        if not self.metrics:
            return "-"
        if self.market == "KR":
            return f"{self.metrics.close:,.0f}원"
        return f"${self.metrics.close:,.2f}"

    @property
    def change_text(self) -> str:
        if not self.metrics:
            return "-"
        return f"{self.metrics.change_pct:+.2f}%"

    @property
    def drawdown_text(self) -> str:
        if not self.metrics:
            return "-"
        return f"{self.metrics.drawdown20:+.1f}%"

    @property
    def rsi_text(self) -> str:
        if not self.metrics:
            return "-"
        return f"{self.metrics.rsi:.1f}"

    @property
    def ma_text(self) -> str:
        """빗각 / MA20 상태 한 줄."""
        m = self.metrics
        if not m:
            return "-"
        parts = [f"MA20 {m.disparity20:+.1f}%"]
        parts.append("5일선 위" if m.ma5_gap >= 0 else "5일선 아래")
        if m.wedge_gap:
            word = "상회" if m.wedge_gap >= 0 else "하회"
            mark = "·돌파" if m.wedge_breakout else ""
            parts.append(f"{m.wedge_dir} 빗각 {word} {abs(m.wedge_gap):.1f}%{mark}")
        return " · ".join(parts)

    @property
    def detail_text(self) -> str:
        """각 조건의 근거를 한 줄로."""
        m = self.metrics
        if not m:
            return self.error or "지표를 계산하지 못했습니다."
        strong = (
            f"60일선 기울기 {m.ma60_slope_pct:+.2f}%({SLOPE_BARS}일) · "
            f"60일 수익률 {m.ret60_pct:+.1f}%"
        )
        pull = (
            f"20일 고점 대비 {m.drawdown20:+.1f}% · MA20 괴리 {m.disparity20:+.1f}% · "
            f"RSI14 {m.rsi:.1f}"
        )
        rebounds = []
        if m.up:
            rebounds.append(f"상승 마감 {m.change_pct:+.2f}%")
        elif m.bullish:
            rebounds.append("양봉 마감")
        if m.ma5_reclaim:
            rebounds.append("5일선 회복")
        if m.wedge_breakout:
            rebounds.append("하락 빗각 돌파")
        reb = " · ".join(rebounds) or "반등 신호 없음"
        marks = "".join("✅" if ok else "❌" for ok in self.conditions)
        return f"{marks}  {strong} | {pull} | {reb} (거래량 {m.volume_ratio:.2f}배)"


# --------------------------------------------------------------------------
# 조회
# --------------------------------------------------------------------------
def _load_bars(cand: Candidate, retries: int = 1) -> Tuple[List[Bar], str]:
    """후보 종목의 일봉. 실패하면 DataError."""
    last_error: Optional[Exception] = None
    for attempt in range(retries + 1):
        try:
            if cand.market == "KR":
                bars = fetch_kr_daily(cand.symbol, count=BAR_COUNT_KR)
                if len(bars) >= MIN_BARS:
                    return bars, "네이버 금융"
                for suffix in (".KS", ".KQ"):
                    try:
                        bars = fetch_yahoo_daily(cand.symbol + suffix, BAR_COUNT_US)
                        if len(bars) >= MIN_BARS:
                            return bars, "Yahoo Finance"
                    except Exception:  # noqa: BLE001
                        continue
                raise DataError(f"일봉이 {len(bars)}개뿐입니다.")
            bars = fetch_yahoo_daily(cand.symbol, BAR_COUNT_US)
            if len(bars) >= MIN_BARS:
                return bars, "Yahoo Finance"
            raise DataError(f"일봉이 {len(bars)}개뿐입니다.")
        except Exception as exc:  # noqa: BLE001
            last_error = exc
            if attempt < retries:
                time.sleep(0.4 * (attempt + 1))
    raise DataError(str(last_error) if last_error else "일봉을 가져오지 못했습니다.")


def screen_candidate(cand: Candidate) -> ScreenResult:
    """종목 한 개를 조회·판정한다. 오류도 결과로 돌려준다(검색은 계속)."""
    result = ScreenResult(
        name=cand.name, code=cand.symbol, query=cand.symbol, market=cand.market, tag=cand.tag
    )
    try:
        bars, _source = _load_bars(cand)
        metrics = analyze_bars(bars)
    except (DataError, ValueError) as exc:
        result.error = str(exc) or "조회 실패"
        return result
    except Exception as exc:  # noqa: BLE001
        result.error = f"{exc.__class__.__name__}: {exc}"
        return result

    conditions = check_conditions(metrics)
    result.metrics = metrics
    result.conditions = conditions
    result.passed = sum(1 for ok in conditions if ok)
    result.quality = _quality(metrics)
    return result


def screen(
    pool_key: str,
    workers: int = 8,
    on_progress: Optional[Callable[[int, int], None]] = None,
) -> Tuple[List[ScreenResult], float]:
    """풀 하나를 병렬로 검색한다. (정렬된 결과, 걸린 초)"""
    pool = get_pool(pool_key)
    results: List[ScreenResult] = []
    started = time.time()
    total = pool.size
    done = 0
    with ThreadPoolExecutor(max_workers=max(1, min(workers, total))) as ex:
        futures = {ex.submit(screen_candidate, cand): cand for cand in pool.members}
        for future in as_completed(futures):
            try:
                results.append(future.result())
            except Exception as exc:  # noqa: BLE001
                cand = futures[future]
                results.append(ScreenResult(
                    name=cand.name, code=cand.symbol, query=cand.symbol,
                    market=cand.market, tag=cand.tag,
                    error=f"{exc.__class__.__name__}: {exc}",
                ))
            done += 1
            if on_progress:
                try:
                    on_progress(done, total)
                except Exception:  # noqa: BLE001
                    pass

    order = {cand.symbol: i for i, cand in enumerate(pool.members)}
    results.sort(key=lambda r: (order.get(r.code, 999),))
    results.sort(key=lambda r: (-r.passed, -r.quality))
    return results, time.time() - started


def top_results(results: Sequence[ScreenResult], min_passed: int = 3) -> List[ScreenResult]:
    """3/3처럼 기준 이상만 골라 낸다(콘솔·다른 스크립트용)."""
    return [r for r in results if r.ok and r.passed >= min_passed]


# --------------------------------------------------------------------------
# CLI 점검
# --------------------------------------------------------------------------
def _cli(keys: Sequence[str]) -> int:
    failed_total = 0
    for key in keys:
        pool = get_pool(key)
        print(f"\n=== {pool.label} ({pool.size}종목, 조회 시작) ===")
        results, elapsed = screen(key)
        ok = [r for r in results if r.ok]
        errors = [r for r in results if not r.ok]
        counts = {n: len([r for r in ok if r.passed == n]) for n in (3, 2, 1, 0)}
        print(f"조회 {len(ok)}/{len(results)}종목 · {elapsed:.1f}초 · "
              f"3/3 {counts[3]} · 2/3 {counts[2]} · 1/3 {counts[1]} · 0/3 {counts[0]}")
        for r in results:
            if not r.ok:
                continue
            if r.passed < 2:
                continue
            m = r.metrics
            assert m is not None
            print(f"  [{r.passed}/3] {r.name:<22} {r.price_text:>12} {r.change_text:>8} "
                  f"고점대비 {r.drawdown_text:>7} RSI {r.rsi_text:>5}  {r.ma_text}")
            print(f"          {r.detail_text}")
        if errors:
            failed_total += len(errors)
            print("  조회 실패:", ", ".join(f"{r.name}({r.error[:40]})" for r in errors))
    return 0 if failed_total == 0 else 1


if __name__ == "__main__":
    import sys

    args = [a.lower() for a in sys.argv[1:] if a.lower() in POOLS]
    sys.exit(_cli(args or list(POOLS)))
