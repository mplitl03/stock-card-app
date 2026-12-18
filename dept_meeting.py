"""🏢 6부서 회의 — 종목을 앱이 고르고, 여섯 관문이 순서대로 통과시킨다.

2026-12-08 사용자 요청(1차: HYPERPASS 'AI 6부서 증권사' 형태) → 같은 날 밤 2차 설계 변경:
**점수 합산을 폐기하고 '관문(gate)' 방식**으로 간다. 하나라도 걸리면 탈락(진입 없음).
점수는 '무엇을 먼저 볼지' 정하는 기술 순위에만 쓰고, 판정은 관문 통과/탈락으로만 낸다.

관문 (2026-12-08 외부 리뷰 합의 · **4주간 동결**)
  1 마켓 스위치 (전 종목 공통)  코스피·코스닥 각각 20일선 위 → 정상 / 그 시장이 아래 → 수량 절반 /
                                지수 당일 -2% 이하 → 신규 전면 중단(후보 0개)
  2 스크리닝                    일 거래대금 100억 원 이상 · 20일선 위 · 최근 5일 +30% 이상 상승 제외
  3 펀더멘털(배제용, 점수 없음)  2년 연속 영업적자 · 관리종목 · 최근 3개월 유상증자/CB/BW 공시 → 탈락.
                                통과해도 점수를 매기지 않는다. 공시(유증·CB·BW) 미확인 또는 연간 영업이익
                                2개년 자료 없음 → **보류(후보 아님)**. 관리종목 미확인은 경고만 붙인다.
  4 기술적                    KODEX 200 규칙 그대로 셋 다 — ① 20일선 우상향 ② 종가 > 20일선
                                ③ ADX 하락 후 상승 전환. 여기가 유일한 진입 사유다.
                                (20선 대비 -3%~+1%·거래량 ≤ 평균은 규칙에 없는 참고(D안) 표시·순위용)
  5 리스크 + 수량 자동 계산      허용손실 = 계좌 1% / 손절 = 20일선 × 0.97
                                수량 = 허용손실 ÷ (진입가-손절가). 변동성 상위 20%·마켓 절반이면 수량 절반.
  6 운용 출력                   최대 3종목 표(진입가·손절가·참고 목표·수량·손실액). 국내 슬롯 1 안내.
                                청산은 20선 이탈 하나로 통일 — 고정 목표 익절은 넣지 않는다(+15%는 참고).

왜 펀더멘털을 점수로 쓰지 않는가: 사용자 실측 보유 기간이 평균 17.4거래일(중간값 15일)이라
3~4주 스윙이다. 그 기간의 성과를 PER·PBR로 설명할 근거가 약해 배제용으로만 쓴다.

**LLM·외부 유료 API는 쓰지 않는다.** 앱이 이미 쓰는 데이터(네이버 금융 일봉·통합정보·요약 재무,
DART 공개 공시 → 막힌 환경에서는 네이버 증권 공시 목록, Yahoo 지수·환율)만으로 계산하는 규칙 엔진이다.
"""

from __future__ import annotations

import json
import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from datetime import timedelta
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

import streamlit as st

from data_fetcher import (
    Bar,
    DataError,
    fetch_index_daily,
    fetch_investor_trend,
    fetch_kr_daily,
    fetch_naver_integration,
    fetch_yahoo_daily,
    get_stock,
)
from html_util import clean_html
from refresh_util import now_kst
from screener import POOLS, Candidate
from supply_dart import (
    Disclosure,
    fetch_disclosures,
    fetch_finance,
    fetch_naver_disclosures,
    is_etf_name,
)
from trend_chart import sma

# --------------------------------------------------------------------------
# 기준값 — 여기 숫자를 바꾸면 관문 판정이 바뀐다
# --------------------------------------------------------------------------
MIN_BARS = 60
BAR_COUNT = 160

# --------------------------------------------------------------------------
# 확정 기준 (2026-12-08 외부 리뷰 합의 · **4주간 동결**, 임의 변경 금지)
# --------------------------------------------------------------------------
# 관문 2 — 스크리닝
VALUE_MIN_WON = 10_000_000_000   # 일 거래대금 100억 원 이상
SURGE_5D_MAX = 30.0              # 최근 5일 +30% 이상 상승 제외

# 관문 1 — 마켓 스위치
MARKET_DROP_HALT = -2.0          # 지수 당일 -2% 이하 → 신규 전면 중단

# 관문 4 — 참고(D안) 표시·기술 순위용. 판정은 KODEX 규칙 3조건만 쓴다.
GAP_MIN = -3.0                   # 종가 / 20일선 - 1 ≥ -3%
GAP_MAX = 1.0                    # 종가 / 20일선 - 1 ≤ +1%
VOLUME_MAX_RATIO = 1.0           # 거래량 ≤ 20일 평균

# 관문 5 — 수량
RISK_PCT = 0.01                  # 1회 허용 손실 = 계좌의 1%
CAPITAL_DEFAULT = 1_000_000      # 국내 실험 자본(한투 계좌 100만 원)
STOP_LINE_FACTOR = 0.97          # 손절 = 20일선 × 0.97
TARGET_REF_PCT = 0.15            # 참고 목표 +15% (청산 규칙 아님 — 청산은 20선 이탈)
VOL_HALF_PCT = 80.0              # 변동성 유니버스 상위 20% → 수량 절반
BOT_ADX_LEVEL = 25.0             # 봇(KODEX 200) 규칙 — ADX가 25 아래에서 위로 꺾인 날
SLOTS_KR = 1
BOT_SYMBOL = "069500"
# 봇 연결은 이번 범위 밖이다. 나중에 붙일 때를 위해 스위치를 OFF로 두는 설계만 남긴다:
#   BOT_WIRED = False  → 이 화면은 주문을 내지 않고 표만 낸다(읽기 전용).
BOT_WIRED = False

DEEP_LIMIT = 20               # 1차 통과 상위 20종목에만 관문 4~5(내부 상한, 노출 안 함)
SHOW_LIMIT = 3                # 화면에 보이는 최대 종목 수
FORWARD_HORIZONS = (1, 3, 5, 10, 20)   # 성적표 — 기록 후 거래일 수익률
FORWARD_DAYS = 5              # (구) 기본 호라이즌

CACHE_TTL = 300
FUND_TTL = 600
# 공시 판정 — DART가 막힌 환경을 위한 네이버 우회(결과는 하루 단위 캐시)
DISC_CACHE_DIR = Path(__file__).resolve().parent / "data" / "disc-cache"
DART_TIMEOUT = 4.0        # DART가 막혀 있을 때 한 종목이 오래 붙잡히지 않게 짧게 끊는다
DART_COOLDOWN = 600       # DART 실패를 기억하는 시간(초) — 그동안은 네이버로 바로 간다
NAVER_MONTHS = 3          # 네이버에서 덮을 개월 수(관문 규칙의 3개월과 같다)
NAVER_RETRY_GAP = 0.4     # 네이버 실패 시 재시도 1회 전 대기(초)
LOG_DIR = Path(__file__).resolve().parent / "data" / "dept-log"

DISCLAIMER = (
    "이건 투자 조언이 아니라 형님 규칙(20선 진입·손절, 1슬롯, 자본 1% 리스크)을 그대로 계산한 것입니다. "
    "주문은 하지 않습니다."
)

_CACHE: Dict[str, Tuple[float, Any]] = {}
_CACHE_LOCK = threading.Lock()


def _cache_get(key: str, ttl: float) -> Any:
    with _CACHE_LOCK:
        hit = _CACHE.get(key)
    if not hit:
        return None
    stamp, value = hit
    if time.time() - stamp > ttl:
        return None
    return value


def _cache_put(key: str, value: Any) -> Any:
    with _CACHE_LOCK:
        _CACHE[key] = (time.time(), value)
    return value


def clear_cache() -> None:
    with _CACHE_LOCK:
        _CACHE.clear()


# --------------------------------------------------------------------------
# 작은 수학 도구
# --------------------------------------------------------------------------
def _mean(values: Sequence[float]) -> float:
    return sum(values) / len(values) if values else 0.0


def _stdev(values: Sequence[float]) -> float:
    if len(values) < 2:
        return 0.0
    m = _mean(values)
    return (sum((v - m) ** 2 for v in values) / len(values)) ** 0.5


def _lin(x: float, x0: float, x1: float, y0: float, y1: float) -> float:
    """x0→y0, x1→y1 직선을 x에서 읽고 y0~y1 사이로 자른다."""
    if x1 == x0:
        return y0
    t = max(0.0, min(1.0, (x - x0) / (x1 - x0)))
    return y0 + t * (y1 - y0)


def pct_rank(values: Sequence[float], value: Optional[float]) -> Optional[float]:
    if value is None or len(values) < 2:
        return None
    return 100.0 * sum(1 for v in values if v < value) / (len(values) - 1)


def daily_returns(bars: Sequence[Bar]) -> List[float]:
    return [bars[i].close / bars[i - 1].close - 1.0
            for i in range(1, len(bars)) if bars[i - 1].close]


def adx(bars: Sequence[Bar], n: int = 14) -> List[Optional[float]]:
    """Wilder ADX(14) — 국내 봇(KODEX 200) 매수 조건과 같은 지표.

    trend_chart에는 ADX가 없어 이 모듈에만 둔다(TR·+DM·-DM·DX·ADX 모두 Wilder 평활).
    """
    out: List[Optional[float]] = [None] * len(bars)
    if len(bars) < n * 2 + 1:
        return out
    tr = [0.0] * len(bars)
    plus_dm = [0.0] * len(bars)
    minus_dm = [0.0] * len(bars)
    for i in range(1, len(bars)):
        high, low, prev_close = bars[i].high, bars[i].low, bars[i - 1].close
        tr[i] = max(high - low, abs(high - prev_close), abs(low - prev_close))
        up = high - bars[i - 1].high
        down = bars[i - 1].low - low
        plus_dm[i] = up if (up > down and up > 0) else 0.0
        minus_dm[i] = down if (down > up and down > 0) else 0.0
    atr = sum(tr[1:n + 1]) / n
    smooth_plus = sum(plus_dm[1:n + 1]) / n
    smooth_minus = sum(minus_dm[1:n + 1]) / n
    dx: List[Optional[float]] = [None] * len(bars)
    for i in range(n, len(bars)):
        if i > n:
            atr = (atr * (n - 1) + tr[i]) / n
            smooth_plus = (smooth_plus * (n - 1) + plus_dm[i]) / n
            smooth_minus = (smooth_minus * (n - 1) + minus_dm[i]) / n
        pdi = 100.0 * smooth_plus / atr if atr else 0.0
        ndi = 100.0 * smooth_minus / atr if atr else 0.0
        total = pdi + ndi
        dx[i] = 100.0 * abs(pdi - ndi) / total if total else 0.0
    idx = [i for i, v in enumerate(dx) if v is not None]
    if len(idx) < n:
        return out
    prev = sum(float(dx[i]) for i in idx[:n]) / n
    out[idx[n - 1]] = prev
    for i in idx[n:]:
        prev = (prev * (n - 1) + float(dx[i])) / n
        out[i] = prev
    return out


