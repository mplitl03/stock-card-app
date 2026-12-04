"""종목 데이터 조회 모듈.

국내 주식은 네이버 금융(자동완성 + 일봉 차트 API)에서, 해외 주식과 지수는
Yahoo Finance chart API에서 일봉(OHLCV)을 가져온다. 어떤 경로든 실패하면
다른 경로로 다시 시도해 최소 60거래일 이상의 일봉을 확보한다.
"""

from __future__ import annotations

import html
import re
import threading
import time
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone
from difflib import SequenceMatcher
from email.utils import parsedate_to_datetime
from typing import Any, Dict, Iterable, List, Optional, Tuple

import requests

TIMEOUT = 15
AUX_TIMEOUT = 8      # 수급·PER 같은 보조 조회는 짧게 끊어 전체 검색이 늘어지지 않게 한다
UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
)
HEADERS = {"User-Agent": UA, "Accept": "*/*", "Accept-Language": "ko-KR,ko;q=0.9,en;q=0.8"}

MIN_BARS = 60


class DataError(Exception):
    """데이터를 가져오지 못했을 때 사용자에게 보여줄 오류."""


@dataclass
class Bar:
    """일봉 한 개."""

    date: date
    open: float
    high: float
    low: float
    close: float
    volume: float = 0.0


@dataclass
class NewsItem:
    """카드에 반영할 뉴스 한 건."""

    title: str              # 정제된 기사 제목
    date: date              # 발행일(KST)
    source: str             # 언론사
    link: str               # 기사 링크
    feed: str = ""          # 수집 경로 (Google News / 네이버 금융 / Yahoo Finance)
    summary: str = ""       # 기사 요약(있으면)
    score: float = 0.0      # 선별 점수(내부용)

    def as_dict(self, in_card: bool = False) -> Dict[str, Any]:
        return {
            "title": self.title,
            "date": self.date.isoformat(),
            "source": self.source,
            "link": self.link,
            "in_card": in_card,
        }


@dataclass
class Resolution:
    """검색어 -> 종목 식별 결과."""

    name: str          # 표시 이름 (예: 티와이홀딩스, S&P 500)
    code: str          # 표시 코드 (예: 363280, SPX, AAPL)
    market: str        # "KR" | "US"
    kind: str          # "stock" | "index"
    symbol: str        # 데이터 조회용 심볼 (국내 6자리 코드 또는 Yahoo 심볼)
    yahoo_symbol: str = ""
    matched_by: str = ""


@dataclass
class StockData:
    """카드 생성에 필요한 종목 데이터 묶음."""

    query: str
    name: str
    code: str
    market: str
    kind: str
    symbol: str
    bars: List[Bar]
    source: str = ""
    fundamentals: Dict[str, str] = field(default_factory=dict)
    prev_close: Optional[float] = None
    news: List["NewsItem"] = field(default_factory=list)

    @property
    def currency(self) -> str:
        if self.kind == "index":
            return "pt"
        return "원" if self.market == "KR" else "USD"

    @property
    def market_label(self) -> str:
        return "한국" if self.market == "KR" else "미국"

    @property
    def last(self) -> Bar:
        return self.bars[-1]


# --------------------------------------------------------------------------
# 지수 별칭
# --------------------------------------------------------------------------
# 정규화된 검색어 -> (Yahoo 심볼, 표시 이름, 표시 코드, 시장)
INDEX_ALIASES: Dict[str, tuple] = {
    "s&p500": ("^GSPC", "S&P 500", "SPX", "US"),
    "sp500": ("^GSPC", "S&P 500", "SPX", "US"),
    "s&p": ("^GSPC", "S&P 500", "SPX", "US"),
    "spx": ("^GSPC", "S&P 500", "SPX", "US"),
    "gspc": ("^GSPC", "S&P 500", "SPX", "US"),
    "에스앤피500": ("^GSPC", "S&P 500", "SPX", "US"),
    "에스앤피": ("^GSPC", "S&P 500", "SPX", "US"),
    "미국s&p500": ("^GSPC", "S&P 500", "SPX", "US"),
    "나스닥": ("^IXIC", "나스닥 종합", "IXIC", "US"),
    "나스닥종합": ("^IXIC", "나스닥 종합", "IXIC", "US"),
    "나스닥지수": ("^IXIC", "나스닥 종합", "IXIC", "US"),
    "nasdaq": ("^IXIC", "나스닥 종합", "IXIC", "US"),
    "ixic": ("^IXIC", "나스닥 종합", "IXIC", "US"),
    "나스닥100": ("^NDX", "나스닥 100", "NDX", "US"),
    "ndx": ("^NDX", "나스닥 100", "NDX", "US"),
    "다우": ("^DJI", "다우존스 30", "DJI", "US"),
    "다우존스": ("^DJI", "다우존스 30", "DJI", "US"),
    "다우지수": ("^DJI", "다우존스 30", "DJI", "US"),
    "dji": ("^DJI", "다우존스 30", "DJI", "US"),
    "dow": ("^DJI", "다우존스 30", "DJI", "US"),
    "러셀2000": ("^RUT", "러셀 2000", "RUT", "US"),
    "rut": ("^RUT", "러셀 2000", "RUT", "US"),
    "vix": ("^VIX", "VIX 공포지수", "VIX", "US"),
    "공포지수": ("^VIX", "VIX 공포지수", "VIX", "US"),
    "코스피": ("^KS11", "코스피", "KOSPI", "KR"),
    "kospi": ("^KS11", "코스피", "KOSPI", "KR"),
    "ks11": ("^KS11", "코스피", "KOSPI", "KR"),
    "코스닥": ("^KQ11", "코스닥", "KOSDAQ", "KR"),
    "kosdaq": ("^KQ11", "코스닥", "KOSDAQ", "KR"),
    "kq11": ("^KQ11", "코스닥", "KOSDAQ", "KR"),
    "니케이": ("^N225", "니케이 225", "N225", "US"),
    "니케이225": ("^N225", "니케이 225", "N225", "US"),
    "n225": ("^N225", "니케이 225", "N225", "US"),
    "nikkei": ("^N225", "니케이 225", "N225", "US"),
    "필라델피아반도체": ("^SOX", "필라델피아 반도체", "SOX", "US"),
    "sox": ("^SOX", "필라델피아 반도체", "SOX", "US"),
    "코스피200": ("^KS200", "코스피 200", "KOSPI200", "KR"),
    "kospi200": ("^KS200", "코스피 200", "KOSPI200", "KR"),
    "ks200": ("^KS200", "코스피 200", "KOSPI200", "KR"),
    # ---- 선물 (Yahoo 티커의 '=' 표기 그대로) ----
    "es=f": ("ES=F", "E-mini S&P 500 선물", "ES=F", "US"),
    "es선물": ("ES=F", "E-mini S&P 500 선물", "ES=F", "US"),
    "s&p500선물": ("ES=F", "E-mini S&P 500 선물", "ES=F", "US"),
    "에미니s&p500선물": ("ES=F", "E-mini S&P 500 선물", "ES=F", "US"),
    "nq=f": ("NQ=F", "E-mini 나스닥 100 선물", "NQ=F", "US"),
    "nq선물": ("NQ=F", "E-mini 나스닥 100 선물", "NQ=F", "US"),
    "나스닥100선물": ("NQ=F", "E-mini 나스닥 100 선물", "NQ=F", "US"),
    "나스닥선물": ("NQ=F", "E-mini 나스닥 100 선물", "NQ=F", "US"),
    "ym=f": ("YM=F", "E-mini 다우 선물", "YM=F", "US"),
    "ym선물": ("YM=F", "E-mini 다우 선물", "YM=F", "US"),
    "다우선물": ("YM=F", "E-mini 다우 선물", "YM=F", "US"),
    "다우존스선물": ("YM=F", "E-mini 다우 선물", "YM=F", "US"),
    # ---- 마이크로 선물: 가격은 같은 지수를 따라가므로 기초 E-mini와 같은 카드를 준다 ----
    "mes=f": ("ES=F", "E-mini S&P 500 선물", "ES=F", "US"),
    "mes선물": ("ES=F", "E-mini S&P 500 선물", "ES=F", "US"),
    "마이크로s&p": ("ES=F", "E-mini S&P 500 선물", "ES=F", "US"),
    "마이크로s&p500": ("ES=F", "E-mini S&P 500 선물", "ES=F", "US"),
    "마이크로에스앤피": ("ES=F", "E-mini S&P 500 선물", "ES=F", "US"),
    "mnq=f": ("NQ=F", "E-mini 나스닥 100 선물", "NQ=F", "US"),
    "mnq선물": ("NQ=F", "E-mini 나스닥 100 선물", "NQ=F", "US"),
    "마이크로나스닥": ("NQ=F", "E-mini 나스닥 100 선물", "NQ=F", "US"),
    "마이크로나스닥100": ("NQ=F", "E-mini 나스닥 100 선물", "NQ=F", "US"),
    "mym=f": ("YM=F", "E-mini 다우 선물", "YM=F", "US"),
    "mym선물": ("YM=F", "E-mini 다우 선물", "YM=F", "US"),
    "마이크로다우": ("YM=F", "E-mini 다우 선물", "YM=F", "US"),
    "마이크로다우존스": ("YM=F", "E-mini 다우 선물", "YM=F", "US"),
}

