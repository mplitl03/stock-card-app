"""🗺️ 시장 지도 — 지수 현황 · 섹터/주도주 히트맵 · RS(상대강도) 지도.

앤트위키(ant.wiki)의 '산업·테마 히트맵'·'산업 RS 지도'처럼, 지수 위주로 보는 사람이
"오늘 어느 섹터가 지수를 이끌고 있는지"를 한 화면에서 보도록 만든 모듈이다.
잡주 백화점이 아니라 ① 주요 지수 ② 11개(미국)·9개(한국) 섹터 대표 ETF/평균
③ 각 섹터의 대표주·주도주로만 구성한다.

  섹션 A  주요 지수 현황  — S&P500·나스닥100·다우·러셀2000·반도체 / 코스피·코스피200·코스닥
  섹션 B  히트맵          — Plotly treemap. 크기=압축 시총 가중치, 색=등락률
  섹션 C  RS 지도         — X=20거래일 초과수익(%p), Y=60거래일 초과수익(%p) 버블
  섹션 D  주도 섹터 요약  — 기준지수 대비 초과성과 상위 섹터와 그 대표주

이 모듈은 Streamlit에 의존하지 않는다(테스트·미리보기 스크립트에서 그대로 쓴다).
일봉은 data_fetcher의 네이버 / Yahoo 조회를 재사용하고, 실패한 종목은 지도에서 빼고
경고로 남긴다(전체를 실패로 만들지 않는다).

CLI 점검:  python market_map.py            # 미국·한국 수집 요약
          python market_map.py kr         # 한국만
"""

from __future__ import annotations

import math
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from datetime import date
from typing import Dict, List, Optional, Sequence, Tuple

import plotly.graph_objects as go

from data_fetcher import (
    Bar,
    DataError,
    fetch_index_daily,
    fetch_kr_daily,
    fetch_yahoo_daily,
)

# --------------------------------------------------------------------------
# 시장·지표 기준
# --------------------------------------------------------------------------
MARKET_US = "us"
MARKET_KR = "kr"

MARKET_LABELS: Dict[str, str] = {
    MARKET_US: "🇺🇸 미국 (지수·섹터·주도주)",
    MARKET_KR: "🇰🇷 한국 (지수·섹터·주도주)",
}

METRIC_TODAY = "today"
METRIC_1M = "1m"
METRIC_3M = "3m"

METRIC_LABELS: Dict[str, str] = {
    METRIC_TODAY: "오늘 등락률",
    METRIC_1M: "최근 1개월",
    METRIC_3M: "최근 3개월",
}

# 등락률 색 범례 상한(%). 이보다 큰 값은 같은 색으로 잘라 극단값이 색을 다 먹지 않게 한다.
# 상한은 '값의 85분위'와 CAP 중 작은 쪽을 써서, 크게 오른 날에도 칸마다 색이 갈리게 한다.
METRIC_CAP: Dict[str, float] = {METRIC_TODAY: 8.0, METRIC_1M: 20.0, METRIC_3M: 40.0}
METRIC_MIN_CAP: Dict[str, float] = {METRIC_TODAY: 1.5, METRIC_1M: 4.0, METRIC_3M: 8.0}
HEAT_FONT = 10.5            # 히트맵 글자 크기(px, CSS 기준)
SECTOR_FONT_BOLD = True

HEAT_SCALE: List[list] = [
    [0.00, "#14306B"],   # 깊은 남색 (크게 하락)
    [0.18, "#2456A8"],
    [0.36, "#3C5C8C"],
    [0.50, "#2C323E"],   # 0% 근처 중립 다크그레이
    [0.64, "#8A5B3C"],
    [0.82, "#D2543F"],
    [1.00, "#E8402F"],   # 빨강 (크게 상승)
]

DEFAULT_WORKERS = 10

# --------------------------------------------------------------------------
# 지수
# --------------------------------------------------------------------------
@dataclass(frozen=True)
class IndexDef:
    """지수 한 개(스트립 카드)."""

    name: str
    label: str        # 카드에 쓰는 짧은 이름
    symbol: str       # Yahoo 심볼(국내는 ^KS11 / ^KS200 / ^KQ11)
    note: str = ""    # 카드 아래 작은 글씨


_INDEX_US: Tuple[IndexDef, ...] = (
    IndexDef("S&P 500", "S&P500", "^GSPC", "대형주 500"),
    IndexDef("나스닥 100", "나스닥100", "^NDX", "기술 대형주"),
    IndexDef("다우존스 30", "다우", "^DJI", "우량 30"),
    IndexDef("러셀 2000", "러셀2000", "^RUT", "중소형"),
    IndexDef("필라델피아 반도체", "반도체", "^SOX", "SOX"),
)

_INDEX_KR: Tuple[IndexDef, ...] = (
    IndexDef("코스피", "코스피", "^KS11", "전 종목"),
    IndexDef("코스피 200", "코스피200", "^KS200", "대형주 200"),
    IndexDef("코스닥", "코스닥", "^KQ11", "중소·성장"),
)

BENCHMARK: Dict[str, Tuple[str, str]] = {
    # market -> (기준지수 이름, Yahoo 심볼)
    MARKET_US: ("S&P 500", "^GSPC"),
    MARKET_KR: ("코스피", "^KS11"),
}

# --------------------------------------------------------------------------
# 종목 풀 — 섹터별 대표주·주도주
#
# weight: 시총을 조 단위(한국) / 10억 달러 단위(미국)로 옮긴 고정 가중치.
#         히트맵 칸 크기의 '비율'에만 쓰고, 값 자체를 화면에 쓰지는 않는다.
# label : 히트맵 칸에 넣는 짧은 이름(작은 칸에서도 읽히도록).
# --------------------------------------------------------------------------
@dataclass(frozen=True)
class StockDef:
    name: str
    label: str
    symbol: str       # 국내 6자리 코드 / 해외 Yahoo 티커
    weight: float


@dataclass(frozen=True)
class SectorDef:
    name: str                       # 화면 섹터 이름
    short: str                      # RS 지도 버블에 쓰는 짧은 이름
    members: Tuple[StockDef, ...]
    etf: str = ""                   # 대표 ETF(있으면 섹터 등락을 ETF로 계산)
    etf_name: str = ""

    @property
    def weight(self) -> float:
        return sum(m.weight for m in self.members)


