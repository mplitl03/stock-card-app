"""마이크로 선물 페어(MNQ · MES · MYM) 양방향 분석 모듈.

같은 방향(미국 주가지수)을 서로 다른 지수로 나눠 담는 페어 트레이딩 참고 자료를 만든다.
하루 단위(아침 진입 → 당일 청산)로 쓰는 것을 전제로 계산한다.

계산 내용
  1) 1계약 명목가치 = 지수 종가 × 계약 승수
       MNQ = NQ=F × $2 · MES = ES=F × $5 · MYM = YM=F × $0.5
  2) 페어별 계약 비율 3가지
       - 금액 중립   : 두 다리의 명목가치가 같아지는 1~3:N 정수비
       - 변동성 중립 : 최근 20거래일 일간 수익률 표준편차(달러 변동)를 같게 맞춘 비율
       - ATR 중립    : 최근 20거래일 일중 고저폭((High-Low)/Close) 평균으로 맞춘 비율
  3) 스프레드(상대 강도)
       NQ/YM · ES/YM · ES/NQ 비율의 최근 60거래일 추이 + 20일선, 현재 괴리율(%), Wilder RSI(14)
       -> 눌린 자리 / 과열 자리 / 중립 구간 판정 (지표 참고용)
       차트 위 배지(1분 갱신)는 미국 본장에는 지연 0~1초 현물 지수(^NDX·^GSPC·^DJI),
       장외에는 기존 선물(ES=F·NQ=F·YM=F)을 자동으로 골라 쓴다.
  4) 하루 예상 흔들림(달러) = 명목가치 × 일중 평균 변동폭(%)

4번 탭 상단 보조판(2026-12-09)
  5) 주요 거시 지표(FOMC·CPI·NFP·PPI …) 발표 전후 30분 '진입 금지' 판정 — `event_status()`
  6) MES 작전판 — 전일(직전 세션) 고·저·종가와 야간(전일 미국장 마감 → 당일 개장) 고·저,
     일봉·15분봉 ATR(14) 기반 OCO 권장 폭(손절 1.0·1.5×, 익절 3.0×) — `compute_mes_playbook()`

일봉은 `data_fetcher.fetch_yahoo_daily`(시세 시각까지 필요하면 `fetch_yahoo_daily_meta`)를,
15분봉은 `fetch_yahoo_intraday`를 쓴다.
"""

from __future__ import annotations

import io
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta, timezone
from typing import Dict, List, Optional, Sequence, Tuple
from zoneinfo import ZoneInfo

import numpy as np

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib import rcParams  # noqa: E402
from matplotlib.font_manager import FontProperties  # noqa: E402
from matplotlib.ticker import MaxNLocator  # noqa: E402

from card_generator import font_paths  # noqa: E402
from data_fetcher import (  # noqa: E402
    Bar,
    DataError,
    fetch_yahoo_daily,
    fetch_yahoo_daily_meta,
    fetch_yahoo_intraday,
)

# --------------------------------------------------------------------------
# 기준 상수 (여기 값만 바꾸면 판정이 바뀐다)
# --------------------------------------------------------------------------
MIN_BARS = 60            # 페어 계산에 필요한 최소 일봉
RET_WINDOW = 20          # 변동성(수익률 표준편차) 창
ATR_WINDOW = 20          # 일중 고저폭 평균 창
MA_WINDOW = 20           # 스프레드 이동평균
RSI_PERIOD = 14          # 스프레드 Wilder RSI
SPREAD_WINDOW = 60       # 스프레드 차트에 그리는 거래일 수

DEV_LOW = -1.0           # 20일선 대비 -1% 이하 = 눌린 자리
DEV_HIGH = 1.0           # 20일선 대비 +1% 이상 = 과열 후보
RSI_LOW = 42.0
RSI_HIGH = 62.0

# 배지에 쓰는 자리 이름
BADGE_STATES = {"low": "눌림", "high": "과열", "neutral": "중립"}

# 차트 위 배지(1분 자동 갱신)가 믿는 일봉 캐시 시간(초).
# 갱신 주기 60초보다 짧아야 매번 새 시세를 받아 온다. data_fetcher 기본 캐시(120초)를
# 그대로 두면 1분마다 다시 계산해도 같은 값이 나온다(2026-12-05 사용자 지적).
PAIR_BADGE_CACHE_SECONDS = 50

# --------------------------------------------------------------------------
# 실시간 현물/선물 자동 전환 (2026-12-05)
# --------------------------------------------------------------------------
# 미국 본장에는 선물(ES=F 등)이 약 10분 지연이라 1분 매매 배지에 아쉽다. 같은 지수의
# 현물 지수는 지연이 0~1초라, 본장 중에는 현물 일봉으로 괴리율·RSI를 계산하고 장외에는
# 기존 선물로 돌아간다. 현물 시계열끼리 비교하므로 20일선·괴리율·RSI가 일관된다.
SPOT_SYMBOLS: Dict[str, str] = {"MNQ": "^NDX", "MES": "^GSPC", "MYM": "^DJI"}
SPOT_FRESH_SECONDS = 600     # regularMarketTime이 지금에서 10분 안이면 실시간으로 본다
ET = ZoneInfo("America/New_York")
US_OPEN_ET = time(9, 30)     # 정규장 개장 (미국 동부시간)
US_CLOSE_ET = time(16, 0)    # 정규장 마감

SOURCE_MODE_SPOT = "spot_realtime"        # 미국 본장 실시간 현물 지수
SOURCE_MODE_FUTURES = "futures_delayed"  # 장외 선물(약 10분 지연)

SPREAD_NOTE = "지표 참고용이며 스프레드 손절선·증거금 확인 필수"
SESSION_NOTE = (
    "아시아장(09시 전후)은 호가 얇음 주의 · 주요 변동은 유럽장 개장(16~17시 KST) 및 "
    "미국 본장 개장(23:30 KST) 전후"
)

# 색 (앱·카드와 같은 다크 테마)
BG = "#0A0C0B"
PANEL = "#121816"
GRID = "#1C2420"
TEXT = "#EDF4EF"
MUTED = "#93A49C"
GOLD = "#C6F24E"
UP = "#FF4D4D"       # 상승·20일선 위 = 빨강(한국식 등락색)
DOWN = "#4DA3FF"     # 하락·20일선 아래 = 밝은 파랑


# --------------------------------------------------------------------------
# 계약 정의
# --------------------------------------------------------------------------
@dataclass(frozen=True)
class Contract:
    """마이크로 선물 한 종목."""

    code: str          # 표시 코드 (MNQ)
    name: str          # 표시 이름
    ticker: str        # Yahoo 심볼 (NQ=F)
    multiplier: float  # 계약 승수 (달러/포인트)
    index_label: str   # 스프레드 판정 문구에 쓰는 지수 이름 (나스닥 / S&P)


CONTRACTS: Dict[str, Contract] = {
    "MNQ": Contract("MNQ", "마이크로 나스닥100", "NQ=F", 2.0, "나스닥"),
    "MES": Contract("MES", "마이크로 S&P 500", "ES=F", 5.0, "S&P"),
    "MYM": Contract("MYM", "마이크로 다우", "YM=F", 0.5, "다우"),
}

# (기준 다리, 상대 다리) — 스프레드는 기준/상대 비율로 본다
PAIRS: Tuple[Tuple[str, str], ...] = (("MNQ", "MYM"), ("MES", "MYM"), ("MES", "MNQ"))