# 국내 지수는 Yahoo가 일봉을 거의 주지 않는 경우가 있어(^KS200은 1봉) 네이버 지수로 대체한다.
NAVER_INDEX_SYMBOLS: Dict[str, str] = {
    "^KS11": "KOSPI",
    "^KQ11": "KOSDAQ",
    "^KS200": "KPI200",
}

_HANGUL = re.compile(r"[가-힣]")


def _normalize(text: str) -> str:
    return re.sub(r"[\s\.\^_\-]+", "", text.strip().lower())


# --------------------------------------------------------------------------
# 조회 도우미: 스레드별 세션(연결 재사용) + 짧은 TTL 캐시
# --------------------------------------------------------------------------
_LOCAL = threading.local()
_CACHE: Dict[str, Tuple[float, Any]] = {}
_CACHE_LOCK = threading.Lock()
CACHE_TTL = 120          # 일봉·수급·PER 공통 재사용 시간(초)


def _session() -> requests.Session:
    """스레드마다 하나씩 두고 연결을 재사용한다(병렬 조회에서 체감 속도 차가 크다)."""
    sess = getattr(_LOCAL, "session", None)
    if sess is None:
        sess = requests.Session()
        sess.headers.update(HEADERS)
        _LOCAL.session = sess
    return sess


def _cache_get(key: str, max_age: Optional[float] = None) -> Any:
    """캐시에서 꺼낸다. max_age(초)를 주면 그보다 오래된 값은 없는 것으로 본다.

    기본은 CACHE_TTL(120초)이고, 1분마다 갱신하는 실시간 차트 배지처럼 더 짧은
    신선도가 필요한 쪽은 max_age로 창을 좁혀 쓴다.
    """
    with _CACHE_LOCK:
        hit = _CACHE.get(key)
    if hit is None:
        return None
    stamp, value = hit
    if time.time() - stamp > (CACHE_TTL if max_age is None else max_age):
        return None
    return value


def _cache_put(key: str, value: Any) -> None:
    with _CACHE_LOCK:
        _CACHE[key] = (time.time(), value)


_KEY_LOCKS: Dict[str, threading.Lock] = {}


def _key_lock(key: str) -> threading.Lock:
    """키 하나에 대한 잠금 — 같은 시세를 여러 스레드·세션이 동시에 부를 때
    한 번만 네트워크로 나가고 나머지는 방금 받은 값을 쓰게 한다."""
    with _CACHE_LOCK:
        lock = _KEY_LOCKS.get(key)
        if lock is None:
            lock = _KEY_LOCKS[key] = threading.Lock()
        return lock


def clear_cache() -> None:
    """캐시를 비운다(점검·수동 확인용)."""
    with _CACHE_LOCK:
        _CACHE.clear()


def _get(url: str, params: Optional[dict] = None,
         timeout: Optional[float] = None) -> requests.Response:
    resp = _session().get(url, params=params, timeout=timeout or TIMEOUT)
    resp.raise_for_status()
    return resp


# --------------------------------------------------------------------------
# 네이버 금융 자동완성
# --------------------------------------------------------------------------
def naver_autocomplete(query: str) -> List[dict]:
    """네이버 금융 종목 자동완성. 국내/해외 종목이 함께 돌아온다."""
    try:
        resp = _get("https://ac.stock.naver.com/ac", {"q": query, "target": "stock"})
        payload = resp.json()
    except Exception:
        return []
    items = payload.get("items") or []
    out = []
    for item in items:
        if item.get("category") not in (None, "stock", "index"):
            continue
        out.append(item)
    return out


