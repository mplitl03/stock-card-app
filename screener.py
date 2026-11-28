"""눌림목 반등 검색기(스크리너).

세 가지 원칙을 일봉 지표로 정량화해 종목을 걸러 낸다.

  ① 강한 종목  : 60일선(MA60) 기울기 > 0 이거나 최근 60거래일 수익률 > 0
  ② 눌린 자리  : 20거래일 고점 대비 -4% ~ -20% 조정,
                 또는 MA20 괴리율 -5% ~ +2% 이면서 RSI14가 35 ~ 58(과열 해소)
  ③ 반등 확인  : 최신 거래일 상승 마감(양봉) 또는 5일선 회복 또는 하락 빗각 상향 돌파

세 조건을 모두 채운 종목(3/3)을 먼저, 그다음 2/3을 보여 준다. 여기에 판단을 돕는
보조 지표 세 가지를 배지로 함께 보여 준다(점수에는 넣지 않는다).

  ④ 거래량 동반 : 최신 거래일 거래량 / 20일 평균 >= 1.2배 (거래량이 0인 지수는 N/A)
  ⑤ 장기 추세   : 종가 > MA200 (일봉 200봉 이상일 때만 계산)
  ⑥ 손익비 참고 : (20일 저항 - 현재가) / (현재가 - 20일 지지)
  ⑦ 추격 방지   : 최신 거래일 등락률 +0.5% ~ +6.0% (이미 급등한 자리는 제외)
  ⑧ 수급 동반   : 국내 개별주 최근 5거래일 외국인+기관 순매수 합계 > 0 (그 외 N/A)
  ⑨ 흑자 확인   : PER > 0 (국내는 네이버, 해외는 Yahoo / ETF·지수는 N/A)

이 중 ①~③과 ④⑤⑥⑦, 그리고 확인된 ⑧⑨를 모두 통과한 종목을 '⭐ 핵심 조건 모두 충족'
최상위 후보로 따로 모은다. N/A인 항목은 결격 사유로 삼지 않는다.

국내·미국·ETF·지수·선물 풀은 ThreadPoolExecutor로 병렬 조회한다.

CLI 점검:  python screener.py            # 네 풀 모두
          python screener.py kr us etf idx  # 원하는 풀만
"""

from __future__ import annotations

import math
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from datetime import date
from typing import Callable, Dict, List, Optional, Sequence, Tuple

import numpy as np