# --------------------------------------------------------------------------
# 결과 자료구조
# --------------------------------------------------------------------------
@dataclass
class Instrument:
    """한 계약의 실시간 명목가치와 변동성 통계."""

    code: str
    name: str
    ticker: str
    multiplier: float
    close: float
    notional: float          # 1계약 명목가치 (달러)
    last_date: date
    bars: int
    source: str
    ret_std_pct: float       # 20일 일간 수익률 표준편차 (%)
    atr_pct: float           # 20일 일중 (High-Low)/Close 평균 (%)
    dollar_std: float        # 1계약 하루 표준편차 (달러)
    dollar_atr: float        # 1계약 하루 평균 흔들림 (달러)

    @property
    def label(self) -> str:
        return f"{self.code} ({self.name})"


@dataclass
class RatioPlan:
    """계약 비율 한 가지 (금액 / 변동성 / ATR 중립)."""

    base: str
    quote: str
    base_exp: float          # 기준 1계약의 명목가치 또는 달러 변동
    quote_exp: float         # 상대 1계약의 명목가치 또는 달러 변동
    base_n: int
    quote_n: int
    mismatch_pct: float      # (상대 n×변동 - 기준 n×변동) / 기준 n×변동 × 100 (부호 있음)

    @property
    def ratio_text(self) -> str:
        return f"{self.base} {self.base_n} : {self.quote} {self.quote_n}"

    def quote_contracts(self, base_contracts: float) -> float:
        """기준 다리 계약 수 -> 상대 다리 계약 수(소수)."""
        if self.quote_exp <= 0:
            return 0.0
        return base_contracts * self.base_exp / self.quote_exp


@dataclass
class PairView:
    """페어 한 쌍의 비율·스프레드·판정."""

    base: str
    quote: str
    base_name: str
    quote_name: str
    spread_label: str        # "NQ/YM"
    money: RatioPlan
    vol: RatioPlan
    atr: RatioPlan
    spread_now: float
    spread_ma20: float
    spread_dev_pct: float
    spread_rsi: float
    spread_min: float
    spread_max: float
    spread_first_date: date
    spread_last_date: date
    spread_points: int
    verdict_key: str         # low | high | neutral
    verdict_title: str
    verdict_action: str
    verdict_note: str
    base_dollar_atr: float   # 기준 1계약 하루 평균 흔들림 (달러)
    quote_dollar_atr: float
    chart_png: bytes = b""

    @property
    def title(self) -> str:
        return f"{self.base} ↔ {self.quote}"


@dataclass
class SpreadStat:
    """한 페어의 스프레드 지표 묶음(차트 없이 숫자만)."""

    dates: List[date]
    spread: np.ndarray
    ma: np.ndarray
    now: float
    ma20: float
    dev_pct: float
    rsi: float
    key: str                 # low | high | neutral
    title: str
    action: str
    note: str


@dataclass
class PairBadge:
    """차트 위에 한 줄로 띄우는 페어 요약(20일선 괴리율·RSI)."""

    base: str
    quote: str
    label: str               # "ES/YM"
    dev_pct: float
    rsi: float
    key: str                 # low | high | neutral
    state: str               # 눌림 | 과열 | 중립
    asof: date
    points: int


@dataclass
class PairBadges:
    """탭을 열자마자 띄우는 페어 배지 묶음(계약 코드 -> 배지)."""

    asof: date
    source: str
    source_mode: str = SOURCE_MODE_FUTURES   # spot_realtime | futures_delayed
    badges: Dict[str, PairBadge] = field(default_factory=dict)

    @property
    def is_realtime_spot(self) -> bool:
        """미국 본장 실시간 현물 지수로 계산했는지."""
        return self.source_mode == SOURCE_MODE_SPOT


@dataclass
class PairSnapshot:
    """탭이 한 번에 보여 주는 계산 묶음."""

    asof: date
    source: str
    instruments: Dict[str, Instrument]
    pairs: List[PairView] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)

    def pair(self, base: str) -> PairView:
        for item in self.pairs:
            if item.base == base:
                return item
        raise KeyError(base)


# --------------------------------------------------------------------------
# 조회
# --------------------------------------------------------------------------
def fetch_contract_bars(ticker: str, period: str = "1y",
                        max_age: Optional[float] = None) -> List[Bar]:
    """계약의 일봉을 가져온다(1년 -> 2년 순으로 재시도, 최소 60봉).

    max_age(초)는 캐시를 믿을 시간 — 차트 위 배지는 1분마다 새 값이 필요해
    짧은 창(PAIR_BADGE_CACHE_SECONDS)을 넘긴다.
    """
    attempts: List[str] = []
    ranges = [period] + (["2y"] if period != "2y" else [])
    for span in ranges:
        try:
            bars = fetch_yahoo_daily(ticker, span, max_age=max_age)
        except Exception as exc:  # noqa: BLE001
            attempts.append(f"{span} 실패({exc.__class__.__name__})")
            continue
        if len(bars) >= MIN_BARS:
            return bars
        attempts.append(f"{span} {len(bars)}봉")
    raise DataError(
        f"{ticker} 일봉을 충분히 가져오지 못했습니다(최소 {MIN_BARS}봉 필요). "
        f"시도: {', '.join(attempts) if attempts else '없음'}."
    )


def _aware_utc(now: Optional[datetime] = None) -> datetime:
    """기준 시각을 UTC aware로 맞춘다(없으면 지금, naive는 UTC로 본다)."""
    if now is None:
        return datetime.now(timezone.utc)
    if now.tzinfo is None:
        return now.replace(tzinfo=timezone.utc)
    return now.astimezone(timezone.utc)


def us_regular_session(now: Optional[datetime] = None) -> bool:
    """지금이 미국 동부시간 기준 정규장(월~금 09:30~16:00 ET)인지.

    서머타임은 ZoneInfo가 알아서 바꾼다. 휴장일은 여기서 알 수 없으므로
    `regularMarketTime` 신선도 검사(spot_quotes_fresh)가 같이 걸러 낸다.
    """
    et = _aware_utc(now).astimezone(ET)
    if et.weekday() >= 5:          # 토·일
        return False
    return US_OPEN_ET <= et.time() < US_CLOSE_ET


def _market_time(value) -> Optional[datetime]:
    """Yahoo meta.regularMarketTime(epoch 초) -> UTC 시각(없으면 None)."""
    try:
        stamp = float(value)
    except (TypeError, ValueError):
        return None
    if not stamp:
        return None
    return datetime.fromtimestamp(stamp, tz=timezone.utc)


def spot_quotes_fresh(times: Dict[str, Optional[datetime]],
                      now: Optional[datetime] = None,
                      max_age: float = SPOT_FRESH_SECONDS) -> bool:
    """현물 지수 세 개가 모두 max_age 안에 갱신된 값인지.

    하나라도 시각이 없거나 오래됐으면(휴장·지연·조회 실패) 현물을 믿지 않는다.
    시계가 5분 넘게 미래로 어긋난 값도 신뢰하지 않는다.
    """
    if not times or set(times) != set(SPOT_SYMBOLS):
        return False
    now_utc = _aware_utc(now)
    for moment in times.values():
        if moment is None:
            return False
        age = (now_utc - moment).total_seconds()
        if age > max_age or age < -300:
            return False
    return True


def choose_badge_source(now: Optional[datetime] = None,
                        spot_times: Optional[Dict[str, Optional[datetime]]] = None,
                        spot_ready: bool = True) -> str:
    """배지를 어느 시세로 계산할지 — 미국 본장 + 신선한 현물이면 현물, 아니면 선물."""
    if not spot_ready:
        return SOURCE_MODE_FUTURES
    moment = _aware_utc(now)
    if not us_regular_session(moment):
        return SOURCE_MODE_FUTURES
    if not spot_quotes_fresh(spot_times or {}, moment):
        return SOURCE_MODE_FUTURES
    return SOURCE_MODE_SPOT