_SECTORS_US: Tuple[SectorDef, ...] = (
    SectorDef(
        "기술·반도체", "기술",
        (
            StockDef("NVIDIA", "NVIDIA", "NVDA", 4200),
            StockDef("Microsoft", "MSFT", "MSFT", 3600),
            StockDef("Apple", "Apple", "AAPL", 3400),
            StockDef("Broadcom", "AVGO", "AVGO", 1200),
            StockDef("TSMC", "TSMC", "TSM", 900),
            StockDef("Oracle", "Oracle", "ORCL", 600),
        ),
        etf="XLK", etf_name="기술 XLK",
    ),
    SectorDef(
        "커뮤니케이션", "커뮤",
        (
            StockDef("Alphabet", "GOOGL", "GOOGL", 2400),
            StockDef("Meta", "META", "META", 1600),
            StockDef("Netflix", "NFLX", "NFLX", 480),
        ),
        etf="XLC", etf_name="커뮤 XLC",
    ),
    SectorDef(
        "경기소비재", "경기소비",
        (
            StockDef("Amazon", "AMZN", "AMZN", 2300),
            StockDef("Tesla", "TSLA", "TSLA", 1100),
            StockDef("Costco", "COST", "COST", 420),
            StockDef("Home Depot", "HD", "HD", 400),
        ),
        etf="XLY", etf_name="경기소비 XLY",
    ),
    SectorDef(
        "금융", "금융",
        (
            StockDef("Berkshire B", "BRK-B", "BRK-B", 1050),
            StockDef("JPMorgan", "JPM", "JPM", 800),
            StockDef("Visa", "V", "V", 620),
            StockDef("Mastercard", "MA", "MA", 500),
        ),
        etf="XLF", etf_name="금융 XLF",
    ),
    SectorDef(
        "헬스케어", "헬스",
        (
            StockDef("Eli Lilly", "LLY", "LLY", 800),
            StockDef("Johnson & Johnson", "JNJ", "JNJ", 420),
            StockDef("UnitedHealth", "UNH", "UNH", 330),
        ),
        etf="XLV", etf_name="헬스 XLV",
    ),
    SectorDef(
        "산업재", "산업재",
        (
            StockDef("GE Aerospace", "GE", "GE", 280),
            StockDef("Caterpillar", "CAT", "CAT", 200),
            StockDef("Honeywell", "HON", "HON", 150),
        ),
        etf="XLI", etf_name="산업재 XLI",
    ),
    SectorDef(
        "에너지", "에너지",
        (
            StockDef("ExxonMobil", "XOM", "XOM", 470),
            StockDef("Chevron", "CVX", "CVX", 280),
        ),
        etf="XLE", etf_name="에너지 XLE",
    ),
    SectorDef(
        "필수소비재", "필수소비",
        (
            StockDef("Walmart", "WMT", "WMT", 780),
            StockDef("Procter & Gamble", "PG", "PG", 400),
            StockDef("Coca-Cola", "KO", "KO", 310),
        ),
        etf="XLP", etf_name="필수소비 XLP",
    ),
    SectorDef(
        "유틸리티", "유틸",
        (
            StockDef("NextEra", "NEE", "NEE", 160),
            StockDef("Southern", "SO", "SO", 100),
        ),
        etf="XLU", etf_name="유틸 XLU",
    ),
    SectorDef(
        "소재", "소재",
        (
            StockDef("Linde", "LIN", "LIN", 210),
            StockDef("Freeport", "FCX", "FCX", 70),
        ),
        etf="XLB", etf_name="소재 XLB",
    ),
    SectorDef(
        "부동산", "부동산",
        (
            StockDef("Prologis", "PLD", "PLD", 120),
            StockDef("American Tower", "AMT", "AMT", 95),
        ),
        etf="XLRE", etf_name="부동산 XLRE",
    ),
)

_SECTORS_KR: Tuple[SectorDef, ...] = (
    SectorDef(
        "반도체", "반도체",
        (
            StockDef("삼성전자", "삼성전자", "005930", 460),
            StockDef("SK하이닉스", "SK하이닉스", "000660", 300),
            StockDef("한미반도체", "한미반도체", "042700", 12),
            StockDef("리노공업", "리노공업", "058470", 4),
        ),
    ),
    SectorDef(
        "2차전지·소재", "2차전지",
        (
            StockDef("LG에너지솔루션", "LG엔솔", "373220", 80),
            StockDef("삼성SDI", "삼성SDI", "006400", 25),
            StockDef("POSCO홀딩스", "POSCO홀딩", "005490", 22),
            StockDef("에코프로비엠", "에코프로BM", "247540", 16),
        ),
    ),
    SectorDef(
        "자동차·모빌리티", "자동차",
        (
            StockDef("현대차", "현대차", "005380", 45),
            StockDef("기아", "기아", "000270", 35),
            StockDef("현대모비스", "현대모비스", "012330", 20),
        ),
    ),
    SectorDef(
        "조선·방산·기계", "조선·방산",
        (
            StockDef("HD현대중공업", "HD현중", "329180", 25),
            StockDef("한화에어로스페이스", "한화에어로", "012450", 20),
            StockDef("두산에너빌리티", "두산에너빌", "034020", 18),
            StockDef("삼성중공업", "삼성중공업", "010140", 10),
        ),
    ),
    SectorDef(
        "금융·지주", "금융",
        (
            StockDef("KB금융", "KB금융", "105560", 32),
            StockDef("삼성물산", "삼성물산", "028260", 26),
            StockDef("신한지주", "신한지주", "055550", 22),
            StockDef("하나금융지주", "하나금융", "086790", 18),
        ),
    ),
    SectorDef(
        "바이오", "바이오",
        (
            StockDef("삼성바이오로직스", "삼성바이오", "207940", 60),
            StockDef("셀트리온", "셀트리온", "068270", 35),
            StockDef("알테오젠", "알테오젠", "196170", 12),
        ),
    ),
    SectorDef(
        "전력·에너지", "전력·에너지",
        (
            StockDef("한국전력", "한전", "015760", 15),
            StockDef("LS ELECTRIC", "LS일렉", "010120", 8),
            StockDef("HD현대일렉트릭", "HD일렉", "267260", 8),
        ),
    ),
    SectorDef(
        "인터넷·SW", "인터넷",
        (
            StockDef("NAVER", "NAVER", "035420", 28),
            StockDef("카카오", "카카오", "035720", 18),
            StockDef("삼성SDS", "삼성SDS", "018260", 12),
        ),
    ),
    SectorDef(
        "화학", "화학",
        (
            StockDef("LG화학", "LG화학", "051910", 22),
            StockDef("한화솔루션", "한화솔루션", "009830", 6),
            StockDef("롯데케미칼", "롯데케미칼", "011170", 4),
        ),
    ),
)

SECTORS: Dict[str, Tuple[SectorDef, ...]] = {MARKET_US: _SECTORS_US, MARKET_KR: _SECTORS_KR}
INDICES: Dict[str, Tuple[IndexDef, ...]] = {MARKET_US: _INDEX_US, MARKET_KR: _INDEX_KR}