from data_fetcher import (
    Bar,
    DataError,
    InvestorTrend,
    Valuation,
    fetch_index_daily,
    fetch_investor_trend,
    fetch_kr_daily,
    fetch_naver_valuation,
    fetch_yahoo_daily,
    fetch_yahoo_valuation,
)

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
MA200_BARS = 200             # MA200을 계산할 최소 일봉 수(이보다 적으면 N/A)
VOL_RATIO_MIN = 1.2          # ④ 거래량 동반 기준(20일 평균 대비 배수)
CHANGE_PCT_MIN = 0.5         # ⑦ 추격 방지: 최신 거래일 등락률 하한(%)
CHANGE_PCT_MAX = 6.0         # ⑦ 추격 방지: 상한(%). 이미 +7% 이상 급등한 자리는 제외
SUPPLY_DAYS = 5              # ⑧ 수급: 최근 몇 거래일 합계를 볼지
CORE_RR_MIN = 1.5            # ⭐ 핵심 조건의 손익비 기준
DEFAULT_WORKERS = 10         # 병렬 조회 스레드 수(수급·PER 추가 조회까지 감당)
BAR_COUNT_KR = 300           # 국내 일봉 요청 개수(MA200까지 계산하려면 200봉 이상 필요)
BAR_COUNT_US = "2y"          # 해외 일봉 요청 범위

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
    (
        "④ 거래량 동반 (보조)",
        f"최신 거래일 거래량이 20일 평균의 {VOL_RATIO_MIN}배 이상이면 배지가 켜집니다. "
        "눌린 자리에서 반등이 거래량을 동반하는지 보는 지표입니다. "
        "거래량이 0으로 오는 현물 지수(^SOX 등)는 0배로 오판하지 않고 N/A로 표시하며, "
        "검색에서는 걸러 내지 않습니다.",
    ),
    (
        "⑤ 장기 추세 (보조)",
        f"종가가 200일선(MA200) 위면 배지가 켜집니다. 일봉이 {MA200_BARS}봉 이상일 때만 계산하고, "
        "그보다 짧으면 N/A로 둡니다. 중기 눌림이 장기 상승 추세 안에서 나온 것인지 보는 기준입니다.",
    ),
    (
        "⑥ 손익비 참고 (보조)",
        "(20거래일 저항선 - 현재가) / (현재가 - 20거래일 지지선). 1보다 크면 남은 상단 여지가 "
        "하단 위험보다 크다는 뜻입니다. 현재가가 저항 위이거나 지지 아래면 계산이 성립하지 않아 N/A입니다. "
        "손익비는 진입가·손절가를 정하는 값이 아니라 자리만 보는 참고 수치입니다.",
    ),
    (
        "⑦ 추격 매수 방지 (보조)",
        f"최신 거래일 등락률이 {CHANGE_PCT_MIN:+.1f}% ~ {CHANGE_PCT_MAX:+.1f}% 안이면 배지가 켜집니다. "
        "눌린 자리에서 깔끔하게 반등을 시작한 폭만 보고, 이미 +7% 이상 급등해 추격이 되는 자리는 "
        "배지를 끕니다. 하루에 크게 오른 종목을 뒤늦게 쫓는 것을 막는 장치입니다.",
    ),
    (
        "⑧ 수급 동반 (보조·국내 개별주)",
        f"네이버 증권의 투자자별 순매수에서 최근 {SUPPLY_DAYS}거래일 외국인 + 기관 순매수 합계가 "
        "플러스면 배지가 켜집니다. 국내 개별주만 계산하고, 미국 주식·ETF·지수는 N/A로 둡니다. "
        "조회가 늦거나 실패해도 예외 없이 N/A로 표시하며 결격 사유로 삼지 않습니다.",
    ),
    (
        "⑨ 부실주 제외 (보조)",
        "PER이 0보다 크면(이익을 내면) 배지가 켜집니다. 국내는 네이버 증권, 미국 개별주는 Yahoo의 "
        "최근 trailing PER을 봅니다. 적자면 배지를 끄고, ETF·지수처럼 PER 개념이 없거나 확인할 수 "
        "없는 경우는 N/A로 둡니다.",
    ),
]


CORE_TITLE = "⭐ 핵심 조건 모두 충족"
CORE_EMPTY_MESSAGE = (
    "현재 장세에서 핵심 조건을 모두 동시에 통과한 종목은 없습니다. "
    "무리한 진입 대신 아래 3/3·2/3 후보를 참고하세요."
)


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
    kind: str = "stock"  # "stock" | "index" (지수·선물은 단위 없이 표시)


@dataclass(frozen=True)
class Pool:
    key: str
    label: str
    note: str
    members: Tuple[Candidate, ...]
    asset: str = "stock"   # "stock" | "etf" | "index" (수급·PER 적용 범위를 가른다)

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

# Yahoo Finance 티커 기준. 선물은 '=F' 표기를 그대로 쓴다.
_INDEX_FUTURES: Tuple[Candidate, ...] = (
    Candidate("S&P 500", "^GSPC", "US", "지수", "index"),
    Candidate("나스닥 100", "^NDX", "US", "지수", "index"),
    Candidate("나스닥 종합", "^IXIC", "US", "지수", "index"),
    Candidate("다우존스 30", "^DJI", "US", "지수", "index"),
    Candidate("E-mini S&P 500 선물", "ES=F", "US", "선물", "index"),
    Candidate("E-mini 나스닥 100 선물", "NQ=F", "US", "선물", "index"),
    Candidate("E-mini 다우 선물", "YM=F", "US", "선물", "index"),
    Candidate("필라델피아 반도체", "^SOX", "US", "지수", "index"),
    Candidate("러셀 2000", "^RUT", "US", "지수", "index"),
    Candidate("코스피", "^KS11", "KR", "지수", "index"),
    Candidate("코스피 200", "^KS200", "KR", "지수", "index"),
)