def _pick_candidate(query: str, items: List[dict]) -> Optional[dict]:
    """검색어에 가장 잘 맞는 후보를 고른다."""
    if not items:
        return None
    q = query.strip().lower()
    norm_q = _normalize(query)

    def score(item: dict) -> tuple:
        name = str(item.get("name", ""))
        code = str(item.get("code", ""))
        s = 0
        if name.lower() == q or _normalize(name) == norm_q:
            s += 100
        if code.lower() == q:
            s += 90
        if name.lower().startswith(q):
            s += 40
        if q and q in name.lower():
            s += 20
        # 한글 검색어면 국내 종목 우선, 영문 검색어면 해외 종목 우선
        if _HANGUL.search(query):
            s += 8 if item.get("nationCode") == "KOR" else 0
        else:
            s += 8 if item.get("nationCode") != "KOR" else 0
        # 보통주(우선주 '우', '우B' 등) 후순위
        if name.endswith("우") or name.endswith("우B") or name.endswith("우C"):
            s -= 25
        return (-s, len(name))

    return sorted(items, key=score)[0]


def _yahoo_symbol_from_naver(item: dict) -> str:
    code = str(item.get("reutersCode") or item.get("code") or "")
    # 네이버 해외 종목 코드는 'AAPL.O', 'BRK.B.N' 같은 접미사를 붙인다.
    parts = code.split(".")
    if len(parts) > 1 and parts[-1] in {"O", "N", "K", "A", "P", "Q", "Z", "OB", "NQ"}:
        base = ".".join(parts[:-1])
        return base.replace(".", "-")
    return code


# --------------------------------------------------------------------------
# 일봉 조회
# --------------------------------------------------------------------------
def fetch_kr_daily(code: str, count: int = 140) -> List[Bar]:
    """네이버 금융 차트 API(fchart)로 국내 일봉을 가져온다."""
    cache_key = f"kr-daily:{code}:{count}"
    cached = _cache_get(cache_key)
    if cached is not None:
        return list(cached)
    url = "https://fchart.stock.naver.com/sise.nhn"
    resp = _get(url, {"symbol": code, "timeframe": "day", "count": count, "requestType": 0})
    text = resp.content.decode("euc-kr", errors="ignore")
    bars: List[Bar] = []
    for match in re.finditer(r'data="([^"]+)"', text):
        parts = match.group(1).split("|")
        if len(parts) < 5:
            continue
        try:
            d = datetime.strptime(parts[0], "%Y%m%d").date()
            o, h, l, c = (float(parts[1]), float(parts[2]), float(parts[3]), float(parts[4]))
            v = float(parts[5]) if len(parts) > 5 and parts[5] else 0.0
        except (ValueError, IndexError):
            continue
        bars.append(Bar(d, o, h, l, c, v))
    bars.sort(key=lambda b: b.date)
    if bars:
        _cache_put(cache_key, list(bars))
    return bars


def fetch_yahoo_daily(symbol: str, range_: str = "1y",
                      max_age: Optional[float] = None) -> List[Bar]:
    """Yahoo Finance chart API로 일봉을 가져온다.

    max_age(초)를 주면 그 시간 안에 받아 둔 캐시만 재사용한다 — 실시간 차트 위
    괴리율·RSI 배지처럼 1분마다 새 시세가 필요한 곳이 기본 120초 캐시에 막히지
    않게 하려고 열어 둔 창이다. 캐시가 비었으면 키별 잠금으로 한 번만 조회한다.
    """
    bars, _ = fetch_yahoo_daily_meta(symbol, range_, max_age=max_age)
    return bars


def _split_daily_cache(value: Any) -> Tuple[List[Bar], Dict[str, Any]]:
    """캐시·조회 결과를 (일봉, meta)로 푼다. 일봉 목록만 있던 예전 형식도 받는다."""
    if isinstance(value, tuple) and len(value) == 2 and isinstance(value[1], dict):
        return list(value[0]), dict(value[1])
    return list(value), {}


def fetch_yahoo_daily_meta(symbol: str, range_: str = "1y",
                           max_age: Optional[float] = None
                           ) -> Tuple[List[Bar], Dict[str, Any]]:
    """일봉과 함께 chart 응답의 meta(regularMarketTime·regularMarketPrice 등)를 준다.

    실시간 차트 위 배지가 현물 지수(^GSPC·^NDX·^DJI)를 믿어도 되는지
    `meta.regularMarketTime` 신선도로 판단하려고 meta까지 같이 돌려준다. 일봉과
    같은 캐시 키를 써서, 한쪽만 오래된 값으로 계산하는 일이 없게 한다.
    """
    cache_key = f"yahoo-daily:{symbol}:{range_}"
    cached = _cache_get(cache_key, max_age)
    if cached is not None:
        return _split_daily_cache(cached)
    with _key_lock(cache_key):
        cached = _cache_get(cache_key, max_age)
        if cached is not None:
            return _split_daily_cache(cached)
        result = _fetch_yahoo_daily_uncached(symbol, range_)
        bars, meta = _split_daily_cache(result)
        if bars:
            _cache_put(cache_key, (list(bars), dict(meta)))
        return bars, meta


def _fetch_yahoo_daily_uncached(symbol: str, range_: str
                                ) -> Tuple[List[Bar], Dict[str, Any]]:
    """캐시를 보지 않고 Yahoo Finance에서 일봉과 meta를 받아 온다(캐시 저장은 호출부).

    meta에는 `regularMarketTime`(마지막 시세 시각, epoch 초)이 들어 있어 현물
    지수가 지금 값인지 판단하는 데 쓴다.
    """
    url = f"https://query1.finance.yahoo.com/v8/finance/chart/{requests.utils.quote(symbol)}"
    resp = _get(url, {"range": range_, "interval": "1d", "includePrePost": "false"})
    payload = resp.json()
    chart = payload.get("chart") or {}
    if chart.get("error"):
        raise DataError(str(chart.get("error")))
    results = chart.get("result") or []
    if not results:
        raise DataError("Yahoo Finance 응답에 결과가 없습니다.")
    result = results[0]
    meta = result.get("meta") or {}
    timestamps = result.get("timestamp") or []
    quote = ((result.get("indicators") or {}).get("quote") or [{}])[0]
    opens = quote.get("open") or []
    highs = quote.get("high") or []
    lows = quote.get("low") or []
    closes = quote.get("close") or []
    volumes = quote.get("volume") or []

    bars: List[Bar] = []
    for i, ts in enumerate(timestamps):
        try:
            c = closes[i]
            if c is None:
                continue
            o = opens[i] if i < len(opens) and opens[i] is not None else c
            h = highs[i] if i < len(highs) and highs[i] is not None else c
            l = lows[i] if i < len(lows) and lows[i] is not None else c
            v = volumes[i] if i < len(volumes) and volumes[i] is not None else 0
        except IndexError:
            continue
        d = datetime.fromtimestamp(int(ts), tz=timezone.utc).date()
        bars.append(Bar(d, float(o), float(h), float(l), float(c), float(v or 0)))
    bars.sort(key=lambda b: b.date)
    return bars, dict(meta)