MARKET_NOTE: Dict[str, str] = {
    MARKET_US: "섹터 등락은 대표 ETF(XLK·XLC…), 칸 크기는 시총을 압축한 고정 가중치입니다.",
    MARKET_KR: "국내는 섹터 대표 ETF 대신 구성 종목 평균을 쓰고, 칸 크기는 시총을 압축한 고정 가중치입니다.",
}


def market_labels() -> Dict[str, str]:
    return dict(MARKET_LABELS)


def metric_labels() -> Dict[str, str]:
    return dict(METRIC_LABELS)


def sectors_of(market: str) -> Tuple[SectorDef, ...]:
    return SECTORS.get(market, SECTORS[MARKET_US])


def stock_count(market: str) -> int:
    return sum(len(s.members) for s in sectors_of(market))


# --------------------------------------------------------------------------
# 지표 계산
# --------------------------------------------------------------------------
class MarketMapError(Exception):
    """지도를 그릴 만큼 데이터를 얻지 못했을 때."""


def _pct(new: float, base: float) -> float:
    return (new / base - 1.0) * 100.0 if base else 0.0


def _returns(bars: Sequence[Bar]) -> Tuple[float, float, float]:
    """(오늘 등락률, 20거래일 수익률, 60거래일 수익률). 일봉이 짧으면 그만큼 0."""
    closes = [b.close for b in bars]
    change = _pct(closes[-1], closes[-2]) if len(closes) >= 2 else 0.0
    ret20 = _pct(closes[-1], closes[-21]) if len(closes) >= 21 else 0.0
    ret60 = _pct(closes[-1], closes[-61]) if len(closes) >= 61 else 0.0
    return change, ret20, ret60


def metric_value(change: float, ret20: float, ret60: float, metric: str) -> float:
    if metric == METRIC_1M:
        return ret20
    if metric == METRIC_3M:
        return ret60
    return change


def _fmt_pct(value: float, digits: int = 1) -> str:
    return f"{value:+.{digits}f}%"


# --------------------------------------------------------------------------
# 데이터 묶음
# --------------------------------------------------------------------------
@dataclass
class Quote:
    """지도에 올리는 종목(또는 ETF) 한 개."""

    name: str
    label: str
    code: str
    market: str
    sector: str
    weight: float
    kind: str = "stock"            # "stock" | "etf"
    close: float = 0.0
    change_pct: float = 0.0
    ret20: float = 0.0
    ret60: float = 0.0
    asof: Optional[date] = None
    error: str = ""

    @property
    def ok(self) -> bool:
        return not self.error and self.asof is not None

    def value(self, metric: str) -> float:
        return metric_value(self.change_pct, self.ret20, self.ret60, metric)

    @property
    def price_text(self) -> str:
        if not self.ok:
            return "-"
        if self.kind == "etf":
            return f"${self.close:,.2f}"
        if self.market == MARKET_KR:
            return f"{self.close:,.0f}원"
        return f"${self.close:,.2f}"


@dataclass
class IndexStat:
    """지수 스트립 카드 한 장."""

    name: str
    label: str
    symbol: str
    note: str = ""
    close: float = 0.0
    change_pct: float = 0.0
    ret20: float = 0.0
    ret60: float = 0.0
    ma20_gap: float = 0.0
    asof: Optional[date] = None
    error: str = ""

    @property
    def ok(self) -> bool:
        return not self.error and self.asof is not None

    @property
    def trend(self) -> Tuple[str, str]:
        """(배지 문구, css class). 20일선 위치 + 20일 흐름으로 한 단어 판정."""
        if not self.ok:
            return ("-", "flat")
        if self.ma20_gap >= 0.7 and self.ret20 > 0:
            return ("상승 추세", "up")
        if self.ma20_gap >= 0.0 and self.ret20 > 0:
            return ("반등", "up")
        if self.ma20_gap <= -1.0:
            return ("조정", "down")
        if self.ret20 < 0:
            return ("약세", "down")
        return ("횡보", "flat")

    @property
    def price_text(self) -> str:
        return f"{self.close:,.2f}" if self.ok else "-"

    @property
    def change_text(self) -> str:
        return _fmt_pct(self.change_pct, 2) if self.ok else "-"


@dataclass
class SectorStat:
    """섹터 한 개 — 히트맵 묶음/RS 버블/요약 카드의 단위."""

    name: str
    short: str
    etf: str
    basis: str                     # 화면에 쓰는 계산 근거("ETF XLK" / "구성 4종목 평균")
    weight: float                  # 시총 가중치 합(압축 전)
    members: List[Quote] = field(default_factory=list)
    change_pct: float = 0.0
    ret20: float = 0.0
    ret60: float = 0.0
    rel20: float = 0.0             # 기준지수 대비 20거래일 초과수익(%p)
    rel60: float = 0.0             # 기준지수 대비 60거래일 초과수익(%p)

    @property
    def ok(self) -> bool:
        return bool(self.members)

    def value(self, metric: str) -> float:
        return metric_value(self.change_pct, self.ret20, self.ret60, metric)

    @property
    def leaders(self) -> List[Quote]:
        """섹터 안에서 오늘 가장 강한 순서."""
        return sorted([q for q in self.members if q.ok], key=lambda q: -q.change_pct)

    @property
    def score(self) -> float:
        """주도력 점수 — 단기(40%)+중기(60%) 초과수익. 정렬용."""
        return self.rel20 * 0.4 + self.rel60 * 0.6

    @property
    def quadrant(self) -> str:
        """RS 사분면 키: leader|rising|rebound|weak."""
        if self.rel20 >= 0 and self.rel60 >= 0:
            return "leader"
        if self.rel20 < 0 and self.rel60 >= 0:
            return "rising"
        if self.rel20 >= 0 and self.rel60 < 0:
            return "rebound"
        return "weak"


@dataclass
class MarketSnapshot:
    """한 시장의 지도 데이터 묶음."""

    market: str
    label: str
    benchmark_name: str
    benchmark_symbol: str
    benchmark_change: float = 0.0
    benchmark_ret20: float = 0.0
    benchmark_ret60: float = 0.0
    asof: Optional[date] = None
    indices: List[IndexStat] = field(default_factory=list)
    sectors: List[SectorStat] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)
    elapsed: float = 0.0
    source: str = "네이버 금융 · Yahoo Finance"

    @property
    def quotes(self) -> List[Quote]:
        return [q for s in self.sectors for q in s.members]

    @property
    def ok_count(self) -> int:
        return sum(1 for q in self.quotes if q.ok)

    @property
    def failed(self) -> List[Quote]:
        return [q for q in self.quotes if not q.ok]

    def leaders(self, top_n: int = 4) -> List[SectorStat]:
        """기준지수 대비 초과성과가 큰 섹터부터(자료가 있는 섹터만)."""
        ok = [s for s in self.sectors if s.ok]
        return sorted(ok, key=lambda s: -s.score)[:top_n]

    def top_quotes(self, limit: int = 6) -> List[Quote]:
        """오늘 등락률 상위 종목(요약 카드 보조용)."""
        return sorted([q for q in self.quotes if q.ok], key=lambda q: -q.change_pct)[:limit]