def _fmt_price(value: Optional[float]) -> str:
    return "-" if value is None else f"{value:,.0f}"


def _fmt_won(value: Optional[float]) -> str:
    return "-" if value is None else f"{value:,.0f}원"


def _kb(value: Optional[float]) -> str:
    if value is None:
        return "-"
    man = value / 10000.0
    if abs(man) >= 10000:
        return f"{man / 10000:+.1f}억주"
    return f"{man:+.1f}만주"


# --------------------------------------------------------------------------
# 종목 한 개의 1차 재료
# --------------------------------------------------------------------------
@dataclass
class StockRow:
    cand: Candidate
    bars: List[Bar]
    close: float
    change_pct: float
    ma20: float
    ma20_slope_pct: float
    ma20_gap_pct: float
    value20: float
    vol_ratio: float
    ret5_pct: float
    ret20_pct: float
    vol_sd_pct: float
    mdd20_pct: float
    value_pct: Optional[float] = None
    vol_pct: Optional[float] = None
    screen_score: float = 0.0
    fails: List[str] = field(default_factory=list)
    value_today: float = 0.0
    vol_today_ratio: float = 0.0   # 당일 거래량 / 20일 평균 — 관문 4의 '거래량 ≤ 평균'
    board: str = "KS"          # 상장 시장 — KS(코스피) | KQ(코스닥)

    @property
    def passes(self) -> bool:
        return not self.fails

    @property
    def name(self) -> str:
        return self.cand.name

    @property
    def code(self) -> str:
        return self.cand.symbol


def universe() -> List[Candidate]:
    """국내 대표주 28 + 관심 ETF 10(KODEX 200 포함) — 1단계는 국내만."""
    seen: set[str] = set()
    out: List[Candidate] = []
    for key in ("kr", "etf"):
        for cand in POOLS[key].members:
            if cand.symbol in seen:
                continue
            seen.add(cand.symbol)
            out.append(cand)
    return out


def screen_metrics(cand: Candidate, bars: Sequence[Bar]) -> StockRow:
    closes = [b.close for b in bars]
    volumes = [b.volume for b in bars]
    n = len(bars)
    if n < MIN_BARS:
        return StockRow(cand, list(bars), closes[-1] if closes else 0.0, 0.0, 0.0, 0.0, 0.0,
                        0.0, 0.0, 0.0, 0.0, 0.0, 0.0, fails=[f"일봉 {n}개(60개 필요)"])
    last, prev = closes[-1], closes[-2]
    ma20 = _mean(closes[-20:])
    ma20_5ago = _mean(closes[-25:-5])
    avg_vol20 = _mean(volumes[-20:])
    value20 = _mean([closes[i] * volumes[i] for i in range(n - 20, n)])
    peak, mdd = 0.0, 0.0
    for close in closes[-20:]:
        peak = max(peak, close)
        if peak:
            mdd = min(mdd, (close / peak - 1.0) * 100.0)
    row = StockRow(
        cand=cand,
        bars=list(bars),
        close=last,
        change_pct=(last / prev - 1.0) * 100.0 if prev else 0.0,
        ma20=ma20,
        ma20_slope_pct=(ma20 / ma20_5ago - 1.0) * 100.0 if ma20_5ago else 0.0,
        ma20_gap_pct=(last / ma20 - 1.0) * 100.0 if ma20 else 0.0,
        value20=value20,
        value_today=last * volumes[-1],
        vol_today_ratio=volumes[-1] / avg_vol20 if avg_vol20 else 0.0,
        vol_ratio=_mean(volumes[-5:]) / avg_vol20 if avg_vol20 else 0.0,
        ret5_pct=(last / closes[-6] - 1.0) * 100.0 if closes[-6] else 0.0,
        ret20_pct=(last / closes[-21] - 1.0) * 100.0 if closes[-21] else 0.0,
        vol_sd_pct=_stdev(daily_returns(bars)[-20:]) * 100.0,
        mdd20_pct=mdd,
    )
    row.fails = filter_reasons(row)
    return row


def filter_reasons(row: StockRow) -> List[str]:
    """관문 2 — 일 거래대금 100억 미만 · 20일선 아래 · 5일 +30% 이상 급등."""
    fails: List[str] = []
    if row.value_today < VALUE_MIN_WON:
        fails.append(f"거래대금 {row.value_today / 1e8:,.0f}억(100억 미만)")
    if row.close < row.ma20:
        fails.append(f"20일선 아래({row.ma20_gap_pct:+.1f}%)")
    if row.ret5_pct > SURGE_5D_MAX:
        fails.append(f"5일 {row.ret5_pct:+.1f}% 급등(+{SURGE_5D_MAX:.0f}% 이상)")
    return fails


def screening_score(row: StockRow) -> float:
    """1차 통과 종목 중 '관문 4~5를 돌릴 상위 20개'를 고르는 데만 쓰는 적합도."""
    value_pts = _lin(row.value_today / 1e8, 100, 1000, 0, 30)
    gap_pts = _lin(abs(row.ma20_gap_pct), 0.0, 8.0, 30, 0)
    vol_pts = _lin(row.vol_ratio, 0.5, 1.0, 25, 0)
    heat_pts = 15 - _lin(row.ret5_pct, 5.0, SURGE_5D_MAX, 0, 15)
    return max(0.0, min(100.0, value_pts + gap_pts + vol_pts + heat_pts))


# --------------------------------------------------------------------------
# 관문 1 — 마켓 스위치
# --------------------------------------------------------------------------
INDEX_DEFS: Tuple[Tuple[str, str], ...] = (
    ("코스피", "^KS11"),
    ("코스닥", "^KQ11"),
    ("S&P500", "^GSPC"),
    ("나스닥100", "^NDX"),
)

MARKET_OK = "정상"
MARKET_HALF = "절반"
MARKET_HALT = "중단"


@dataclass
class IndexRow:
    name: str
    close: float
    ma20: Optional[float]
    ma60: Optional[float]
    ret20: Optional[float]
    change_pct: Optional[float] = None

    @property
    def above20(self) -> Optional[bool]:
        return None if not self.ma20 else self.close > self.ma20


@dataclass
class MarketSnapshot:
    indices: List[IndexRow] = field(default_factory=list)
    usdkrw: Optional[float] = None
    usdkrw_20d: Optional[float] = None
    foreign5: Optional[float] = None
    organ5: Optional[float] = None
    kospi200_close: Optional[float] = None
    kospi200_ma200: Optional[float] = None
    night_note: str = ""
    asof: str = ""
    notes: List[str] = field(default_factory=list)

    def index(self, name: str) -> Optional[IndexRow]:
        return next((r for r in self.indices if r.name == name), None)


def _index_row(name: str, symbol: str) -> Optional[IndexRow]:
    try:
        bars, _ = fetch_index_daily(symbol)
    except Exception:  # noqa: BLE001
        return None
    if len(bars) < 21:
        return None
    closes = [b.close for b in bars]
    change = (closes[-1] / closes[-2] - 1.0) * 100.0 if closes[-2] else None
    ma20 = sma(closes, 20)[-1]
    ma60 = sma(closes, 60)[-1] if len(closes) >= 60 else None
    ret20 = (closes[-1] / closes[-21] - 1.0) * 100.0 if closes[-21] else None
    return IndexRow(name, closes[-1], ma20, ma60, ret20, change)


def build_market() -> MarketSnapshot:
    hit = _cache_get("market", CACHE_TTL)
    if hit is not None:
        return hit
    snap = MarketSnapshot(asof=now_kst().strftime("%m-%d %H:%M"))
    snap.indices = [row for row in (_index_row(n, s) for n, s in INDEX_DEFS) if row]
    if len(snap.indices) < 2:
        snap.notes.append(f"지수 {len(snap.indices)}/4개만 조회됨")
    try:
        fx = fetch_yahoo_daily("KRW=X", "1y")
        if len(fx) >= 21:
            snap.usdkrw = fx[-1].close
            snap.usdkrw_20d = (fx[-1].close / fx[-21].close - 1.0) * 100.0
    except Exception:  # noqa: BLE001
        snap.notes.append("원달러 조회 실패")
    try:
        k200, _ = fetch_index_daily("^KS200", naver_count=300)
        closes = [b.close for b in k200]
        if len(closes) >= 200:
            snap.kospi200_close = closes[-1]
            snap.kospi200_ma200 = sma(closes, 200)[-1]
    except Exception:  # noqa: BLE001
        snap.notes.append("코스피200 200일선 조회 실패")
    try:
        trend = fetch_investor_trend(BOT_SYMBOL, days=5)
        snap.foreign5 = trend.foreign
        snap.organ5 = trend.organ
    except Exception:  # noqa: BLE001
        snap.notes.append("수급 조회 실패")
    snap.night_note = "코스피200 야간선물 — 이 앱에 시세 경로가 없어 참고 표시를 생략했습니다."
    return _cache_put("market", snap)


@dataclass
class MarketSwitch:
    state: str                      # 정상 | 절반 | 중단 | 판정 불가
    reason: str
    detail: List[str] = field(default_factory=list)
    kospi: Optional[IndexRow] = None
    kosdaq: Optional[IndexRow] = None

    @property
    def halted(self) -> bool:
        return self.state == MARKET_HALT

    def half_for(self, board: str) -> bool:
        """그 종목이 상장된 시장(코스피/코스닥)이 20일선 아래면 수량 절반."""
        if self.halted:
            return True
        row = self.kospi if board != "KQ" else self.kosdaq
        return bool(row is not None and row.above20 is False)


def market_switch(snap: MarketSnapshot) -> MarketSwitch:
    """관문 1 — 각 시장 20일선 위면 정상, 아래면 그 시장 종목 수량 절반, 지수 -2% 이하면 전면 중단."""
    kospi, kosdaq = snap.index("코스피"), snap.index("코스닥")
    if kospi is None and kosdaq is None:
        return MarketSwitch("판정 불가", "코스피·코스닥 시세를 받지 못했습니다.", list(snap.notes), kospi, kosdaq)
    detail = []
    for row in (kospi, kosdaq):
        if row is None:
            continue
        gap = "" if row.ma20 is None else f"{(row.close / row.ma20 - 1) * 100:+.1f}%"
        chg = "" if row.change_pct is None else f"{row.change_pct:+.2f}%"
        detail.append(f"{row.name} {row.close:,.2f} · 20일선 {'위' if row.above20 else '아래'}({gap}) · 당일 {chg}")
    drops = [r for r in (kospi, kosdaq) if r is not None and r.change_pct is not None
             and r.change_pct <= MARKET_DROP_HALT]
    if drops:
        names = ", ".join(f"{r.name} {r.change_pct:+.2f}%" for r in drops)
        return MarketSwitch(MARKET_HALT, f"지수 급락({names}) — 신규 매수 전면 중단", detail, kospi, kosdaq)
    below = [r.name for r in (kospi, kosdaq) if r is not None and r.above20 is False]
    if below:
        return MarketSwitch(MARKET_HALF, f"{'·'.join(below)} 20일선 아래 — 그 시장 종목은 수량 절반",
                            detail, kospi, kosdaq)
    if kospi is None or kosdaq is None:
        return MarketSwitch("판정 불가", "코스피·코스닥 중 한쪽 시세가 없어 20일선을 다 확인하지 못했습니다.",
                            detail, kospi, kosdaq)
    return MarketSwitch(MARKET_OK, "코스피·코스닥 모두 20일선 위 — 정상", detail, kospi, kosdaq)