# 한국 시간 — 분봉 시각은 전부 KST로 맞춘다(사용자가 보는 시계와 같게).
KST = timezone(timedelta(hours=9))


def fetch_yahoo_intraday(symbol: str, interval: str = "15m",
                         range_: str = "5d") -> List[Bar]:
    """Yahoo Finance chart API로 분봉(기본 15분봉)을 가져온다.

    2026-12-04 사용자가 추세 차트에 15분봉을 달라고 해 추가했다. 봉의 `date`는
    **KST 기준 datetime**이다(다른 함수의 일봉은 date). Yahoo가 주는 timestamp는
    UTC 초 단위라 9시간을 더해 KST로 바꾸고, 표시할 때 시:분이 그대로 보이게 한다.
    15분봉은 종가가 비어 있는 봉(null)이 섞여 오므로 그 봉은 건너뛴다.
    """
    cache_key = f"yahoo-intraday:{symbol}:{interval}:{range_}"
    cached = _cache_get(cache_key)
    if cached is not None:
        return list(cached)
    url = f"https://query1.finance.yahoo.com/v8/finance/chart/{requests.utils.quote(symbol)}"
    resp = _get(url, {"range": range_, "interval": interval, "includePrePost": "false"})
    payload = resp.json()
    chart = payload.get("chart") or {}
    if chart.get("error"):
        raise DataError(str(chart.get("error")))
    results = chart.get("result") or []
    if not results:
        raise DataError("Yahoo Finance 응답에 결과가 없습니다.")
    result = results[0]
    timestamps = result.get("timestamp") or []
    quote = ((result.get("indicators") or {}).get("quote") or [{}])[0]
    opens = quote.get("open") or []
    highs = quote.get("high") or []
    lows = quote.get("low") or []
    closes = quote.get("close") or []
    volumes = quote.get("volume") or []

    bars: List[Bar] = []
    for i, ts in enumerate(timestamps):
        try:
            c = closes[i]
            if c is None:
                continue
            o = opens[i] if i < len(opens) and opens[i] is not None else c
            h = highs[i] if i < len(highs) and highs[i] is not None else c
            l = lows[i] if i < len(lows) and lows[i] is not None else c
            v = volumes[i] if i < len(volumes) and volumes[i] is not None else 0
        except IndexError:
            continue
        moment = datetime.fromtimestamp(int(ts), tz=KST).replace(tzinfo=None)
        bars.append(Bar(moment, float(o), float(h), float(l), float(c), float(v or 0)))
    bars.sort(key=lambda b: b.date)
    if bars:
        _cache_put(cache_key, list(bars))
    return bars


def fetch_index_daily(symbol: str, yahoo_range: str = "2y",
                      naver_count: int = 300) -> Tuple[List[Bar], str]:
    """지수·선물 일봉. 국내 지수는 네이버 금융을 먼저 보고 Yahoo로 대체한다.

    ^KS200처럼 Yahoo가 1봉만 주는 심볼이 있고, 2026-12-01에는 ^KS11·^KQ11의
    Yahoo 일봉이 2026-11-30 봉을 건너뛰고 11-27 종가에 멈춰 등락률이 +7%대로
    틀리게 나왔다. 그래서 NAVER_INDEX_SYMBOLS에 있는 국내 지수는 네이버 금융
    일봉을 먼저 쓰고, 실패하거나 봉이 모자랄 때만 Yahoo로 되돌아간다.
    해외 지수·선물은 Yahoo만 쓴다.
    반환: (일봉, 출처). 어느 경로로도 부족하면 DataError.
    """
    attempts: List[str] = []

    naver_code = NAVER_INDEX_SYMBOLS.get(symbol)
    if naver_code:
        try:
            bars = fetch_kr_daily(naver_code, count=naver_count)
            if len(bars) >= MIN_BARS:
                return bars, "네이버 금융"
            attempts.append(f"네이버 일봉 {len(bars)}개")
        except Exception as exc:  # noqa: BLE001
            attempts.append(f"네이버 실패({exc.__class__.__name__})")

    try:
        bars = fetch_yahoo_daily(symbol, yahoo_range)
        if len(bars) >= MIN_BARS:
            return bars, "Yahoo Finance"
        attempts.append(f"Yahoo 일봉 {len(bars)}개")
    except Exception as exc:  # noqa: BLE001
        attempts.append(f"Yahoo 실패({exc.__class__.__name__})")

    raise DataError(
        "일봉 데이터를 충분히 가져오지 못했습니다. "
        f"시도: {', '.join(attempts) if attempts else '없음'}. 잠시 뒤 다시 시도해 주세요."
    )


def fetch_naver_integration(code: str) -> Dict[str, str]:
    """네이버 증권 종목 통합 정보(시총·PER 등)를 best-effort로 가져온다."""
    cache_key = f"integration:{code}"
    cached = _cache_get(cache_key)
    if cached is not None:
        return dict(cached)
    try:
        resp = _get(f"https://m.stock.naver.com/api/stock/{code}/integration")
        payload = resp.json()
    except Exception:
        return {}
    out: Dict[str, str] = {}
    for info in payload.get("totalInfos") or []:
        key = info.get("code") or ""
        value = str(info.get("value") or "").strip()
        if key and value:
            out[key] = value
    if out:
        _cache_put(cache_key, dict(out))
    return out


# --------------------------------------------------------------------------
# 수급·PER (검색기 ⑧⑨)
# --------------------------------------------------------------------------
def _parse_number(value: Any) -> Optional[float]:
    """'+2,554,942' · '-948,317' · '5.64배' 같은 문자열 -> float. 못 읽으면 None."""
    if value is None:
        return None
    text = str(value).strip().replace(",", "")
    if not text or text.upper() in {"N/A", "NA", "NONE", "-", "--"}:
        return None
    match = re.search(r"[-+]?\d+(?:\.\d+)?", text)
    if not match:
        return None
    try:
        return float(match.group())
    except ValueError:
        return None


@dataclass(frozen=True)
class InvestorTrend:
    """최근 며칠 외국인·기관 순매수 합계(주)."""

    days: int
    foreign: float
    organ: float
    start_date: Optional[date] = None
    end_date: Optional[date] = None

    @property
    def total(self) -> float:
        return self.foreign + self.organ

    @property
    def period_text(self) -> str:
        if self.start_date and self.end_date:
            return f"{self.start_date.isoformat()}~{self.end_date.isoformat()}"
        return ""