# --------------------------------------------------------------------------
# 조회
# --------------------------------------------------------------------------
def _fetch_bars(symbol: str, market: str, kind: str = "stock") -> List[Bar]:
    """종목/ETF/지수 일봉. 실패하면 DataError."""
    if kind == "index":
        bars, _source = fetch_index_daily(symbol, "1y", 200)
        return bars
    if market == MARKET_KR:
        bars = fetch_kr_daily(symbol, count=140)
        if len(bars) >= 61:
            return bars
        for suffix in (".KS", ".KQ"):
            try:
                bars = fetch_yahoo_daily(symbol + suffix, "1y")
            except Exception:  # noqa: BLE001
                continue
            if len(bars) >= 61:
                return bars
        raise DataError(f"일봉 {len(bars)}개로는 3개월 수익률을 낼 수 없습니다.")
    bars = fetch_yahoo_daily(symbol, "1y")
    if len(bars) < 61:
        raise DataError(f"일봉 {len(bars)}개로는 3개월 수익률을 낼 수 없습니다.")
    return bars


def _quote_from(defn: StockDef, sector: str, market: str, kind: str = "stock") -> Quote:
    quote = Quote(name=defn.name, label=defn.label, code=defn.symbol, market=market,
                  sector=sector, weight=defn.weight, kind=kind)
    try:
        bars = _fetch_bars(defn.symbol, market, kind)
    except (DataError, Exception) as exc:  # noqa: BLE001 — 한 종목 실패는 지도에서만 뺀다
        quote.error = f"{exc.__class__.__name__}: {exc}" if not isinstance(exc, DataError) else str(exc)
        return quote
    if not bars:
        quote.error = "일봉이 없습니다."
        return quote
    quote.close = float(bars[-1].close)
    quote.change_pct, quote.ret20, quote.ret60 = _returns(bars)
    quote.asof = bars[-1].date
    return quote


def _index_from(defn: IndexDef) -> IndexStat:
    stat = IndexStat(name=defn.name, label=defn.label, symbol=defn.symbol, note=defn.note)
    try:
        bars = _fetch_bars(defn.symbol, MARKET_US, kind="index")
    except Exception as exc:  # noqa: BLE001
        stat.error = str(exc) or exc.__class__.__name__
        return stat
    if not bars:
        stat.error = "일봉이 없습니다."
        return stat
    closes = [b.close for b in bars]
    stat.close = float(closes[-1])
    stat.change_pct, stat.ret20, stat.ret60 = _returns(bars)
    if len(closes) >= 20:
        ma20 = sum(closes[-20:]) / 20.0
        stat.ma20_gap = _pct(stat.close, ma20)
    stat.asof = bars[-1].date
    return stat


def _etf_quote(sector: SectorDef, market: str) -> Optional[Quote]:
    """대표 ETF가 정의돼 있으면 ETF 자체 등락을 섹터 값으로 쓴다(미국)."""
    if not sector.etf:
        return None
    defn = StockDef(sector.etf_name or sector.etf, sector.etf, sector.etf, 0.0)
    quote = _quote_from(defn, sector.name, market, kind="etf")
    return quote if quote.ok else None


def collect_market(market: str = MARKET_US, workers: int = DEFAULT_WORKERS) -> MarketSnapshot:
    """한 시장의 지수·섹터·주도주를 병렬로 모아 MarketSnapshot을 만든다.

    한 종목이 실패해도 전체는 계속하고, 실패는 warnings로 남긴다.
    어느 섹터도 값이 없으면 MarketMapError.
    """
    started = time.time()
    market = market if market in SECTORS else MARKET_US
    bench_name, bench_symbol = BENCHMARK[market]
    snap = MarketSnapshot(market=market, label=MARKET_LABELS[market],
                          benchmark_name=bench_name, benchmark_symbol=bench_symbol)

    sectors = sectors_of(market)
    jobs: List[tuple] = []
    for sec in sectors:
        for defn in sec.members:
            jobs.append(("stock", sec, defn))
        if sec.etf and market == MARKET_US:
            jobs.append(("etf", sec, None))

    results: Dict[tuple, Quote] = {}
    with ThreadPoolExecutor(max_workers=max(1, min(workers, len(jobs) + len(INDICES[market])))) as ex:
        stock_futures = {}
        for kind, sec, defn in jobs:
            if kind == "etf":
                stock_futures[ex.submit(_etf_quote, sec, market)] = (kind, sec, None)
            else:
                stock_futures[ex.submit(_quote_from, defn, sec.name, market, "stock")] = (
                    kind, sec, defn)
        index_futures = {ex.submit(_index_from, d): d for d in INDICES[market]}
        bench_future = ex.submit(_index_from, IndexDef(bench_name, bench_name, bench_symbol))

        for future, key in stock_futures.items():
            kind, sec, defn = key
            try:
                value = future.result()
            except Exception as exc:  # noqa: BLE001
                value = None
                snap.warnings.append(f"{sec.name} 조회 실패: {exc.__class__.__name__}")
            if value is not None:
                results[(sec.name, kind, value.code)] = value
        for future, defn in index_futures.items():
            try:
                snap.indices.append(future.result())
            except Exception as exc:  # noqa: BLE001
                stat = IndexStat(name=defn.name, label=defn.label, symbol=defn.symbol,
                                 note=defn.note, error=str(exc))
                snap.indices.append(stat)
        try:
            bench = bench_future.result()
            snap.benchmark_change, snap.benchmark_ret20, snap.benchmark_ret60 = (
                bench.change_pct, bench.ret20, bench.ret60)
            snap.asof = bench.asof
        except Exception as exc:  # noqa: BLE001
            snap.warnings.append(f"기준지수({bench_name}) 조회 실패: {exc.__class__.__name__}")

    snap.indices.sort(key=lambda s: [d.symbol for d in INDICES[market]].index(s.symbol))

    # 섹터 묶음
    for sec in sectors:
        stat = SectorStat(
            name=sec.name, short=sec.short, etf=sec.etf,
            basis=(sec.etf_name or sec.etf) if (sec.etf and market == MARKET_US)
                  else f"구성 {len(sec.members)}종목 평균",
            weight=sec.weight,
        )
        stat.members = [results[(sec.name, "stock", d.symbol)]
                        for d in sec.members if (sec.name, "stock", d.symbol) in results]
        etf_quote = results.get((sec.name, "etf", sec.etf)) if sec.etf else None
        ok_members = [q for q in stat.members if q.ok]
        if not ok_members:
            snap.warnings.append(f"{sec.name}: 값이 있는 종목이 없어 지도에서 뺐습니다.")
            continue
        avg_change = sum(q.change_pct for q in ok_members) / len(ok_members)
        avg_20 = sum(q.ret20 for q in ok_members) / len(ok_members)
        avg_60 = sum(q.ret60 for q in ok_members) / len(ok_members)
        if etf_quote is not None:
            stat.change_pct, stat.ret20, stat.ret60 = (
                etf_quote.change_pct, etf_quote.ret20, etf_quote.ret60)
            stat.basis = f"ETF {sec.etf} {_fmt_pct(etf_quote.change_pct)}"
        else:
            stat.change_pct, stat.ret20, stat.ret60 = avg_change, avg_20, avg_60
        stat.rel20 = stat.ret20 - snap.benchmark_ret20
        stat.rel60 = stat.ret60 - snap.benchmark_ret60
        snap.sectors.append(stat)

    if not snap.sectors:
        raise MarketMapError("지수·섹터 데이터를 하나도 받지 못했습니다. 잠시 뒤 다시 시도해 주세요.")
    if snap.asof is None:
        dates = [q.asof for q in snap.quotes if q.asof]
        snap.asof = max(dates) if dates else None
    failed = snap.failed
    if failed:
        snap.warnings.insert(0, f"{len(failed)}종목을 지도에서 뺐습니다: "
                                + ", ".join(q.name for q in failed[:5])
                                + ("…" if len(failed) > 5 else ""))
    snap.elapsed = time.time() - started
    return snap