# --------------------------------------------------------------------------
# 상장 시장(코스피/코스닥) — 수량 절반 판정에 쓴다
# --------------------------------------------------------------------------
NAVER_BASIC = "https://m.stock.naver.com/api/stock/{code}/basic"


def fetch_listing_market(code: str) -> str:
    """"KS"(코스피) | "KQ"(코스닥). 실패하면 코스피로 본다(대표주·ETF 대부분 코스피)."""
    key = f"board:{code}"
    hit = _cache_get(key, 86400)
    if hit is not None:
        return hit
    try:
        import requests
        resp = requests.get(NAVER_BASIC.format(code=code),
                            headers={"User-Agent": "Mozilla/5.0"}, timeout=6)
        payload = resp.json()
        board = str(((payload or {}).get("stockExchangeType") or {}).get("code") or "KS")
        board = "KQ" if board.upper() == "KQ" else "KS"
    except Exception:  # noqa: BLE001
        board = "KS"
    return _cache_put(key, board)


# --------------------------------------------------------------------------
# 관문 3 — 펀더멘털 (배제용, 점수 없음)
# --------------------------------------------------------------------------
@dataclass
class FundData:
    """배제 판정용 재무 — 2년 연속 영업적자 여부만 본다(점수 없음)."""
    per: Optional[float] = None
    op_annuals: List[Tuple[str, float]] = field(default_factory=list)   # [(연도, 영업이익)]
    market_warning: Optional[bool] = None    # True=관리종목, None=확인 불가
    source: str = ""
    note: str = ""

    @property
    def empty(self) -> bool:
        return self.per is None and not self.op_annuals


def _num(text: Any) -> Optional[float]:
    if text is None:
        return None
    digits = "".join(ch for ch in str(text) if ch.isdigit() or ch in ".-")
    try:
        return float(digits)
    except ValueError:
        return None


def fetch_fund_data(cand: Candidate) -> FundData:
    key = f"fund:{cand.symbol}"
    hit = _cache_get(key, FUND_TTL)
    if hit is not None:
        return hit
    if cand.kind == "index" or is_etf_name(cand.name):
        return _cache_put(key, FundData(note="ETF·지수는 개별 기업 재무제표 대상이 아닙니다"
                                            "(지수 ETF는 유상증자·CB·BW 공시 대상도 아닙니다)."))
    data = FundData(source="네이버 금융")
    info = fetch_naver_integration(cand.symbol)
    data.per = _num(info.get("per"))
    flag = " ".join(f"{k}={v}" for k, v in info.items() if "관리" in k or "관리" in str(v))
    if flag:
        data.market_warning = "관리종목" in flag
    try:
        fin = fetch_finance(cand.symbol)
        annuals = [p for p in fin.annuals if p.op_profit is not None][-2:]
        data.op_annuals = [(p.label, float(p.op_profit)) for p in annuals]
        if not data.op_annuals:
            data.note = "연간 영업이익 자료 없음"
    except Exception:  # noqa: BLE001
        data.note = "요약 재무 조회 실패"
    return _cache_put(key, data)


def _disclosures(cand: Candidate) -> Tuple[Optional[bool], str]:
    """최근 3개월 유상증자·CB·BW 공시 판정 — DART 먼저, 안 되면 네이버 금융.

    반환: (True 통과 / False 탈락 / None 보류, 사유). 사유에는 **어느 소스로 판정했는지**를 남긴다.
    DART가 예외·타임아웃·빈 응답이면 네이버 공시 목록으로 넘어가고, 둘 다 실패해야 보류다.
    판정은 관문 규칙 그대로 — 최근 90일 제목에 유상증자·CB·BW 키워드.
    결과는 **하루 단위로 캐시**(메모리 + data/disc-cache)해 다시 계산해도 같은 날은 다시 긁지 않는다.
    """
    day = now_kst().date().isoformat()
    key = f"disc:{cand.symbol}:{day}"
    hit = _cache_get(key, 24 * 3600)
    if hit is not None:
        return hit
    cached = _disc_cache_get(day, cand.symbol)
    if cached is not None:
        return _cache_put(key, cached)

    misses: List[str] = []
    # 1) DART — 접속되면 지금까지처럼 DART 공시로 판정한다(기존 경로 유지)
    if dart_available():
        try:
            rows = fetch_disclosures(cand.name, cand.symbol, pages=1, timeout=DART_TIMEOUT)
        except Exception:  # noqa: BLE001
            _mark_dart_down()
            misses.append("DART 접속 실패")
        else:
            if rows:
                _mark_dart_up()
                return _disc_save(key, day, cand.symbol, judge_disclosures(rows, "DART"))
            _mark_dart_down()          # 빈 응답 — 이 환경에서는 막힌 것과 같다
            misses.append("DART 응답 없음")
    else:
        misses.append("DART 접속 차단(최근 실패 기억)")

    # 2) 네이버 증권 공시 목록 — 실패하면 한 번만 더
    rows = None
    for attempt in (1, 2):
        try:
            rows = fetch_naver_disclosures(cand.symbol, months=NAVER_MONTHS)
        except Exception:  # noqa: BLE001
            rows = None
            if attempt == 1:
                time.sleep(NAVER_RETRY_GAP)
        else:
            break
    if rows is None:
        misses.append("네이버 공시 조회 실패")
        return _disc_save(key, day, cand.symbol, (None, " · ".join(misses)))
    if not rows:
        # 0건은 '공시가 깨끗하다'가 아니라 '그 코드로는 공시를 못 본다'이다(우선주 등).
        misses.append("네이버 공시 0건(우선주 코드는 공시가 없습니다)")
        return _disc_save(key, day, cand.symbol, (None, " · ".join(misses)))
    return _disc_save(key, day, cand.symbol, judge_disclosures(rows, "네이버"))


CB_MARKERS = ("유상증자", "주주배정", "제3자배정", "전환사채", "신주인수권", "신주인수권부사채",
              "교환사채")
# CB·BW는 짧은 영문이라 단어 경계로만 본다(KCB·CBSC 같은 다른 영문에 걸리지 않게)
_CB_BW_RE = re.compile(r"(?<![A-Za-z])(CB|BW)(?![A-Za-z])")
AMEND_MARKERS = ("정정", "철회")
# 종속회사·자회사 공시 — 본주 희석이 아니므로 탈락이 아니라 경고
SUBSIDIARY_MARKERS = ("종속회사", "자회사", "종속법인")
DISCLOSURE_DAYS = 90


def is_subsidiary_title(title: str) -> bool:
    return any(mark in (title or "") for mark in SUBSIDIARY_MARKERS)


def has_disclosure_marker(title: str) -> bool:
    """관문 3이 보는 키워드 — 유상증자·주주배정·제3자배정·전환사채·CB·BW·신주인수권."""
    return any(mark in title for mark in CB_MARKERS) or bool(_CB_BW_RE.search(title or ""))


# DART 상태 — 실패를 기억해 종목마다 타임아웃을 기다리지 않는다(10분 뒤 다시 시도)
_DART_STATE: Dict[str, float] = {"blocked_until": 0.0}


def dart_available() -> bool:
    return time.time() >= _DART_STATE["blocked_until"]


def _mark_dart_down(seconds: float = DART_COOLDOWN) -> None:
    _DART_STATE["blocked_until"] = time.time() + seconds


def _mark_dart_up() -> None:
    _DART_STATE["blocked_until"] = 0.0


def _disc_cache_path(day: str) -> Path:
    return DISC_CACHE_DIR / f"{day}.json"