def fetch_spot_bars(max_age: Optional[float] = None
                    ) -> Tuple[Dict[str, List[Bar]], Dict[str, Optional[datetime]]]:
    """현물 지수(^NDX·^GSPC·^DJI) 일봉과 마지막 시세 시각(regularMarketTime).

    계약 코드(MNQ·MES·MYM)를 키로 돌려준다. 하나라도 받지 못하면 그 코드는 빠지고,
    호출부는 `spot_quotes_fresh`로 세 개가 다 있는지 확인해 선물로 넘어간다.
    max_age를 넘기면 배지 갱신 주기(PAIR_BADGE_CACHE_SECONDS)보다 짧은 캐시만 믿는다.
    """
    bars_by_code: Dict[str, List[Bar]] = {}
    times: Dict[str, Optional[datetime]] = {}
    for code, symbol in SPOT_SYMBOLS.items():
        for span in ("1y", "2y"):
            try:
                bars, meta = fetch_yahoo_daily_meta(symbol, span, max_age=max_age)
            except Exception:  # noqa: BLE001 — 못 받으면 선물로 넘어간다
                continue
            if len(bars) >= MIN_BARS:
                bars_by_code[code] = bars
                times[code] = _market_time(meta.get("regularMarketTime"))
                break
    return bars_by_code, times


# --------------------------------------------------------------------------
# 지표
# --------------------------------------------------------------------------
def _returns_std_pct(closes: np.ndarray, window: int = RET_WINDOW) -> float:
    """최근 window거래일 일간 수익률의 표준편차(%)."""
    s = np.asarray(closes, dtype=float)
    if s.size < window + 1:
        raise DataError(f"수익률 표준편차를 내려면 일봉이 {window + 1}개 이상 필요합니다.")
    prev = s[-(window + 1):-1]
    cur = s[-window:]
    with np.errstate(divide="ignore", invalid="ignore"):
        rets = (cur - prev) / prev
    rets = rets[np.isfinite(rets)]
    if rets.size < 2:
        raise DataError("수익률을 계산할 수 있는 일봉이 부족합니다.")
    return float(np.std(rets, ddof=1) * 100)


def _intraday_range_pct(bars: Sequence[Bar], window: int = ATR_WINDOW) -> float:
    """최근 window거래일 일중 고저폭 (High-Low)/Close 평균(%)."""
    rows = [b for b in bars[-window:] if b.close > 0]
    if not rows:
        raise DataError("일중 고저폭을 계산할 일봉이 없습니다.")
    ranges = [(b.high - b.low) / b.close * 100 for b in rows]
    return float(np.mean(ranges))


def _sma(values: np.ndarray, window: int) -> np.ndarray:
    """단순이동평균(앞부분은 NaN)."""
    s = np.asarray(values, dtype=float)
    out = np.full(s.size, np.nan)
    if s.size < window:
        return out
    csum = np.cumsum(np.insert(s, 0, 0.0))
    out[window - 1:] = (csum[window:] - csum[:-window]) / window
    return out


def _rsi_wilder(values: np.ndarray, period: int = RSI_PERIOD) -> np.ndarray:
    """Wilder 방식 RSI(0~100). 앞부분은 NaN."""
    s = np.asarray(values, dtype=float)
    out = np.full(s.size, np.nan)
    if s.size < period + 1:
        return out
    diff = np.diff(s)
    gain = np.clip(diff, 0.0, None)
    loss = np.clip(-diff, 0.0, None)

    def _rsi(avg_g: float, avg_l: float) -> float:
        if avg_l <= 0:
            return 100.0 if avg_g > 0 else 50.0
        return 100.0 - 100.0 / (1.0 + avg_g / avg_l)

    avg_g = float(gain[:period].mean())
    avg_l = float(loss[:period].mean())
    out[period] = _rsi(avg_g, avg_l)
    for i in range(period + 1, s.size):
        avg_g = (avg_g * (period - 1) + gain[i - 1]) / period
        avg_l = (avg_l * (period - 1) + loss[i - 1]) / period
        out[i] = _rsi(avg_g, avg_l)
    return out


def _align_ratio(base_bars: Sequence[Bar], quote_bars: Sequence[Bar]) -> Tuple[List[date], np.ndarray]:
    """두 계약의 공통 거래일에서 기준/상대 종가 비율 시계열."""
    quote_close = {b.date: b.close for b in quote_bars if b.close > 0}
    dates: List[date] = []
    values: List[float] = []
    for bar in base_bars:
        other = quote_close.get(bar.date)
        if other and bar.close > 0:
            dates.append(bar.date)
            values.append(bar.close / other)
    if len(values) < MA_WINDOW + RSI_PERIOD:
        raise DataError(
            f"두 계약의 공통 거래일이 {len(values)}일뿐이라 스프레드를 계산할 수 없습니다."
        )
    return dates, np.asarray(values, dtype=float)


# --------------------------------------------------------------------------
# 계약 비율
# --------------------------------------------------------------------------
def _best_ratio(base_exp: float, quote_exp: float, base: str, quote: str,
                max_quote: int = 8) -> RatioPlan:
    """기준 n계약에 가장 가까운 상대 계약 수(기준 1~3 대 상대 1~8)를 고른다.

    기준을 3계약까지 보는 이유: MES/MNQ처럼 1계약 값이 0.7배쯤 차이 나는 페어는
    1:N·2:N만으로는 맞출 수 없고(2:1이 -26%), 3:2로 가야 1% 안쪽이 된다.
    """
    if base_exp <= 0 or quote_exp <= 0:
        raise DataError(f"{base}/{quote} 변동값이 0이라 비율을 계산할 수 없습니다.")
    best: Optional[Tuple[Tuple[float, int, int], int, int, float]] = None
    for n_base in (1, 2, 3):
        for n_quote in range(1, max_quote + 1):
            base_side = n_base * base_exp
            quote_side = n_quote * quote_exp
            mismatch = (quote_side - base_side) / base_side * 100
            key = (round(abs(mismatch), 6), n_base * n_quote, n_base)
            if best is None or key < best[0]:
                best = (key, n_base, n_quote, mismatch)
    assert best is not None
    _, n_base, n_quote, mismatch = best
    return RatioPlan(
        base=base, quote=quote,
        base_exp=base_exp, quote_exp=quote_exp,
        base_n=n_base, quote_n=n_quote, mismatch_pct=mismatch,
    )


# --------------------------------------------------------------------------
# 자리 판정
# --------------------------------------------------------------------------
def _subject_particle(word: str) -> str:
    """받침 유무에 맞는 주격 조사(이/가)."""
    if not word:
        return "가"
    last = word[-1]
    if "가" <= last <= "힣":
        return "이" if (ord(last) - 0xAC00) % 28 else "가"
    return "가"