# --------------------------------------------------------------------------
# 섹션 A — 지수 스트립
# --------------------------------------------------------------------------
def index_rows(snap: MarketSnapshot) -> List[Dict[str, str]]:
    """지수 카드에 바로 넣을 수 있는 문자열 묶음(화면·테스트 공용)."""
    rows = []
    for stat in snap.indices:
        trend, trend_key = stat.trend
        rows.append({
            "label": stat.label,
            "price": stat.price_text,
            "change": stat.change_text,
            "change_key": "up" if stat.change_pct > 0 else ("down" if stat.change_pct < 0 else "flat"),
            "trend": trend,
            "trend_key": trend_key,
            "note": stat.note,
            "ret20": _fmt_pct(stat.ret20) if stat.ok else "-",
        })
    return rows


# --------------------------------------------------------------------------
# 섹션 B — 히트맵
# --------------------------------------------------------------------------
def _squash(weight: float) -> float:
    """시총 가중치를 압축한다(칸이 너무 작아져 이름이 사라지는 것을 막는다).

    지수·주도주 위주로 보는 지도라 가장 큰 칸과 가장 작은 칸의 차이를 7배 안으로
    좁힌다. 비율은 고정 상수라서 날마다 칸 배치가 흔들리지 않는다.
    """
    return max(weight, 1.0) ** 0.42


def _color_range(values: Sequence[float], metric: str) -> float:
    """색 범례의 반지름(±%). 85분위로 잡아 극단값 하나가 색을 독차지하지 않게 한다."""
    cap = METRIC_CAP.get(metric, 8.0)
    floor = METRIC_MIN_CAP.get(metric, 1.5)
    ordered = sorted((abs(v) for v in values), reverse=True)
    if ordered:
        idx = max(0, min(len(ordered) - 1, int(len(ordered) * 0.15)))
        peak = ordered[idx]
    else:
        peak = floor
    return max(floor, min(peak, cap))


def _has_hangul(text: str) -> bool:
    return any("가" <= ch <= "힣" for ch in text)


def _text_px(text: str, font: float = HEAT_FONT) -> float:
    """글자 폭 어림치(px). 한글은 글자당 font, 라틴·숫자는 그 0.62배로 본다."""
    total = 0.0
    for ch in text:
        if "가" <= ch <= "힣":
            total += font
        elif ch == " ":
            total += font * 0.32
        else:
            total += font * 0.62
    return total


def _split_label(label: str) -> str:
    """두 줄로 나눌 자리를 고른다 — 한글/라틴 경계를 우선하고, 되도록 가운데 가까이."""
    n = len(label)
    mid = n / 2.0
    best_i, best_score = None, -1e9
    for i in range(2, n - 1):
        head, tail = label[:i], label[i:]
        boundary = _has_hangul(head) != _has_hangul(tail)
        score = (3.0 if boundary else 0.0)
        if boundary and _has_hangul(head[-1]):
            score += 1.0
        if head.isascii() and not tail.isascii():
            score += 1.0                      # POSCO / 홀딩 처럼 라틴 뒤에 한글
        if head[-1].isascii() and tail[0].isascii() and head[-1].isalnum() and tail[0].isalnum():
            score -= 2.0                      # 라틴 단어를 중간에서 자르지 않는다
        if _has_hangul(head) and not any(ch.isascii() and ch.isalnum() for ch in head):
            score += 0.6                      # 앞줄이 한글로만 이루어짐
        if 2 <= len(head) <= 6 and 2 <= len(tail) <= 6:
            score += 0.5
        score -= abs(i - mid) * 0.35
        if score > best_score:
            best_i, best_score = i, score
    cut = best_i or max(2, min(n - 2, round(mid)))
    return f"{label[:cut]}<br>{label[cut:]}"


def _fit_tile_text(label: str, value_text: str, area: float) -> Tuple[str, str]:
    """칸 넓이 추정치로 (이름, 등락률) 글자를 정한다. 작은 칸은 글자를 비운다.

    트리맵 칸은 가로로 길기도 하고 세로로 길기도 해서, 넓이의 제곱근에 0.68을 곱한
    값을 '가늘게 놓였을 때의 폭'으로 본다. 글자가 칸 밖으로 나가는 것보다 비우는 편이 낫다.
    """
    if area < 1500:
        return ("", "")
    width = math.sqrt(max(area, 1.0))
    narrow = width * 0.68          # 가늘게 놓였을 때를 가정한 폭
    tall = width * 1.35
    if _text_px(label) <= narrow - 6:
        name = label
    elif _has_hangul(label) and area >= 2600 and _text_px(label) <= (narrow - 6) * 2.1:
        name = _split_label(label)
    else:
        return ("", "")
    lines = 2 if "<br>" in name else 1
    need_h = lines * HEAT_FONT * 1.5 + HEAT_FONT * 1.7
    show_value = (area >= 2600 and tall >= need_h and _text_px(value_text) <= narrow - 4)
    return (name, value_text if show_value else "")