def fetch_investor_trend(code: str, days: int = 5) -> InvestorTrend:
    """국내 종목의 최근 N거래일 외국인·기관 순매수(주)를 네이버 증권에서 가져온다.

    실패하거나 읽을 수 없으면 DataError. 호출하는 쪽에서 N/A로 처리한다.
    """
    cache_key = f"trend:{code}:{days}"
    cached = _cache_get(cache_key)
    if cached is not None:
        return cached
    try:
        resp = _get(f"https://m.stock.naver.com/api/stock/{code}/trend", timeout=AUX_TIMEOUT)
        rows = resp.json()
    except Exception as exc:  # noqa: BLE001
        raise DataError(f"수급 조회 실패({exc.__class__.__name__})") from exc
    if not isinstance(rows, list):
        raise DataError("수급 데이터 형식이 예상과 다릅니다.")

    foreign = organ = 0.0
    used = 0
    stamps: List[date] = []
    for row in rows[:days]:
        if not isinstance(row, dict):
            continue
        f_val = _parse_number(row.get("foreignerPureBuyQuant"))
        o_val = _parse_number(row.get("organPureBuyQuant"))
        if f_val is None and o_val is None:
            continue
        foreign += f_val or 0.0
        organ += o_val or 0.0
        used += 1
        stamp = str(row.get("bizdate") or "")
        if len(stamp) == 8:
            try:
                stamps.append(datetime.strptime(stamp, "%Y%m%d").date())
            except ValueError:
                pass
    if used < 3:
        raise DataError("수급 데이터가 부족합니다.")
    trend = InvestorTrend(
        days=used, foreign=foreign, organ=organ,
        start_date=min(stamps) if stamps else None,
        end_date=max(stamps) if stamps else None,
    )
    _cache_put(cache_key, trend)
    return trend


@dataclass(frozen=True)
class Valuation:
    """⑨ 흑자 확인용 값. PER이 없으면 EPS로 판단한다(적자는 PER을 N/A로 준다)."""

    per: Optional[float] = None
    eps: Optional[float] = None
    source: str = ""

    @property
    def profitable(self) -> Optional[bool]:
        """흑자 여부. 둘 다 확인할 수 없으면 None(N/A)."""
        if self.per is not None:
            return self.per > 0
        if self.eps is not None:
            return self.eps > 0
        return None


def fetch_naver_valuation(code: str) -> Valuation:
    """국내 종목 PER·EPS(네이버 증권 통합 정보). 확인 불가면 둘 다 None."""
    try:
        info = fetch_naver_integration(code)
    except Exception:  # noqa: BLE001
        return Valuation()
    return Valuation(
        per=_parse_number(info.get("per")),
        eps=_parse_number(info.get("eps")),
        source="네이버 금융",
    )


def _yahoo_series_last(symbol: str, type_: str) -> Optional[float]:
    """Yahoo fundamentals-timeseries에서 한 지표의 마지막 값을 읽는다(없거나 실패하면 None).

    quoteSummary는 crumb이 필요해 막히므로 timeseries 응답을 쓴다.
    """
    url = ("https://query1.finance.yahoo.com/ws/fundamentals-timeseries/v1/finance/timeseries/"
           f"{requests.utils.quote(symbol)}")
    now = int(time.time())
    try:
        resp = _get(
            url,
            {
                "symbol": symbol, "type": type_, "merge": "false",
                "period1": now - 400 * 86400, "period2": now + 86400,
            },
            timeout=AUX_TIMEOUT,
        )
        payload = resp.json()
    except Exception:  # noqa: BLE001
        return None
    last: Optional[float] = None
    for block in ((payload.get("timeseries") or {}).get("result") or []):
        for entry in block.get(type_) or []:
            value = _parse_number((entry.get("reportedValue") or {}).get("raw"))
            if value is not None:
                last = value
    return last


def fetch_yahoo_valuation(symbol: str) -> Valuation:
    """해외 종목 trailing PER(없으면 연간 EPS). ETF·지수처럼 값이 없으면 둘 다 None."""
    cache_key = f"val-us:{symbol}"
    cached = _cache_get(cache_key)
    if cached is not None:
        return cached
    per = _yahoo_series_last(symbol, "trailingPeRatio")
    eps = None if per is not None else _yahoo_series_last(symbol, "annualDilutedEPS")
    valuation = Valuation(per=per, eps=eps, source="Yahoo Finance")
    if per is not None or eps is not None:
        _cache_put(cache_key, valuation)
    return valuation


# --------------------------------------------------------------------------
# 뉴스 조회
# --------------------------------------------------------------------------
KST = timezone(timedelta(hours=9))

# 시세에 영향을 주는 이슈 키워드(제목에 있으면 우선 선별)
IMPACT_KEYWORDS: Tuple[str, ...] = (
    # 국내
    "실적", "영업이익", "매출", "순이익", "어닝", "분기", "잠정", "컨센서스", "목표가", "목표주가",
    "투자의견", "상향", "하향", "수주", "계약", "공급", "납품", "증설", "투자", "인수", "합병",
    "지분", "자사주", "소각", "배당", "유상증자", "무상증자", "감자", "전환사채", "공시", "워크아웃",
    "채무", "구조조정", "매각", "분할", "승인", "허가", "규제", "제재", "과징금", "벌금", "담합",
    "소송", "판결", "특허", "신제품", "출시", "양산", "수출", "가격 인상", "가격인상", "감산",
    "증산", "공장", "생산", "리콜", "파업", "파산", "회생", "상장", "편입", "퇴출", "관세",
    "금리", "연준", "fomc", "물가", "환율", "유가", "반도체", "업황", "경기", "증안펀드",
    "공매도", "외국인", "기관", "신사업", "수혜", "타결", "협상", "정책", "보조금", "세제",
    # 해외
    "earnings", "revenue", "profit", "guidance", "forecast", "upgrade", "downgrade",
    "price target", "contract", "order", "acquisition", "merger", "buyback", "dividend",
    "lawsuit", "settlement", "tariff", "inflation", "federal reserve", "fed ", "supply",
    "investment", "stake", "approval", "recall", "layoff", "outlook", "quarter", "rally",
    "selloff", "sell-off", "record high", "jobs report", "cpi",
)

# 카드에 올리지 않는 제목(부고·광고성·생활 정보)
NOISE_KEYWORDS: Tuple[str, ...] = (
    "부고", "부음", "별세", "빙부상", "빙모상", "모친상", "부친상", "장인상", "장모상", "장례",
    "발인", "동정", "화보", "포토", "사진", "운세", "광고", "제휴", "프리미엄콘텐츠", "리딩방",
    "주식 시작했습니다", "chatgpt", "로또", "이벤트", "모집", "채용", "공모전", "설명회", "세미나",
    "칼럼", "기고", "사설", "오피니언", "만평", "부동산", "맛집", "여행", "건강",
    "구독", "최저가", "쿠폰", "무료배송", "렌탈", "중고", "toss", "판매처", "가격비교",
    "기탁", "봉사", "나눔", "후원", "성금", "물품 전달", "장학", "기부",
)