def _verdict(base_label: str, quote_label: str, dev_pct: float,
             rsi: float) -> Tuple[str, str, str, str]:
    """(key, 제목, 방향 참고, 근거). 기준/상대 지수 이름을 받아 문구를 맞춘다."""
    if dev_pct >= DEV_HIGH and rsi < RSI_LOW:
        return (
            "neutral",
            "신호 엇갈림 (추세 추종 또는 관망)",
            "가격은 20일선 위인데 RSI가 약세권 — 방향을 정하지 말고 지켜보는 자리",
            f"20일선 대비 {dev_pct:+.1f}% · RSI14 {rsi:.1f}",
        )
    if dev_pct <= DEV_LOW and rsi > RSI_HIGH:
        return (
            "neutral",
            "신호 엇갈림 (추세 추종 또는 관망)",
            "가격은 20일선 아래인데 RSI가 강세권 — 힘의 방향이 섞인 자리",
            f"20일선 대비 {dev_pct:+.1f}% · RSI14 {rsi:.1f}",
        )
    if dev_pct >= DEV_HIGH and rsi > RSI_HIGH:
        return (
            "high",
            f"{base_label} 단기 상대 과열 자리",
            f"롱({quote_label}) + 숏({base_label}) 방향 참고",
            f"스프레드가 20일선보다 {dev_pct:+.1f}% 위 · RSI14 {rsi:.1f}",
        )
    if dev_pct <= DEV_LOW or rsi < RSI_LOW:
        return (
            "low",
            f"상대적으로 {base_label}{_subject_particle(base_label)} {quote_label} 대비 눌린 자리",
            f"롱({base_label}) + 숏({quote_label}) 방향 참고",
            f"스프레드 20일선 대비 {dev_pct:+.1f}% · RSI14 {rsi:.1f}",
        )
    return (
        "neutral",
        "중립 구간 (추세 추종 또는 관망)",
        "20일선과 RSI 어느 쪽도 한쪽으로 치우치지 않은 자리",
        f"20일선 대비 {dev_pct:+.1f}% · RSI14 {rsi:.1f}",
    )