def _disc_cache_get(day: str, symbol: str) -> Optional[Tuple[Optional[bool], str]]:
    """그날 이미 판정한 종목이면 사유까지 그대로 돌려준다(네트워크 없이)."""
    try:
        payload = json.loads(_disc_cache_path(day).read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        return None
    item = (payload.get("items") or {}).get(symbol)
    if not isinstance(item, dict) or "ok" not in item:
        return None
    return item.get("ok"), str(item.get("why") or "")


def _disc_save(key: str, day: str, symbol: str,
               answer: Tuple[Optional[bool], str]) -> Tuple[Optional[bool], str]:
    """메모리 + 하루 단위 파일 캐시에 남긴다."""
    try:
        DISC_CACHE_DIR.mkdir(parents=True, exist_ok=True)
        path = _disc_cache_path(day)
        payload: Dict[str, Any] = {"date": day, "items": {}}
        if path.exists():
            try:
                payload = json.loads(path.read_text(encoding="utf-8")) or payload
            except Exception:  # noqa: BLE001
                payload = {"date": day, "items": {}}
        payload.setdefault("items", {})[symbol] = {"ok": answer[0], "why": answer[1]}
        path.write_text(json.dumps(payload, ensure_ascii=False, indent=1), encoding="utf-8")
    except Exception:  # noqa: BLE001
        pass
    return _cache_put(key, answer)


def clear_disclosure_cache() -> None:
    """하루 캐시를 버린다 — 같은 날 다시 긁어야 할 때만 쓴다(평소엔 자동 캐시)."""
    _DART_STATE["blocked_until"] = 0.0
    try:
        for path in DISC_CACHE_DIR.glob("*.json"):
            path.unlink()
    except Exception:  # noqa: BLE001
        pass


def judge_disclosures(rows: Sequence[Disclosure], source: str) -> Tuple[bool, str]:
    """공시 목록 -> (탈락 여부, 사유). 최근 90일 제목에 유증·CB·BW가 있으면 탈락.

    **종속회사·자회사 공시는 탈락이 아니라 경고** — 내가 사는 주식이 희석되는 게 아니다
    (예: '유상증자결정(종속회사의 주요경영사항)'). 본사 공시가 하나라도 있으면 탈락.
    '정정'·'철회'가 붙은 제목도 보수적으로 포함하고 사유에 표시한다.
    """
    cutoff = now_kst().date() - timedelta(days=DISCLOSURE_DAYS)
    recent = [d for d in rows if d.day is not None and d.day >= cutoff]
    bad = [d for d in recent if has_disclosure_marker(d.title)]
    direct = [d for d in bad if not is_subsidiary_title(d.title)]
    sub = [d for d in bad if is_subsidiary_title(d.title)]
    if direct:
        first = direct[0]
        note = ""
        if any(mark in first.title for mark in AMEND_MARKERS):
            note += " · 정정·철회(보수적 포함)"
        if len(direct) > 1:
            note += f" · 같은 유형 {len(direct)}건"
        return False, f"{first.date_text} {first.title}{note} — {source}"
    if sub:
        first = sub[0]
        return True, (f"경고 — {first.date_text} {first.title} (종속회사 공시라 본주 희석 아님"
                      f" · 같은 유형 {len(sub)}건) — {source}")
    return True, f"{source} 공시 {len(recent)}건 확인 — 유증·CB·BW 없음"


def _disc_source_label(why: str) -> str:
    """공시를 못 봤을 때의 문구 — 어느 소스까지 시도했는지 적는다."""
    if "네이버" in why:
        return "공시(DART·네이버) 미확인" if "DART" in why else "공시(네이버) 미확인"
    return "DART 공시 미확인"


def fundamental_gate(cand: Candidate, fund: FundData,
                     disclosure: Optional[Tuple[Optional[bool], str]] = None) -> Tuple[Optional[bool], str, List[str]]:
    """관문 3 — (판정, 사유, 근거).

    True = 통과 · False = 탈락 · **None = 보류**(자료가 없어 통과로 볼 수 없다 → 후보에서 빠진다).

    보류로 두는 것: 공시(유상증자·CB·BW) 미확인 · 연간 영업이익 2개년 자료 없음(ETF 포함).
    보류로 두지 않는 것: 관리종목 미확인 — 네이버 통합정보에 그 필드가 없어 항상 미확인이라
    보류로 하면 전 종목이 영구 보류가 된다. 그래서 경고 문구만 붙인다.
    """
    detail: List[str] = []
    warn: List[str] = []
    if fund.market_warning is True:
        return False, "관리종목", detail + ["네이버 금융 통합정보에 관리종목 표시"]
    if fund.market_warning is None:
        warn.append("관리종목 여부 미확인(정보 없음)")

    # 2년 연속 영업적자 — 확정된 탈락은 보류보다 먼저 본다
    if len(fund.op_annuals) >= 2:
        (y0, v0), (y1, v1) = fund.op_annuals[-2], fund.op_annuals[-1]
        detail.append(f"영업이익 {y0} {v0:,.0f}원 → {y1} {v1:,.0f}원")
        if v0 < 0 and v1 < 0:
            return False, f"2년 연속 영업적자({y0} {v0:,.0f}원 · {y1} {v1:,.0f}원)", detail
        detail.append("2년 연속 적자 아님")
    else:
        detail.append(fund.note or "연간 영업이익 2개년 자료 없음")

    # 최근 3개월 유증·CB·BW 공시
    if disclosure is None:
        detail.append("공시(유상증자·CB·BW) — 확인하지 않음")
    else:
        ok, why = disclosure
        detail.append("공시: " + why)
        if ok is False:
            return False, f"유상증자·CB 공시 — {why}", detail

    pending: List[str] = []
    if len(fund.op_annuals) < 2:
        pending.append(fund.note or "연간 영업이익 2개년 자료 없음")
    if disclosure is None:
        pending.append("DART 공시(유증·CB·BW) 미확인")
    elif disclosure[0] is None:
        pending.append(f"{_disc_source_label(disclosure[1])} — {disclosure[1]}")
    if pending:
        reason = "보류(후보 아님) — " + " · ".join(pending)
        if warn:
            reason += " · ⚠ " + " · ".join(warn)
        return None, reason, detail + [f"⚠ {w}" for w in warn]

    reason = "통과 — 2년 연속 적자·유증/CB/BW 없음"
    if warn:
        reason += " · ⚠ " + " · ".join(warn)
    return True, reason, detail + [f"⚠ {w}" for w in warn]


# --------------------------------------------------------------------------
# 관문 4 — 기술적 방아쇠 (유일한 진입 사유)
# --------------------------------------------------------------------------
TRIGGER_LABEL = "20선 눌림"


@dataclass
class Trigger:
    ok: bool
    kind: str
    tech_rank: float
    reason: str
    detail: List[str] = field(default_factory=list)
    adx: Optional[float] = None
    adx_prev: Optional[float] = None


def ma20_up(row: StockRow) -> bool:
    """20일선 우상향 — KODEX 규칙(`strategy_kr_trend`)과 같이 **하루 전 대비**로 본다.

    `row.ma20_slope_pct`는 5일 전 대비라 규칙과 미세하게 다르므로 판정에 쓰지 않는다.
    """
    closes = [b.close for b in row.bars]
    if len(closes) < 21:
        return False
    now = sum(closes[-20:]) / 20.0
    prev = sum(closes[-21:-1]) / 20.0
    return now > prev


def trigger_analysis(row: StockRow) -> Trigger:
    """관문 4 — 사용자 KODEX 200 규칙(strategy_kr_trend.py)과 같은 세 조건, 셋 다.

    ① 20일선 우상향 ② 종가 > 20일선 ③ ADX 하락 후 상승 전환.
    여기가 유일한 진입 사유다. 20선 대비 -3%~+1%와 거래량 ≤ 20일 평균은 규칙에 없으므로
    판정에서 뺀다 — 화면에는 '참고(D안)'으로만 적고, 기술 순위 계산에만 쓴다.
    """
    closes = [b.close for b in row.bars]
    adx_line = adx(row.bars)
    i = len(closes) - 1
    a, a1 = adx_line[i], adx_line[i - 1]
    a2 = adx_line[i - 2] if i >= 2 else None
    ma_up = ma20_up(row)                    # ① 20일선 우상향(하루 전 대비, 규칙과 동일)
    above = row.close > row.ma20            # ② 종가 > 20일선
    turned = bool(a is not None and a1 is not None and a2 is not None
                  and a2 > a1 and a > a1)   # ③ 하락 뒤 상승 전환(KODEX 규칙과 같은 식)
    ok = ma_up and above and turned
    band_ok = GAP_MIN <= row.ma20_gap_pct <= GAP_MAX      # 참고(D안) — 판정에 쓰지 않음
    vol_ok = row.vol_today_ratio <= VOLUME_MAX_RATIO      # 참고(D안) — 판정에 쓰지 않음
    if a is not None and a1 is not None and a2 is not None:
        adx_text = (f"ADX {a2:.1f} → {a1:.1f} → {a:.1f} 하락 후 상승 전환 {'✅' if turned else '✗'}")
    else:
        adx_text = "ADX 값 없음 ✗(조건: 하락 뒤 상승)"
    detail = [
        f"20일선 방향 {'우상향' if ma_up else '하락'} {'✅' if ma_up else '✗'} — 조건: 우상향(하루 전 20선 대비)",
        f"종가 {row.close:,.0f} vs 20선 {row.ma20:,.0f} — {row.ma20_gap_pct:+.2f}% {'✅' if above else '✗'} — 조건: 종가 > 20선",
        adx_text,
        (f"참고(D안) — 20선 대비 {row.ma20_gap_pct:+.2f}% {'✅' if band_ok else '✗'} "
         f"(조건 {GAP_MIN:+.0f}%~{GAP_MAX:+.0f}%) · 당일 거래량 {row.vol_today_ratio:.2f}배 "
         f"{'✅' if vol_ok else '✗'} (조건 ≤ {VOLUME_MAX_RATIO:.1f}배 · 20일 평균 대비) — 판정에 쓰지 않음"),
    ]
    # 기술 순위(0~100) — 20선에 가까울수록·거래량이 말랐을수록·ADX 상승폭이 클수록·변동성이 낮을수록 위
    gap_pts = _lin(abs(row.ma20_gap_pct), 0.0, 3.0, 100, 40)
    vol_pts = _lin(row.vol_today_ratio, 0.4, 1.0, 100, 0)
    adx_rise = (a - a1) if (a is not None and a1 is not None) else 0.0
    adx_pts = _lin(adx_rise, 0.0, 2.0, 0, 100)
    sd_pts = _lin(row.vol_sd_pct, 1.0, 4.0, 100, 0)
    tech_rank = round(0.35 * gap_pts + 0.30 * vol_pts + 0.20 * adx_pts + 0.15 * sd_pts, 1)
    if ok:
        reason = f"{TRIGGER_LABEL} — 20선 우상향 · 종가>20선 · ADX 전환"
    else:
        missing = [name for name, good in (("20선 우상향", ma_up), ("종가>20선", above),
                                           ("ADX 전환", turned)) if not good]
        reason = "미충족 — " + "·".join(missing)
    return Trigger(ok, TRIGGER_LABEL, tech_rank, reason, detail, a, a1)


# --------------------------------------------------------------------------
# 관문 5 — 리스크 + 수량
# --------------------------------------------------------------------------
@dataclass
class Position:
    ok: bool
    entry: float
    stop: float
    target: float
    qty: int
    risk_amount: float
    reason: str
    detail: List[str] = field(default_factory=list)
    half: bool = False
    capped: bool = False

    @property
    def cost(self) -> float:
        return self.entry * self.qty

    @property
    def rr(self) -> Optional[float]:
        risk = self.entry - self.stop
        return (self.target - self.entry) / risk if risk > 0 else None


def size_position(row: StockRow, capital: float, half: bool = False) -> Position:
    """관문 5 — 허용손실 = 계좌 1%, 손절 = 20선 × 0.97, 수량 = 허용손실 ÷ (진입가-손절가)."""
    entry = row.close
    stop = row.ma20 * STOP_LINE_FACTOR
    budget = capital * RISK_PCT
    per_share = entry - stop
    detail = [
        f"허용손실 {budget:,.0f}원 = 계좌 {capital:,.0f}원 × {RISK_PCT * 100:.0f}%",
        f"손절 {stop:,.0f}원 = 20일선 {row.ma20:,.0f} × {STOP_LINE_FACTOR:.2f} "
        f"(진입가 대비 {(stop / entry - 1) * 100:+.2f}%)",
    ]
    if per_share <= 0:
        return Position(False, entry, stop, entry * (1 + TARGET_REF_PCT), 0, 0.0,
                        "손절가가 진입가보다 위 — 수량 계산 불가", detail, half)
    qty = int(budget // per_share)
    capped = False
    max_by_capital = int(capital // entry) if entry else 0
    if qty > max_by_capital:
        qty = max_by_capital
        capped = True
        detail.append(f"계좌 한도로 수량 축소 — {capital:,.0f}원으로 살 수 있는 최대 {qty}주")
    if half and qty >= 2:
        qty //= 2
        detail.append("수량 절반 적용(마켓 20일선 아래 또는 변동성 상위 20%)")
    if qty < 1:
        return Position(False, entry, stop, entry * (1 + TARGET_REF_PCT), 0, 0.0,
                        f"수량 0 — 1주 손절폭 {per_share:,.0f}원이 허용손실 {budget:,.0f}원보다 큼",
                        detail, half, capped)
    loss = qty * per_share
    target = entry * (1 + TARGET_REF_PCT)
    detail.append(f"수량 {qty}주 · 매입금액 {qty * entry:,.0f}원(계좌의 {qty * entry / capital * 100:.0f}%)")
    detail.append(f"참고 목표 {target:,.0f}원(+{TARGET_REF_PCT * 100:.0f}%) — 청산 규칙 아님, 청산은 20선 이탈")
    return Position(True, entry, stop, target, qty, loss, "수량 산출", detail, half, capped)


# --------------------------------------------------------------------------
# 한 종목의 관문 기록
# --------------------------------------------------------------------------
@dataclass
class GateResult:
    gate: int
    label: str
    passed: Optional[bool]      # True 통과 / False 탈락 / None 판정 불가
    reason: str
    pending: bool = False       # True = 자료 없음 → 보류(후보 아님, 통과도 탈락도 아님)


@dataclass
class Review:
    row: StockRow
    gates: List[GateResult]
    trigger: Optional[Trigger] = None
    position: Optional[Position] = None
    tech_rank: float = 0.0

    @property
    def cand(self) -> Candidate:
        return self.row.cand

    @property
    def failed(self) -> bool:
        return any(g.passed is False for g in self.gates)

    @property
    def pending_gates(self) -> List[GateResult]:
        return [g for g in self.gates if g.pending]

    @property
    def pending(self) -> bool:
        """자료가 없어 '보류'된 관문이 있는지 — 통과로 치지 않는다."""
        return bool(self.pending_gates)

    @property
    def status(self) -> str:
        """pass | pending | fail — 탈락이 있으면 탈락이 우선."""
        if self.failed:
            return "fail"
        return "pending" if self.pending else "pass"

    @property
    def passed(self) -> bool:
        return self.status == "pass"

    @property
    def failed_gate(self) -> Optional[int]:
        for gate in self.gates:
            if gate.passed is False:
                return gate.gate
        return None

    @property
    def first_fail(self) -> str:
        for gate in self.gates:
            if gate.passed is False:
                return f"관문 {gate.gate} {gate.label} — {gate.reason}"
        for gate in self.gates:
            if gate.pending:
                return f"🔶 보류 — 관문 {gate.gate} {gate.label} — {gate.reason}"
        return "통과"

    @property
    def pending_reason(self) -> str:
        """보류 사유 한 줄 — 무엇이 미확인인지."""
        return " · ".join(g.reason for g in self.pending_gates)

    def unknown_gates(self) -> List[str]:
        """보류는 아니지만 확인하지 못한 관문(마켓 판정 불가 등) — 통과 유지, 참고 표시."""
        return [f"관문 {g.gate} {g.label}" for g in self.gates if g.passed is None and not g.pending]


def evaluate(row: StockRow, market: MarketSwitch, fund: FundData,
             disclosure: Optional[Tuple[Optional[bool], str]], capital: float) -> Review:
    """관문 1~5를 순서대로 — 하나라도 걸리면 그 뒤는 계산하지 않는다.

    관문 3 '보류'는 관문 4까지 보고 나서 정한다. 기술 조건이 안 서면 그 종목은 어차피
    후보가 아니므로 '관문 4 탈락'으로 적고(진단에 쓸모), 기술까지 서는데 관문 3 자료가
    없을 때만 '보류(후보 아님)'로 남긴다.
    """
    gates: List[GateResult] = []
    m_ok: Optional[bool] = None if market.state == "판정 불가" else not market.halted
    gates.append(GateResult(1, "마켓 스위치", m_ok, market.reason))
    g2 = False if row.fails else True
    gates.append(GateResult(2, "스크리닝", g2, "통과" if g2 else " · ".join(row.fails)))
    if g2 is False:
        return Review(row, gates)

    g3, g3_reason, _ = fundamental_gate(row.cand, fund, disclosure)
    gates.append(GateResult(3, "펀더멘털(배제)", g3, g3_reason, pending=(g3 is None)))
    if g3 is False:
        return Review(row, gates)

    trigger = trigger_analysis(row)
    gates.append(GateResult(4, "기술적(20선 눌림)", trigger.ok, trigger.reason))
    if not trigger.ok or g3 is None:
        return Review(row, gates, trigger, tech_rank=trigger.tech_rank)

    half = market.half_for(row.board) or (row.vol_pct is not None and row.vol_pct >= VOL_HALF_PCT)
    position = size_position(row, capital, half)
    gates.append(GateResult(5, "리스크·수량", position.ok, position.reason))
    return Review(row, gates, trigger, position, trigger.tech_rank)


# --------------------------------------------------------------------------
# 발굴 하루치
# --------------------------------------------------------------------------
@dataclass
class Discovery:
    asof: str
    universe: int
    skipped: List[str]
    screened: int
    deepened: int
    market: MarketSnapshot
    switch: MarketSwitch
    reviews: List[Review] = field(default_factory=list)
    picks: List[Review] = field(default_factory=list)
    all_rows: List[StockRow] = field(default_factory=list)
    screened_rows: List[StockRow] = field(default_factory=list)
    funnel: Dict[str, int] = field(default_factory=dict)
    notes: List[str] = field(default_factory=list)
    saved_path: Optional[str] = None

    def failed(self, gate: int) -> List[Review]:
        return [r for r in self.reviews if r.failed_gate == gate]


def _load_bars(cand: Candidate) -> Tuple[Optional[List[Bar]], str]:
    try:
        bars = fetch_kr_daily(cand.symbol, count=BAR_COUNT)
    except Exception as exc:  # noqa: BLE001
        return None, f"{cand.name}: {exc.__class__.__name__}"
    if len(bars) < MIN_BARS:
        return None, f"{cand.name}: 일봉 {len(bars)}개"
    return bars, ""


def _sort_picks(picks: Iterable[Review]) -> List[Review]:
    """관문을 통과한 것만 — 기술 순위 하나로만 줄을 세운다."""
    return sorted(picks, key=lambda r: -r.tech_rank)


def discover(capital: float = CAPITAL_DEFAULT, save: bool = True) -> Discovery:
    """관문 1 → 2 → (상위 20) 3~5 → 최대 3종목."""
    cands = universe()
    notes: List[str] = []
    with ThreadPoolExecutor(max_workers=10) as pool:
        loaded = list(pool.map(_load_bars, cands))
    rows: List[StockRow] = []
    skipped: List[str] = []
    for cand, (bars, problem) in zip(cands, loaded):
        if bars is None:
            skipped.append(problem)
            continue
        rows.append(screen_metrics(cand, bars))
    if skipped:
        notes.append(f"{len(skipped)}종목 제외: " + ", ".join(skipped[:4]))

    values = [r.value20 for r in rows]
    sds = [r.vol_sd_pct for r in rows]
    for row in rows:
        row.value_pct = pct_rank(values, row.value20)
        row.vol_pct = pct_rank(sds, row.vol_sd_pct)
        row.screen_score = screening_score(row)
        row.fails = filter_reasons(row)

    snap = build_market()
    switch = market_switch(snap)
    screened = [r for r in rows if r.passes]
    screened.sort(key=lambda r: r.screen_score, reverse=True)
    deep_rows = screened[:DEEP_LIMIT]
    if deep_rows:
        with ThreadPoolExecutor(max_workers=8) as pool:
            boards = list(pool.map(lambda r: fetch_listing_market(r.cand.symbol), deep_rows))
        for row, board in zip(deep_rows, boards):
            row.board = board

    result = Discovery(now_kst().strftime("%Y-%m-%d %H:%M"), len(cands), skipped,
                       len(screened), len(deep_rows), snap, switch, notes=notes,
                       all_rows=rows, screened_rows=screened)

    if switch.halted:
        result.notes.append("관문 1에서 전면 중단 — 후보 0개, 관문 4~5는 돌리지 않았습니다.")
        result.funnel = {"gate2": len(rows) - len(screened), "gate3": 0, "gate4": 0, "gate5": 0,
                         "pending": 0, "pass": 0}
        # 전면 중단일에도 1차 통과 종목의 기록은 남긴다(성적표용)
        result.reviews = [Review(r, [GateResult(1, "마켓 스위치", False, switch.reason),
                                     GateResult(2, "스크리닝", bool(r.passes),
                                                "통과" if r.passes else " · ".join(r.fails))])
                          for r in deep_rows]
        if save:
            try:
                result.saved_path = save_day(result, capital)
            except Exception as exc:  # noqa: BLE001
                result.notes.append(f"기록 저장 실패({exc.__class__.__name__})")
        return result

    with ThreadPoolExecutor(max_workers=8) as pool:
        funds = list(pool.map(fetch_fund_data, [r.cand for r in deep_rows]))

    # 관문 4(기술)·관문 3의 재무 부분은 네트워크 없이 먼저 계산하고,
    # 공시(유증·CB)는 관문 2~4를 통과한 후보만 확인한다(공시 조회가 느려서).
    prelim: List[Tuple[StockRow, FundData, Tuple[Optional[bool], str, List[str]], Trigger]] = []
    for row, fund in zip(deep_rows, funds):
        g3 = fundamental_gate(row.cand, fund, None)
        trigger = trigger_analysis(row)
        prelim.append((row, fund, g3, trigger))

    disc_rows = [row for row, _, g3, trigger in prelim
                 if row.passes and g3[0] is not False and trigger.ok]
    disc_map: Dict[str, Tuple[Optional[bool], str]] = {}
    if disc_rows:
        with ThreadPoolExecutor(max_workers=6) as pool:
            answers = list(pool.map(_disclosures, [row.cand for row in disc_rows]))
        disc_map = {row.code: answer for row, answer in zip(disc_rows, answers)}

    reviews: List[Review] = []
    for row, fund, _, _ in prelim:
        disclosure = disc_map.get(row.code) if row in disc_rows else None
        reviews.append(evaluate(row, switch, fund, disclosure, capital))

    result.reviews = reviews
    result.picks = _sort_picks([r for r in reviews if r.passed])[:SHOW_LIMIT]
    pending_count = sum(1 for r in reviews if r.status == "pending")
    result.funnel = {
        "gate2": len(rows) - len(screened),
        "gate3": sum(1 for r in reviews if r.failed_gate == 3),
        "gate4": sum(1 for r in reviews if r.failed_gate == 4),
        "gate5": sum(1 for r in reviews if r.failed_gate == 5),
        "pending": pending_count,
        "pass": sum(1 for r in reviews if r.passed),
    }
    if not result.picks:
        tail = f" (보류 {pending_count}종목 — 자료 미확인이라 후보에서 뺐습니다)" if pending_count else ""
        result.notes.append("오늘은 관문을 모두 통과한 종목이 없습니다." + tail)
    if save:
        try:
            result.saved_path = save_day(result, capital)
        except Exception as exc:  # noqa: BLE001
            result.notes.append(f"기록 저장 실패({exc.__class__.__name__})")
    return result


# --------------------------------------------------------------------------
# 성적표 — 관문별 탈락 종목이 실제로 더 나빴는가
# --------------------------------------------------------------------------
def _review_record(r: Review) -> Dict[str, Any]:
    pos = r.position if r.position and r.position.ok else None
    return {
        "name": r.cand.name,
        "code": r.cand.symbol,
        "close": round(r.row.close, 2),
        "board": r.row.board,
        "value_today": round(r.row.value_today, 0),
        "result": r.status,
        "failed_gate": r.failed_gate,
        "failed_reason": r.first_fail,
        "pending_reason": r.pending_reason,
        "unknown": r.unknown_gates(),
        "gates": {f"gate{g.gate}": ("pass" if g.passed else ("unknown" if g.passed is None else "fail"))
                  for g in r.gates},
        "tech_rank": r.tech_rank,
        "entry": None if pos is None else round(pos.entry, 2),
        "stop": None if pos is None else round(pos.stop, 2),
        "target": None if pos is None else round(pos.target, 2),
        "qty": None if pos is None else pos.qty,
        "risk_amount": None if pos is None else round(pos.risk_amount, 0),
    }


def save_day(result: Discovery, capital: float = CAPITAL_DEFAULT) -> str:
    """data/dept-log/YYYY-MM-DD.json — 그날 실행과 종목별 관문 결과를 남긴다."""
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    day = now_kst().date().isoformat()
    path = LOG_DIR / f"{day}.json"
    payload: Dict[str, Any] = {"date": day, "runs": []}
    if path.exists():
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except Exception:  # noqa: BLE001
            payload = {"date": day, "runs": []}
    runs = payload.setdefault("runs", [])
    runs.append({
        "time": result.asof,
        "capital": capital,
        "universe": result.universe,
        "screened": result.screened,
        "deepened": result.deepened,
        "market": {
            "state": result.switch.state,
            "reason": result.switch.reason,
            "kospi": None if result.switch.kospi is None else round(result.switch.kospi.close, 2),
            "kosdaq": None if result.switch.kosdaq is None else round(result.switch.kosdaq.close, 2),
        },
        "funnel": result.funnel,
        "candidates": [_review_record(r) for r in result.reviews],
    })
    payload["runs"] = runs[-20:]
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=1), encoding="utf-8")
    try:
        return str(path.relative_to(Path(__file__).resolve().parent))
    except ValueError:
        return str(path)


def load_day(day: str) -> Dict[str, Any]:
    path = LOG_DIR / f"{day}.json"
    if not path.exists():
        return {"date": day, "runs": []}
    return json.loads(path.read_text(encoding="utf-8"))


def log_days(limit: int = 10) -> List[str]:
    """기록이 있는 날짜(최근 것부터)."""
    if not LOG_DIR.exists():
        return []
    days = sorted((p.stem for p in LOG_DIR.glob("*.json")), reverse=True)
    return days[:limit]


def forward_return(bars: Sequence[Bar], record_day: str, horizon: int = FORWARD_DAYS) -> Optional[float]:
    """기록일 종가 → 5거래일 뒤 종가 수익률(%). 봉이 모자라면 None(기록 중)."""
    if not bars:
        return None
    idx = next((i for i, b in enumerate(bars) if b.date.isoformat() >= record_day), None)
    if idx is None or idx + horizon >= len(bars):
        return None
    base = bars[idx].close
    if not base:
        return None
    return (bars[idx + horizon].close / base - 1.0) * 100.0


@dataclass
class PerfStats:
    """한 묶음의 성적 — 승률만 보지 않고 기대값까지 같이 낸다."""
    label: str
    n: int = 0
    win_rate: Optional[float] = None       # %
    avg_win: Optional[float] = None        # % (이익 거래만)
    avg_loss: Optional[float] = None       # % (손실 거래만, 음수)
    expectancy: Optional[float] = None     # % = 승률×평균이익 + (1-승률)×평균손실
    breakeven: Optional[float] = None      # 손익분기 승률 %

    @property
    def measured(self) -> bool:
        return self.n > 0

    @property
    def status(self) -> str:
        return "기록 중" if not self.measured else f"{self.n}건"


def perf_stats(label: str, values: Sequence[float]) -> PerfStats:
    values = [float(v) for v in values]
    if not values:
        return PerfStats(label)
    wins = [v for v in values if v > 0]
    losses = [v for v in values if v <= 0]
    win_rate = 100.0 * len(wins) / len(values)
    avg_win = round(_mean(wins), 2) if wins else None
    avg_loss = round(_mean(losses), 2) if losses else None
    expectancy = None
    if avg_win is not None or avg_loss is not None:
        expectancy = round((win_rate / 100.0) * (avg_win or 0.0)
                           + (1 - win_rate / 100.0) * (avg_loss or 0.0), 2)
    breakeven = None
    if avg_win and avg_loss:
        breakeven = round(100.0 * abs(avg_loss) / (abs(avg_loss) + avg_win), 1)
    return PerfStats(label, len(values), round(win_rate, 1), avg_win, avg_loss, expectancy, breakeven)


@dataclass
class GroupPerf:
    group: str
    closed: PerfStats
    holding: PerfStats
    total: PerfStats
    horizons: Dict[int, Optional[float]] = field(default_factory=dict)
    horizon_counts: Dict[int, int] = field(default_factory=dict)


GATE_GROUPS = (("통과", 0), ("보류", -1), ("관문 2 탈락", 2), ("관문 3 탈락", 3),
               ("관문 4 탈락", 4), ("관문 5 탈락", 5))


def simulate_trade(bars: Sequence[Bar], record_day: str) -> Optional[Tuple[str, float, int]]:
    """기록일 종가 진입 → 20선 이탈(또는 20선×0.97)에서 청산, 아니면 보유 중 평가손익.

    (상태, 수익률 %, 보유 거래일) — 기록일 뒤 봉이 없으면 None.
    """
    closes = [b.close for b in bars]
    idx = next((i for i, b in enumerate(bars) if b.date.isoformat() >= record_day), None)
    if idx is None or idx >= len(bars) - 1 or not closes[idx]:
        return None
    ma20 = sma(closes, 20)
    entry = closes[idx]
    stop = (ma20[idx] or entry) * STOP_LINE_FACTOR
    for i in range(idx + 1, len(bars)):
        line = ma20[i]
        if line is None or not line:
            continue
        if closes[i] < line or closes[i] <= stop:
            return "청산", (closes[i] / entry - 1.0) * 100.0, i - idx
    return "보유", (closes[-1] / entry - 1.0) * 100.0, len(bars) - 1 - idx


def scoreboard(days: Optional[Sequence[str]] = None) -> List[GroupPerf]:
    """관문 그룹별 성적 — 청산 완료/보유 중/합산을 나눠 승률·기대값을 낸다.

    탈락 종목도 '신호대로 매매했다고 가정'해 같은 기준으로 계산한다.
    """
    hit = _cache_get("scoreboard", CACHE_TTL)
    if hit is not None:
        return hit
    days = list(days) if days is not None else log_days(20)
    closed: Dict[str, List[float]] = {label: [] for label, _ in GATE_GROUPS}
    holding: Dict[str, List[float]] = {label: [] for label, _ in GATE_GROUPS}
    horizon_values: Dict[str, Dict[int, List[float]]] = {
        label: {h: [] for h in FORWARD_HORIZONS} for label, _ in GATE_GROUPS
    }
    seen: set[Tuple[str, str, str]] = set()
    for day in sorted(days):
        payload = load_day(day)
        for run in payload.get("runs", []):
            for cand in run.get("candidates", []):
                result = cand.get("result")
                if result == "pass":
                    label = "통과"
                elif result == "pending":
                    label = "보류"
                else:
                    gate = cand.get("failed_gate")
                    label = next((lab for lab, g in GATE_GROUPS if g == gate), "통과")
                key = (day, cand.get("code", ""), label)
                if label not in closed or key in seen:
                    continue
                seen.add(key)
                bars, _ = _load_bars(Candidate(cand.get("name", ""), cand.get("code", ""), "KR", ""))
                if bars is None:
                    continue
                trade = simulate_trade(bars, day)
                if trade is not None:
                    status, ret, _ = trade
                    (closed if status == "청산" else holding)[label].append(ret)
                for horizon in FORWARD_HORIZONS:
                    value = forward_return(bars, day, horizon)
                    if value is not None:
                        horizon_values[label][horizon].append(value)
    out: List[GroupPerf] = []
    for label, _ in GATE_GROUPS:
        out.append(GroupPerf(
            group=label,
            closed=perf_stats("청산 완료", closed[label]),
            holding=perf_stats("보유 중", holding[label]),
            total=perf_stats("합산", closed[label] + holding[label]),
            horizons={h: (round(_mean(v), 2) if v else None) for h, v in horizon_values[label].items()},
            horizon_counts={h: len(v) for h, v in horizon_values[label].items()},
        ))
    return _cache_put("scoreboard", out)


BENCHMARK_TEXT = (
    "사용자 ADX 규칙 실측: 40건 · 승률 42.5% · 평균이익 +15.3% · 평균손실 -3.7% · "
    "기대값 +4.4% · 손익분기 승률 19.5%"
)


def bot_check(cand: Candidate, row: StockRow, snap: MarketSnapshot) -> str:
    """국내 봇(KODEX 200 1종목·1슬롯)과 오늘 이 종목을 대조한 한 줄."""
    closes = [b.close for b in row.bars]
    adx_line = adx(row.bars)
    i = len(closes) - 1
    a, a1 = adx_line[i], adx_line[i - 1]
    a2 = adx_line[i - 2] if i >= 2 else None
    turn_up = bool(a is not None and a1 is not None and a2 is not None
                   and a2 > a1 and a > a1)   # 봇과 동일: 하락 뒤 상승 전환(ADX 레벨 조건 없음)
    conds = [("20선 우상향", ma20_up(row)),
             ("종가>20선", row.close > row.ma20),
             ("ADX 상향 꺾임", turn_up)]
    ok = all(v for _, v in conds)
    parts = " · ".join(f"{'✅' if v else '✗'} {label}" for label, v in conds)
    adx_text = f"ADX {a:.1f}(전일 {a1:.1f})" if a is not None and a1 is not None else "ADX 없음"
    head = "🤖 봇 매수 조건 충족" if ok else "🤖 봇 매수 조건 아님"
    tail = "" if cand.symbol == BOT_SYMBOL else " — 봇 실제 대상은 KODEX 200(069500) 1종목"
    return f"{head} — {parts} · {adx_text}{tail}"


# --------------------------------------------------------------------------
# 화면
# --------------------------------------------------------------------------
CSS = """
<style>
.dm-kpi { display: grid; grid-template-columns: repeat(4, 1fr); gap: .4rem; margin: .25rem 0 .6rem 0; }
.dm-kpi > div { background: linear-gradient(180deg, rgba(255,255,255,.06), rgba(255,255,255,.02));
  border: 1px solid rgba(255,255,255,.08); border-radius: 12px; padding: .45rem .5rem; }
.dm-kpi b { display: block; font-size: 1.02rem; color: #EDF4EF; font-variant-numeric: tabular-nums; }
.dm-kpi span { font-size: .64rem; color: #93A49C; }
.dm-gate-bar { display: flex; align-items: center; gap: .45rem; padding: .5rem .65rem;
  border-radius: 14px; border: 1px solid rgba(255,255,255,.1); margin: 0 0 .55rem 0;
  background: linear-gradient(180deg, rgba(255,255,255,.07), rgba(255,255,255,.02)); }
.dm-gate-bar b { font-size: .95rem; }
.dm-gate-bar small { margin-left: auto; color: #93A49C; font-size: .7rem; }
.dm-ok { border-color: rgba(52,211,153,.4); }
.dm-ok b { color: #34D399; }
.dm-half { border-color: rgba(255,191,77,.45); }
.dm-half b { color: #FFD166; }
.dm-halt { border-color: rgba(255,176,32,.55); background: rgba(255,176,32,.10); }
.dm-halt b { color: #FFB020; }
.dm-na { border-color: rgba(255,255,255,.15); }
.dm-na b { color: #93A49C; }
.dm-funnel { display: flex; flex-wrap: wrap; gap: .3rem; margin: 0 0 .7rem 0; }
.dm-chip { font-size: .7rem; padding: .18rem .5rem; border-radius: 999px; color: #C0D0C8;
  border: 1px solid rgba(255,255,255,.12); background: rgba(255,255,255,.04); }
.dm-chip b { color: #EDF4EF; }
.dm-chip.pass { border-color: rgba(52,211,153,.45); color: #9FF0D0; }
.dm-slot { border: 1px solid rgba(198,242,78,.35); background: rgba(198,242,78,.08);
  border-radius: 12px; padding: .45rem .6rem; font-size: .78rem; color: #DCFBA0; margin: 0 0 .7rem 0; }
.dm-table { width: 100%; border-collapse: collapse; font-size: .78rem; margin: .2rem 0 .5rem 0; }
.dm-table th { color: #93A49C; font-weight: 600; font-size: .68rem; text-align: right;
  padding: .28rem .3rem; border-bottom: 1px solid rgba(255,255,255,.1); }
.dm-table th:first-child, .dm-table td:first-child { text-align: left; }
.dm-table td { padding: .38rem .3rem; text-align: right; border-bottom: 1px solid rgba(255,255,255,.05);
  font-variant-numeric: tabular-nums; color: #DCE8E1; }
.dm-table td.name { font-weight: 700; color: #F4FAF6; }
.dm-table td small { display: block; color: #8E9E96; font-size: .62rem; font-weight: 400; }
.dm-gates { display: grid; gap: .25rem; margin: .4rem 0 .2rem 0; }
.dm-g { display: flex; gap: .4rem; align-items: baseline; font-size: .74rem; line-height: 1.45;
  padding: .3rem .45rem; border-radius: 9px; background: rgba(255,255,255,.035);
  border: 1px solid rgba(255,255,255,.06); }
.dm-g i { font-style: normal; font-size: .62rem; color: #93A49C; min-width: 3.1rem; }
.dm-g b { font-weight: 650; color: #DCE8E1; white-space: nowrap; }
.dm-g span { color: #A9BAB1; }
.dm-g.fail { border-color: rgba(255,79,163,.4); background: rgba(255,79,163,.07); }
.dm-g.fail b { color: #FF9AC4; }
.dm-g.pass b { color: #7FE9C0; }
.dm-g.unknown b, .dm-g.pending b { color: #C6F24E; }
.dm-g.pending { border-color: rgba(198,242,78,.35); background: rgba(198,242,78,.07); }
.dm-bot { margin: .35rem 0 0 0; font-size: .74rem; line-height: 1.5; color: #D8E4DC;
  padding: .4rem .5rem; border-radius: 10px; background: rgba(198,242,78,.06);
  border: 1px solid rgba(198,242,78,.2); }
.dm-disc { margin: .7rem 0 .2rem 0; font-size: .68rem; line-height: 1.5; color: #7F9089; }
.dm-note { font-size: .7rem; color: #8E9E96; margin: .1rem 0 .5rem 0; }
</style>
"""


def _md(html: str) -> None:
    st.markdown(clean_html(html), unsafe_allow_html=True)


def _esc(text: Any) -> str:
    return str(text).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def _switch_html(switch: MarketSwitch) -> str:
    css = {"정상": "dm-ok", "절반": "dm-half", "중단": "dm-halt"}.get(switch.state, "dm-na")
    icon = {"정상": "🟢", "절반": "🟡", "중단": "⛔"}.get(switch.state, "⚪")
    return (f'<div class="dm-gate-bar {css}"><b>{icon} 관문 1 마켓 스위치 — {_esc(switch.state)}</b>'
            f'<small>{_esc(switch.reason)}</small></div>')


def _gate_rows(review: Review) -> str:
    rows = []
    for gate in review.gates:
        if gate.pending:
            css, mark = "pending", "🔶"
        else:
            css = "pass" if gate.passed else ("unknown" if gate.passed is None else "fail")
            mark = "✅" if gate.passed else ("△" if gate.passed is None else "❌")
        rows.append(f'<div class="dm-g {css}"><i>관문 {gate.gate}</i><b>{mark} {_esc(gate.label)}</b>'
                    f'<span>{_esc(gate.reason)}</span></div>')
    return f'<div class="dm-gates">{"".join(rows)}</div>'


def _picks_table(picks: Sequence[Review], capital: float) -> str:
    head = ("<tr><th>종목</th><th>진입가</th><th>손절가</th><th>참고 목표</th>"
            "<th>수량</th><th>손실액</th><th>손익비</th></tr>")
    body = []
    for review in picks:
        pos = review.position
        if pos is None:
            continue
        body.append(
            f'<tr><td class="name">{_esc(review.cand.name)}'
            f'<small>{_esc(review.cand.symbol)} · {_esc(review.trigger.kind if review.trigger else "")}</small></td>'
            f'<td>{_fmt_price(pos.entry)}<small>{review.row.change_pct:+.2f}%</small></td>'
            f'<td>{_fmt_price(pos.stop)}<small>{(pos.stop / pos.entry - 1) * 100:+.1f}%</small></td>'
            f'<td>{_fmt_price(pos.target)}<small>+{TARGET_REF_PCT * 100:.0f}%</small></td>'
            f'<td>{pos.qty}주<small>{(pos.cost / capital * 100):.0f}% 자본</small></td>'
            f'<td>{pos.risk_amount:,.0f}원<small>자본 {RISK_PCT * 100:.0f}%</small></td>'
            f'<td>{pos.rr:.1f}<small>{"절반" if pos.half else ""}</small></td></tr>'
        )
    return f'<table class="dm-table">{head}{"".join(body)}</table>'


def _state_key(kind: str) -> str:
    return f"dm_{kind}"


def _discovery_for(refresh_token: int, capital: int) -> Discovery:
    state = st.session_state.get(_state_key("state"))
    if state and state.get("token") == refresh_token and state.get("capital") == capital:
        return state["result"]
    hit = _cache_get(f"discover:{capital}", CACHE_TTL)
    if hit is None:
        hit = discover(capital=capital)
        _cache_put(f"discover:{capital}", hit)
    st.session_state[_state_key("state")] = {"token": refresh_token, "capital": capital, "result": hit}
    return hit


def render_dept_meeting_tab(refresh_token: int = 0) -> None:
    """🏢 6부서 회의 탭 — 기본은 '앱이 고른 오늘의 후보', 두 번째 경로는 직접 검색."""
    _md(CSS)
    with st.expander("⚙️ 설정 · 사용법", expanded=False):
        col_a, col_b = st.columns(2)
        with col_a:
            capital = st.number_input("국내 자본 (원)", min_value=100_000, max_value=100_000_000,
                                      value=CAPITAL_DEFAULT, step=100_000, key="dm_capital",
                                      help="1회 허용 손실은 이 자본의 1%입니다. 기본은 한투 실험 자본 100만 원.")
        with col_b:
            st.number_input("지금 국내 보유 종목 수 (0~1)", min_value=0, max_value=SLOTS_KR, value=0,
                            step=1, key="dm_holdings",
                            help="국내 봇은 1슬롯입니다. 1이면 실제로는 새로 살 수 없습니다.")
        st.markdown(
            f"**앱이 먼저 고릅니다** — 국내 대표주 28 + 관심 ETF 10에서 관문 1~2를 통과한 상위 {DEEP_LIMIT}종목에 "
            "관문 3~5를 돌리고, 최대 3종목을 표로 보여 줍니다(20은 내부 계산 상한).\n\n"
            "**관문** — ① 마켓: 코스피·코스닥 각각 20일선 위면 정상, 그 시장이 아래면 수량 절반, "
            f"지수 당일 {MARKET_DROP_HALT:.0f}% 이하면 신규 전면 중단 ② 스크리닝: 일 거래대금 "
            f"{VALUE_MIN_WON / 1e8:.0f}억 이상 · 20일선 위 · 5일 +{SURGE_5D_MAX:.0f}% 이상 상승 제외 "
            "③ 펀더멘털(배제 전용, 점수 없음): 2년 연속 영업적자·관리종목·최근 3개월 유증/CB/BW → 탈락, "
            "공시 미확인·연간 영업이익 2개년 자료 없음 → 🔶 보류(후보 아님), 관리종목 미확인은 경고만 "
            f"④ 기술: KODEX 200 규칙 그대로 20일선 우상향 · 종가 > 20일선 · ADX 하락 후 상승 전환, 셋 다 "
            f"(20선 대비 {GAP_MIN:+.0f}%~{GAP_MAX:+.0f}%·거래량 ≤ 20일 평균은 규칙에 없어 참고(D안) 표시만) "
            f"⑤ 수량: 허용손실 계좌 {RISK_PCT * 100:.0f}% ÷ (진입가 - 손절가), 손절 = 20선 × {STOP_LINE_FACTOR:.2f}, "
            "변동성 상위 20%는 절반 ⑥ 표 출력(최대 3종목).\n\n"
            "**청산** — 20선 이탈 하나로 통일합니다. +15%는 참고 목표로만 적습니다(이익 거래 평균 +15.3%·29.6일, "
            "손실 -3.7%·8.3일 실측 기준).\n\n"
            "**운영 원칙** — 기준은 4주간 동결 / 탈락도 기록 / 신호대로 매매했다고 가정해 성적 계산. "
            "통과가 여럿이면 기술 순위(20선과의 거리·거래량·ADX 상승폭·변동성)로만 줄을 세웁니다.")
        if st.button("🔄 발굴 다시 계산", key="dm_recompute", width="stretch"):
            clear_cache()
            st.session_state.pop(_state_key("state"), None)
            st.rerun()

    capital = int(st.session_state.get("dm_capital", CAPITAL_DEFAULT))
    holdings = int(st.session_state.get("dm_holdings", 0))
    try:
        with st.spinner("관문 1~5로 오늘의 후보를 고르는 중…"):
            result = _discovery_for(refresh_token, capital)
    except Exception as exc:  # noqa: BLE001
        st.error(f"발굴 중 문제가 생겼습니다: {exc}")
        return

    _md(_switch_html(result.switch))
    trigger_pass = sum(1 for r in result.reviews
                       if any(g.gate == 4 and g.passed for g in r.gates))
    _md(
        '<div class="dm-kpi">'
        f'<div><b>{result.universe}</b><span>유니버스</span></div>'
        f'<div><b>{result.screened}</b><span>1차(관문2) 통과</span></div>'
        f'<div><b>{trigger_pass}</b><span>관문4 통과</span></div>'
        f'<div><b>{len(result.picks)}</b><span>표시 후보(최대 3)</span></div>'
        '</div>'
    )
    funnel = result.funnel
    _md(
        '<div class="dm-funnel">'
        f'<span class="dm-chip">관문2 탈락 <b>{funnel.get("gate2", 0)}</b></span>'
        f'<span class="dm-chip">관문3 탈락 <b>{funnel.get("gate3", 0)}</b></span>'
        f'<span class="dm-chip">관문4 탈락 <b>{funnel.get("gate4", 0)}</b></span>'
        f'<span class="dm-chip">관문5 탈락 <b>{funnel.get("gate5", 0)}</b></span>'
        f'<span class="dm-chip">🔶 보류 <b>{funnel.get("pending", 0)}</b></span>'
        f'<span class="dm-chip pass">통과 <b>{funnel.get("pass", 0)}</b></span>'
        '</div>'
    )
    if result.switch.halted:
        _md('<div class="dm-slot">⛔ 관문 1 전면 중단 — 오늘은 후보를 내지 않습니다. '
            '지수가 -3% 이상 빠진 날은 규칙상 신규 매수하지 않습니다.</div>')
    elif result.switch.detail:
        st.caption(" · ".join(result.switch.detail))
    if result.notes:
        st.caption(" · ".join(result.notes))

    # 🔶 보류 — 자료가 없어 통과로 보지 않고 후보에서 뺀 종목
    pending_reviews = [r for r in result.reviews if r.status == "pending"]
    if pending_reviews:
        pending_rows = "".join(
            f'<div class="dm-g pending"><i>보류</i><b>🔶 {_esc(r.cand.name)}</b>'
            f'<span>{_esc(r.pending_reason or "자료 미확인")}</span></div>'
            for r in pending_reviews)
        _md(f'<div class="dm-note">🔶 보류 {len(pending_reviews)}종목 — 자료가 없어 통과로 보지 않고 '
            '후보에서 뺐습니다(탈락 아님 · 후보 아님).</div>'
            + '<div class="dm-gates">' + pending_rows + '</div>')
    gate3_pending = sum(1 for r in result.reviews if any(g.gate == 3 and g.pending for g in r.gates))
    if gate3_pending > len(pending_reviews):
        st.caption(f"관문 3 자료 미확인 {gate3_pending}종목 — 그중 {len(pending_reviews)}종목은 "
                   "기술 조건까지 서서 보류로 빠졌고, 나머지는 관문 4에서 먼저 걸려 후보 대상이 아니었습니다.")

    _md(f'<div class="dm-slot">🎯 국내 슬롯 {SLOTS_KR} — 오늘 후보 중 실제로 새로 살 수 있는 건 '
        f'<b>{max(0, SLOTS_KR - holdings) if result.picks else 0}종목</b>'
        f'{"" if result.picks else "(통과 후보 없음)"}입니다. 봇은 KODEX 200 1종목만 매매합니다.</div>')
    if result.picks:
        _md(_picks_table(result.picks, capital))
        for idx, review in enumerate(result.picks):
            pos = review.position
            label = (f"{idx + 1}위 {review.cand.name} · 진입 {_fmt_price(pos.entry)} · "
                     f"손절 {_fmt_price(pos.stop)} · {pos.qty}주 · 손실 {pos.risk_amount:,.0f}원")
            with st.expander(label, expanded=(idx == 0)):
                _md(_gate_rows(review))
                with st.expander("📐 수량·리스크 계산 근거", expanded=False):
                    for line in (pos.detail if pos else []):
                        st.markdown(f"- {line}")
                    if review.trigger:
                        for line in review.trigger.detail:
                            st.markdown(f"- {line}")
                _md(f'<div class="dm-bot">{_esc(bot_check(review.cand, review.row, result.market))}</div>')
                if review.unknown_gates():
                    st.caption("확인 못 한 항목(참고): " + " · ".join(review.unknown_gates()))
    elif not result.switch.halted:
        st.info("오늘은 관문을 모두 통과한 종목이 없습니다. 관문별 탈락 사유는 아래 '전체 관문 결과'에서 볼 수 있습니다.")

    # 관문 4(방아쇠)에서만 걸린 종목 — 내일 무엇이 서면 신호인지 보여 준다(진입 후보 아님)
    waiting = sorted([r for r in result.reviews if r.failed_gate == 4],
                     key=lambda r: -(r.tech_rank or 0))[:3]
    if waiting and not result.picks:
        rows_html = []
        for review in waiting:
            need = [line for line in (review.trigger.detail if review.trigger else []) if "✗" in line]
            rows_html.append(
                f'<div class="dm-g"><i>기술 {review.tech_rank:.0f}</i><b>{_esc(review.cand.name)}</b>'
                f'<span>{_esc(" · ".join(need[:2]) or "방아쇠 미충족")}</span></div>')
        _md('<div class="dm-note">🕯 오늘 방아쇠가 서지 않은 종목 — 진입 후보가 아니라 "무엇이 서면 신호인지" 보는 용도입니다.</div>'
            + '<div class="dm-gates">' + "".join(rows_html) + '</div>')

    if result.reviews:
        with st.expander(f"더 보기 — 오늘 계산한 {len(result.reviews)}종목의 관문 결과", expanded=False):
            table = []
            for review in result.reviews:
                table.append({
                    "종목": review.cand.name,
                    "현재가": _fmt_price(review.row.close),
                    "등락": f"{review.row.change_pct:+.1f}%",
                    "기술순위": f"{review.tech_rank:.0f}" if review.trigger else "-",
                    "결과": ("✅ 통과" if review.status == "pass"
                          else ("🔶 보류" if review.status == "pending" else f"❌ {review.first_fail}")),
                })
            st.dataframe(table, hide_index=True, width="stretch")
            st.caption("20종목 상한은 내부 계산량이고, 표시는 최대 3종목입니다.")

    # ---- 성적표
    with st.expander("📊 성적표 — 관문별로 걸러낸 종목이 실제로 더 나빴는가", expanded=False):
        try:
            groups = scoreboard()
        except Exception as exc:  # noqa: BLE001
            st.caption(f"성적표를 계산하지 못했습니다({exc.__class__.__name__}).")
            groups = []

        def pct(value: Optional[float], signed: bool = True) -> str:
            if value is None:
                return "-"
            return f"{value:+.2f}%" if signed else f"{value:.1f}%"

        if groups:
            main = next((g for g in groups if g.group == "통과"), None)
            st.markdown("**신호(통과) 성적 — 청산 완료 / 보유 중 / 합산**")
            rows = []
            if main is not None:
                for label, stat in (("청산 완료", main.closed), ("보유 중", main.holding), ("합산", main.total)):
                    rows.append({
                        "구분": label, "표본": stat.status, "승률": pct(stat.win_rate, False),
                        "평균이익": pct(stat.avg_win), "평균손실": pct(stat.avg_loss),
                        "기대값": pct(stat.expectancy), "손익분기 승률": pct(stat.breakeven, False),
                    })
            if rows:
                st.dataframe(rows, hide_index=True, width="stretch")
            st.caption("기대값 = 승률×평균이익 − (1−승률)×평균손실. 4주 시점에는 이기는 거래(평균 29.6일)가 "
                       "아직 보유 중이라 청산분만 보면 실제보다 나쁩니다.")

            st.markdown("**관문별 합산 — 걸러낸 종목이 실제로 더 나빴는가**")
            gate_rows = []
            for group in groups:
                stat = group.total
                gate_rows.append({
                    "그룹": group.group, "표본": stat.status, "승률": pct(stat.win_rate, False),
                    "평균이익": pct(stat.avg_win), "평균손실": pct(stat.avg_loss),
                    "기대값": pct(stat.expectancy), "손익분기 승률": pct(stat.breakeven, False),
                })
            st.dataframe(gate_rows, hide_index=True, width="stretch")

            st.markdown("**1·3·5·10·20거래일 뒤 평균 수익률(합산)**")
            horizon_rows = []
            for group in groups:
                line = {"그룹": group.group}
                for horizon in FORWARD_HORIZONS:
                    value = group.horizons.get(horizon)
                    line[f"{horizon}일"] = pct(value) if value is not None else "-"
                horizon_rows.append(line)
            st.dataframe(horizon_rows, hide_index=True, width="stretch")

        days = log_days(20)
        if not any(g.total.measured for g in groups):
            st.info(f"기록 중 — 기록 {len(days)}일. 이 규칙은 이기는 거래가 평균 29.6일 걸려 "
                    "4주(20거래일)가 지나야 청산분이 쌓입니다.")
        st.caption(f"최근 기록: {', '.join(days[:3]) or '없음'} · 벤치마크 — {BENCHMARK_TEXT}")
        st.caption("4주는 중간 점검, 최종 판단은 3개월 · 기준은 4주 동결입니다.")

    # ---- 두 번째 경로: 직접 검색
    with st.expander("🔎 직접 검색 — 티커·종목명으로 관문 돌리기", expanded=False):
        st.text_input("종목명 또는 티커", key="dm_query", placeholder="예: 삼성전자, 005930, KODEX 200")
        if st.button("관문 돌리기", key="dm_go", type="primary", width="stretch"):
            st.session_state["dm_direct"] = (st.session_state.get("dm_query") or "").strip()
        direct = st.session_state.get("dm_direct") or ""
        if direct:
            try:
                with st.spinner(f"'{direct}' 관문 확인 중…"):
                    review = review_one(direct, result, capital)
            except (DataError, ValueError) as exc:
                st.error(str(exc))
            except Exception as exc:  # noqa: BLE001
                st.error(f"관문을 돌리지 못했습니다: {exc}")
            else:
                _md(_gate_rows(review))
                pos = review.position
                if review.passed and pos is not None:
                    _md(_picks_table([review], capital))
                _md(f'<div class="dm-bot">{_esc(bot_check(review.cand, review.row, result.market))}</div>')
                if review.status == "pending":
                    st.caption("🔶 보류 — 후보 아님: " + review.pending_reason)
                if review.unknown_gates():
                    st.caption("확인 못 한 항목(참고): " + " · ".join(review.unknown_gates()))

    _md('<div class="dm-note">🇺🇸 미국은 2단계입니다 — 미국은 SOXL 무한매수 봇 별도 운용 중입니다.</div>')
    _md('<div class="dm-note">🧷 운영 원칙 — 기준 4주간 동결 / 탈락도 기록 / 신호 가정 매매. '
        '봇 연결은 이번 범위 밖입니다(스위치 OFF 상태).</div>')
    _md(f'<div class="dm-disc">⚠️ {_esc(DISCLAIMER)}</div>')


def review_one(query: str, discovery: Optional[Discovery] = None,
               capital: float = CAPITAL_DEFAULT) -> Review:
    """직접 검색 종목 하나에 관문 1~5를 그대로 돌린다."""
    stock = get_stock(query, with_news=False)
    cand = Candidate(stock.name, stock.symbol, stock.market, stock.kind, "stock")
    row = screen_metrics(cand, stock.bars)
    if discovery is not None and discovery.screened_rows:
        prev = next((r for r in discovery.screened_rows
                     if r.code == stock.symbol or r.name == stock.name), None)
        if prev is not None:
            row.value_pct = prev.value_pct
    row.screen_score = screening_score(row)
    row.fails = filter_reasons(row)
    row.board = fetch_listing_market(cand.symbol)
    if discovery is not None and discovery.all_rows and cand.market == "KR":
        row.vol_pct = pct_rank([r.vol_sd_pct for r in discovery.all_rows], row.vol_sd_pct)
    fund = fetch_fund_data(cand)
    switch = discovery.switch if discovery is not None else market_switch(build_market())
    disclosure = _disclosures(cand) if row.passes else None
    return evaluate(row, switch, fund, disclosure, capital)