# 언론사명에 들어 있으면 카드에서 빼는 곳(상품·광고 모음)
NOISE_SOURCES: Tuple[str, ...] = (
    "프리미엄콘텐츠", "toss", "쿠팡", "smartstore", "네이버쇼핑", "traders union",
    "코인리더스", "beincrypto", "coinmarketcap",
)

# 시황 전체를 다룬 제목(종목명이 없으면 그 종목 뉴스로 보기 어렵다)
_MARKET_WIDE = re.compile(
    r"코스피|코스닥|증시|증안펀드|외국인|기관|공매도|환율|국채|뉴욕증시|다우|나스닥|주간 시황",
)

# 내용 없이 등락만 전하는 제목
_MECHANICAL = re.compile(
    r"(특징주|속보|마감|장중|개장|급등|급락|상한가|하한가|신고가|신저가)"
    r"|주가.*(올라|내려|상승|하락|급등|급락)|(상승|하락) 마감",
)

_TAG = re.compile(r"<[^>]+>")
_WS = re.compile(r"\s+")
_HANGUL_CHAR = re.compile(r"[가-힣]")
_TICKER_PAREN = re.compile(r"\s*\((?:[A-Z]{1,6}(?:\.[A-Z]{1,3})?)\)")
_LEAD_BRACKET = re.compile(r"^\[[^\]]{1,24}\]\s*")

NEWS_WINDOW_DAYS = 30       # 이 기간 안의 기사를 우선 사용
NEWS_WINDOW_WIDE = 120      # 해당 기간 안에 2건이 안 되면 넓혀서 재시도
NEWS_MAX = 5


def _strip_html(text: str) -> str:
    return _WS.sub(" ", _TAG.sub(" ", html.unescape(text or ""))).strip()


def clean_headline(title: str, source: str = "") -> str:
    """구글 뉴스가 붙이는 기사 출처 접미사와 머리표를 덜어 낸 제목."""
    t = _strip_html(title)
    if source:
        t = re.sub(r"\s+-\s+" + re.escape(_strip_html(source)) + r"\s*$", "", t)
    # '... By 인포스탁데일리 - Investing.com 한국어' 같은 중계 문구 정리
    t = re.sub(r"\s+By\s+[^,]{2,40}(\s+-\s+[^,]{2,40})?\s*$", "", t, flags=re.I)
    # 마지막 ' - 매체명' 꼬리 (짧은 매체명일 때만)
    t = re.sub(r"\s+-\s+[^-]{2,28}$", "", t)
    for _ in range(2):
        new = _LEAD_BRACKET.sub("", t)
        if new == t:
            break
        t = new
    t = _TICKER_PAREN.sub("", t)
    # 끝에 붙은 [자막뉴스] 같은 꼬리표
    t = re.sub(r"\s*\[[^\]]{1,14}\]\s*$", "", t)
    t = _WS.sub(" ", t).strip(" -·|")
    return t


def clean_source(source: str) -> str:
    """'https://www.moneystorm.kr/' -> 'moneystorm' 처럼 표시용으로 다듬는다."""
    s = _strip_html(source)
    s = re.sub(r"^https?://", "", s, flags=re.I)
    s = re.sub(r"^www\.", "", s, flags=re.I)
    s = s.rstrip("/")
    s = re.sub(r"\.(com|co\.kr|kr|net|or\.kr|go\.kr)$", "", s, flags=re.I)
    return s.strip() or "뉴스"