# --------------------------------------------------------------------------
# 스프레드 차트 (다크 테마 PNG)
# --------------------------------------------------------------------------
def _spread_chart(dates: Sequence[date], values: np.ndarray, ma: np.ndarray,
                  label: str, dev_pct: float) -> bytes:
    reg, bold = font_paths()
    fp = FontProperties(fname=reg, size=9)
    fp_bold = FontProperties(fname=bold or reg, size=10.5)
    fp_small = FontProperties(fname=reg, size=8)
    rcParams["axes.unicode_minus"] = False

    fig, ax = plt.subplots(figsize=(7.4, 3.05), dpi=150)
    fig.patch.set_facecolor(BG)
    ax.set_facecolor(BG)

    x = np.arange(len(dates))
    ax.plot(x, values, color=TEXT, linewidth=1.8, label="스프레드", zorder=3)
    ax.plot(x, ma, color=GOLD, linewidth=1.5, linestyle="--", label="20일선", zorder=2)
    ax.fill_between(x, values, ma, where=np.isfinite(ma),
                    color=UP if dev_pct >= 0 else DOWN, alpha=0.12, zorder=1)
    ax.scatter([x[-1]], [values[-1]], color=GOLD, s=34, zorder=4,
               edgecolors=BG, linewidths=1.2)

    ax.grid(True, color=GRID, linewidth=0.7, alpha=0.55)
    ax.set_axisbelow(True)
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    for side in ("left", "bottom"):
        ax.spines[side].set_color(GRID)
    ax.tick_params(colors=MUTED, labelsize=8, length=0)

    span = max(4, len(dates) // 6)
    ticks = list(range(0, len(dates), span))
    if ticks[-1] != len(dates) - 1:
        ticks.append(len(dates) - 1)
    ax.set_xticks(ticks)
    ax.set_xticklabels([dates[i].strftime("%m.%d") for i in ticks], fontproperties=fp_small)
    ax.yaxis.set_major_locator(MaxNLocator(nbins=5))
    for lab in ax.get_yticklabels():
        lab.set_fontproperties(fp_small)

    lo = float(np.nanmin(values))
    hi = float(np.nanmax(values))
    pad = (hi - lo) * 0.12 or 0.001
    ax.set_ylim(lo - pad, hi + pad)

    ax.set_title(f"{label} 스프레드 · 최근 {len(dates)}거래일", color=TEXT,
                 fontproperties=fp_bold, loc="left", pad=8)
    ax.text(1.0, 1.03, f"현재 {values[-1]:.4f} · 괴리 {dev_pct:+.2f}%",
            transform=ax.transAxes, ha="right", va="bottom",
            color=UP if dev_pct >= 0 else DOWN, fontproperties=fp_small)

    leg = ax.legend(loc="upper left", fontsize=8, frameon=False, ncols=2,
                    prop=fp_small, handlelength=1.6)
    for text in leg.get_texts():
        text.set_color(MUTED)

    fig.tight_layout(pad=0.6)
    buf = io.BytesIO()
    fig.savefig(buf, format="png", facecolor=BG, dpi=150)
    plt.close(fig)
    return buf.getvalue()


# --------------------------------------------------------------------------
# 전체 계산
# --------------------------------------------------------------------------
def compute_spread_stat(base: str, quote: str,
                        bars_by_ticker: Dict[str, List[Bar]],
                        symbols: Optional[Dict[str, str]] = None) -> SpreadStat:
    """페어 한 쌍의 스프레드·20일선 괴리율·Wilder RSI(14)·자리 판정.

    symbols를 주면 그 심볼의 일봉으로 계산한다 — 배지는 본장에 현물(^NDX·^GSPC·^DJI),
    장외에 선물을 쓰므로 어느 시계열인지에 따라 심볼 묶음이 바뀐다.
    """
    tickers = symbols or {code: c.ticker for code, c in CONTRACTS.items()}
    cb = CONTRACTS[base]
    cq = CONTRACTS[quote]
    dates, spread = _align_ratio(bars_by_ticker[tickers[base]], bars_by_ticker[tickers[quote]])
    ma = _sma(spread, MA_WINDOW)
    rsi_series = _rsi_wilder(spread, RSI_PERIOD)
    if not np.isfinite(ma[-1]) or not np.isfinite(rsi_series[-1]):
        raise DataError(f"{base}/{quote} 스프레드 지표를 계산할 수 없습니다(일봉 부족).")
    now = float(spread[-1])
    ma_now = float(ma[-1])
    dev = (now - ma_now) / ma_now * 100.0 if ma_now else 0.0
    rsi = float(rsi_series[-1])
    key, title, action, note = _verdict(cb.index_label, cq.index_label, dev, rsi)
    return SpreadStat(
        dates=dates, spread=spread, ma=ma,
        now=now, ma20=ma_now, dev_pct=dev, rsi=rsi,
        key=key, title=title, action=action, note=note,
    )


def compute_pair_badges(max_age: Optional[float] = None,
                        now: Optional[datetime] = None,
                        source: str = "auto") -> PairBadges:
    """차트 위 배지용 요약 — 세 페어의 20일선 괴리율·RSI만 계산한다(차트 PNG 없음).

    배지는 페어 라벨(NQ/YM · ES/YM · ES/NQ)을 키로 담는다(기준 코드는 MES가 겹친다).
    max_age를 주면 그 시간 안의 일봉 캐시만 쓴다 — 1분 자동 갱신 배지는
    PAIR_BADGE_CACHE_SECONDS를 넘겨 매번 새 시세를 받되, 바로 옆 세션·클릭에는
    같은 조회를 나눠 쓴다.

    source:
      "auto"(기본) — 미국 본장이고 현물 지수 시세가 신선하면 현물(^NDX·^GSPC·^DJI),
                     아니면 장외 선물(ES=F·NQ=F·YM=F)로 안전하게 돌아간다.
      SOURCE_MODE_SPOT / SOURCE_MODE_FUTURES — 점검·테스트용 강제 선택.
    """
    moment = _aware_utc(now)
    source_mode = SOURCE_MODE_FUTURES
    symbols: Dict[str, str] = {code: c.ticker for code, c in CONTRACTS.items()}
    bars_by_ticker: Dict[str, List[Bar]] = {}

    # 본장이면 현물을 먼저 시도하고, 신선도·봉 수를 통과해야 현물 모드로 간다.
    spot_bars: Dict[str, List[Bar]] = {}
    if source == SOURCE_MODE_SPOT or (source == "auto" and us_regular_session(moment)):
        try:
            spot_bars, spot_times = fetch_spot_bars(max_age=max_age)
        except Exception:  # noqa: BLE001 — 현물 조회가 통째로 실패해도 선물로 돌아간다
            spot_bars, spot_times = {}, {}
        ready = len(spot_bars) == len(SPOT_SYMBOLS)
        if source == SOURCE_MODE_SPOT:
            use_spot = ready
        else:
            use_spot = choose_badge_source(moment, spot_times, spot_ready=ready) == SOURCE_MODE_SPOT
        if use_spot:
            source_mode = SOURCE_MODE_SPOT
            symbols = SPOT_SYMBOLS
            bars_by_ticker = {SPOT_SYMBOLS[code]: bars for code, bars in spot_bars.items()}

    if source_mode == SOURCE_MODE_FUTURES:
        for ticker in sorted({c.ticker for c in CONTRACTS.values()}):
            bars_by_ticker[ticker] = fetch_contract_bars(ticker, max_age=max_age)

    badges: Dict[str, PairBadge] = {}
    asof = max(bars[-1].date for bars in bars_by_ticker.values())
    for base, quote in PAIRS:
        cb = CONTRACTS[base]
        cq = CONTRACTS[quote]
        stat = compute_spread_stat(base, quote, bars_by_ticker, symbols=symbols)
        # 라벨은 계산 시계열과 무관하게 선물 페어 이름(NQ/YM)을 유지 — 앱이 이 라벨로 페어를 찾는다.
        label = f"{cb.ticker.replace('=F', '')}/{cq.ticker.replace('=F', '')}"
        badges[label] = PairBadge(
            base=base, quote=quote,
            label=label,
            dev_pct=stat.dev_pct, rsi=stat.rsi,
            key=stat.key, state=BADGE_STATES.get(stat.key, "중립"),
            asof=asof, points=len(stat.dates),
        )
    return PairBadges(asof=asof, source="Yahoo Finance",
                      source_mode=source_mode, badges=badges)


def compute_pair_snapshot() -> PairSnapshot:
    """세 계약을 조회해 페어 분석 묶음을 만든다. 실패하면 DataError."""
    tickers = sorted({c.ticker for c in CONTRACTS.values()})
    bars_by_ticker: Dict[str, List[Bar]] = {}
    warnings: List[str] = []
    for ticker in tickers:
        bars_by_ticker[ticker] = fetch_contract_bars(ticker)

    instruments: Dict[str, Instrument] = {}
    for code, contract in CONTRACTS.items():
        bars = bars_by_ticker[contract.ticker]
        closes = np.asarray([b.close for b in bars], dtype=float)
        close = float(closes[-1])
        notional = close * contract.multiplier
        std_pct = _returns_std_pct(closes)
        atr_pct = _intraday_range_pct(bars)
        instruments[code] = Instrument(
            code=code,
            name=contract.name,
            ticker=contract.ticker,
            multiplier=contract.multiplier,
            close=close,
            notional=notional,
            last_date=bars[-1].date,
            bars=len(bars),
            source="Yahoo Finance",
            ret_std_pct=std_pct,
            atr_pct=atr_pct,
            dollar_std=notional * std_pct / 100.0,
            dollar_atr=notional * atr_pct / 100.0,
        )

    pairs: List[PairView] = []
    for base, quote in PAIRS:
        ib = instruments[base]
        iq = instruments[quote]
        cb = CONTRACTS[base]
        cq = CONTRACTS[quote]

        money = _best_ratio(ib.notional, iq.notional, base, quote)
        vol = _best_ratio(ib.dollar_std, iq.dollar_std, base, quote)
        atr = _best_ratio(ib.dollar_atr, iq.dollar_atr, base, quote)

        stat = compute_spread_stat(base, quote, bars_by_ticker)
        dates, spread, ma = stat.dates, stat.spread, stat.ma
        now, ma_now, dev, rsi = stat.now, stat.ma20, stat.dev_pct, stat.rsi
        key, title, action, note = stat.key, stat.title, stat.action, stat.note

        window = min(SPREAD_WINDOW, len(dates))
        chart = _spread_chart(
            dates[-window:], spread[-window:], ma[-window:],
            f"{cb.ticker.replace('=F', '')}/{cq.ticker.replace('=F', '')}", dev,
        )
        if atr.quote_n > 6:
            warnings.append(f"{base}/{quote} ATR 비율이 1:{atr.quote_n}로 커서 상대 다리 계약이 많습니다.")

        pairs.append(PairView(
            base=base, quote=quote,
            base_name=cb.name, quote_name=cq.name,
            spread_label=f"{cb.ticker.replace('=F', '')}/{cq.ticker.replace('=F', '')}",
            money=money, vol=vol, atr=atr,
            spread_now=now, spread_ma20=ma_now, spread_dev_pct=dev, spread_rsi=rsi,
            spread_min=float(np.min(spread[-window:])),
            spread_max=float(np.max(spread[-window:])),
            spread_first_date=dates[-window],
            spread_last_date=dates[-1],
            spread_points=window,
            verdict_key=key, verdict_title=title, verdict_action=action, verdict_note=note,
            base_dollar_atr=ib.dollar_atr, quote_dollar_atr=iq.dollar_atr,
            chart_png=chart,
        ))

    asof = max(i.last_date for i in instruments.values())
    return PairSnapshot(asof=asof, source="Yahoo Finance",
                        instruments=instruments, pairs=pairs, warnings=warnings)


# --------------------------------------------------------------------------
# 주요 거시 이벤트 — 발표 전후 30분 '진입 금지' 배지 (2026-12-09)
# --------------------------------------------------------------------------
# FOMC·CPI처럼 발표 직후 1~2분에 호가가 비고 스프레드가 크게 벌어지는 지표는 그 전후
# 30분을 '진입 금지'로 두고 본다. 시각은 전부 KST(서울) 기준이며, 표에 한 줄만 추가하면
# 화면·배지·테스트가 같이 따라온다(구조를 고칠 필요 없음).
KST = ZoneInfo("Asia/Seoul")
EVENT_BLOCK_MINUTES = 30          # 발표 전후 이만큼(분)이면 진입 금지
EVENT_LOOKAHEAD_HOURS = 48        # 오늘 예정이 없을 때 '다음 이벤트'를 보여 주는 창(시간)


@dataclass(frozen=True)
class MacroEvent:
    """주요 거시 지표 한 건 — KST 기준 발표 시각."""

    key: str            # fomc · cpi · nfp · ppi …
    name: str           # 화면에 쓰는 이름
    when: datetime      # KST aware

    def hm(self) -> str:
        """KST 시:분 표기(HH:MM)."""
        return self.when.astimezone(KST).strftime("%H:%M")

    def md_hm(self) -> str:
        """KST 월-일 시:분 표기(MM-DD HH:MM)."""
        return self.when.astimezone(KST).strftime("%m-%d %H:%M")


# 최신 확인된 일정(2026-12-09 확인 · BLS 발표 일정·연준 FOMC 일정).
# 12월은 서머타임이 아니라 08:30 ET = 22:30 KST, FOMC 성명 14:00 ET = 다음날 04:00 KST.
# 새 일정은 같은 형식으로 아래에 덧붙이면 된다.
MACRO_EVENTS: Tuple[MacroEvent, ...] = (
    MacroEvent("nfp", "미국 고용보고서(NFP·11월)", datetime(2026, 12, 4, 22, 30, tzinfo=KST)),
    MacroEvent("fomc", "FOMC 금리 결정·기자회견", datetime(2026, 12, 10, 4, 0, tzinfo=KST)),
    MacroEvent("cpi", "미국 CPI(11월)", datetime(2026, 12, 10, 22, 30, tzinfo=KST)),
    MacroEvent("ppi", "미국 PPI(11월)", datetime(2026, 12, 15, 22, 30, tzinfo=KST)),
    MacroEvent("nfp", "미국 고용보고서(NFP·12월)", datetime(2027, 1, 8, 22, 30, tzinfo=KST)),
    MacroEvent("cpi", "미국 CPI(12월)", datetime(2027, 1, 13, 22, 30, tzinfo=KST)),
    MacroEvent("ppi", "미국 PPI(12월)", datetime(2027, 1, 14, 22, 30, tzinfo=KST)),
)


@dataclass
class EventStatus:
    """지금이 지표 발표 전후 30분인지 + 오늘 예정 지표 안내."""

    blocked: bool
    line: str                                   # 화면에 그대로 쓰는 한 줄
    tone: str = "clear"                         # block | today | clear
    active: Optional[MacroEvent] = None         # 30분 창 안의 이벤트
    active_delta_minutes: Optional[float] = None  # 발표까지 남은(음수)/지난(양수) 분
    today: List[MacroEvent] = field(default_factory=list)
    next_event: Optional[MacroEvent] = None
    minutes_to_next: Optional[float] = None


def _kst_moment(now: Optional[datetime] = None) -> datetime:
    """기준 시각을 KST aware로 맞춘다(없으면 지금, naive는 KST로 본다)."""
    if now is None:
        return datetime.now(KST)
    if now.tzinfo is None:
        return now.replace(tzinfo=KST)
    return now.astimezone(KST)


def humanize_minutes(minutes: float) -> str:
    """남은(지난) 시간을 '27시간 21분'·'43분'·'1일 3시간'처럼 읽기 좋게 바꾼다."""
    total = int(round(abs(float(minutes))))
    if total < 1:
        return "곧"
    if total < 60:
        return f"{total}분"
    hours, mins = divmod(total, 60)
    if hours < 24:
        return f"{hours}시간" + (f" {mins}분" if mins else "")
    days, hh = divmod(hours, 24)
    return f"{days}일" + (f" {hh}시간" if hh else "")


def event_status(now: Optional[datetime] = None,
                 events: Optional[Sequence[MacroEvent]] = None,
                 window_minutes: float = EVENT_BLOCK_MINUTES) -> EventStatus:
    """지표 발표 전후 window_minutes 안이면 진입 금지, 아니면 오늘 예정 지표를 한 줄로.

    "지금 몇 시"만 보는 순수 계산이라 네트워크를 타지 않는다(테스트는 now·events를 주입).
    """
    moment = _kst_moment(now)
    rows = sorted(events if events is not None else MACRO_EVENTS, key=lambda e: e.when)

    active: Optional[MacroEvent] = None
    delta: Optional[float] = None
    for ev in rows:
        diff = (moment - ev.when.astimezone(KST)).total_seconds() / 60.0
        if abs(diff) <= window_minutes and (delta is None or abs(diff) < abs(delta)):
            active, delta = ev, diff

    today = [ev for ev in rows if ev.when.astimezone(KST).date() == moment.date()]
    ahead = [ev for ev in rows if ev.when.astimezone(KST) >= moment]
    next_event = ahead[0] if ahead else None
    minutes_to_next = (
        (next_event.when.astimezone(KST) - moment).total_seconds() / 60.0
        if next_event is not None else None
    )

    if active is not None and delta is not None:
        when_word = (f"{humanize_minutes(delta)} 전" if delta < 0
                     else f"{humanize_minutes(delta)} 지남")
        line = (f"🚫 지표 발표 전후 {int(window_minutes)}분 — 진입 금지 · "
                f"{active.name} ({when_word})")
        return EventStatus(blocked=True, line=line, tone="block", active=active,
                           active_delta_minutes=delta, today=today,
                           next_event=next_event, minutes_to_next=minutes_to_next)

    upcoming_today = [ev for ev in today if ev.when.astimezone(KST) > moment]
    if upcoming_today:
        bits = []
        for ev in upcoming_today[:2]:
            left = (ev.when.astimezone(KST) - moment).total_seconds() / 60.0
            bits.append(f"{ev.hm()} {ev.name} — {humanize_minutes(left)} 뒤")
        return EventStatus(blocked=False, line="🕒 오늘 " + " · ".join(bits),
                           tone="today", today=today,
                           next_event=next_event, minutes_to_next=minutes_to_next)

    if today:
        passed = today[-1]
        return EventStatus(blocked=False, line=f"🕒 오늘 {passed.hm()} {passed.name} 발표 지남",
                           tone="today", today=today,
                           next_event=next_event, minutes_to_next=minutes_to_next)

    line = "✅ 오늘 주요 거시 지표 없음"
    if next_event is not None and minutes_to_next is not None \
            and minutes_to_next <= EVENT_LOOKAHEAD_HOURS * 60:
        line += (f" · 다음 {next_event.name} {next_event.md_hm()} "
                 f"({humanize_minutes(minutes_to_next)} 뒤)")
    return EventStatus(blocked=False, line=line, tone="clear", today=today,
                       next_event=next_event, minutes_to_next=minutes_to_next)


# --------------------------------------------------------------------------
# MES 작전판 — 전일·야간 고저 + ATR OCO 폭 (2026-12-09)
# --------------------------------------------------------------------------
# 15분 20선은 사용자와 합의해 넣지 않는다(차트에서 보는 값과 이중 표시가 됐다).
PLAYBOOK_SYMBOL = "ES=F"
MES_MULTIPLIER = 5.0              # MES 1계약 = 지수 1포인트당 $5
ATR_PERIOD = 14
PLAYBOOK_INTRADAY_RANGE = "5d"
PLAYBOOK_INTRADAY_INTERVAL = "15m"
PLAYBOOK_CACHE_SECONDS = 90       # 작전판 계산 재사용(15분봉·일봉 캐시보다 짧게)


@dataclass
class NightRange:
    """야간(전일 미국장 마감 → 당일 개장) 고·저."""

    start: datetime        # KST aware
    end: datetime          # KST aware
    high: float
    low: float
    live: bool             # 아직 개장 전이라 범위가 늘어나는 중인지
    bars: int

    @property
    def window_text(self) -> str:
        return f"{self.start:%m-%d %H:%M}~{self.end:%H:%M}"


@dataclass
class OcoPlan:
    """ATR 한 값에서 나온 OCO 권장 폭(포인트·MES 1계약 달러)."""

    label: str             # "일봉 ATR14"
    atr: float             # 포인트
    stop_mult: float = 1.0
    wide_stop_mult: float = 1.5
    target_mult: float = 3.0

    def pts(self, mult: float) -> float:
        return self.atr * mult

    def dollars(self, mult: float) -> float:
        return self.pts(mult) * MES_MULTIPLIER

    @property
    def text(self) -> str:
        """한 줄 요약 — 손절 1.0× · 1.5×, 익절 3.0×."""
        return (f"손절 1.0× {self.pts(self.stop_mult):.1f}p/${self.dollars(self.stop_mult):,.0f} · "
                f"1.5× {self.pts(self.wide_stop_mult):.1f}p/${self.dollars(self.wide_stop_mult):,.0f} · "
                f"익절 3.0× {self.pts(self.target_mult):.1f}p/${self.dollars(self.target_mult):,.0f}")


@dataclass
class MesPlaybook:
    """4번 탭 상단 작전판 — 전일·야간 고저와 ATR OCO 폭."""

    asof: datetime
    ok: bool = True
    note: str = ""
    prev: Optional[Bar] = None          # 직전(전일) 세션 일봉
    night: Optional[NightRange] = None
    daily: Optional[OcoPlan] = None     # 일봉 ATR(14)
    fast: Optional[OcoPlan] = None      # 15분봉 ATR(14)
    vwap: Optional[float] = None        # 당일 세션(18:00 ET~) ES=F VWAP
    vwap_diff: Optional[float] = None   # 최근 15분봉 종가 - VWAP (포인트)
    last_close: Optional[float] = None  # 최근 15분봉 종가 (10분 지연 참고)
    long_rr: Optional[float] = None     # 롱 손익비 (가까운 저항 ÷ 15m ATR)
    short_rr: Optional[float] = None    # 숏 손익비 (가까운 지지 ÷ 15m ATR)
    long_target: Optional[float] = None  # 롱 목표 저항가
    short_target: Optional[float] = None # 숏 목표 지지가


def atr_wilder(bars: Sequence[Bar], period: int = ATR_PERIOD) -> Optional[float]:
    """Wilder ATR — True Range(전일 종가 갭 포함)의 평활 평균. 봉이 모자라면 None."""
    rows = [b for b in bars if b.close > 0 and b.high >= b.low]
    if len(rows) < period + 1:
        return None
    ranges: List[float] = []
    for prev, cur in zip(rows, rows[1:]):
        ranges.append(max(cur.high - cur.low,
                          abs(cur.high - prev.close),
                          abs(cur.low - prev.close)))
    atr = sum(ranges[:period]) / period
    for tr in ranges[period:]:
        atr = (atr * (period - 1) + tr) / period
    return float(atr)


def previous_session(bars: Sequence[Bar], now: Optional[datetime] = None) -> Optional[Bar]:
    """직전(전일) 세션 일봉 — 마지막 봉이 아직 진행 중이면 그 앞 봉을 준다.

    Yahoo ES=F 일봉은 미국장이 열려 있는 동안 오늘 봉을 이미 넣어 준다(종가=현재가).
    16:00 ET 마감~18:00 ET 재개 사이의 한 시간은 마지막 봉이 이미 완성된 봉이다.
    """
    rows = [b for b in bars if b.close > 0]
    if not rows:
        return None
    et = _aware_utc(now).astimezone(ET)
    last = rows[-1]
    in_progress = last.date == et.date() and et.time() < US_CLOSE_ET
    if in_progress:
        return rows[-2] if len(rows) >= 2 else None
    return last


def us_session_bounds(now: Optional[datetime] = None) -> Tuple[datetime, datetime]:
    """직전 미국 정규장 마감(16:00 ET)과 이번 개장(09:30 ET) — UTC aware.

    야간 범위는 이 두 시각 사이(전일 마감 → 당일 개장)로 잡는다. 개장 전이면
    끝을 '지금'으로 잘라 늘어나는 중인 범위를 보여 준다. 토·일에는 다가오는 월요일
    개장까지를 한 범위로 본다(주말 포함 범위). 휴장일은 알 수 없으므로 평일 기준으로만
    계산한다(휴장일에는 범위가 비어 note로 알린다).
    """
    moment = _aware_utc(now)
    et = moment.astimezone(ET)
    open_et = et.replace(hour=US_OPEN_ET.hour, minute=US_OPEN_ET.minute,
                         second=0, microsecond=0)
    while open_et.weekday() >= 5:      # 토·일이면 다가오는 월요일 개장
        open_et += timedelta(days=1)
    close_et = (open_et - timedelta(days=1)).replace(
        hour=US_CLOSE_ET.hour, minute=US_CLOSE_ET.minute, second=0, microsecond=0)
    while close_et.weekday() >= 5:     # 주말이면 금요일 마감으로
        close_et -= timedelta(days=1)
    return close_et.astimezone(timezone.utc), open_et.astimezone(timezone.utc)


def night_range(bars: Sequence[Bar], now: Optional[datetime] = None) -> Optional[NightRange]:
    """15분봉에서 야간(전일 미국장 마감 → 당일 개장) 고·저를 뽑는다.

    개장 전이면 '지금'까지를 범위로 본다(늘어나는 중). `fetch_yahoo_intraday`의
    봉 시각은 naive KST라 여기서 KST로 붙여 비교한다.
    범위 안에 봉이 하나도 없으면(휴장·조회 실패) None.
    """
    moment = _aware_utc(now)
    start_utc, open_utc = us_session_bounds(moment)
    end_utc = min(moment, open_utc)
    highs: List[float] = []
    lows: List[float] = []
    for bar in bars:
        stamp = bar.date
        if not isinstance(stamp, datetime):
            continue
        ts = (stamp.replace(tzinfo=KST) if stamp.tzinfo is None else stamp.astimezone(timezone.utc))
        ts_utc = ts.astimezone(timezone.utc)
        if start_utc < ts_utc <= end_utc and bar.high > 0 and bar.low > 0:
            highs.append(bar.high)
            lows.append(bar.low)
    if not highs:
        return None
    return NightRange(
        start=start_utc.astimezone(KST), end=end_utc.astimezone(KST),
        high=max(highs), low=min(lows),
        live=moment < open_utc, bars=len(highs),
    )


def session_vwap(bars: Sequence[Bar], now: Optional[datetime] = None) -> tuple[Optional[float], Optional[float]]:
    """현재 CME 세션(직전 18:00 ET 이후)의 15분봉 기준 ES=F VWAP과 현재가 차이를 계산한다."""
    moment = _kst_moment(now)
    now_et = moment.astimezone(ET)
    session_start = now_et.replace(hour=18, minute=0, second=0, microsecond=0)
    if now_et < session_start:
        session_start -= timedelta(days=1)
    while session_start.weekday() == 5:  # 토요일 18:00 ET는 휴장
        session_start -= timedelta(days=1)
    tpv = 0.0
    vol = 0.0
    last_close: Optional[float] = None
    for bar in bars:
        stamp = bar.date
        if not isinstance(stamp, datetime):
            continue
        ts = (stamp.replace(tzinfo=KST) if stamp.tzinfo is None else stamp.astimezone(timezone.utc))
        if ts.astimezone(ET) >= session_start and bar.volume and bar.volume > 0 and bar.close > 0:
            tp = (bar.high + bar.low + bar.close) / 3.0
            tpv += tp * bar.volume
            vol += bar.volume
            last_close = bar.close
    if vol <= 0 or last_close is None:
        return None, None
    vwap_val = tpv / vol
    return vwap_val, last_close - vwap_val


def compute_mes_playbook(now: Optional[datetime] = None,
                         daily_bars: Optional[Sequence[Bar]] = None,
                         intraday_bars: Optional[Sequence[Bar]] = None
                         ) -> MesPlaybook:
    """MES 작전판 — 전일 고·저·종가, 야간 고·저, 일봉·15분봉 ATR OCO 폭.

    시세 조회가 실패해도 예외를 던지지 않는다(앱이 죽지 않게) — 받은 것만 채우고
    `ok=False`·`note`로 무엇이 빠졌는지 알린다. 테스트는 두 봉 목록을 주입한다.
    """
    moment = _kst_moment(now)
    notes: List[str] = []
    daily = list(daily_bars) if daily_bars is not None else None
    intraday = list(intraday_bars) if intraday_bars is not None else None

    if daily is None:
        try:
            daily = fetch_yahoo_daily(PLAYBOOK_SYMBOL, "6mo", max_age=PLAYBOOK_CACHE_SECONDS)
        except Exception as exc:  # noqa: BLE001 — 작전판 한 칸이 비어도 탭은 그린다
            notes.append(f"일봉 조회 실패({exc.__class__.__name__})")
            daily = []
    if intraday is None:
        try:
            intraday = fetch_yahoo_intraday(PLAYBOOK_SYMBOL,
                                            PLAYBOOK_INTRADAY_INTERVAL,
                                            PLAYBOOK_INTRADAY_RANGE)
        except Exception as exc:  # noqa: BLE001
            notes.append(f"15분봉 조회 실패({exc.__class__.__name__})")
            intraday = []

    prev = previous_session(daily, moment) if daily else None
    night = night_range(intraday, moment) if intraday else None
    vwap_val, vwap_diff = session_vwap(intraday, moment) if intraday else (None, None)
    last_close: Optional[float] = None
    for b in reversed(intraday or ()):
        if b.close > 0:
            last_close = b.close
            break
    if prev is None and daily:
        notes.append("전일 일봉 없음")
    if night is None and intraday:
        notes.append("야간 범위 봉 없음(휴장일 수 있음)")

    daily_atr = atr_wilder(daily) if daily else None
    fast_atr = atr_wilder(intraday) if intraday else None
    if daily_atr is None:
        notes.append("일봉 ATR 계산 불가(봉 부족)")
    if fast_atr is None:
        notes.append("15분 ATR 계산 불가(봉 부족)")

    ok = bool(prev or night or daily_atr or fast_atr)
    long_rr: Optional[float] = None
    short_rr: Optional[float] = None
    long_target: Optional[float] = None
    short_target: Optional[float] = None
    if last_close is not None and fast_atr and fast_atr > 0:
        res_candidates = sorted(
            x for x in (prev.high if prev else None, night.high if night else None)
            if x is not None and x > last_close + 1.0
        )
        if res_candidates:
            long_target = res_candidates[0]
            long_rr = (long_target - last_close) / fast_atr
        sup_candidates = sorted(
            (x for x in (vwap_val, prev.low if prev else None, night.low if night else None)
             if x is not None and x < last_close - 1.0),
            reverse=True,
        )
        if sup_candidates:
            short_target = sup_candidates[0]
            short_rr = (last_close - short_target) / fast_atr

    return MesPlaybook(
        asof=moment, ok=ok, note="; ".join(notes),
        prev=prev, night=night,
        daily=OcoPlan("일봉 ATR14", daily_atr) if daily_atr else None,
        fast=OcoPlan("15분 ATR14", fast_atr) if fast_atr else None,
        vwap=vwap_val,
        vwap_diff=vwap_diff,
        last_close=last_close,
        long_rr=long_rr,
        short_rr=short_rr,
        long_target=long_target,
        short_target=short_target,
    )


# --------------------------------------------------------------------------
# CLI 점검
# --------------------------------------------------------------------------
def _report(snap: PairSnapshot) -> str:
    lines = [f"기준일 {snap.asof} · 출처 {snap.source}", ""]
    lines.append(f"{'계약':<5}{'종가':>12}{'승수':>7}{'명목가치':>13}{'σ20':>8}{'ATR%20':>9}{'하루흔들림':>13}")
    for inst in snap.instruments.values():
        lines.append(
            f"{inst.code:<5}{inst.close:>12,.2f}{inst.multiplier:>7.1f}"
            f"{inst.notional:>13,.0f}{inst.ret_std_pct:>7.2f}%{inst.atr_pct:>8.2f}%"
            f"{inst.dollar_atr:>13,.0f}"
        )
    for pair in snap.pairs:
        lines.append("")
        lines.append(f"[{pair.title}] 스프레드 {pair.spread_label} "
                     f"{pair.spread_now:.4f} · 20일선 {pair.spread_ma20:.4f} "
                     f"({pair.spread_dev_pct:+.2f}%) · RSI14 {pair.spread_rsi:.1f}")
        for label, plan in (("금액 중립  ", pair.money), ("변동성 중립", pair.vol), ("ATR 중립  ", pair.atr)):
            lines.append(f"  {label} {plan.ratio_text:<16} 차이 {plan.mismatch_pct:+6.2f}%"
                         f"   ({pair.base} 1계약 -> {pair.quote} {plan.quote_contracts(1):.2f}계약)")
        lines.append(f"  판정 {pair.verdict_title} / {pair.verdict_action}")
        lines.append(f"  근거 {pair.verdict_note} · 하루 예상: "
                     f"{pair.base} ${pair.base_dollar_atr:,.0f} · {pair.quote} ${pair.quote_dollar_atr:,.0f}")
        lines.append(f"  차트 {len(pair.chart_png):,} bytes PNG")
    if snap.warnings:
        lines.append("")
        lines.extend(f"주의: {w}" for w in snap.warnings)
    return "\n".join(lines)


def compute_pair_intraday_badges(interval: str = "15m",
                                 range_str: str = "5d",
                                 max_age: Optional[float] = 55) -> Dict[str, PairBadge]:
    """4분할 상단 바용 — 세 페어(ES/NQ·NQ/YM·ES/YM)의 15분봉 20선 괴리율·RSI14.

    15분봉 기준이라 장중 단기 과열(RSI 65+)·눌림(RSI 35-)이 바로 잡힌다.
    """
    from concurrent.futures import ThreadPoolExecutor

    syms = {"ES": "ES=F", "NQ": "NQ=F", "YM": "YM=F"}
    series: Dict[str, Dict[datetime, float]] = {}
    with ThreadPoolExecutor(max_workers=3) as pool:
        futs = {k: pool.submit(fetch_yahoo_intraday, sym, interval, range_str)
                for k, sym in syms.items()}
        for k, fut in futs.items():
            try:
                rows = fut.result()
                series[k] = {r.date: r.close for r in rows}
            except Exception:  # noqa: BLE001
                series[k] = {}

    # 15분봉은 일봉(±1%)과 달리 60일 상위 5% 괴리율 기준을 페어별로 적용
    intraday_dev_th = {"ES/NQ": 0.45, "NQ/YM": 0.75, "ES/YM": 0.35}
    out: Dict[str, PairBadge] = {}
    for base, quote in (("ES", "NQ"), ("NQ", "YM"), ("ES", "YM")):
        bm, qm = series.get(base, {}), series.get(quote, {})
        common = sorted(set(bm) & set(qm))
        if len(common) < MA_WINDOW + 2:
            continue
        ratio = np.array([bm[t] / qm[t] for t in common], dtype=float)
        ma = _sma(ratio, MA_WINDOW)
        rsi_s = _rsi_wilder(ratio, RSI_PERIOD)
        if not (np.isfinite(ma[-1]) and np.isfinite(rsi_s[-1]) and ma[-1] > 0):
            continue
        dev = (float(ratio[-1]) - float(ma[-1])) / float(ma[-1]) * 100.0
        rsi = float(rsi_s[-1])
        lbl = f"{base}/{quote}"
        th = intraday_dev_th.get(lbl, 0.45)
        if rsi <= 30.0 or (dev <= -th and rsi <= 35.0):
            key, state = "low", "눌림"
        elif rsi >= 70.0 or (dev >= th and rsi >= 65.0):
            key, state = "high", "과열"
        else:
            key, state = "neutral", "중립"
        out[lbl] = PairBadge(
            base=base, quote=quote, label=lbl,
            dev_pct=dev, rsi=rsi, key=key, state=state,
            asof=common[-1].date(), points=len(common),
        )
    return out


if __name__ == "__main__":  # 간단 수동 점검
    import sys
    from pathlib import Path

    snapshot = compute_pair_snapshot()
    print(_report(snapshot))
    if "--out" in sys.argv:
        out_dir = Path(sys.argv[sys.argv.index("--out") + 1])
        out_dir.mkdir(parents=True, exist_ok=True)
        for pair in snapshot.pairs:
            path = out_dir / f"{pair.spread_label.replace('/', '')}_spread_{snapshot.asof}.png"
            path.write_bytes(pair.chart_png)
            print("saved", path)