def _srgb(hex_color: str) -> Tuple[float, float, float]:
    h = hex_color.lstrip("#")
    return tuple(int(h[i:i + 2], 16) / 255.0 for i in (0, 2, 4))  # type: ignore[return-value]


def scale_color(value: float, bound: float,
                scale: Sequence[Sequence] = HEAT_SCALE) -> str:
    """값(-bound~+bound)을 색 스케일의 색으로 바꾼다(색 범례와 같은 보간)."""
    t = 0.5 if not bound else 0.5 + 0.5 * (value / bound)
    t = min(1.0, max(0.0, t))
    for idx in range(len(scale) - 1):
        left, right = scale[idx], scale[idx + 1]
        if left[0] <= t <= right[0]:
            span = (right[0] - left[0]) or 1.0
            k = (t - left[0]) / span
            a, b = _srgb(left[1]), _srgb(right[1])
            r, g, bl = (a[i] + (b[i] - a[i]) * k for i in range(3))
            return f"#{int(round(r * 255)):02X}{int(round(g * 255)):02X}{int(round(bl * 255)):02X}"
    return scale[-1][1]


def _colorbar_trace(bound: float, metric: str) -> go.Scatter:
    """히트맵과 같은 색 범례를 그리기 위한 보이지 않는 점(색 범례 전용)."""
    return go.Scatter(
        x=[None], y=[None], mode="markers",
        marker=dict(
            color=[0.0], colorscale=HEAT_SCALE, cmin=-bound, cmax=bound, cmid=0.0,
            showscale=True, size=0.1, opacity=0.0,
            colorbar=dict(
                orientation="h", thickness=7, len=0.62,
                x=0.5, xanchor="center", y=-0.015, yanchor="top",
                outlinewidth=0, tickfont=dict(size=9, color="#8A94A6"),
                tickvals=[-bound, 0, bound],
                ticktext=[f"-{bound:.1f}%", "0%", f"+{bound:.1f}%"],
                title=dict(text=METRIC_LABELS.get(metric, ""), side="top",
                           font=dict(size=9, color="#6E7787")),
            ),
        ),
        hoverinfo="skip", showlegend=False,
    )


def _heat_hover(name: str, sector: str, q: Optional[Quote], value: float, metric: str) -> str:
    lines = [f"<b>{name}</b>", sector]
    if q is None:
        lines.append(f"{METRIC_LABELS.get(metric, '')} {_fmt_pct(value)}")
        return "<br>".join(lines)
    lines.append(f"{METRIC_LABELS.get(metric, '')} <b>{_fmt_pct(value)}</b>")
    lines.append(f"오늘 {_fmt_pct(q.change_pct)} · 1개월 {_fmt_pct(q.ret20)} · 3개월 {_fmt_pct(q.ret60)}")
    lines.append(q.price_text)
    return "<br>".join(lines)


def build_heatmap_figure(snap: MarketSnapshot, metric: str = METRIC_TODAY,
                         width: Optional[int] = None, height: int = 560,
                         background: str = "rgba(0,0,0,0)",
                         assume_width: Optional[int] = None) -> go.Figure:
    """섹터 > 종목 2단 트리맵. 크기=압축 시총, 색=지표 등락률(중립=다크그레이).

    assume_width: 글자가 칸에 들어가는지 판단할 때 쓰는 화면 폭(모바일 390 기준).
                  Streamlit처럼 폭을 모를 때 라벨을 칸 밖으로 내보내지 않으려고 쓴다.
    """
    metric = metric if metric in METRIC_LABELS else METRIC_TODAY
    values = [q.value(metric) for q in snap.quotes if q.ok] or [0.0]
    bound = _color_range(values, metric)
    root_fill = background if background.startswith("#") else "#0A0E15"
    view_w = assume_width or width or 390
    plot_area = max(1.0, view_w * (height - 40) * 0.84)
    total_size = sum(_squash(q.weight) for q in snap.quotes if q.ok) or 1.0

    labels: List[str] = []
    parents: List[str] = []
    ids: List[str] = []
    sizes: List[float] = []
    colors: List[float] = []
    hover: List[str] = []
    texts: List[str] = []

    for sec in snap.sectors:
        members = [q for q in sec.members if q.ok]
        if not members:
            continue
        sec_id = f"sec:{sec.name}"
        sec_value = sec.value(metric)
        sec_size = sum(_squash(q.weight) for q in members)
        labels.append(f"<b>{sec.name}</b>" if SECTOR_FONT_BOLD else sec.name)
        parents.append("")
        ids.append(sec_id)
        sizes.append(sec_size)
        colors.append(sec_value)
        texts.append(_fmt_pct(sec_value))
        hover.append(_heat_hover(sec.name, sec.basis, None, sec_value, metric))
        for q in members:
            value = q.value(metric)
            size = _squash(q.weight)
            area = plot_area * (size / total_size)
            name, pct = _fit_tile_text(q.label, _fmt_pct(value), area)
            labels.append(name)
            parents.append(sec_id)
            ids.append(f"q:{sec.name}:{q.code}")
            sizes.append(size)
            colors.append(value)
            texts.append(pct)
            hover.append(_heat_hover(q.name, sec.name, q, value, metric))

    fig = go.Figure(go.Treemap(
        labels=labels,
        parents=parents,
        ids=ids,
        values=sizes,
        branchvalues="total",
        text=texts,
        textinfo="label+text",
        hovertext=hover,
        hoverinfo="text",
        marker=dict(
            colors=[scale_color(v, bound) for v in colors],
            line=dict(width=1.6, color=root_fill),
        ),
        textfont=dict(size=HEAT_FONT, color="#F6F9FE"),
        tiling=dict(pad=0),
        pathbar=dict(visible=False),
        root=dict(color=root_fill),
        sort=False,
        textposition="middle center",
        hovertemplate="%{hovertext}<extra></extra>",
    ))
    # 색 범례는 보이지 않는 점으로 그리고, 트리맵 잘쌍은 투명하게 맞춘다
    fig.add_trace(_colorbar_trace(bound, metric))
    fig.update_layout(
        margin=dict(l=0, r=0, t=4, b=34),
        paper_bgcolor=background,
        plot_bgcolor=background,
        font=dict(family="-apple-system, 'Noto Sans KR', 'Malgun Gothic', sans-serif",
                  color="#DCE2EC"),
        width=width,
        height=height,
        hoverlabel=dict(bgcolor="#1B2230", bordercolor="#2A3242",
                        font=dict(size=11, color="#E6ECF5")),
    )
    fig.update_xaxes(visible=False)
    fig.update_yaxes(visible=False)
    return fig