def quote_clause(title: str, limit: int = 44) -> str:
    """카드 문장에 넣을 짧은 인용구. 안쪽 큰따옴표는 홑따옴표로 바꾼다."""
    t = (title or "").replace("“", "'").replace("”", "'").replace('"', "'")
    t = re.sub(r"'{2,}", "'", t)
    t = _WS.sub(" ", t).strip(" '·")
    if len(t) > limit:
        cut = t[:limit]
        if " " in cut[limit // 2:]:
            cut = cut[: cut.rfind(" ")]
        t = cut.rstrip(" ,·…-") + "…"
    return t


def _kst_date(pub: str) -> Optional[date]:
    try:
        return parsedate_to_datetime(pub).astimezone(KST).date()
    except Exception:  # noqa: BLE001
        return None


def fetch_google_news(query: str, limit: int = 20) -> List[NewsItem]:
    """Google News RSS에서 헤드라인을 가져온다(실패하면 빈 리스트)."""
    url = "https://news.google.com/rss/search"
    try:
        resp = _get(url, {"q": query, "hl": "ko", "gl": "KR", "ceid": "KR:ko"})
        root = ET.fromstring(resp.content)
    except Exception:  # noqa: BLE001
        return []

    out: List[NewsItem] = []
    for el in root.findall("./channel/item"):
        raw_title = el.findtext("title") or ""
        pub = el.findtext("pubDate") or ""
        src_el = el.find("source")
        source = (src_el.text or "") if src_el is not None else ""
        link = el.findtext("link") or ""
        d = _kst_date(pub)
        if not raw_title or d is None or not link:
            continue
        title = clean_headline(raw_title, source)
        if not title:
            continue
        out.append(NewsItem(title=title, date=d, source=clean_source(source) or "뉴스",
                            link=link, feed="Google News"))
        if len(out) >= limit:
            break
    return out


def fetch_naver_stock_news(code: str, limit: int = 10) -> List[NewsItem]:
    """네이버 증권 종목 뉴스(국내 종목). 실패하면 빈 리스트."""
    try:
        resp = _get(f"https://m.stock.naver.com/api/news/stock/{code}",
                    {"pageSize": limit, "page": 1})
        payload = resp.json()
    except Exception:  # noqa: BLE001
        return []
    blocks = payload if isinstance(payload, list) else [payload]
    out: List[NewsItem] = []
    for block in blocks:
        if not isinstance(block, dict):
            continue
        for item in block.get("items") or []:
            raw_title = str(item.get("title") or item.get("titleFull") or "")
            stamp = str(item.get("datetime") or "")
            source = str(item.get("officeName") or "") or "네이버 뉴스"
            link = (str(item.get("mobileNewsUrl") or item.get("newsUrl") or "")
                    or f"https://n.news.naver.com/mnews/article/{item.get('officeId', '')}/{item.get('articleId', '')}")
            if not raw_title or not link:
                continue
            try:
                d = datetime.strptime(stamp, "%Y%m%d%H%M").date()
            except ValueError:
                continue
            out.append(NewsItem(title=clean_headline(raw_title, source), date=d,
                                source=clean_source(source), link=link, feed="네이버 금융",
                                summary=_strip_html(str(item.get("body") or ""))))
    return out


def fetch_yahoo_news(query: str, limit: int = 15) -> List[NewsItem]:
    """Yahoo Finance 검색 뉴스(해외 종목·지수). 실패하면 빈 리스트."""
    try:
        resp = _get("https://query1.finance.yahoo.com/v1/finance/search",
                    {"q": query, "newsCount": limit, "quotesCount": 0})
        payload = resp.json()
    except Exception:  # noqa: BLE001
        return []
    out: List[NewsItem] = []
    for item in payload.get("news") or []:
        raw_title = str(item.get("title") or "")
        link = str(item.get("link") or "")
        publisher = str(item.get("publisher") or "Yahoo Finance")
        ts = item.get("providerPublishTime")
        if not raw_title or not link or not ts:
            continue
        try:
            d = datetime.fromtimestamp(int(ts), tz=timezone.utc).astimezone(KST).date()
        except (ValueError, OSError, OverflowError):
            continue
        out.append(NewsItem(title=clean_headline(raw_title, publisher), date=d,
                            source=clean_source(publisher), link=link, feed="Yahoo Finance"))
        if len(out) >= limit:
            break
    return out


def _norm_for_match(text: str) -> str:
    return re.sub(r"[^0-9a-z가-힣]", "", (text or "").lower())


def _score_news(item: NewsItem, terms: Iterable[str], ref_date: date) -> float:
    """시세를 움직일 만한 기사인지 점수화한다."""
    title = item.title
    low = title.lower()
    flat = _norm_for_match(title)
    score = 0.0

    age = (ref_date - item.date).days
    if age < 0:
        age = 0
    if age <= 2:
        score += 4.0
    elif age <= 7:
        score += 3.0
    elif age <= 14:
        score += 1.5
    elif age > 30:
        score -= 4.0

    hits = sum(1 for k in IMPACT_KEYWORDS if k in low)
    score += min(hits, 3) * 2.2

    if any(t and _norm_for_match(t) in flat for t in terms):
        score += 2.5
    if terms and terms[0] and re.search(re.escape(str(terms[0])) + r"\s?우(?![가-힣])", title):
        score -= 1.5   # 우선주 이야기는 보통주 카드에 덜 맞다
    if _HANGUL_CHAR.search(title):
        score += 0.8
    if _MECHANICAL.search(title) and hits == 0:
        score -= 3.0
    if len(title) < 12:
        score -= 1.0
    return score


def _is_noise(item: NewsItem) -> bool:
    low = item.title.lower()
    if any(k in low for k in NOISE_KEYWORDS):
        return True
    src = item.source.lower()
    return any(k in src for k in NOISE_SOURCES)


def _same_story(a: str, b: str) -> bool:
    """제목이 사실상 같은 기사인지(매체만 다른 중복) 본다."""
    x, y = _norm_for_match(a)[:60], _norm_for_match(b)[:60]
    if not x or not y:
        return False
    if x[:10] == y[:10]:
        return True
    return SequenceMatcher(None, x, y).ratio() >= 0.75


def select_news(items: List[NewsItem], terms: Iterable[str], ref_date: date,
                limit: int = NEWS_MAX, require_term: bool = False) -> List[NewsItem]:
    """중복·잡음을 걸러내고 점수·최신순으로 최대 limit건을 고른다.

    require_term: 제목에 종목명이 들어 있는 기사만 남긴다(국내 종목). 종목 뉴스 API에서
    받은 기사는 해당 종목 기사로 이미 걸러져 있으므로 적용하지 않는다.
    """
    terms = [t for t in terms if t]
    term_flats = [_norm_for_match(t) for t in terms]
    seen: List[str] = []
    clean: List[NewsItem] = []
    for item in items:
        if not item.title or _is_noise(item):
            continue
        flat = _norm_for_match(item.title)
        named = any(t and t in flat for t in term_flats)
        if require_term and not named and _MARKET_WIDE.search(item.title):
            continue
        if any(_same_story(item.title, prev) for prev in seen):
            continue
        seen.append(item.title)
        item.score = _score_news(item, terms, ref_date)
        clean.append(item)
    clean = [it for it in clean if it.score > -2.0]
    if not clean:
        return []

    pool = [it for it in clean if (ref_date - it.date).days <= NEWS_WINDOW_DAYS]
    if len(pool) < 2:
        pool = [it for it in clean if (ref_date - it.date).days <= NEWS_WINDOW_WIDE]
    if not pool:
        return []

    pool.sort(key=lambda it: (it.score, it.date), reverse=True)
    picked: List[NewsItem] = []
    per_source: Dict[str, int] = {}
    for item in pool:
        if len(picked) >= limit:
            break
        # 같은 매체 기사는 최대 2건까지만 (다양성)
        if per_source.get(item.source, 0) >= 2:
            continue
        per_source[item.source] = per_source.get(item.source, 0) + 1
        picked.append(item)
    return picked


def collect_news(name: str, code: str, market: str, kind: str, symbol: str,
                 ref_date: Optional[date] = None) -> List[NewsItem]:
    """종목·지수에 맞는 경로로 뉴스를 모아 선별한다. 어떤 오류에도 빈 리스트."""
    ref = ref_date or date.today()
    ticker = (symbol or "").lstrip("^")
    terms = [name, code, ticker]
    collected: List[NewsItem] = []

    if market == "KR" and kind == "stock":
        collected += fetch_naver_stock_news(code)
        collected += fetch_google_news(name)
    elif kind == "index" and market == "KR":
        collected += fetch_google_news(name)
        collected += fetch_google_news(f"{name} 증시")
    else:
        # 해외 종목·지수: 한글 검색과 티커 검색 두 갈래로 모은다
        if kind == "index":
            collected += fetch_google_news(f"{name} 증시")
        collected += fetch_google_news(name)
        if ticker and ticker.upper() not in name.upper():
            collected += fetch_google_news(ticker)
        collected += fetch_yahoo_news(ticker or name)

    try:
        return select_news(
            collected, terms, ref,
            require_term=(market == "KR" and kind == "stock"),
        )
    except Exception:  # noqa: BLE001
        return []


# --------------------------------------------------------------------------
# 검색어 해석
# --------------------------------------------------------------------------
def resolve(query: str) -> Resolution:
    """사용자가 입력한 종목명/티커를 조회 가능한 종목으로 바꾼다."""
    raw = (query or "").strip()
    if not raw:
        raise DataError("종목명이나 티커를 입력해 주세요.")

    norm = _normalize(raw)
    if norm in INDEX_ALIASES:
        symbol, name, code, market = INDEX_ALIASES[norm]
        return Resolution(name=name, code=code, market=market, kind="index",
                          symbol=symbol, yahoo_symbol=symbol, matched_by="alias")

    # 6자리 숫자 = 국내 종목 코드
    if re.fullmatch(r"\d{6}", raw):
        items = naver_autocomplete(raw)
        item = _pick_candidate(raw, items)
        if item:
            return Resolution(
                name=str(item.get("name") or raw),
                code=str(item.get("code") or raw),
                market="KR", kind="stock",
                symbol=str(item.get("code") or raw),
                matched_by="code",
            )
        return Resolution(name=raw, code=raw, market="KR", kind="stock",
                          symbol=raw, matched_by="code")

    items = naver_autocomplete(raw)
    item = _pick_candidate(raw, items)
    if item:
        nation = item.get("nationCode")
        if nation == "KOR":
            return Resolution(
                name=str(item.get("name")),
                code=str(item.get("code")),
                market="KR", kind="stock",
                symbol=str(item.get("code")),
                matched_by="naver",
            )
        ysym = _yahoo_symbol_from_naver(item)
        return Resolution(
            name=str(item.get("name")),
            code=ysym,
            market="US", kind="stock",
            symbol=ysym, yahoo_symbol=ysym,
            matched_by="naver",
        )

    # 마지막 시도: 입력값을 그대로 Yahoo 심볼로 (선물의 '=' 표기 포함)
    sym = raw.upper()
    if re.fullmatch(r"[A-Z0-9\.\-\^=]{1,14}", sym):
        return Resolution(name=sym, code=sym, market="US",
                          kind="index" if sym.startswith("^") else "stock",
                          symbol=sym, yahoo_symbol=sym, matched_by="yahoo-direct")

    raise DataError(f"'{raw}'에 해당하는 종목을 찾지 못했습니다. 종목명이나 티커를 다시 확인해 주세요.")


def _fetch_bars(res: Resolution) -> tuple:
    """해석된 종목의 일봉과 출처를 가져온다(여러 경로 재시도)."""
    attempts: List[str] = []
    if res.market == "KR" and res.kind == "stock":
        try:
            bars = fetch_kr_daily(res.symbol)
            if len(bars) >= MIN_BARS:
                return bars, "네이버 금융"
            attempts.append(f"네이버 금융 일봉 {len(bars)}개")
        except Exception as exc:  # noqa: BLE001
            attempts.append(f"네이버 금융 실패({exc.__class__.__name__})")
        for suffix in (".KS", ".KQ"):
            try:
                bars = fetch_yahoo_daily(res.symbol + suffix)
                if len(bars) >= MIN_BARS:
                    return bars, "Yahoo Finance"
            except Exception:  # noqa: BLE001
                continue
            attempts.append(f"Yahoo {res.symbol + suffix}")

    ysym = res.yahoo_symbol or res.symbol
    if res.kind == "index":  # 지수·선물은 Yahoo 우선 + 국내 지수는 네이버 대체
        return fetch_index_daily(ysym)

    try:
        bars = fetch_yahoo_daily(ysym)
        if len(bars) >= MIN_BARS:
            return bars, "Yahoo Finance"
        attempts.append(f"Yahoo 일봉 {len(bars)}개")
    except Exception as exc:  # noqa: BLE001
        attempts.append(f"Yahoo 실패({exc.__class__.__name__})")

    if "." in ysym:  # BRK.B -> BRK-B (Yahoo 표기)
        try:
            bars = fetch_yahoo_daily(ysym.replace(".", "-"))
            if len(bars) >= MIN_BARS:
                return bars, "Yahoo Finance"
        except Exception:  # noqa: BLE001
            pass

    raise DataError(
        "일봉 데이터를 충분히 가져오지 못했습니다. "
        f"시도: {', '.join(attempts) if attempts else '없음'}. 잠시 뒤 다시 시도해 주세요."
    )


def get_stock(query: str, with_news: bool = True) -> StockData:
    """검색어로 StockData를 만든다."""
    res = resolve(query)
    bars, source = _fetch_bars(res)
    if len(bars) < MIN_BARS:
        raise DataError(f"일봉이 {len(bars)}개뿐이라 분석할 수 없습니다(최소 {MIN_BARS}개 필요).")

    fundamentals: Dict[str, str] = {}
    if res.market == "KR" and res.kind == "stock":
        fundamentals = fetch_naver_integration(res.symbol)

    name, code = res.name, res.code
    if res.matched_by == "yahoo-direct":
        # Yahoo에서 정식 이름을 확인 (표시용)
        try:
            meta = fetch_yahoo_meta(res.symbol)
            name = meta.get("shortName") or meta.get("longName") or res.symbol
            code = res.symbol
        except Exception:  # noqa: BLE001
            pass

    prev_close = bars[-2].close if len(bars) >= 2 else bars[-1].open
    news: List[NewsItem] = []
    if with_news:
        try:
            news = collect_news(name=name, code=code, market=res.market, kind=res.kind,
                                symbol=res.symbol, ref_date=bars[-1].date)
        except Exception:  # noqa: BLE001  뉴스는 보조 정보이므로 실패해도 카드는 만든다
            news = []
    return StockData(
        query=query, name=name, code=code, market=res.market, kind=res.kind,
        symbol=res.symbol, bars=bars, source=source,
        fundamentals=fundamentals, prev_close=prev_close, news=news,
    )


def fetch_yahoo_meta(symbol: str) -> Dict[str, Any]:
    url = f"https://query1.finance.yahoo.com/v8/finance/chart/{requests.utils.quote(symbol)}"
    resp = _get(url, {"range": "1mo", "interval": "1d"})
    payload = resp.json()
    results = ((payload.get("chart") or {}).get("result") or [{}])
    return results[0].get("meta") or {}


def search_suggestions(query: str, limit: int = 5) -> List[Dict[str, str]]:
    """입력 중 보여줄 후보 목록(선택 사항)."""
    out = []
    for item in naver_autocomplete(query)[: limit * 2]:
        out.append({
            "name": str(item.get("name") or ""),
            "code": str(item.get("code") or ""),
            "market": "국내" if item.get("nationCode") == "KOR" else "해외",
            "type": str(item.get("typeName") or ""),
        })
    return out[:limit]


if __name__ == "__main__":  # 간단 수동 점검
    import sys

    for q in sys.argv[1:] or ["티와이홀딩스", "PKC", "^GSPC", "AAPL"]:
        data = get_stock(q)
        print(q, "->", data.name, data.code, data.market, data.kind, len(data.bars),
              data.bars[-1], data.source)
        for n in data.news:
            print(f"   · {n.date} {n.source} [{n.feed}] {n.title} ({n.score:.1f})")
            print(f"     {n.link[:100]}")