POOLS: Dict[str, Pool] = {
    "kr": Pool("kr", "국내 주요 종목", "코스피·코스닥 시총 상위와 대표 유동성 종목", _KR_MAIN),
    "us": Pool("us", "미국 주요 종목", "S&P500·나스닥 대표 대형주", _US_MAIN),
    "etf": Pool("etf", "내 관심 ETF (ISA·연금용)", "ISA·연금 계좌에서 보는 미국 지수·테마 ETF",
                _ETF_ISA, asset="etf"),
    "idx": Pool("idx", "주요 지수·선물", "미국·국내 대표 지수와 E-mini 선물",
                _INDEX_FUTURES, asset="index"),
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
    # ---- 보조 지표(④⑤⑥) ----
    volume_ratio_valid: bool = False   # False면 거래량 1.2배 판정 불가(N/A)
    ma200: Optional[float] = None      # 일봉 200봉 미만이면 None
    low20: float = 0.0                 # 20거래일 장중 저점(지지선)
    risk_reward: Optional[float] = None  # (저항 - 종가) / (종가 - 지지)

    @property
    def above_ma200(self) -> Optional[bool]:
        """200일선 위인지. 200봉이 안 되면 None(N/A)."""
        if self.ma200 is None or not self.ma200:
            return None
        return self.close > self.ma200

    @property
    def volume_ok(self) -> Optional[bool]:
        """④ 거래량 동반. 거래량이 0으로 오는 지수는 None(N/A)."""
        if not self.volume_ratio_valid:
            return None
        return self.volume_ratio >= VOL_RATIO_MIN


def analyze_bars(bars: Sequence[Bar]) -> Metrics:
    """일봉 -> 지표. 일봉이 부족하면 ValueError."""
    if len(bars) < MIN_BARS:
        raise ValueError(f"일봉이 {len(bars)}개뿐이라 지표를 계산할 수 없습니다(최소 {MIN_BARS}개).")

    closes = np.array([b.close for b in bars], dtype=float)
    opens = np.array([b.open for b in bars], dtype=float)
    highs = np.array([b.high for b in bars], dtype=float)
    lows = np.array([b.low for b in bars], dtype=float)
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
    volume_ratio_valid = bool(avg_volume20 > 0 and float(volumes[-1]) > 0)
    volume_ratio = float(volumes[-1] / avg_volume20) if volume_ratio_valid else 0.0

    # ④⑤⑥ 보조 지표
    low20 = float(lows[-20:].min())
    ma200: Optional[float] = None
    if len(closes) >= MA200_BARS:
        value = float(_sma(closes, MA200_BARS)[-1])
        if not math.isnan(value):
            ma200 = value
    risk_reward: Optional[float] = None
    if close > low20 and high20 > close:
        risk_reward = (high20 - close) / (close - low20)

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
        volume_ratio_valid=volume_ratio_valid,
        ma200=ma200,
        low20=low20,
        risk_reward=risk_reward,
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


def _qty_text(value: float) -> str:
    """주식을 '만주' 단위로 줄여 쓴다(수급 배지·상세 문구용)."""
    if abs(value) >= 10000:
        return f"{value / 10000:+,.1f}만주"
    return f"{value:+,.0f}주"


def core_misses(result: "ScreenResult") -> List[str]:
    """⭐ 핵심 조건에서 빠진 항목 목록. 통과면 빈 리스트.

    N/A인 항목(미국 주식의 수급, ETF·지수의 PER/수급 등)은 결격 사유로 삼지 않는다.
    """
    if not result.ok or result.metrics is None:
        return ["지표 없음"]
    m = result.metrics
    misses: List[str] = []
    if result.passed < 3:
        misses.append(f"3/3 미달({result.passed}/3)")
    if m.volume_ok is not True:
        misses.append("거래량")
    if m.above_ma200 is not True:
        misses.append("200일선")
    if m.risk_reward is None or m.risk_reward < CORE_RR_MIN:
        misses.append(f"손익비 {CORE_RR_MIN}")
    if not (CHANGE_PCT_MIN <= m.change_pct <= CHANGE_PCT_MAX):
        misses.append("추격 방지")
    supply_ok = result.supply_ok
    if supply_ok is False:
        misses.append("수급")
    per_ok = result.per_ok
    if per_ok is False:
        misses.append("흑자")
    return misses


def core_pass(result: "ScreenResult") -> bool:
    """⭐ 핵심 조건 모두 충족 판정."""
    return not core_misses(result)


def core_candidates(results: Sequence["ScreenResult"]) -> List["ScreenResult"]:
    """핵심 조건을 모두 통과한 종목만 품질순으로."""
    picked = [r for r in results if core_pass(r)]
    picked.sort(key=lambda r: (-(r.metrics.risk_reward if r.metrics and r.metrics.risk_reward else 0.0),
                               -r.quality))
    return picked


@dataclass
class ScreenResult:
    """검색 결과 한 줄."""

    name: str
    code: str
    query: str
    market: str
    tag: str
    kind: str = "stock"
    metrics: Optional[Metrics] = None
    conditions: Tuple[bool, bool, bool] = (False, False, False)
    passed: int = 0
    quality: float = 0.0
    error: str = ""
    asset: str = "stock"                      # "stock" | "etf" | "index"
    supply: Optional[InvestorTrend] = None    # ⑧ 국내 개별주만(그 외 None=N/A)
    valuation: Optional[Valuation] = None     # ⑨ 확인된 경우만(None=N/A)

    # --- 화면 표시용 ---
    @property
    def ok(self) -> bool:
        return self.metrics is not None and not self.error

    @property
    def price_text(self) -> str:
        if not self.metrics:
            return "-"
        if self.kind == "index":
            return f"{self.metrics.close:,.2f}"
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
        vol = f"거래량 {m.volume_ratio:.2f}배" if m.volume_ratio_valid else "거래량 N/A"
        ma200 = "-" if m.ma200 is None else f"MA200 {m.ma200:,.2f}"
        rr = "-" if m.risk_reward is None else f"손익비 {m.risk_reward:.2f}"
        supply = "수급 N/A" if self.supply is None else f"수급 {_qty_text(self.supply.total)}"
        if self.per is not None:
            per = f"PER {self.per:.1f}"
        elif self.valuation is not None and self.valuation.eps is not None:
            per = f"EPS {self.valuation.eps:+,.1f}"
        else:
            per = "PER N/A"
        return (
            f"{marks}  {strong} | {pull} | {reb} "
            f"({vol} · {ma200} · {rr} · {supply} · {per})"
        )

    # --- 보조 지표 배지 (④⑤⑥) ---
    @property
    def volume_badge(self) -> Tuple[str, str]:
        """('거래량 1.3x', 'on'|'off'|'na')"""
        m = self.metrics
        if not m:
            return ("거래량 -", "na")
        if not m.volume_ratio_valid:
            return ("거래량 N/A", "na")
        return (f"거래량 {m.volume_ratio:.1f}x", "on" if m.volume_ok else "off")

    @property
    def ma200_badge(self) -> Tuple[str, str]:
        """('200일선↑', 'on'|'off'|'na')"""
        m = self.metrics
        if not m or m.above_ma200 is None:
            return ("200일선 -", "na")
        return ("200일선↑", "on") if m.above_ma200 else ("200일선↓", "off")

    @property
    def risk_reward_badge(self) -> Tuple[str, str]:
        """('손익비 2.1', 'on'|'off'|'na'). 1 이상을 이긴 자리로 본다."""
        m = self.metrics
        if not m or m.risk_reward is None:
            return ("손익비 -", "na")
        return (f"손익비 {m.risk_reward:.1f}", "on" if m.risk_reward >= 1.0 else "off")

    # --- 실전 조건 배지 (⑦⑧⑨) ---
    @property
    def change_in_range(self) -> bool:
        """⑦ 적정 반등폭(추격 매수 방지) 안에 있는지."""
        m = self.metrics
        if not m:
            return False
        return CHANGE_PCT_MIN <= m.change_pct <= CHANGE_PCT_MAX

    @property
    def chase_badge(self) -> Tuple[str, str]:
        """('반등폭 +3.1%', 'on'|'off'|'na')"""
        m = self.metrics
        if not m:
            return ("반등폭 -", "na")
        return (f"반등폭 {m.change_pct:+.1f}%", "on" if self.change_in_range else "off")

    @property
    def supply_ok(self) -> Optional[bool]:
        """⑧ 외국인·기관 순매수 우위. 확인할 수 없으면 None(N/A)."""
        if self.supply is None:
            return None
        return self.supply.total > 0

    @property
    def supply_badge(self) -> Tuple[str, str]:
        """('외인·기관 순매수', 'on'|'off'|'na')"""
        ok = self.supply_ok
        if ok is None:
            return ("수급 N/A", "na")
        return ("외인·기관 순매수", "on") if ok else ("외인·기관 순매도", "off")

    @property
    def per(self) -> Optional[float]:
        """⑨ 확인된 PER(배). 없으면 None."""
        return self.valuation.per if self.valuation is not None else None

    @property
    def per_ok(self) -> Optional[bool]:
        """⑨ 흑자(PER > 0, PER이 없으면 EPS > 0). 확인할 수 없으면 None(N/A)."""
        if self.valuation is None:
            return None
        return self.valuation.profitable

    @property
    def per_badge(self) -> Tuple[str, str]:
        """('흑자(PER 12.4)', 'on'|'off'|'na')"""
        ok = self.per_ok
        if ok is None or self.valuation is None:
            return ("흑자 N/A", "na")
        val = self.valuation
        if ok:
            if val.per is not None:
                return (f"흑자(PER {val.per:.1f})", "on")
            return ("흑자(EPS 플러스)", "on")
        if val.per is not None:
            return (f"적자(PER {val.per:.1f})", "off")
        if val.eps is not None:
            money = f"{val.eps:+,.0f}원" if self.market == "KR" else f"${val.eps:+,.2f}"
            return (f"적자(EPS {money})", "off")
        return ("적자", "off")

    @property
    def aux_badges(self) -> List[Tuple[str, str]]:
        return [self.volume_badge, self.ma200_badge, self.risk_reward_badge]

    @property
    def all_badges(self) -> List[Tuple[str, str]]:
        """화면에 붙는 배지 전부(④⑤⑥⑦⑧⑨)."""
        return self.aux_badges + [self.chase_badge, self.supply_badge, self.per_badge]

    # --- ⭐ 핵심 조건 모두 충족 ---
    @property
    def core_ok(self) -> bool:
        """3/3 + 거래량 + 200일선 + 손익비 1.5 + 추격 방지 + (확인된) 수급·흑자."""
        return core_pass(self)

    @property
    def core_misses(self) -> List[str]:
        """핵심 조건에서 걸린 항목 이름(통과면 빈 리스트)."""
        return core_misses(self)

    def passes_filters(self, only_volume: bool = False, only_ma200: bool = False) -> bool:
        """선택형 필터. 판정 불가(N/A)는 필터를 켜면 제외한다."""
        if not self.ok:
            return False
        m = self.metrics
        assert m is not None
        if only_volume and m.volume_ok is not True:
            return False
        if only_ma200 and m.above_ma200 is not True:
            return False
        return True


# --------------------------------------------------------------------------
# 조회
# --------------------------------------------------------------------------
def _load_bars(cand: Candidate, retries: int = 1) -> Tuple[List[Bar], str]:
    """후보 종목의 일봉. 실패하면 DataError."""
    last_error: Optional[Exception] = None
    for attempt in range(retries + 1):
        try:
            if cand.symbol.startswith("^") or cand.symbol.endswith("=F"):
                # 지수·선물: Yahoo 우선, ^KS200 같은 심볼은 네이버 지수로 대체
                bars, source = fetch_index_daily(cand.symbol, BAR_COUNT_US, BAR_COUNT_KR)
                if len(bars) >= MIN_BARS:
                    return bars, source
                raise DataError(f"일봉이 {len(bars)}개뿐입니다.")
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


def _attach_extras(result: ScreenResult, cand: Candidate) -> None:
    """⑧ 수급·⑨ PER를 결과에 붙인다.

    국내 개별주만 수급을 보고, PER은 국내·미국 개별주 모두 본다. ETF·지수는 조회하지 않고
    N/A(None)로 둔다. 어떤 실패든 예외를 올리지 않는다.
    """
    if not result.ok or result.asset != "stock":
        return
    try:
        if cand.market == "KR":
            try:
                result.supply = fetch_investor_trend(cand.symbol, SUPPLY_DAYS)
            except Exception:  # noqa: BLE001  수급은 N/A로 둔다
                result.supply = None
            result.valuation = fetch_naver_valuation(cand.symbol)
        else:
            result.valuation = fetch_yahoo_valuation(cand.symbol)
    except Exception:  # noqa: BLE001
        result.valuation = None


def screen_candidate(cand: Candidate, asset: str = "") -> ScreenResult:
    """종목 한 개를 조회·판정한다. 오류도 결과로 돌려준다(검색은 계속)."""
    result = ScreenResult(
        name=cand.name, code=cand.symbol, query=cand.symbol, market=cand.market,
        tag=cand.tag, kind=cand.kind,
        asset=asset or ("index" if cand.kind == "index" else "stock"),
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
    _attach_extras(result, cand)
    return result


def screen(
    pool_key: str,
    workers: int = DEFAULT_WORKERS,
    on_progress: Optional[Callable[[int, int], None]] = None,
) -> Tuple[List[ScreenResult], float]:
    """풀 하나를 병렬로 검색한다. (정렬된 결과, 걸린 초)"""
    pool = get_pool(pool_key)
    results: List[ScreenResult] = []
    started = time.time()
    total = pool.size
    done = 0
    with ThreadPoolExecutor(max_workers=max(1, min(workers, total))) as ex:
        futures = {ex.submit(screen_candidate, cand, pool.asset): cand for cand in pool.members}
        for future in as_completed(futures):
            try:
                results.append(future.result())
            except Exception as exc:  # noqa: BLE001
                cand = futures[future]
                results.append(ScreenResult(
                    name=cand.name, code=cand.symbol, query=cand.symbol,
                    market=cand.market, tag=cand.tag, kind=cand.kind,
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
        core = core_candidates(ok)
        counts = {n: len([r for r in ok if r.passed == n]) for n in (3, 2, 1, 0)}
        print(f"조회 {len(ok)}/{len(results)}종목 · {elapsed:.1f}초 · "
              f"{CORE_TITLE} {len(core)} · 3/3 {counts[3]} · 2/3 {counts[2]} · "
              f"1/3 {counts[1]} · 0/3 {counts[0]}")
        for r in core:
            print(f"  ⭐ {r.name:<22} {r.price_text:>12} {r.change_text:>8}  {r.supply_badge[0]} · {r.per_badge[0]}")
        for r in results:
            if not r.ok or r.passed < 2 or r.core_ok:
                continue
            print(f"  [{r.passed}/3] {r.name:<22} {r.price_text:>12} {r.change_text:>8} "
                  f"고점대비 {r.drawdown_text:>7} RSI {r.rsi_text:>5}  {r.ma_text}")
            badges = " ".join(f"{text}{'✓' if state == 'on' else ''}" for text, state in r.all_badges)
            print(f"          {r.detail_text}  | {badges}")
        if errors:
            failed_total += len(errors)
            print("  조회 실패:", ", ".join(f"{r.name}({r.error[:40]})" for r in errors))
    return 0 if failed_total == 0 else 1


if __name__ == "__main__":
    import sys

    args = [a.lower() for a in sys.argv[1:] if a.lower() in POOLS]
    sys.exit(_cli(args or list(POOLS)))