# --------------------------------------------------------------------------
# 섹션 C — RS 지도
# --------------------------------------------------------------------------
QUADRANTS: List[Dict[str, str]] = [
    {"key": "leader", "label": "🔥 주도", "desc": "현재 시장 주도", "x": 1, "y": 1,
     "color": "#E8504B", "fill": "rgba(232, 80, 75, 0.07)"},
    {"key": "rising", "label": "🌱 부상", "desc": "모멘텀 전환 후보", "x": 0, "y": 1,
     "color": "#E5B84B", "fill": "rgba(229, 184, 75, 0.07)"},
    {"key": "rebound", "label": "🔄 단기 반등", "desc": "단기 반등", "x": 1, "y": 0,
     "color": "#4A8FE7", "fill": "rgba(74, 143, 231, 0.07)"},
    {"key": "weak", "label": "❄️ 약세", "desc": "약세", "x": 0, "y": 0,
     "color": "#6E7787", "fill": "rgba(110, 119, 135, 0.06)"},
]
QUADRANT_BY_KEY: Dict[str, Dict[str, str]] = {q["key"]: q for q in QUADRANTS}


def _axis_bounds(values: Sequence[float], pad_ratio: float = 0.30, minimum: float = 2.0) -> Tuple[float, float]:
    """0선이 가운데 오도록 좌우 대칭 축 범위를 만든다."""
    peak = max((abs(v) for v in values), default=minimum)
    span = max(minimum, peak * (1.0 + pad_ratio))
    return -span, span


def _label_clusters(group: Sequence[SectorStat], span_x: float, span_y: float,
                    near_x: float = 0.13, near_y: float = 0.13) -> List[List[int]]:
    """좌표가 거의 겹치는 섞터끼리 묶는다(이름표를 같이 배치하려고)."""
    parent = list(range(len(group)))

    def find(i: int) -> int:
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    for i, a in enumerate(group):
        for j in range(i + 1, len(group)):
            b = group[j]
            if abs(a.rel20 - b.rel20) < span_x * near_x and abs(a.rel60 - b.rel60) < span_y * near_y:
                parent[find(i)] = find(j)
    clusters: Dict[int, List[int]] = {}
    for i in range(len(group)):
        clusters.setdefault(find(i), []).append(i)
    return list(clusters.values())


def _add_bubble_labels(fig: go.Figure, group: Sequence[SectorStat], sizes: Dict[str, float],
                       x_lo: float, x_hi: float, y_lo: float, y_hi: float) -> None:
    """버블 이름표를 버블 바로 밖에 붙인다.

    좌표가 거의 겹치는 섞터 묶음은 '가장 아래 버블은 아래에, 가장 위 버블은 위에'
    이름표를 달아 서로 가리지 않게 한다(가장자리에 닿으면 반대로).
    """
    span_x = max(x_hi - x_lo, 1e-6)
    span_y = max(y_hi - y_lo, 1e-6)
    for cluster in _label_clusters(group, span_x, span_y):
        ordered = sorted(cluster, key=lambda i: group[i].rel60)
        for rank, idx in enumerate(ordered):
            sector = group[idx]
            radius = sizes[sector.name] / 2.0
            if len(ordered) == 1:
                above = sector.rel60 < y_hi - span_y * 0.14
                gap = radius + 7
            elif rank == 0:
                above, gap = False, radius + 7
            elif rank == len(ordered) - 1:
                above, gap = True, radius + 7
            else:
                above = rank % 2 == 1
                gap = radius + 7 + 13 * (rank // 2)
            if above and sector.rel60 > y_hi - span_y * 0.22:
                above = False
            elif not above and sector.rel60 < y_lo + span_y * 0.22:
                above = True
            fig.add_annotation(
                x=sector.rel20, y=sector.rel60, text=sector.short, showarrow=False,
                xanchor="center", yanchor="bottom" if above else "top",
                yshift=math.ceil(gap) if above else -math.ceil(gap),
                font=dict(size=10, color="#E6ECF5"),
            )


def build_rs_map_figure(snap: MarketSnapshot, width: Optional[int] = None,
                        height: int = 470, background: str = "rgba(0,0,0,0)") -> go.Figure:
    """X=20거래일 초과수익, Y=60거래일 초과수익. 버블 크기=섹터 시총 가중치."""
    sectors = [s for s in snap.sectors if s.ok]
    if not sectors:
        raise MarketMapError("RS 지도를 그릴 섹터가 없습니다.")

    x_lo, x_hi = _axis_bounds([s.rel20 for s in sectors])
    y_lo, y_hi = _axis_bounds([s.rel60 for s in sectors])

    weights = {s.name: math.sqrt(max(s.weight, 1.0)) for s in sectors}
    w_min, w_max = min(weights.values()), max(weights.values())
    if w_max > w_min:
        sizes = {s.name: 14 + (weights[s.name] - w_min) / (w_max - w_min) * 18
                 for s in sectors}
    else:
        sizes = {s.name: 22 for s in sectors}

    fig = go.Figure()

    # 4분면 배경 음영
    for quad in QUADRANTS:
        fig.add_shape(
            type="rect",
            x0=0 if quad["x"] else x_lo, x1=x_hi if quad["x"] else 0,
            y0=0 if quad["y"] else y_lo, y1=y_hi if quad["y"] else 0,
            line=dict(width=0),
            fillcolor=quad["fill"],
            layer="below",
        )

    # 0선
    fig.add_shape(type="line", x0=0, x1=0, y0=y_lo, y1=y_hi,
                  line=dict(color="#39424F", width=1, dash="dot"), layer="below")
    fig.add_shape(type="line", x0=x_lo, x1=x_hi, y0=0, y1=0,
                  line=dict(color="#39424F", width=1, dash="dot"), layer="below")

    for key in ("weak", "rebound", "rising", "leader"):
        quad = QUADRANT_BY_KEY[key]
        # 큰 버블을 먼저 그려 작은 버블이 위에 보이게 한다
        group = sorted([s for s in sectors if s.quadrant == key], key=lambda s: -sizes[s.name])
        if not group:
            continue
        points = [(s.rel20, s.rel60) for s in group]
        fig.add_trace(go.Scatter(
            x=[p[0] for p in points],
            y=[p[1] for p in points],
            mode="markers",
            name=quad["label"],
            marker=dict(
                size=[sizes[s.name] for s in group],
                color=quad["color"],
                line=dict(width=1.4, color="#0E1117"),
                opacity=0.78,
            ),
            hovertext=[
                f"<b>{s.name}</b> · {quad['label']}<br>"
                f"단기(20일) {s.rel20:+.1f}%p · 중기(60일) {s.rel60:+.1f}%p"
                f"<br>{snap.benchmark_name} 대비 · 근거 {s.basis}"
                f"<br>1개월 {s.ret20:+.1f}% · 3개월 {s.ret60:+.1f}%"
                for s in group
            ],
            hovertemplate="%{hovertext}<extra></extra>",
        ))
        _add_bubble_labels(fig, group, sizes, x_lo, x_hi, y_lo, y_hi)

    # 4분면 이름표(모서리)
    for quad in QUADRANTS:
        fig.add_annotation(
            x=x_hi if quad["x"] else x_lo,
            y=y_hi if quad["y"] else y_lo,
            xanchor="right" if quad["x"] else "left",
            yanchor="top" if quad["y"] else "bottom",
            text=f"<b>{quad['label']}</b>",
            showarrow=False,
            font=dict(size=10, color=quad["color"]),
            bgcolor="rgba(14, 17, 23, 0.72)",
            borderpad=2,
            xshift=-4 if quad["x"] else 4,
            yshift=-4 if quad["y"] else 4,
        )

    edge = 0.06
    fig.update_xaxes(
        range=[x_lo, x_hi], zeroline=False, showgrid=False,
        title=dict(text=f"단기 RS · 20거래일 (%p, {snap.benchmark_name} 대비)",
                   font=dict(size=10, color="#8A94A6"), standoff=6),
        tickfont=dict(size=9, color="#6E7787"),
        side="bottom",
    )
    fig.update_yaxes(
        range=[y_lo, y_hi], zeroline=False, showgrid=False,
        title=dict(text="중기 RS · 60일 (%p)",
                   font=dict(size=10, color="#8A94A6"), standoff=4),
        tickfont=dict(size=9, color="#6E7787"),
    )
    fig.update_layout(
        margin=dict(l=42, r=10, t=18, b=30),
        paper_bgcolor=background,
        plot_bgcolor=background,
        font=dict(family="-apple-system, 'Noto Sans KR', 'Malgun Gothic', sans-serif",
                  color="#DCE2EC"),
        width=width,
        height=height,
        showlegend=False,
        hoverlabel=dict(bgcolor="#1B2230", bordercolor="#2A3242",
                        font=dict(size=11, color="#E6ECF5")),
        dragmode=False,
    )
    fig.update_xaxes(showspikes=False)
    fig.update_yaxes(showspikes=False)
    _ = edge
    return fig


# --------------------------------------------------------------------------
# 섹션 D — 주도 섹터 요약
# --------------------------------------------------------------------------
@dataclass
class LeaderCard:
    """요약 카드 한 장 — 섹터 + 그 안의 주도주."""

    name: str
    quadrant_label: str
    quadrant_key: str
    rel20: float
    rel60: float
    basis: str
    members: List[Tuple[str, float]]      # (이름, 오늘 등락률) — 강한 순서 3개

    @property
    def rel20_text(self) -> str:
        return f"{self.rel20:+.1f}%p"

    @property
    def rel60_text(self) -> str:
        return f"{self.rel60:+.1f}%p"


def leader_cards(snap: MarketSnapshot, top_n: int = 4, members: int = 3) -> List[LeaderCard]:
    """초과성과 상위 섹터와 그 대표주 등락률(오늘 기준)."""
    cards: List[LeaderCard] = []
    for sec in snap.leaders(top_n):
        quad = QUADRANT_BY_KEY.get(sec.quadrant, QUADRANT_BY_KEY["weak"])
        cards.append(LeaderCard(
            name=sec.name,
            quadrant_label=quad["label"],
            quadrant_key=quad["key"],
            rel20=sec.rel20,
            rel60=sec.rel60,
            basis=sec.basis,
            members=[(q.name, q.change_pct) for q in sec.leaders[:members]],
        ))
    return cards


def summary_rows(snap: MarketSnapshot, top_n: int = 4) -> List[Dict[str, str]]:
    """화면 테스트용 요약 문자열(섹터·근거·대표주)."""
    rows = []
    for card in leader_cards(snap, top_n):
        rows.append({
            "name": card.name,
            "quadrant": card.quadrant_label,
            "rel20": card.rel20_text,
            "rel60": card.rel60_text,
            "basis": card.basis,
            "members": " · ".join(f"{n} {_fmt_pct(v)}" for n, v in card.members),
        })
    return rows


# --------------------------------------------------------------------------
# CLI 점검
# --------------------------------------------------------------------------
def _cli(markets: Sequence[str]) -> int:
    for market in markets:
        t0 = time.time()
        try:
            snap = collect_market(market)
        except MarketMapError as exc:
            print(f"\n=== {MARKET_LABELS[market]} === 지도 생성 실패: {exc}")
            return 1
        print(f"\n=== {MARKET_LABELS[market]} === {snap.ok_count}종목 · "
              f"{len(snap.sectors)}섹터 · {snap.elapsed:.1f}초 · 기준일 {snap.asof}")
        print(f"기준지수 {snap.benchmark_name}: {snap.benchmark_change:+.2f}% · "
              f"20일 {snap.benchmark_ret20:+.1f}% · 60일 {snap.benchmark_ret60:+.1f}%")
        for row in index_rows(snap):
            print(f"  {row['label']:<8} {row['price']:>11} {row['change']:>8}  {row['trend']}")
        for sector in sorted(snap.sectors, key=lambda s: -s.score):
            quad = QUADRANT_BY_KEY[sector.quadrant]["label"]
            leaders = ", ".join(f"{q.name} {q.change_pct:+.1f}%" for q in sector.leaders[:3])
            print(f"  {quad} {sector.name:<10} 단기 {sector.rel20:+5.1f}%p · 중기 {sector.rel60:+6.1f}%p "
                  f"| {leaders}")
        for warning in snap.warnings:
            print("  ⚠️", warning)
        for metric in METRIC_LABELS:
            fig = build_heatmap_figure(snap, metric)
            rs = build_rs_map_figure(snap)
            print(f"  · {METRIC_LABELS[metric]} 히트맵 {len(fig.data)}트레이스 / "
                  f"RS 버블 {len([t for t in rs.data])}트레이스")
    print(f"\n전체 {time.time() - t0:.1f}초")
    return 0


if __name__ == "__main__":
    import sys

    args = [a.lower() for a in sys.argv[1:] if a.lower() in SECTORS]
    sys.exit(_cli(args or [MARKET_US, MARKET_KR]))
