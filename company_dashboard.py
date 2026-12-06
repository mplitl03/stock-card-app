"""🏢 종목 종합 — 개요·재무점수 / 밸류에이션 / 목표주가 / 수급·공시 / 실적.

무료 공개 데이터만 쓴다.

  미국  Yahoo Finance
        · v8/chart            현재가·52주 범위·5년 일봉
        · v10/quoteSummary    PER·PBR·ROE·목표주가·기관 보유(crumb 쿠키 필요)
        · fundamentals-timeseries  연간 EPS·자본총계·주식수
  한국  네이버 금융(m.stock)
        · /integration        현재가·시총·PER·추정PER·PBR·배당·52주·동종업종
        · /finance/annual     연간 매출·이익·ROE·부채비율·EPS·BPS·PER·PBR·DPS
        · /integration(consensusInfo) · /api/research/company/{id}  목표주가·의견
        · Yahoo v8/chart      5년 일봉(과거 배수 계산용)

이 모듈은 데이터 수집 · 점수 산출 · 차트(plotly) · HTML 조각 · CSS 까지 담당하고,
Streamlit 렌더링은 app.py 가 맡는다.
"""

from __future__ import annotations

import html
import json
import math
import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

import plotly.graph_objects as go
import requests

from html_util import clean_html

# --------------------------------------------------------------------------
# 디자인 토큰 (app.py CSS 와 동일)
# --------------------------------------------------------------------------
BG = "#0A0C0B"
PANEL = "#121816"
LINE = "#1C2420"
GOLD = "#C6F24E"
TEXT = "#EDF4EF"
MUTED = "#93A49C"
DIM = "#5E6F67"
UP = "#3BE8A0"          # 상승 = 밝은 민트그린(2026-12-06 다크 그린 글래스)
DOWN = "#FF4FA3"        # 하락 = 마젠타
FONT = "system-ui, -apple-system, 'Apple SD Gothic Neo', 'Malgun Gothic', sans-serif"

CD_CACHE_SECONDS = 600
FORMAT_VERSION = "cd-1"     # 점수·표시 규칙이 바뀌면 캐시 키도 바뀐다
EOK_WON = 1e8               # 1억원 — 네이버 /finance/annual 손익 금액 단위

UA = ("Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15 "
      "(KHTML, like Gecko) Version/17.0 Mobile/15E148 Safari/604.1")
UA_PC = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
         "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36")
TIMEOUT = 14.0
AUX_TIMEOUT = 8.0

VIEWS = ["🧭 개요·점수", "💎 밸류에이션", "🎯 목표주가", "📊 수급·공시", "📑 실적"]


class DashboardError(Exception):
    """화면에 그대로 보여 줄 수 있는 오류."""


# --------------------------------------------------------------------------
# 작은 도구들
# --------------------------------------------------------------------------
def _num(value: Any) -> Optional[float]:
    """문자열·dict(raw) 등에서 숫자 하나를 꺼낸다. 못 읽으면 None."""
    if value is None:
        return None
    if isinstance(value, dict):
        value = value.get("raw")
    if isinstance(value, (int, float)):
        return float(value) if math.isfinite(float(value)) else None
    text = str(value).strip().replace(",", "").replace("배", "").replace("%", "")
    if not text or text.upper() in {"N/A", "NA", "NONE", "-", "--", "NULL"}:
        return None
    text = text.replace("−", "-")
    try:
        return float(text)
    except ValueError:
        match = re.search(r"-?\d+(?:\.\d+)?", text)
        return float(match.group()) if match else None


def _ratio_pct(value: Any) -> Optional[float]:
    """Yahoo 비율(0.0345) -> 퍼센트(3.45). Yahoo 의 마진·성장률·ROE·배당 필드는 모두 비율."""
    n = _num(value)
    return None if n is None else n * 100.0


def _pct(value: Any) -> Optional[float]:
    """이미 퍼센트로 오는 필드(debtToEquity 등) — 그대로 쓴다."""
    return _num(value)


def _safe_div(a: Optional[float], b: Optional[float]) -> Optional[float]:
    if a is None or b is None or b == 0:
        return None
    return a / b


def fmt_number(value: Optional[float], digits: int = 1) -> str:
    if value is None:
        return "-"
    if abs(value) >= 1000:
        return f"{value:,.0f}"
    return f"{value:,.{digits}f}"


def fmt_pct(value: Optional[float], digits: int = 1, signed: bool = False,
            unit: str = "%") -> str:
    if value is None:
        return "-"
    sign = "+" if (signed and value > 0) else ""
    return f"{sign}{value:,.{digits}f}{unit}"


def fmt_mult(value: Optional[float], digits: int = 2) -> str:
    if value is None:
        return "-"
    return f"{value:,.{digits}f}배"


def fmt_price(value: Optional[float], currency: str = "USD") -> str:
    if value is None:
        return "-"
    if currency == "KRW":
        return f"{value:,.0f}원"
    return f"${value:,.2f}"


def fmt_money(value: Optional[float], currency: str = "USD") -> str:
    """시가총액·매출 같은 큰 금액."""
    if value is None:
        return "-"
    if currency == "KRW":
        jo = value / 1e12
        if jo >= 1:
            eok = (value % 1e12) / 1e8
            return f"{jo:,.0f}조 {eok:,.0f}억원" if eok >= 1 else f"{jo:,.1f}조원"
        return f"{value / 1e8:,.0f}억원"
    if abs(value) >= 1e12:
        return f"${value / 1e12:,.2f}T"
    if abs(value) >= 1e9:
        return f"${value / 1e9:,.1f}B"
    if abs(value) >= 1e6:
        return f"${value / 1e6:,.0f}M"
    return f"${value:,.0f}"


def esc(text: Any) -> str:
    return html.escape(str(text or ""))


def _ramp(value: Optional[float], lo: float, hi: float,
          base: float = 0.0, top: float = 100.0) -> Optional[float]:
    """lo -> base, hi -> top 으로 선형 환산하고 0~100 으로 자른다 (hi < lo 이면 역방향)."""
    if value is None:
        return None
    if hi == lo:
        return top if value >= hi else base
    ratio = (value - lo) / (hi - lo)
    ratio = max(0.0, min(1.0, ratio))
    return max(0.0, min(100.0, base + (top - base) * ratio))


def _avg(values: Sequence[Optional[float]], weights: Sequence[float]) -> Optional[float]:
    pairs = [(v, w) for v, w in zip(values, weights) if v is not None]
    if not pairs:
        return None
    total_w = sum(w for _, w in pairs)
    if total_w <= 0:
        return None
    return sum(v * w for v, w in pairs) / total_w


def _percentile(series: Iterable[float], value: Optional[float]) -> Optional[float]:
    """value 가 분포에서 놓인 위치(0~100, 낮을수록 작다)."""
    if value is None:
        return None
    vals = sorted(float(v) for v in series if v is not None)
    if len(vals) < 4:
        return None
    below = sum(1 for v in vals if v < value)
    equal = sum(1 for v in vals if v == value)
    return (below + equal * 0.5) / len(vals) * 100.0


def _median(values: Iterable[Optional[float]]) -> Optional[float]:
    vals = sorted(float(v) for v in values if v is not None)
    if not vals:
        return None
    mid = len(vals) // 2
    return vals[mid] if len(vals) % 2 else (vals[mid - 1] + vals[mid]) / 2.0


def _position(pct: Optional[float]) -> Tuple[str, str]:
    """백분위 -> (배지, 톤)."""
    if pct is None:
        return "비교 불가", "na"
    if pct <= 33:
        return "낮음", "low"
    if pct <= 66:
        return "적정", "mid"
    return "높음", "high"


# --------------------------------------------------------------------------
# HTTP
# --------------------------------------------------------------------------
_local = threading.local()
_cache: Dict[str, Tuple[float, Any]] = {}
_cache_lock = threading.Lock()


def _cache_get(key: str) -> Any:
    with _cache_lock:
        hit = _cache.get(key)
        if not hit:
            return None
        stamp, value = hit
        if time.time() - stamp > CD_CACHE_SECONDS:
            _cache.pop(key, None)
            return None
        return value


def _cache_put(key: str, value: Any) -> None:
    with _cache_lock:
        _cache[key] = (time.time(), value)


def clear_cache() -> None:
    with _cache_lock:
        _cache.clear()


def _session() -> requests.Session:
    sess = getattr(_local, "session", None)
    if sess is None:
        sess = requests.Session()
        # Yahoo 는 모바일 UA 를 429 로 막는 경우가 있어 PC UA 를 쓴다(네이버도 동일하게 통한다).
        sess.headers.update({
            "User-Agent": UA_PC, "Accept": "*/*",
            "Accept-Language": "ko-KR,ko;q=0.9,en;q=0.8",
        })
        _local.session = sess
    return sess


def _get_json(url: str, params: Optional[dict] = None, timeout: float = TIMEOUT,
              headers: Optional[dict] = None) -> Any:
    resp = _session().get(url, params=params, timeout=timeout, headers=headers)
    resp.raise_for_status()
    return resp.json()


def _warn(bucket: List[str], text: str) -> None:
    if text not in bucket:
        bucket.append(text)


# --------------------------------------------------------------------------
# Yahoo Finance
# --------------------------------------------------------------------------
def _yahoo_crumb(force: bool = False) -> Optional[str]:
    """quoteSummary 는 crumb 쿠키가 필요하다. 실패하면 None."""
    crumb = getattr(_local, "crumb", None)
    if crumb and not force:
        return crumb
    sess = _session()
    try:
        sess.get("https://fc.yahoo.com", timeout=AUX_TIMEOUT)
    except Exception:  # noqa: BLE001 - 쿠키만 받으면 되므로 실패는 무시
        pass
    try:
        resp = sess.get("https://query1.finance.yahoo.com/v1/test/getcrumb",
                        timeout=AUX_TIMEOUT)
        if resp.status_code == 200 and resp.text.strip():
            _local.crumb = resp.text.strip()
            return _local.crumb
    except Exception:  # noqa: BLE001
        return None
    return None


def yahoo_quote_summary(symbol: str, modules: str) -> Dict[str, Any]:
    """quoteSummary 한 번. crumb 재발급 1회 재시도. 실패하면 {}."""
    key = f"qs:{symbol}:{modules}"
    cached = _cache_get(key)
    if cached is not None:
        return dict(cached)
    for attempt in (0, 1):
        crumb = _yahoo_crumb(force=attempt == 1)
        params = {"modules": modules}
        if crumb:
            params["crumb"] = crumb
        try:
            payload = _get_json(
                f"https://query2.finance.yahoo.com/v10/finance/quoteSummary/{requests.utils.quote(symbol)}",
                params, timeout=TIMEOUT,
            )
            result = ((payload.get("quoteSummary") or {}).get("result") or [{}])[0]
            if result:
                _cache_put(key, dict(result))
                return dict(result)
        except Exception:  # noqa: BLE001
            continue
    return {}


def yahoo_timeseries(symbol: str, type_: str, years: int = 8) -> List[Tuple[date, float]]:
    """연간 재무 시계열 (EPS·자본총계·주식수 등). [(기준일, 값)] 오래된 순."""
    key = f"ts:{symbol}:{type_}:{years}"
    cached = _cache_get(key)
    if cached is not None:
        return list(cached)
    now = int(time.time())
    try:
        payload = _get_json(
            ("https://query1.finance.yahoo.com/ws/fundamentals-timeseries/v1/finance/"
             f"timeseries/{requests.utils.quote(symbol)}"),
            {"symbol": symbol, "type": type_, "merge": "false",
             "period1": now - years * 366 * 86400, "period2": now + 86400},
            timeout=TIMEOUT,
        )
    except Exception:  # noqa: BLE001
        return []
    out: List[Tuple[date, float]] = []
    for block in ((payload.get("timeseries") or {}).get("result") or []):
        for entry in block.get(type_) or []:
            as_of = str(entry.get("asOfDate") or "")
            value = _num((entry.get("reportedValue") or {}).get("raw"))
            if not as_of or value is None:
                continue
            try:
                out.append((datetime.strptime(as_of, "%Y-%m-%d").date(), value))
            except ValueError:
                continue
    out.sort(key=lambda item: item[0])
    if out:
        _cache_put(key, list(out))
    return out


def yahoo_bars(symbol: str, range_: str = "5y") -> List[Tuple[date, float]]:
    """일봉 종가 -> [(날짜, 종가)] 오래된 순."""
    key = f"bars:{symbol}:{range_}"
    cached = _cache_get(key)
    if cached is not None:
        return list(cached)
    try:
        payload = _get_json(
            f"https://query1.finance.yahoo.com/v8/finance/chart/{requests.utils.quote(symbol)}",
            {"range": range_, "interval": "1d"}, timeout=TIMEOUT,
        )
    except Exception:  # noqa: BLE001
        return []
    result = ((payload.get("chart") or {}).get("result") or [{}])[0]
    stamps = result.get("timestamp") or []
    closes = (((result.get("indicators") or {}).get("quote") or [{}])[0].get("close")) or []
    out: List[Tuple[date, float]] = []
    for stamp, close in zip(stamps, closes):
        if close is None:
            continue
        try:
            out.append((datetime.fromtimestamp(int(stamp), tz=None).date(), float(close)))
        except (ValueError, OSError):
            continue
    if out:
        _cache_put(key, list(out))
    return out


def yahoo_meta(symbol: str) -> Dict[str, Any]:
    try:
        payload = _get_json(
            f"https://query1.finance.yahoo.com/v8/finance/chart/{requests.utils.quote(symbol)}",
            {"range": "5d", "interval": "1d"}, timeout=TIMEOUT,
        )
    except Exception:  # noqa: BLE001
        return {}
    return (((payload.get("chart") or {}).get("result") or [{}])[0].get("meta")) or {}


def _exchange_label(name: str) -> str:
    """NasdaqGS -> NASDAQ 처럼 짧게."""
    text = (name or "").strip()
    low = text.lower()
    if low.startswith("nasdaq"):
        return "NASDAQ"
    if low.startswith("nyse"):
        return "NYSE"
    if low.startswith("amex") or low.startswith("nyse american"):
        return "AMEX"
    return text


def _pe_points(symbol: str) -> List[Tuple[date, float]]:
    """Yahoo 가 계산한 시점별 TTM PER — 관측일이 띄엄띄엄하지만 실제 배수다."""
    points = yahoo_timeseries(symbol, "trailingPeRatio", years=8)
    out: List[Tuple[date, float]] = []
    for day, value in points:
        if value is not None and value > 0:
            out.append((day, value))
    return out


# --------------------------------------------------------------------------
# 네이버 금융 (한국)
# --------------------------------------------------------------------------
NAVER_INTEGRATION = "https://m.stock.naver.com/api/stock/{code}/integration"
NAVER_BASIC = "https://m.stock.naver.com/api/stock/{code}/basic"
NAVER_FINANCE = "https://m.stock.naver.com/api/stock/{code}/finance/{period}"
NAVER_RESEARCH = "https://m.stock.naver.com/api/research/company/{rid}"


def naver_basic(code: str) -> Dict[str, Any]:
    """거래소 이름(KOSPI/KOSDAQ)·시장 상태 — 실패해도 화면은 그대로 뜨게 빈 dict."""
    key = f"naver:basic:{code}"
    cached = _cache_get(key)
    if cached is not None:
        return dict(cached)
    try:
        payload = _get_json(NAVER_BASIC.format(code=code), timeout=AUX_TIMEOUT)
    except Exception:  # noqa: BLE001
        return {}
    if isinstance(payload, dict):
        _cache_put(key, payload)
        return dict(payload)
    return {}


def naver_integration(code: str) -> Dict[str, Any]:
    key = f"naver:int:{code}"
    cached = _cache_get(key)
    if cached is not None:
        return dict(cached)
    try:
        payload = _get_json(NAVER_INTEGRATION.format(code=code), timeout=TIMEOUT)
    except Exception as exc:  # noqa: BLE001
        raise DashboardError(f"네이버 금융 통합 정보를 받지 못했습니다 ({exc.__class__.__name__})") from exc
    if not isinstance(payload, dict):
        raise DashboardError("네이버 금융 응답 형식이 예상과 다릅니다.")
    _cache_put(key, payload)
    return dict(payload)


def _naver_infos(payload: Dict[str, Any]) -> Dict[str, str]:
    return {str(i.get("code") or ""): str(i.get("value") or "")
            for i in (payload.get("totalInfos") or []) if i.get("code")}


@dataclass
class YearPoint:
    """연간 실적 한 해 (한국: 네이버 금융 재무, 미국: Yahoo).

    금액 단위: revenue·op_profit·net_income은 화면·시총과 같은 **원(KRW)/달러(USD)** 단위다.
    네이버 `/finance/annual`은 손익 금액을 **억원**으로 주므로(2026-11-29 현대차 화면에서
    1,862,545억원이 '0억원'으로 찍힌 사고) 파싱할 때 원으로 환산해 담는다.
    EPS·BPS·DPS는 원, op_margin·roe·debt_ratio·current_ratio·per·pbr은 % 또는 배다.
    """

    year: int
    label: str
    revenue: Optional[float] = None
    op_profit: Optional[float] = None
    net_income: Optional[float] = None
    op_margin: Optional[float] = None
    roe: Optional[float] = None
    debt_ratio: Optional[float] = None
    current_ratio: Optional[float] = None
    eps: Optional[float] = None
    bps: Optional[float] = None
    per: Optional[float] = None
    pbr: Optional[float] = None
    dps: Optional[float] = None
    consensus: bool = False

    @property
    def computed_margin(self) -> Optional[float]:
        if self.op_margin is not None:
            return self.op_margin
        return _safe_div(self.op_profit, self.revenue) and _safe_div(self.op_profit, self.revenue) * 100.0


def naver_annual_points(code: str) -> List[YearPoint]:
    """네이버 금융 annual 재무 -> 연간 포인트(오래된 순). 실패하면 [].

    ⚠️ 네이버 `/finance/annual`의 행마다 단위가 다르다.
      · 매출액·영업이익·당기순이익: **억원**  → YearPoint에는 원으로 환산해 담는다
      · EPS·BPS·주당배당금: 원 그대로
      · 영업이익률·ROE·부채비율·당좌비율·PER·PBR: % 또는 배 그대로
    금액을 억원인 채로 두면 fmt_money()가 또 1e8로 나누어 '0억원'이 된다
    (2026-11-29 사용자 화면: 현대차 2025년 매출 1,862,545억원 -> 0억원).
    """
    key = f"naver:annual:{code}"
    cached = _cache_get(key)
    if cached is not None:
        return list(cached)
    try:
        payload = _get_json(NAVER_FINANCE.format(code=code, period="annual"), timeout=TIMEOUT)
    except Exception:  # noqa: BLE001
        return []
    info = (payload or {}).get("financeInfo") or {}
    titles = info.get("trTitleList") or []
    rows = info.get("rowList") or []
    by_title = {str(r.get("title") or "").strip(): r.get("columns") or {} for r in rows}

    def cell(title: str, key_: str) -> Optional[float]:
        return _num((by_title.get(title) or {}).get(key_, {}).get("value"))

    def money(title: str, key_: str) -> Optional[float]:
        """억원으로 오는 손익 금액 -> 원."""
        value = cell(title, key_)
        return None if value is None else value * EOK_WON

    out: List[YearPoint] = []
    for title in titles:
        key_ = str(title.get("key") or "")
        label = str(title.get("title") or "").rstrip(".")
        if not key_ or not label:
            continue
        year_text = re.match(r"(\d{4})", label)
        if not year_text:
            continue
        revenue = money("매출액", key_) or money("영업수익", key_) or money("수익(매출액)", key_)
        op_profit = money("영업이익", key_)
        if revenue is None and op_profit is None:
            continue
        out.append(YearPoint(
            year=int(year_text.group(1)),
            label=label,
            revenue=revenue,
            op_profit=op_profit,
            net_income=money("당기순이익", key_),
            op_margin=cell("영업이익률", key_),
            roe=cell("ROE", key_),
            debt_ratio=cell("부채비율", key_),
            current_ratio=cell("당좌비율", key_),
            eps=cell("EPS", key_),
            bps=cell("BPS", key_),
            per=cell("PER", key_),
            pbr=cell("PBR", key_),
            dps=cell("주당배당금", key_),
            consensus=str(title.get("isConsensus") or "N") == "Y",
        ))
    out.sort(key=lambda p: p.year)
    if out:
        _cache_put(key, list(out))
    return out


@dataclass
class Opinion:
    broker: str
    date: date
    target: Optional[float]
    opinion: str


def naver_opinions(code: str, researches: Sequence[dict], limit: int = 8) -> List[Opinion]:
    """최근 리서치들의 목표주가·투자의견. (개별 조회는 가볍다)"""
    ids = [r.get("id") for r in (researches or []) if r.get("id")][:limit]
    if not ids:
        return []
    key = f"naver:opinion:{code}:{','.join(str(i) for i in ids)}"
    cached = _cache_get(key)
    if cached is not None:
        return list(cached)

    def one(rid: Any) -> Optional[Opinion]:
        try:
            payload = _get_json(NAVER_RESEARCH.format(rid=rid), timeout=AUX_TIMEOUT)
        except Exception:  # noqa: BLE001
            return None
        body = (payload or {}).get("researchContent") or {}
        target = _num(body.get("goalPrice"))
        stamp = str(body.get("writeDate") or "")
        try:
            when = datetime.strptime(stamp, "%Y-%m-%d").date()
        except ValueError:
            when = date.today()
        return Opinion(
            broker=str(body.get("brokerName") or ""),
            date=when,
            target=target,
            opinion=str(body.get("opinion") or ""),
        )

    out: List[Opinion] = []
    with ThreadPoolExecutor(max_workers=min(6, len(ids))) as pool:
        for item in pool.map(one, ids):
            if item is not None:
                out.append(item)
    out.sort(key=lambda o: o.date, reverse=True)
    if out:
        _cache_put(key, list(out))
    return out


def naver_peer_pers(peers: Sequence[dict], limit: int = 8) -> List[Tuple[str, Optional[float]]]:
    """동종업종 종목들의 PER — 네이버 통합 정보의 per 필드."""
    items = [p for p in (peers or []) if p.get("itemCode")][:limit]
    if not items:
        return []
    key = "naver:peers:" + ",".join(str(p.get("itemCode")) for p in items)
    cached = _cache_get(key)
    if cached is not None:
        return list(cached)

    def one(peer: dict) -> Tuple[str, Optional[float]]:
        try:
            payload = _get_json(NAVER_INTEGRATION.format(code=peer["itemCode"]),
                                timeout=AUX_TIMEOUT)
            per = _num(_naver_infos(payload).get("per"))
        except Exception:  # noqa: BLE001
            per = None
        return str(peer.get("stockName") or peer.get("itemCode")), per

    with ThreadPoolExecutor(max_workers=min(6, len(items))) as pool:
        out = list(pool.map(one, items))
    _cache_put(key, list(out))
    return out


# --------------------------------------------------------------------------
# 미국 동종업종 대표 종목 (Yahoo 업종명 -> 티커)
# --------------------------------------------------------------------------
US_INDUSTRY_PEERS: Dict[str, List[str]] = {
    "Semiconductors": ["AMD", "AVGO", "TXN", "QCOM", "MU", "AMAT", "LRCX", "ADI"],
    "Semiconductor Equipment & Materials": ["AMAT", "LRCX", "KLAC", "ASML", "TER"],
    "Consumer Electronics": ["AAPL", "DELL", "HPQ", "WHR", "SONY"],
    "Software—Infrastructure": ["MSFT", "ORCL", "CRM", "NOW", "SNOW"],
    "Software—Application": ["ADBE", "INTU", "WDAY", "CRWD", "DDOG"],
    "Internet Content & Information": ["GOOGL", "META", "PINS", "SNAP", "BIDU"],
    "Auto Manufacturers": ["TSLA", "GM", "F", "RIVN", "LCID"],
    "Banks—Diversified": ["JPM", "BAC", "C", "WFC", "USB"],
    "Drug Manufacturers—General": ["JNJ", "PFE", "MRK", "ABBV", "LLY"],
    "Oil & Gas Integrated": ["XOM", "CVX", "BP", "SHEL", "COP"],
    "Aerospace & Defense": ["BA", "LMT", "RTX", "GD", "NOC"],
    "Telecom Services": ["T", "VZ", "TMUS", "CMCSA"],
    "Discount Stores": ["WMT", "COST", "TGT", "DG"],
    "Beverages—Non-Alcoholic": ["KO", "PEP", "MNST", "KDP"],
    "Household & Personal Products": ["PG", "CL", "KMB", "EL"],
    "Retail—Internet": ["AMZN", "BABA", "ETSY", "EBAY"],
    "Medical Devices": ["MDT", "ABT", "SYK", "BSX"],
    "Capital Markets": ["GS", "MS", "SCHW", "BLK"],
    "Insurance—Diversified": ["BRK-B", "AIG", "MET", "PRU"],
    "Utilities—Regulated Electric": ["NEE", "DUK", "SO", "AEP"],
    "Specialty Chemicals": ["LIN", "APD", "DD", "PPG", "EMN"],
    "Chemicals": ["LIN", "DOW", "LYB", "CE", "PPG"],
    "Steel": ["NUE", "STLD", "CLF", "X"],
}

US_SECTOR_PEERS: Dict[str, List[str]] = {
    "Technology": ["AAPL", "MSFT", "NVDA", "AVGO", "ORCL", "CRM"],
    "Financial Services": ["JPM", "V", "MA", "BAC", "GS"],
    "Healthcare": ["LLY", "UNH", "JNJ", "MRK", "ABBV"],
    "Consumer Cyclical": ["AMZN", "TSLA", "HD", "MCD", "NKE"],
    "Industrials": ["CAT", "GE", "HON", "UNP", "BA"],
    "Communication Services": ["GOOGL", "META", "NFLX", "DIS", "TMUS"],
    "Consumer Defensive": ["WMT", "PG", "KO", "PEP", "COST"],
    "Energy": ["XOM", "CVX", "COP", "SLB", "EOG"],
    "Basic Materials": ["LIN", "SHW", "FCX", "NEM", "DOW"],
    "Utilities": ["NEE", "DUK", "SO", "AEP", "EXC"],
    "Real Estate": ["PLD", "AMT", "EQIX", "SPG", "O"],
}


def us_peer_pers(industry: str, sector: str, exclude: str, limit: int = 6) -> Tuple[List[Tuple[str, Optional[float]]], str]:
    """업종 대표 종목 PER 목록과 비교 기준 라벨."""
    peers = US_INDUSTRY_PEERS.get(industry or "")
    label = f"{industry} 대표 {len(peers)}종목" if peers else ""
    if not peers:
        peers = US_SECTOR_PEERS.get(sector or "", [])
        label = f"{sector} 섹터 대표 {len(peers)}종목" if peers else ""
    peers = [p for p in peers if p.upper() != exclude.upper()][:limit]
    if not peers:
        return [], ""
    key = "us:peers:" + ",".join(peers)
    cached = _cache_get(key)
    if cached is not None:
        return list(cached), label

    def one(ticker: str) -> Tuple[str, Optional[float]]:
        summary = yahoo_quote_summary(ticker, "summaryDetail")
        per = _num(((summary.get("summaryDetail") or {}).get("trailingPE")))
        return ticker, per

    with ThreadPoolExecutor(max_workers=min(6, len(peers))) as pool:
        out = list(pool.map(one, peers))
    _cache_put(key, list(out))
    return out, label


# --------------------------------------------------------------------------
# 점수
# --------------------------------------------------------------------------
@dataclass
class ScoreItem:
    key: str
    icon: str
    label: str
    value: Optional[float]
    detail: str
    weight: float


@dataclass
class ScoreCard:
    total: Optional[float]
    grade: str
    items: List[ScoreItem]
    note: str
    scored: int


def _grade(total: Optional[float]) -> str:
    if total is None:
        return "-"
    if total >= 80:
        return "매우 우수"
    if total >= 65:
        return "우수"
    if total >= 50:
        return "보통"
    if total >= 35:
        return "주의"
    return "취약"


def compute_score(metrics: Dict[str, Optional[float]]) -> ScoreCard:
    """4대 항목(수익성·성장성·안정성·주주환원) 0~100 점.

    metrics 키 (모두 퍼센트 기준):
      roe, op_margin, revenue_growth, earnings_growth,
      debt_ratio(부채비율 %), current_ratio(당좌·유동비율 %),
      dividend_yield(%), payout_ratio(%)
    """
    roe = metrics.get("roe")
    margin = metrics.get("op_margin")
    revenue_growth = metrics.get("revenue_growth")
    earnings_growth = metrics.get("earnings_growth")
    debt = metrics.get("debt_ratio")
    current = metrics.get("current_ratio")
    div_yield = metrics.get("dividend_yield")
    payout = metrics.get("payout_ratio")

    profitability = _avg([_ramp(roe, 0, 25), _ramp(margin, 0, 25)], [0.6, 0.4])
    growth = _avg([_ramp(revenue_growth, -20, 30), _ramp(earnings_growth, -30, 40)], [0.5, 0.5])
    stability = _avg([_ramp(debt, 250, 20), _ramp(current, 50, 200)], [0.6, 0.4])
    # 무배당이면 0점이 아니라 '환원 없음'을 낮게 반영한다 (배당 없이 자사주만 쓰는 회사 감안)
    yield_score = _ramp(div_yield, 0.0, 4.0) if div_yield is not None else None
    if yield_score is not None and div_yield is not None and div_yield <= 0.01:
        yield_score = 8.0
    payout_score = _ramp(payout, 0, 60)
    shareholder = _avg([yield_score, payout_score], [0.6, 0.4])

    items = [
        ScoreItem("profit", "💵", "수익성", profitability,
                  f"ROE {fmt_pct(roe)} · 영업이익률 {fmt_pct(margin)}", 0.30),
        ScoreItem("growth", "🚀", "성장성", growth,
                  f"매출 {fmt_pct(revenue_growth, signed=True)} · 순이익 "
                  f"{fmt_pct(earnings_growth, signed=True)} (전년 대비)", 0.25),
        ScoreItem("safety", "🛡️", "안정성", stability,
                  f"부채비율 {fmt_pct(debt, 0)} · 유동비율 {fmt_pct(current, 0)}", 0.25),
        ScoreItem("return", "🎁", "주주환원", shareholder,
                  f"배당수익률 {fmt_pct(div_yield)} · 배당성향 {fmt_pct(payout, 0)}", 0.20),
    ]
    total = _avg([i.value for i in items], [i.weight for i in items])
    scored = sum(1 for i in items if i.value is not None)
    missing = [i.label for i in items if i.value is None]
    note = ("4개 항목 모두 채점" if scored == 4 else
            f"{scored}개 항목 채점" + (f" · {', '.join(missing)} 자료 없음" if missing else ""))
    return ScoreCard(total=total, grade=_grade(total), items=items, note=note, scored=scored)


# --------------------------------------------------------------------------
# 스냅샷
# --------------------------------------------------------------------------
@dataclass
class TargetConsensus:
    mean: Optional[float] = None
    high: Optional[float] = None
    low: Optional[float] = None
    count: int = 0
    opinion: str = ""            # 매수·중립·매도
    recommend_mean: Optional[float] = None
    source: str = ""
    asof: str = ""
    note: str = ""
    brokers: List[Opinion] = field(default_factory=list)

    @property
    def empty(self) -> bool:
        return self.mean is None and self.high is None and self.low is None


@dataclass
class CompanySnapshot:
    market: str                  # "US" | "KR"
    code: str
    name: str
    currency: str = "USD"
    exchange: str = ""
    sector: str = ""
    industry: str = ""
    price: Optional[float] = None
    change_pct: Optional[float] = None
    prev_close: Optional[float] = None
    high52: Optional[float] = None
    low52: Optional[float] = None
    market_cap: Optional[float] = None
    volume: Optional[float] = None
    per: Optional[float] = None
    forward_per: Optional[float] = None
    pbr: Optional[float] = None
    roe: Optional[float] = None
    eps: Optional[float] = None
    bps: Optional[float] = None
    dividend_yield: Optional[float] = None
    dividend_per_share: Optional[float] = None
    payout_ratio: Optional[float] = None
    ex_dividend: str = ""
    ev_ebitda: Optional[float] = None
    beta: Optional[float] = None
    op_margin: Optional[float] = None
    net_margin: Optional[float] = None
    gross_margin: Optional[float] = None
    revenue_growth: Optional[float] = None
    earnings_growth: Optional[float] = None
    debt_ratio: Optional[float] = None
    current_ratio: Optional[float] = None
    years: List[YearPoint] = field(default_factory=list)
    bars: List[Tuple[date, float]] = field(default_factory=list)
    pe_history: List[Tuple[date, float]] = field(default_factory=list)
    pbr_history: List[Tuple[date, float]] = field(default_factory=list)
    pe_position: Optional[float] = None      # 과거 대비 백분위
    pbr_position: Optional[float] = None
    peer_position: Optional[float] = None    # 업종 대비 백분위
    peer_median_per: Optional[float] = None
    peer_label: str = ""
    peer_count: int = 0
    peer_rows: List[Tuple[str, Optional[float]]] = field(default_factory=list)
    score: Optional[ScoreCard] = None
    target: TargetConsensus = field(default_factory=TargetConsensus)
    institutions_pct: Optional[float] = None
    insiders_pct: Optional[float] = None
    is_etf: bool = False
    sources: List[str] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)
    asof: str = ""

    # ---- 표시용 파생값
    @property
    def range_pct(self) -> Optional[float]:
        """52주 범위 안에서 현재가 위치(0~100)."""
        if self.price is None or self.high52 is None or self.low52 is None:
            return None
        span = self.high52 - self.low52
        if span <= 0:
            return None
        return max(0.0, min(100.0, (self.price - self.low52) / span * 100.0))

    @property
    def upside(self) -> Optional[float]:
        if self.target.mean is None or not self.price:
            return None
        return (self.target.mean / self.price - 1.0) * 100.0

    @property
    def price_text(self) -> str:
        return fmt_price(self.price, self.currency)

    @property
    def market_label(self) -> str:
        return "한국" if self.market == "KR" else "미국"


def _month_end_points(bars: Sequence[Tuple[date, float]], years: int = 5) -> List[Tuple[date, float]]:
    """일봉 -> 월말 종가(최근 N년)."""
    if not bars:
        return []
    newest = bars[-1][0]
    cut = date(newest.year - years, newest.month, 1)
    out: Dict[Tuple[int, int], Tuple[date, float]] = {}
    for day, close in bars:
        if day < cut:
            continue
        out[(day.year, day.month)] = (day, close)     # 마지막 값이 그 달 월말
    return [out[k] for k in sorted(out)]


def _multiple_history(bars: Sequence[Tuple[date, float]],
                      points: Sequence[Tuple[date, Optional[float]]],
                      lag_days: int = 90) -> List[Tuple[date, float]]:
    """월말 종가 ÷ (그 시점에 공시돼 있던) 연간 EPS·BPS -> 배수 시계열."""
    usable = sorted([(d, v) for d, v in points if v not in (None, 0)])
    if not usable or not bars:
        return []
    out: List[Tuple[date, float]] = []
    for day, close in _month_end_points(bars):
        base: Optional[float] = None
        for as_of, value in usable:
            if as_of + timedelta(days=lag_days) <= day:
                base = value
            else:
                break
        if base is None or base <= 0:
            continue
        out.append((day, close / base))
    return out


def _with_current_point(history: List[Tuple[date, float]],
                        bars: Sequence[Tuple[date, float]],
                        base: Optional[float]) -> List[Tuple[date, float]]:
    """마지막 달을 '오늘 종가 ÷ 현재 BPS'로 맞춘다 — 표시 중인 PBR과 같은 기준."""
    if not history or not bars or not base or base <= 0:
        return history
    today, close = bars[-1]
    return history[:-1] + [(today, close / float(base))]


def _history_before_current(history: Sequence[Tuple[date, float]]) -> List[Tuple[date, float]]:
    """백분위 계산에는 마지막(현재) 점을 빼서 미래를 섞지 않는다."""
    return list(history[:-1]) if len(history) > 1 else list(history)


def _year_growth(years: Sequence[YearPoint], attr: str) -> Optional[float]:
    """마지막 두 '실적 확정' 연도의 증가율(%)."""
    vals = [getattr(y, attr) for y in years if not y.consensus and getattr(y, attr) is not None]
    if len(vals) < 2 or vals[-2] in (None, 0):
        return None
    return (vals[-1] / vals[-2] - 1.0) * 100.0


def _opinion_label_us(key: str) -> str:
    return {
        "strong_buy": "적극 매수", "buy": "매수", "hold": "중립",
        "underperform": "비중 축소", "sell": "매도", "none": "",
    }.get(str(key or "").lower(), "")


def _opinion_from_mean(mean: Optional[float]) -> str:
    """1(매수)~5(매도) 척도 -> 말로."""
    if mean is None:
        return ""
    if mean <= 2.0:
        return "매수"
    if mean <= 3.0:
        return "중립"
    return "매도"


def build_us_snapshot(symbol: str, name: str = "") -> CompanySnapshot:
    """미국 종목 — Yahoo Finance."""
    symbol = (symbol or "").strip()
    if not symbol:
        raise DashboardError("미국 종목 티커가 비어 있습니다.")
    snap = CompanySnapshot(market="US", code=symbol, name=name or symbol, currency="USD")
    meta = yahoo_meta(symbol)
    if not meta:
        raise DashboardError(f"Yahoo Finance에서 {symbol} 시세를 받지 못했습니다.")
    snap.name = name or meta.get("longName") or meta.get("shortName") or symbol
    snap.exchange = _exchange_label(meta.get("fullExchangeName") or meta.get("exchangeName") or "")
    snap.price = _num(meta.get("regularMarketPrice"))
    snap.prev_close = _num(meta.get("previousClose"))
    snap.change_pct = _num(meta.get("regularMarketChangePercent"))
    snap.high52 = _num(meta.get("fiftyTwoWeekHigh"))
    snap.low52 = _num(meta.get("fiftyTwoWeekLow"))
    snap.volume = _num(meta.get("regularMarketVolume"))

    modules = ("summaryDetail,defaultKeyStatistics,financialData,price,assetProfile,"
               "majorHoldersBreakdown")
    summary = yahoo_quote_summary(symbol, modules)
    snap.sources.append("Yahoo Finance")
    if summary:
        detail = summary.get("summaryDetail") or {}
        key_stats = summary.get("defaultKeyStatistics") or {}
        fin = summary.get("financialData") or {}
        profile = summary.get("assetProfile") or {}
        price_mod = summary.get("price") or {}
        holders = summary.get("majorHoldersBreakdown") or {}

        snap.sector = str(profile.get("sector") or "")
        snap.industry = str(profile.get("industry") or "")
        snap.exchange = snap.exchange or _exchange_label(
            str(price_mod.get("fullExchangeName") or price_mod.get("exchangeName") or ""))
        snap.market_cap = _num(detail.get("marketCap")) or _num(price_mod.get("marketCap"))
        snap.per = _num(detail.get("trailingPE"))
        snap.forward_per = _num(detail.get("forwardPE"))
        snap.pbr = _num(key_stats.get("priceToBook"))
        snap.beta = _num(detail.get("beta"))
        snap.dividend_yield = _ratio_pct(detail.get("dividendYield"))
        snap.dividend_per_share = _num(detail.get("dividendRate"))
        snap.payout_ratio = _ratio_pct(detail.get("payoutRatio"))
        snap.ex_dividend = str(detail.get("exDividendDate") or "")
        if snap.ex_dividend.isdigit():
            try:
                snap.ex_dividend = datetime.fromtimestamp(int(snap.ex_dividend)).date().isoformat()
            except (ValueError, OSError):
                snap.ex_dividend = ""
        snap.ev_ebitda = _num(key_stats.get("enterpriseToEbitda"))
        snap.eps = _num(key_stats.get("trailingEps"))
        snap.bps = _num(key_stats.get("bookValue"))
        snap.roe = _ratio_pct(fin.get("returnOnEquity"))
        snap.gross_margin = _ratio_pct(fin.get("grossMargins"))
        snap.op_margin = _ratio_pct(fin.get("operatingMargins"))
        snap.net_margin = _ratio_pct(fin.get("profitMargins"))
        snap.revenue_growth = _ratio_pct(fin.get("revenueGrowth"))
        snap.earnings_growth = _ratio_pct(fin.get("earningsGrowth"))
        snap.debt_ratio = _pct(fin.get("debtToEquity"))          # Yahoo 도 % 단위
        current = _num(fin.get("currentRatio"))
        snap.current_ratio = current * 100.0 if current is not None else None
        snap.institutions_pct = _ratio_pct(holders.get("institutionsPercentHeld"))
        snap.insiders_pct = _ratio_pct(holders.get("insidersPercentHeld"))
        if snap.price is None:
            snap.price = _num(fin.get("currentPrice")) or _num(price_mod.get("regularMarketPrice"))
        if snap.high52 is None:
            snap.high52 = _num(detail.get("fiftyTwoWeekHigh"))
            snap.low52 = _num(detail.get("fiftyTwoWeekLow"))

        tgt = TargetConsensus(
            mean=_num(fin.get("targetMeanPrice")),
            high=_num(fin.get("targetHighPrice")),
            low=_num(fin.get("targetLowPrice")),
            count=int(_num(fin.get("numberOfAnalystOpinions")) or 0),
            opinion=_opinion_label_us(fin.get("recommendationKey")),
            recommend_mean=_num(fin.get("recommendationMean")),
            source="Yahoo Finance 애널리스트 컨센서스",
        )
        if not tgt.empty:
            snap.target = tgt
        if not profile and not fin:
            _warn(snap.warnings, "Yahoo 상세 지표를 일부 받지 못했습니다")
    else:
        _warn(snap.warnings, "Yahoo 상세 지표(quoteSummary)를 받지 못해 일부 항목이 비어 있습니다")

    # ---- 5년 시세 + 과거 배수
    snap.bars = yahoo_bars(symbol, "5y")
    if snap.bars:
        snap.price = snap.price or snap.bars[-1][1]
        snap.asof = snap.bars[-1][0].isoformat()
        if len(snap.bars) >= 2:
            snap.prev_close = snap.bars[-2][1]
            if snap.prev_close:
                snap.change_pct = (snap.price / snap.prev_close - 1.0) * 100.0
    eps_series = yahoo_timeseries(symbol, "annualDilutedEPS", years=8)
    equity_series = yahoo_timeseries(symbol, "annualStockholdersEquity", years=8)
    share_series = yahoo_timeseries(symbol, "annualOrdinarySharesNumber", years=8)
    # PER 과거: Yahoo 가 계산한 TTM PER (실제 배수) → 연간 EPS 근사보다 정확하다
    snap.pe_history = _pe_points(symbol)
    if not snap.pe_history and eps_series:
        snap.pe_history = _multiple_history(snap.bars, eps_series, lag_days=75)
    snap.pe_position = _percentile([v for _, v in snap.pe_history], snap.per)
    if equity_series and share_series:
        by_date_equity = dict(equity_series)
        bps_points = []
        for day, shares in share_series:
            equity = by_date_equity.get(day)
            if equity and shares:
                bps_points.append((day, equity / shares))
        if bps_points:
            snap.pbr_history = _with_current_point(
                _multiple_history(snap.bars, bps_points, lag_days=75), snap.bars, snap.bps)
            snap.pbr_position = _percentile(
                [v for _, v in _history_before_current(snap.pbr_history)], snap.pbr)

    # ---- 연간 실적(차트·성장률 보조)
    revenue_series = yahoo_timeseries(symbol, "annualTotalRevenue", years=8)
    net_series = yahoo_timeseries(symbol, "annualNetIncome", years=8)
    op_series = yahoo_timeseries(symbol, "annualOperatingIncome", years=8)
    rev_map = dict(revenue_series)
    op_map = dict(op_series)
    net_map = dict(net_series)
    years: List[YearPoint] = []
    for as_of, eps in eps_series[-5:]:
        years.append(YearPoint(
            year=as_of.year,
            label=as_of.isoformat(),
            revenue=rev_map.get(as_of),
            op_profit=op_map.get(as_of),
            net_income=net_map.get(as_of),
            eps=eps,
        ))
    snap.years = years
    if snap.revenue_growth is None:
        snap.revenue_growth = _year_growth(years, "revenue")
    if snap.earnings_growth is None:
        growth_net = _year_growth(years, "net_income")
        snap.earnings_growth = growth_net

    # ---- 업종 대비
    peers, label = us_peer_pers(snap.industry, snap.sector, symbol)
    if peers:
        values = [p for _, p in peers if p is not None and p > 0]
        if len(values) >= 3:
            snap.peer_label = label
            snap.peer_rows = peers
            snap.peer_count = len(values)
            snap.peer_median_per = _median(values)
            snap.peer_position = _percentile(values + ([snap.per] if snap.per else []), snap.per) \
                if snap.per else None
        else:
            _warn(snap.warnings, "동종업종 PER 표본이 3개 미만이라 업종 비교를 생략했습니다")

    snap.score = compute_score({
        "roe": snap.roe, "op_margin": snap.op_margin,
        "revenue_growth": snap.revenue_growth, "earnings_growth": snap.earnings_growth,
        "debt_ratio": snap.debt_ratio, "current_ratio": snap.current_ratio,
        "dividend_yield": snap.dividend_yield, "payout_ratio": snap.payout_ratio,
    })
    is_etf = str(meta.get("instrumentType") or "").upper() == "ETF"
    snap.is_etf = is_etf
    if is_etf:
        _warn(snap.warnings, "ETF는 기업 재무제표가 없어 점수·목표주가를 표시하지 않습니다")
    return snap


def build_kr_snapshot(code: str, name: str = "") -> CompanySnapshot:
    """한국 종목 — 네이버 금융 + Yahoo 5년 시세."""
    code = (code or "").strip()
    if not re.fullmatch(r"\d{6}", code):
        raise DashboardError(f"국내 종목 코드가 아닙니다: {code}")
    payload = naver_integration(code)
    infos = _naver_infos(payload)
    snap = CompanySnapshot(market="KR", code=code, name=name or str(payload.get("stockName") or code),
                           currency="KRW")
    snap.name = name or str(payload.get("stockName") or code)
    snap.sources.append("네이버 금융")
    basic = naver_basic(code)
    snap.exchange = str(basic.get("stockExchangeName") or "")

    snap.price = _num(infos.get("lastClosePrice"))
    # integration 의 lastClosePrice 는 직전 거래일 종가인 경우가 있어 basic 의 현재가를 우선한다.
    basic_price = _num(basic.get("closePrice"))
    if basic_price is not None:
        snap.price = basic_price
    snap.high52 = _num(infos.get("highPriceOf52Weeks"))
    snap.low52 = _num(infos.get("lowPriceOf52Weeks"))
    market_cap_text = infos.get("marketValue") or ""
    snap.market_cap = _korean_money(market_cap_text)
    snap.volume = _num(infos.get("accumulatedTradingVolume"))
    snap.per = _num(infos.get("per"))
    snap.forward_per = _num(infos.get("cnsPer"))
    snap.pbr = _num(infos.get("pbr"))
    snap.eps = _num(infos.get("eps"))
    snap.bps = _num(infos.get("bps"))
    snap.dividend_yield = _num(infos.get("dividendYieldRatio"))
    snap.dividend_per_share = _num(infos.get("dividend"))

    # ---- 5년 시세
    yahoo_symbol = f"{code}.KS"
    bars = yahoo_bars(yahoo_symbol, "5y")
    if not bars:
        yahoo_symbol = f"{code}.KQ"
        bars = yahoo_bars(yahoo_symbol, "5y")
    snap.bars = bars
    if bars:
        snap.asof = bars[-1][0].isoformat()
        if snap.price is None:
            snap.price = bars[-1][1]
        naver_prev = _num(basic.get("compareToPreviousClosePrice"))
        naver_chg = _num(basic.get("fluctuationsRatio"))
        if snap.price is not None and naver_prev is not None and naver_chg is not None:
            snap.prev_close = snap.price - naver_prev
            snap.change_pct = naver_chg
        elif len(bars) >= 2:
            prev = bars[-2][1]
            snap.prev_close = prev
            snap.change_pct = (snap.price / prev - 1.0) * 100.0 if prev else None
        # 52주 최고·최저가 없으면 일봉에서
        last_year = [c for d, c in bars if d >= bars[-1][0] - timedelta(days=365)]
        if snap.high52 is None and last_year:
            snap.high52 = max(last_year)
        if snap.low52 is None and last_year:
            snap.low52 = min(last_year)

    # ---- 연간 재무
    years = naver_annual_points(code)
    snap.years = years
    actual = [y for y in years if not y.consensus]
    latest = actual[-1] if actual else (years[-1] if years else None)
    if latest:
        snap.roe = latest.roe
        snap.op_margin = latest.op_margin
        snap.debt_ratio = latest.debt_ratio
        snap.current_ratio = latest.current_ratio
        if latest.eps:
            snap.eps = snap.eps or latest.eps
        if latest.bps:
            snap.bps = snap.bps or latest.bps
        if latest.dps:
            snap.dividend_per_share = snap.dividend_per_share or latest.dps
        snap.net_margin = _safe_div(latest.net_income, latest.revenue)
        snap.net_margin = snap.net_margin * 100.0 if snap.net_margin is not None else None
        snap.dividend_yield = snap.dividend_yield or _safe_div(
            (latest.dps or 0) * 100.0, snap.price)
        if snap.dividend_yield is not None and snap.dividend_yield > 50:
            snap.dividend_yield = None
        snap.payout_ratio = _safe_div((latest.dps or 0) * 100.0, latest.eps) \
            if latest.dps and latest.eps and latest.eps > 0 else None
    snap.revenue_growth = _year_growth(years, "revenue")
    snap.earnings_growth = _year_growth(years, "net_income")

    # ---- 과거 배수 위치
    if bars and years:
        bps_points = [(date(y.year, 12, 31), y.bps) for y in years if y.bps]
        snap.pe_history = _pe_points(yahoo_symbol)
        if not snap.pe_history:
            eps_points = [(date(y.year, 12, 31), y.eps) for y in years if y.eps]
            snap.pe_history = _multiple_history(bars, eps_points, lag_days=90)
        snap.pbr_history = _with_current_point(
            _multiple_history(bars, bps_points, lag_days=90), snap.bars, snap.bps)
        snap.pe_position = _percentile([v for _, v in snap.pe_history], snap.per)
        snap.pbr_position = _percentile([v for _, v in _history_before_current(snap.pbr_history)],
                                        snap.pbr)

    # ---- 동종업종 대비
    peers = payload.get("industryCompareInfo") or []
    peer_rows = naver_peer_pers(peers)
    values = [p for _, p in peer_rows if p is not None and p > 0]
    if len(values) >= 3:
        snap.peer_rows = peer_rows
        snap.peer_count = len(values)
        snap.peer_median_per = _median(values)
        snap.peer_label = f"네이버 동일업종 {len(peer_rows)}종목"
        if snap.per:
            snap.peer_position = _percentile(values + [snap.per], snap.per)

    # ---- 목표주가(컨센서스 + 최근 리포트)
    consensus = payload.get("consensusInfo") or {}
    mean = _num(consensus.get("priceTargetMean"))
    recommend = _num(consensus.get("recommendMean"))
    opinions = naver_opinions(code, payload.get("researches") or [])
    targets = [o.target for o in opinions if o.target]
    if mean or targets:
        high = max(targets) if targets else None
        low = min(targets) if targets else None
        snap.target = TargetConsensus(
            mean=mean or (_median(targets) if targets else None),
            high=high, low=low,
            count=len(targets) or (1 if mean else 0),
            opinion=_opinion_from_mean(recommend),
            recommend_mean=recommend,
            source="네이버 금융 컨센서스",
            asof=str(consensus.get("createDate") or ""),
            brokers=opinions,
        )
        snap.sources.append("네이버 금융 리서치")
        if high is not None and mean is not None and high < mean:
            snap.target.high = max(high, mean)
        if low is not None and mean is not None and low > mean:
            snap.target.low = min(low, mean)

    snap.score = compute_score({
        "roe": snap.roe, "op_margin": snap.op_margin,
        "revenue_growth": snap.revenue_growth, "earnings_growth": snap.earnings_growth,
        "debt_ratio": snap.debt_ratio, "current_ratio": snap.current_ratio,
        "dividend_yield": snap.dividend_yield, "payout_ratio": snap.payout_ratio,
    })
    snap.sources.append("Yahoo Finance(5년 시세)")
    if str(payload.get("stockEndType") or "").lower() in {"etf", "index"}:
        snap.is_etf = True
        _warn(snap.warnings, "ETF는 기업 재무제표가 없어 점수·목표주가를 표시하지 않습니다")
    return snap


def _korean_money(text: str) -> Optional[float]:
    """'1,049조 4,070억' -> 원 단위 숫자."""
    if not text:
        return None
    total = 0.0
    hit = False
    jo = re.search(r"([\d,\.]+)\s*조", text)
    if jo:
        total += float(jo.group(1).replace(",", "")) * 1e12
        hit = True
    eok = re.search(r"([\d,\.]+)\s*억", text)
    if eok:
        total += float(eok.group(1).replace(",", "")) * 1e8
        hit = True
    if hit:
        return total
    return _num(text)


def build_snapshot(meta: Dict[str, Any]) -> CompanySnapshot:
    """app.py 의 카드 메타 -> 종합 분석 스냅샷."""
    market = str(meta.get("market") or "")
    kind = str(meta.get("kind") or "")
    if kind == "지수":
        raise DashboardError("지수는 종합 분석 대상이 아닙니다.")
    code = str(meta.get("code") or "")
    name = str(meta.get("name") or "")
    if market == "한국":
        return build_kr_snapshot(code, name)
    symbol = str(meta.get("symbol") or code)
    return build_us_snapshot(symbol, name)


# --------------------------------------------------------------------------
# 차트
# --------------------------------------------------------------------------
def _base_layout(fig: go.Figure, height: int = 250) -> go.Figure:
    fig.update_layout(
        height=height,
        margin=dict(l=6, r=6, t=26, b=6),
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        font=dict(family=FONT, size=10, color=MUTED),
        showlegend=False,
        hovermode="x unified",
    )
    fig.update_xaxes(showgrid=False, zeroline=False, linecolor="rgba(0,0,0,0)",
                     tickfont=dict(size=9, color=DIM), ticks="")
    fig.update_yaxes(showgrid=True, gridcolor="rgba(255,255,255,.045)", zeroline=False,
                     tickfont=dict(size=9, color=DIM), ticks="")
    return fig


def build_pe_history_figure(snap: CompanySnapshot) -> Optional[go.Figure]:
    """과거 PER 추이 + 중앙값 + 현재 위치."""
    hist = snap.pe_history
    if len(hist) < 3:
        return None
    xs = [d for d, _ in hist]
    ys = [v for _, v in hist]
    median = _median(ys)
    sparse = len(hist) < 8
    fig = go.Figure()
    fig.add_trace(go.Scatter(
        x=xs, y=ys, mode="lines+markers" if sparse else "lines", name="PER",
        line=dict(color=GOLD, width=2),
        marker=dict(size=4, color=GOLD) if sparse else None,
        fill="tozeroy", fillcolor="rgba(198,242,78,.07)",
        hovertemplate="%{x|%Y.%m} · %{y:.1f}배<extra></extra>",
    ))
    if median:
        fig.add_hline(y=median, line=dict(color="rgba(237,244,239,.35)", width=1, dash="dot"))
    if snap.per:
        fig.add_trace(go.Scatter(
            x=[xs[-1]], y=[snap.per], mode="markers", name="현재",
            marker=dict(color=UP, size=7, line=dict(color="#0A0C0B", width=2)),
            hovertemplate="현재 %{y:.1f}배<extra></extra>",
        ))
    _base_layout(fig, 232)
    fig.update_yaxes(title_text="PER(배)", title_font=dict(size=9, color=DIM), tickformat=".0f")
    fig.update_xaxes(nticks=4, tickformat="%y.%m")
    fig.add_annotation(x=1, y=1.13, xref="paper", yref="paper", xanchor="right",
                       text=(f"중앙값 {median:,.1f}배" if median else ""),
                       showarrow=False, font=dict(size=9, color=MUTED))
    return fig


def build_target_band_figure(snap: CompanySnapshot) -> Optional[go.Figure]:
    """최근 12개월 주가 + 목표주가 상단·평균·하단 밴드."""
    if not snap.bars:
        return None
    newest = snap.bars[-1][0]
    cut = newest - timedelta(days=365)
    window = [(d, c) for d, c in snap.bars if d >= cut]
    if len(window) < 20:
        window = snap.bars[-60:]
    xs = [d for d, _ in window]
    ys = [c for _, c in window]
    tgt = snap.target
    fig = go.Figure()
    if tgt.low and tgt.high and tgt.high > tgt.low:
        fig.add_hrect(y0=tgt.low, y1=tgt.high, fillcolor="rgba(198,242,78,.055)",
                      line_width=0, layer="below")
    fig.add_trace(go.Scatter(
        x=xs, y=ys, mode="lines", name="종가",
        line=dict(color="#D2E0D9", width=2),
        fill="tozeroy", fillcolor="rgba(120,138,130,.08)",
        hovertemplate="%{x|%Y.%m.%d} · %{y:,.2f}<extra></extra>",
    ))
    if snap.price:
        fig.add_trace(go.Scatter(
            x=[xs[-1]], y=[snap.price], mode="markers", name="현재",
            marker=dict(color="#FFFFFF", size=6, line=dict(color=BG, width=2)),
            hovertemplate="현재 %{y:,.2f}<extra></extra>",
        ))
    lines = [
        (tgt.high, "상단", DOWN if snap.market == "KR" else "#FF83BE"),
        (tgt.mean, "평균", GOLD),
        (tgt.low, "하단", "#93A49C"),
    ]
    for value, label, color in lines:
        if not value:
            continue
        fig.add_hline(y=value, line=dict(color=color, width=1.1, dash="dash"))
        fig.add_annotation(x=0.01, y=value, xref="paper", yref="y", xanchor="left",
                           yanchor="bottom", text=f"{label} {fmt_number(value, 0)}",
                           showarrow=False, font=dict(size=8, color=color))
    _base_layout(fig, 250)
    fig.update_layout(margin=dict(l=6, r=8, t=24, b=6))
    fig.update_yaxes(tickformat=",.0f")
    fig.update_xaxes(nticks=4, tickformat="%y.%m")
    return fig


# --------------------------------------------------------------------------
# HTML 조각
# --------------------------------------------------------------------------
def _tone_class(value: Optional[float]) -> str:
    if value is None:
        return "flat"
    return "up" if value > 0 else ("down" if value < 0 else "flat")


def header_html(snap: CompanySnapshot) -> str:
    chg = fmt_pct(snap.change_pct, 2, signed=True)
    badges = [snap.exchange or snap.market_label]
    if snap.sector:
        badges.append(snap.sector)
    if snap.industry and snap.industry != snap.sector:
        badges.append(snap.industry)
    badge_html = "".join(f'<span class="cd-tag">{esc(b)}</span>' for b in badges[:3])

    rng = snap.range_pct
    if rng is None:
        range_html = ""
    else:
        pos = max(0.0, min(100.0, rng))
        range_html = f"""
    <div class="cd-range">
      <div class="cd-range-top">
        <span class="cd-range-k">52주 최저 <b>{fmt_price(snap.low52, snap.currency)}</b></span>
        <span class="cd-range-pct">현재 {pos:.0f}%</span>
        <span class="cd-range-k">최고 <b>{fmt_price(snap.high52, snap.currency)}</b></span>
      </div>
      <div class="cd-range-track">
        <div class="cd-range-fill" style="width:{pos:.1f}%"></div>
        <div class="cd-range-dot" style="left:{pos:.1f}%"></div>
      </div>
    </div>"""

    sub = []
    if snap.prev_close:
        sub.append(f"전일 {fmt_price(snap.prev_close, snap.currency)}")
    if snap.market_cap:
        sub.append(f"시총 {fmt_money(snap.market_cap, snap.currency)}")
    if snap.asof:
        sub.append(f"{snap.asof} 종가")
    sub_html = " · ".join(sub)

    return clean_html(f"""
<div class="cd-head">
  <div class="cd-head-top">
    <div class="cd-name">{esc(snap.name)}<span class="cd-tick">{esc(snap.code)}</span></div>
    {badge_html}
  </div>
  <div class="cd-price-line">
    <span class="cd-price">{fmt_price(snap.price, snap.currency)}</span>
    <span class="cd-chg {_tone_class(snap.change_pct)}">{chg}</span>
  </div>
  <div class="cd-sub">{esc(sub_html)}</div>
  {range_html}
</div>""")


def gauge_html(pct: Optional[float], left: str = "낮음", mid: str = "적정",
               right: str = "높음") -> str:
    """낮음·적정·높음 3구간 트랙 위에 현재 위치 포인터."""
    if pct is None:
        return (f'<div class="cd-gauge na"><div class="cd-gauge-track">'
                f'<div class="cd-gauge-seg s1"></div><div class="cd-gauge-seg s2"></div>'
                f'<div class="cd-gauge-seg s3"></div></div>'
                f'<div class="cd-gauge-labels"><span>{esc(left)}</span><span>{esc(mid)}</span>'
                f'<span>{esc(right)}</span></div></div>')
    pos = max(0.0, min(100.0, pct))
    return clean_html(f"""
<div class="cd-gauge">
  <div class="cd-gauge-track">
    <div class="cd-gauge-seg s1"></div><div class="cd-gauge-seg s2"></div><div class="cd-gauge-seg s3"></div>
    <div class="cd-gauge-dot" style="left:{pos:.1f}%"></div>
  </div>
  <div class="cd-gauge-labels"><span>{esc(left)}</span><span>{esc(mid)}</span><span>{esc(right)}</span></div>
</div>""")


def score_html(snap: CompanySnapshot) -> str:
    """재무 건전성 점수 — 반원 게이지 + 4대 항목 막대."""
    card = snap.score
    if card is None or card.total is None:
        return ('<div class="cd-empty">점수를 낼 재무 지표가 부족합니다. '
                'ETF·지수이거나 재무 자료가 없는 종목입니다.</div>')

    total = card.total
    # 반원 게이지 (SVG) — 0~100
    radius = 62
    circ = math.pi * radius              # 반원 길이
    filled = circ * (total / 100.0)
    track_color = "rgba(255,255,255,.07)"
    color = GOLD if total >= 50 else "#F0A45A" if total >= 35 else "#55EDAD"
    gauge = f"""
<svg class="cd-gauge-arc" viewBox="0 0 160 92" width="160" height="92" aria-hidden="true">
  <path d="M18 82 A62 62 0 0 1 142 82" fill="none" stroke="{track_color}" stroke-width="12"
        stroke-linecap="round"/>
  <path d="M18 82 A62 62 0 0 1 142 82" fill="none" stroke="{color}" stroke-width="12"
        stroke-linecap="round" stroke-dasharray="{filled:.1f} {circ:.1f}"/>
  <circle cx="18" cy="82" r="2.2" fill="rgba(255,255,255,.25)"/>
  <circle cx="80" cy="20" r="2.2" fill="rgba(255,255,255,.25)"/>
  <circle cx="142" cy="82" r="2.2" fill="rgba(255,255,255,.25)"/>
</svg>"""

    rows = ""
    for item in card.items:
        if item.value is None:
            bar = '<div class="cd-bar na"><span>자료 없음</span></div>'
            value_text = "-"
        else:
            width = max(2.0, min(100.0, item.value))
            bar = (f'<div class="cd-bar"><span style="width:{width:.1f}%"></span></div>')
            value_text = f"{item.value:.0f}"
        rows += f"""
    <div class="cd-score-row">
      <div class="cd-score-k"><span class="cd-ico">{item.icon}</span>{esc(item.label)}
        <span class="cd-score-v">{value_text}</span></div>
      {bar}
      <div class="cd-score-d">{esc(item.detail)}</div>
    </div>"""

    return clean_html(f"""
<div class="cd-card">
  <div class="cd-card-head"><span class="cd-card-t">🏅 재무 건전성 점수</span>
    <span class="cd-pill">{esc(card.grade)}</span></div>
  <div class="cd-score-hero">
    <div class="cd-score-gauge">{gauge}<div class="cd-score-num">{total:.0f}<span>/100</span></div></div>
    <div class="cd-score-side">
      <div class="cd-score-line">0~100점 · 4개 항목 가중 평균</div>
      <div class="cd-score-line dim">수익성 30% · 성장성 25% · 안정성 25% · 주주환원 20%</div>
      <div class="cd-score-line dim">{esc(card.note)}</div>
    </div>
  </div>
  <div class="cd-score-list">{rows}</div>
  <div class="cd-note">점수는 공개 재무제표 지표를 위 가중치로 환산한 참고값입니다. 업종·규모 차이는 반영하지 않습니다.</div>
</div>""")


def metric_cards_html(snap: CompanySnapshot) -> str:
    """가격·거래·재무 핵심 지표 미니 카드."""
    cards: List[Tuple[str, str, str]] = []
    cards.append(("💰", "시가총액", fmt_money(snap.market_cap, snap.currency)))
    if snap.range_pct is not None:
        cards.append(("📍", "52주 위치", f"{snap.range_pct:.0f}%"))
    cards.append(("📊", "PER", fmt_mult(snap.per)))
    cards.append(("🏷️", "PBR", fmt_mult(snap.pbr)))
    cards.append(("📈", "ROE", fmt_pct(snap.roe)))
    cards.append(("💵", "배당수익률", fmt_pct(snap.dividend_yield, 2)))
    if snap.eps is not None:
        cards.append(("🧾", "EPS", fmt_price(snap.eps, snap.currency)))
    if snap.volume:
        cards.append(("🔄", "거래량", f"{snap.volume / 1e6:,.1f}M" if snap.volume >= 1e6 else f"{snap.volume:,.0f}"))
    body = "".join(
        f'<div class="cd-metric"><div class="cd-metric-k">{icon} {esc(label)}</div>'
        f'<div class="cd-metric-v">{esc(value)}</div></div>'
        for icon, label, value in cards
    )
    return clean_html(f'<div class="cd-metrics">{body}</div>')


def position_rows_html(snap: CompanySnapshot) -> str:
    """밸류에이션 위치 — 과거 대비 / 동종업종 대비."""
    rows = []

    hist_note = f"최근 {len(snap.pe_history)}개월" if snap.pe_history else "자료 없음"
    badge, tone = _position(snap.pe_position)
    median = _median([v for _, v in snap.pe_history]) if snap.pe_history else None
    rows.append(f"""
  <div class="cd-pos">
    <div class="cd-pos-top">
      <span class="cd-pos-t">🕰️ 과거 대비 PER</span>
      <span class="cd-badge {tone}">{esc(badge)}</span>
    </div>
    {gauge_html(snap.pe_position)}
    <div class="cd-pos-foot"><span>현재 <b>{fmt_mult(snap.per)}</b></span>
      <span>중앙값 {fmt_mult(median)}</span><span>{esc(hist_note)}</span></div>
  </div>""")

    if snap.peer_median_per is not None and snap.peer_count:
        badge, tone = _position(snap.peer_position)
        rows.append(f"""
  <div class="cd-pos">
    <div class="cd-pos-top">
      <span class="cd-pos-t">🏭 동종업종 대비 PER</span>
      <span class="cd-badge {tone}">{esc(badge)}</span>
    </div>
    {gauge_html(snap.peer_position)}
    <div class="cd-pos-foot"><span>현재 <b>{fmt_mult(snap.per)}</b></span>
      <span>업종 중앙값 {fmt_mult(snap.peer_median_per)}</span>
      <span>{esc(snap.peer_label)}</span></div>
  </div>""")
    else:
        rows.append("""
  <div class="cd-pos">
    <div class="cd-pos-top"><span class="cd-pos-t">🏭 동종업종 대비 PER</span>
      <span class="cd-badge na">비교 불가</span></div>
    <div class="cd-pos-foot"><span>동종업종 PER 자료를 찾지 못했습니다</span></div>
  </div>""")

    if snap.pbr_position is not None:
        badge, tone = _position(snap.pbr_position)
        pbr_median = _median([v for _, v in snap.pbr_history])
        rows.append(f"""
  <div class="cd-pos">
    <div class="cd-pos-top"><span class="cd-pos-t">📚 과거 대비 PBR</span>
      <span class="cd-badge {tone}">{esc(badge)}</span></div>
    {gauge_html(snap.pbr_position)}
    <div class="cd-pos-foot"><span>현재 <b>{fmt_mult(snap.pbr)}</b></span>
      <span>중앙값 {fmt_mult(pbr_median)}</span>
      <span>최근 {len(snap.pbr_history)}개월</span></div>
  </div>""")
    return clean_html("".join(rows))


def valuation_cards_html(snap: CompanySnapshot) -> str:
    """PER·PBR·ROE·배당 + Forward PER·EV/EBITDA."""
    cards = [
        ("📊", "현재 PER", fmt_mult(snap.per), "최근 12개월 실적"),
        ("⏭️", "Forward PER", fmt_mult(snap.forward_per),
         "컨센서스 EPS 기준" if snap.forward_per else "자료 없음"),
        ("🏷️", "PBR", fmt_mult(snap.pbr), f"BPS {fmt_price(snap.bps, snap.currency)}"),        ("📈", "ROE", fmt_pct(snap.roe), "자기자본이익률"),
        ("💵", "배당수익률", fmt_pct(snap.dividend_yield, 2), "최근 결산 기준"),
        ("🏗️", "EV/EBITDA", fmt_mult(snap.ev_ebitda) if snap.ev_ebitda else "-",
         "Yahoo 기준" if snap.ev_ebitda else "국내 미제공"),
    ]
    body = "".join(
        f'<div class="cd-metric"><div class="cd-metric-k">{icon} {esc(label)}</div>'
        f'<div class="cd-metric-v">{esc(value)}</div>'
        f'<div class="cd-metric-s">{esc(note)}</div></div>'
        for icon, label, value, note in cards
    )
    return clean_html(f'<div class="cd-metrics two">{body}</div>')


def _opinion_text(text: str) -> str:
    """증권사 의견 표기 통일(Buy·Marketperform 등 -> 한글)."""
    key = (text or "").strip().lower()
    table = {
        "buy": "매수", "strong buy": "적극 매수", "trading buy": "단기 매수",
        "marketperform": "시장수익률", "hold": "중립", "neutral": "중립",
        "sell": "매도", "reduce": "비중 축소", "underperform": "비중 축소",
        "outperform": "시장상회", "not rated": "",
    }
    return table.get(key, text or "")


def target_html(snap: CompanySnapshot) -> str:
    """목표주가 컨센서스 — 범위 게이지 + 숫자 카드."""
    tgt = snap.target
    if tgt.empty:
        return ('<div class="cd-empty">🎯 애널리스트 목표주가 컨센서스가 없습니다. '
                '커버리지가 없는 종목이거나 ETF입니다.</div>')

    low, mean, high = tgt.low, tgt.mean, tgt.high
    price = snap.price
    upside = snap.upside

    # 범위 게이지: 하단~상단 사이에 현재가·평균가
    if low is not None and high is not None and high > low:
        def pos(v: Optional[float]) -> Optional[float]:
            if v is None:
                return None
            return max(8.0, min(92.0, (v - low) / (high - low) * 100.0))
        cur_pos = pos(price)
        mean_pos = pos(mean)
        marks = ""
        if mean_pos is not None:
            marks += (f'<div class="cd-tg-mark mean" style="left:{mean_pos:.1f}%">'
                      f'<span>평균</span></div>')
        if cur_pos is not None:
            marks += (f'<div class="cd-tg-mark cur" style="left:{cur_pos:.1f}%">'
                      f'<span>현재</span></div>')
        range_html = f"""
  <div class="cd-tg-bar">
    <div class="cd-tg-track"></div>
    <div class="cd-tg-band" style="left:{(mean_pos or 50):.1f}%"></div>
    {marks}
  </div>
  <div class="cd-tg-ends"><span>하단 {fmt_price(low, snap.currency)}</span>
    <span>상단 {fmt_price(high, snap.currency)}</span></div>"""
    else:
        range_html = ""

    cells = [
        ("하단", fmt_price(tgt.low, snap.currency), ""),
        ("평균", fmt_price(tgt.mean, snap.currency), "gold"),
        ("상단", fmt_price(tgt.high, snap.currency), ""),
        ("현재가", fmt_price(price, snap.currency), ""),
    ]
    grid = "".join(
        f'<div class="cd-tg-cell {cls}"><div class="cd-tg-k">{esc(label)}</div>'
        f'<div class="cd-tg-v">{esc(value)}</div></div>'
        for label, value, cls in cells
    )
    upside_cls = _tone_class(upside)
    meta_bits = []
    if tgt.count:
        meta_bits.append(f"리포트 {tgt.count}건")
    if tgt.opinion:
        meta_bits.append(f"투자의견 {tgt.opinion}")
    if tgt.asof:
        meta_bits.append(tgt.asof)
    meta_text = " · ".join(meta_bits)

    broker_rows = ""
    for op in tgt.brokers[:4]:
        broker_rows += (f'<div class="cd-broker"><span class="b">{esc(op.broker)}</span>'
                        f'<span class="d">{op.date.isoformat() if op.date else "-"}</span>'
                        f'<span class="p">{fmt_price(op.target, snap.currency)}</span>'
                        f'<span class="o">{esc(_opinion_text(op.opinion))}</span></div>')
    broker_block = (f'<div class="cd-brokers">{broker_rows}</div>' if broker_rows else "")

    return clean_html(f"""
<div class="cd-card">
  <div class="cd-card-head"><span class="cd-card-t">🎯 애널리스트 목표주가</span>
    <span class="cd-upside {upside_cls}">상승여력 {fmt_pct(upside, 1, signed=True)}</span></div>
  {range_html}
  <div class="cd-tg-grid">{grid}</div>
  <div class="cd-note">출처 {esc(tgt.source)}{(' · ' + esc(meta_text)) if meta_text else ''}</div>
  {broker_block}
</div>""")


def earnings_cards_html(snap: CompanySnapshot) -> str:
    """실적 요약 카드 (매출·영업이익·순이익 성장)."""
    years = [y for y in snap.years if not y.consensus]
    if not years:
        return ""
    latest = years[-1]
    prev = years[-2] if len(years) >= 2 else None
    rows = []

    def growth(cur: Optional[float], before: Optional[float]) -> Optional[float]:
        if cur is None or before in (None, 0):
            return None
        return (cur / before - 1.0) * 100.0

    items = [
        ("매출", latest.revenue, growth(latest.revenue, prev.revenue if prev else None)),
        ("영업이익", latest.op_profit, growth(latest.op_profit, prev.op_profit if prev else None)),
        ("순이익", latest.net_income, growth(latest.net_income, prev.net_income if prev else None)),
    ]
    for label, value, g in items:
        if value is None:
            continue
        g_html = (f'<span class="cd-earn-g {_tone_class(g)}">{fmt_pct(g, 1, signed=True)}</span>'
                  if g is not None else "")
        rows.append(f'<div class="cd-earn"><span class="k">{esc(label)}</span>'
                    f'<span class="v">{fmt_money(value, snap.currency)}</span>{g_html}</div>')
    if not rows:
        return ""
    return clean_html(f'<div class="cd-card"><div class="cd-card-head">'
            f'<span class="cd-card-t">📑 {latest.year}년 실적</span>'
            f'<span class="cd-pill">{years[0].year}~{latest.year}</span></div>'
            f'<div class="cd-earn-list">{"".join(rows)}</div></div>')


def dividend_html(snap: CompanySnapshot) -> str:
    """배당 정보 카드 — 배당수익률·주당배당금·배당성향 + 연도별 DPS."""
    cells = [
        ("💵 배당수익률", fmt_pct(snap.dividend_yield, 2)),
        ("🧾 주당배당금", fmt_price(snap.dividend_per_share, snap.currency)
         if snap.dividend_per_share else "-"),
        ("🎁 배당성향", fmt_pct(snap.payout_ratio, 0)),
        ("🗓️ 배당락일", snap.ex_dividend or "-"),
    ]
    if all(value == "-" for _, value in cells):
        return ""
    body = "".join(
        f'<div class="cd-metric"><div class="cd-metric-k">{esc(label)}</div>'
        f'<div class="cd-metric-v">{esc(value)}</div></div>'
        for label, value in cells
    )
    dps_rows = ""
    for year in [y for y in snap.years if y.dps][-4:]:
        dps_rows += (f'<div class="cd-earn"><span class="k">{year.year}</span>'
                     f'<span class="v">{fmt_price(year.dps, snap.currency)}</span></div>')
    dps_block = (f'<div class="cd-earn-list" style="margin-top:.4rem">{dps_rows}</div>'
                 if dps_rows else "")
    return clean_html(f'<div class="cd-card"><div class="cd-card-head">'
            f'<span class="cd-card-t">🎁 배당</span>'
            f'<span class="cd-pill">최근 결산</span></div>'
            f'<div class="cd-metrics two" style="margin-bottom:.3rem">{body}</div>'
            f'{dps_block}'
            f'<div class="cd-note">배당은 실적과 무관하게 줄어들 수 있습니다. '
            f'배당락일이 지나면 주가에서 배당만큼 빠지므로 수익률 계산 시 감안해야 합니다.</div></div>')


def holders_html(snap: CompanySnapshot) -> str:
    """미국 종목 — 기관·내부자 보유 비중."""
    if snap.institutions_pct is None and snap.insiders_pct is None:
        return ""
    rows = []
    total = 0.0
    for label, value, color in (("🏦 기관", snap.institutions_pct, DOWN),
                                ("👤 내부자", snap.insiders_pct, GOLD)):
        if value is None:
            continue
        total += value
        rows.append(f'<div class="cd-hold"><div class="cd-hold-top"><span>{esc(label)}</span>'
                    f'<b>{fmt_pct(value, 2)}</b></div>'
                    f'<div class="cd-bar"><span style="width:{max(1.5, min(100.0, value)):.1f}%;'
                    f'background:{color}"></span></div></div>')
    if not rows:
        return ""
    return clean_html(f'<div class="cd-card"><div class="cd-card-head">'
            f'<span class="cd-card-t">🏦 주요 주주 구성</span>'
            f'<span class="cd-pill">Yahoo</span></div>{"".join(rows)}'
            f'<div class="cd-note">기관·내부자 보유 비중(발행주식 대비)입니다. '
            f'국내 종목의 외국인·기관 수급은 📊 수급·공시에서 봅니다.</div></div>')


def year_table_html(snap: CompanySnapshot) -> str:
    """연간 실적·배당 표 (한국: EPS·BPS·PER·PBR·DPS)."""
    years = snap.years[-4:]
    if not years:
        return ""
    head = '<tr><th>연도</th><th>매출</th><th>영업이익</th><th>EPS</th><th>PER</th><th>DPS</th></tr>'
    rows = ""
    for y in years:
        tag = " <span class='cd-cons'>추정</span>" if y.consensus else ""
        rows += (f'<tr><td>{esc(y.label)}{tag}</td>'
                 f'<td>{fmt_money(y.revenue, snap.currency)}</td>'
                 f'<td>{fmt_money(y.op_profit, snap.currency)}</td>'
                 f'<td>{fmt_number(y.eps, 0)}</td>'
                 f'<td>{fmt_mult(y.per, 1)}</td>'
                 f'<td>{fmt_number(y.dps, 0)}</td></tr>')
    return clean_html(f'<div class="cd-table-wrap"><table class="cd-table">{head}{rows}</table></div>')


CD_CSS = """
<style>
/* =====================================================================
   🏢 종목 종합 — 헤더 카드 · 점수 게이지 · 밸류에이션 위치 · 목표주가
   ===================================================================== */
.cd-head {
  background: linear-gradient(160deg, rgba(255,255,255,.07) 0%, rgba(255,255,255,.02) 70%);
  border: 1px solid rgba(255,255,255,.09); border-radius: 16px;
  padding: .85rem .9rem .78rem .9rem; margin: .1rem 0 .9rem 0;
  box-shadow: inset 0 1px 0 rgba(255,255,255,.07), 0 16px 36px rgba(0,0,0,.4);
}
.cd-head-top { display: flex; align-items: center; gap: .34rem; flex-wrap: wrap; }
.cd-name { font-size: 1.08rem; font-weight: 800; letter-spacing: -.02em; color: #F4FAF6; }
.cd-tick { margin-left: .4rem; font-size: .72rem; font-weight: 700; color: #93A49C;
  background: rgba(255,255,255,.06); border-radius: 6px; padding: .1rem .34rem; }
.cd-tag { font-size: .62rem; font-weight: 700; color: #B6C6BE; border: 1px solid rgba(255,255,255,.1);
  border-radius: 999px; padding: .05rem .4rem; white-space: nowrap; }
.cd-price-line { display: flex; align-items: baseline; gap: .5rem; margin: .42rem 0 .1rem 0; }
.cd-price { font-size: 1.72rem; font-weight: 850; letter-spacing: -.03em; color: #FFFFFF;
  font-variant-numeric: tabular-nums; line-height: 1.1; }
.cd-chg { font-size: .95rem; font-weight: 800; font-variant-numeric: tabular-nums; }
.cd-sub { color: #74857D; font-size: .72rem; margin-bottom: .55rem; }
.cd-range { margin-top: .3rem; }
.cd-range-top { display: flex; justify-content: space-between; align-items: baseline;
  font-size: .66rem; color: #74857D; margin-bottom: .28rem; }
.cd-range-k b { color: #CBBCCF; font-weight: 700; }
.cd-range-pct { color: #E4FBA6; font-weight: 800; }
.cd-range-track { position: relative; height: 6px; border-radius: 999px;
  background: linear-gradient(90deg, rgba(255,255,255,.09) 0%, rgba(255,255,255,.16) 50%, rgba(255,255,255,.26) 100%); }
.cd-range-fill { position: absolute; inset: 0 auto 0 0; border-radius: 999px;
  background: rgba(255,255,255,.10); }
.cd-range-dot { position: absolute; top: 50%; width: 11px; height: 11px; border-radius: 50%;
  background: #FFFFFF; border: 2px solid #0A0C0B; transform: translate(-50%, -50%);
  box-shadow: 0 0 0 2px rgba(198,242,78,.55); }

.cd-card { background: linear-gradient(180deg, rgba(255,255,255,.055) 0%, rgba(255,255,255,.02) 100%);
  border: 1px solid rgba(255,255,255,.09); border-radius: 16px;
  padding: .8rem .82rem .72rem .82rem; margin: .1rem 0 .7rem 0;
  box-shadow: inset 0 1px 0 rgba(255,255,255,.06), 0 14px 30px rgba(0,0,0,.34); }
.cd-card-head { display: flex; align-items: center; justify-content: space-between;
  gap: .4rem; margin-bottom: .55rem; }
.cd-card-t { font-size: .93rem; font-weight: 800; color: #EDF4EF; letter-spacing: -.01em; }
.cd-pill { font-size: .64rem; font-weight: 800; color: #E4FBA6;
  background: rgba(198,242,78,.13); border: 1px solid #546E28; border-radius: 999px;
  padding: .08rem .44rem; white-space: nowrap; }
.cd-note { color: #74857D; font-size: .68rem; line-height: 1.5; margin-top: .5rem; }
.cd-empty { color: #85968E; font-size: .78rem; line-height: 1.6;
  background: rgba(255,255,255,.03); border: 1px dashed #242D28; border-radius: 12px;
  padding: .7rem .8rem; margin: .2rem 0 .6rem 0; }

/* ---- 점수 게이지 ---- */
.cd-score-hero { display: flex; align-items: center; gap: .2rem; }
.cd-score-gauge { position: relative; width: 160px; flex: none; }
.cd-gauge-arc { display: block; }
.cd-score-num { position: absolute; left: 0; right: 0; bottom: 4px; text-align: center;
  font-size: 1.62rem; font-weight: 850; color: #FFFFFF; letter-spacing: -.04em;
  font-variant-numeric: tabular-nums; }
.cd-score-num span { font-size: .68rem; font-weight: 700; color: #74857D; margin-left: .1rem; }
.cd-score-side { flex: 1; min-width: 0; padding-left: .2rem; }
.cd-score-line { font-size: .67rem; color: #B6C6BE; line-height: 1.5; }
.cd-score-line.dim { color: #5E6F67; }
.cd-score-list { margin-top: .55rem; }
.cd-score-row { padding: .38rem 0 .34rem 0; border-top: 1px solid rgba(255,255,255,.055); }
.cd-score-row:first-child { border-top: none; }
.cd-score-k { display: flex; align-items: center; gap: .28rem; font-size: .78rem;
  font-weight: 700; color: #DCE9E2; }
.cd-ico { font-size: .8rem; }
.cd-score-v { margin-left: auto; font-size: .84rem; font-weight: 850; color: #FFFFFF;
  font-variant-numeric: tabular-nums; }
.cd-bar { position: relative; height: 5px; border-radius: 999px;
  background: rgba(255,255,255,.07); margin: .3rem 0 .22rem 0; overflow: hidden; }
.cd-bar > span { display: block; height: 100%; border-radius: 999px;
  background: linear-gradient(90deg, #A8D43A, #E4FBA6); }
.cd-bar.na { background: rgba(255,255,255,.04); display: flex; align-items: center; }
.cd-bar.na span { height: auto; background: none; color: #4E6058; font-size: .6rem;
  padding-left: .1rem; }
.cd-score-d { font-size: .66rem; color: #74857D; line-height: 1.45; }

/* ---- 밸류에이션 ---- */
.cd-metrics { display: grid; grid-template-columns: 1fr 1fr; gap: .42rem; margin: .1rem 0 .7rem 0; }
.cd-metric { background: rgba(255,255,255,.04); border: 1px solid rgba(255,255,255,.09);
  border-radius: 13px; padding: .52rem .6rem .48rem .6rem; min-width: 0; }
.cd-metric-k { font-size: .64rem; color: #93A49C; font-weight: 650; white-space: nowrap;
  overflow: hidden; text-overflow: ellipsis; }
.cd-metric-v { font-size: 1.02rem; font-weight: 850; color: #FFFFFF; margin-top: .16rem;
  letter-spacing: -.02em; font-variant-numeric: tabular-nums; white-space: nowrap;
  overflow: hidden; text-overflow: ellipsis; }
.cd-metric-s { font-size: .6rem; color: #5E6F67; margin-top: .1rem; white-space: nowrap;
  overflow: hidden; text-overflow: ellipsis; }
.cd-pos { background: rgba(255,255,255,.04); border: 1px solid rgba(255,255,255,.09); border-radius: 14px;
  padding: .62rem .7rem .58rem .7rem; margin-bottom: .45rem; }
.cd-pos-top { display: flex; align-items: center; justify-content: space-between; gap: .4rem; }
.cd-pos-t { font-size: .8rem; font-weight: 750; color: #DCE9E2; }
.cd-badge { font-size: .64rem; font-weight: 800; border-radius: 999px; padding: .08rem .46rem;
  white-space: nowrap; }
.cd-badge.low { color: #FF9FCF; background: rgba(255,79,163,.16); }
.cd-badge.mid { color: #E4FBA6; background: rgba(198,242,78,.16); }
.cd-badge.high { color: #7AF3C3; background: rgba(59,232,160,.16); }
.cd-badge.na { color: #93A49C; background: rgba(160,178,168,.14); }
.cd-pos-foot { display: flex; justify-content: space-between; gap: .3rem; flex-wrap: wrap;
  font-size: .66rem; color: #74857D; margin-top: .26rem; }
.cd-pos-foot b { color: #DCE9E2; }

.cd-gauge { margin: .48rem 0 .1rem 0; }
.cd-gauge-track { position: relative; display: flex; gap: 3px; height: 8px; }
.cd-gauge-seg { flex: 1; border-radius: 4px; }
.cd-gauge-seg.s1 { background: rgba(255,255,255,.10); }
.cd-gauge-seg.s2 { background: rgba(255,255,255,.17); }
.cd-gauge-seg.s3 { background: rgba(255,255,255,.25); }
.cd-gauge-dot { position: absolute; top: 50%; width: 13px; height: 13px; border-radius: 50%;
  background: #FFFFFF; border: 2.5px solid #0A0C0B; transform: translate(-50%, -50%);
  box-shadow: 0 0 0 2px rgba(255,255,255,.22); }
.cd-gauge-labels { display: flex; justify-content: space-between; font-size: .6rem;
  color: #5E6F67; margin-top: .22rem; }

/* ---- 목표주가 ---- */
.cd-upside { font-size: .78rem; font-weight: 850; font-variant-numeric: tabular-nums; }
.cd-tg-bar { position: relative; height: 30px; margin: .5rem .1rem 0 .1rem; }
.cd-tg-track { position: absolute; left: 0; right: 0; top: 13px; height: 8px; border-radius: 999px;
  background: linear-gradient(90deg, rgba(255,255,255,.09), rgba(255,255,255,.16) 50%, rgba(255,255,255,.26)); }
.cd-tg-mark { position: absolute; top: 0; transform: translateX(-50%); text-align: center; }
.cd-tg-mark::after { content: ""; display: block; width: 3px; height: 15px; margin: 0 auto;
  border-radius: 2px; }
.cd-tg-mark span { font-size: .58rem; font-weight: 800; white-space: nowrap; }
.cd-tg-mark.mean span { color: #E4FBA6; }
.cd-tg-mark.mean::after { background: #E4FBA6; }
.cd-tg-mark.cur span { color: #FFFFFF; }
.cd-tg-mark.cur::after { background: #FFFFFF; box-shadow: 0 0 0 1px rgba(0,0,0,.4); }
.cd-tg-ends { display: flex; justify-content: space-between; font-size: .62rem; color: #5E6F67;
  margin-top: .34rem; }
.cd-tg-grid { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: .3rem;
  margin-top: .45rem; }
.cd-tg-cell { background: rgba(255,255,255,.035); border-radius: 10px; padding: .36rem .3rem;
  text-align: center; min-width: 0; }
.cd-tg-cell.gold { background: rgba(198,242,78,.12); }
.cd-tg-k { font-size: .58rem; color: #93A49C; }
.cd-tg-v { font-size: .76rem; font-weight: 800; color: #FFFFFF; margin-top: .1rem;
  font-variant-numeric: tabular-nums; white-space: nowrap; overflow: hidden;
  text-overflow: ellipsis; }
.cd-tg-cell.gold .cd-tg-v { color: #E4FBA6; }
.cd-brokers { margin-top: .5rem; border-top: 1px solid rgba(255,255,255,.055); padding-top: .34rem; }
.cd-broker { display: flex; align-items: baseline; gap: .4rem; font-size: .68rem;
  padding: .16rem 0; color: #93A49C; }
.cd-broker .b { flex: 1 1 auto; min-width: 0; overflow: hidden; text-overflow: ellipsis;
  white-space: nowrap; color: #D8E6DF; }
.cd-broker .d { color: #5E6F67; font-size: .62rem; }
.cd-broker .p { color: #E4FBA6; font-weight: 750; }
.cd-broker .o { color: #93A49C; min-width: 2.4rem; text-align: right; }

/* ---- 실적 ---- */
.cd-earn-list { margin-top: .1rem; }
.cd-earn { display: flex; align-items: baseline; gap: .45rem; padding: .3rem 0;
  border-top: 1px solid rgba(255,255,255,.055); font-size: .8rem; }
.cd-earn:first-child { border-top: none; }
.cd-earn .k { color: #93A49C; width: 4.1rem; flex: none; }
.cd-earn .v { color: #FFFFFF; font-weight: 800; font-variant-numeric: tabular-nums; }
.cd-earn-g { margin-left: auto; font-size: .72rem; font-weight: 750; }
.cd-table-wrap { overflow-x: auto; border: 1px solid rgba(255,255,255,.09);
  border-radius: 12px; background: rgba(255,255,255,.035); }
table.cd-table { width: 100%; border-collapse: collapse; font-size: .72rem; }
table.cd-table th { color: #93A49C; font-weight: 700; text-align: right; padding: .4rem .45rem;
  border-bottom: 1px solid #1C2420; white-space: nowrap; }
table.cd-table th:first-child, table.cd-table td:first-child { text-align: left; }
table.cd-table td { padding: .38rem .45rem; text-align: right; color: #DCE9E2;
  border-bottom: 1px solid rgba(255,255,255,.05); white-space: nowrap;
  font-variant-numeric: tabular-nums; }
table.cd-table tr:last-child td { border-bottom: none; }
.cd-cons { font-size: .55rem; color: #5E6F67; border: 1px solid #242D28; border-radius: 5px;
  padding: 0 .2rem; }
.cd-hold { margin-bottom: .38rem; }
.cd-hold-top { display: flex; justify-content: space-between; font-size: .74rem; color: #D3E2DA; }
.cd-hold-top b { color: #FFFFFF; font-variant-numeric: tabular-nums; }

/* ---- 알약형 세부 메뉴 ---- */
.st-key-cd_view [data-testid="stRadio"] > div,
.st-key-cd_view [data-testid="stRadio"] div[role="radiogroup"] {
  display: flex; flex-direction: row; align-items: center; flex-wrap: nowrap;
  gap: .2rem; overflow-x: auto; scrollbar-width: none; padding-bottom: .1rem; }
.st-key-cd_view [data-testid="stRadio"] > div::-webkit-scrollbar { display: none; }
.st-key-cd_view [data-testid="stRadio"] label { display: flex; align-items: center;
  margin: 0; border: 1px solid #1C2420; border-radius: 999px;
  padding: .26rem .42rem; background: rgba(255,255,255,.04); white-space: nowrap; }
.st-key-cd_view [data-testid="stRadio"] label > div:first-child,
.st-key-cd_view [data-testid="stRadio"] div[role="radiogroup"] > label > div:first-of-type {
  display: none !important; }
.st-key-cd_view [data-testid="stRadio"] label p { font-size: .66rem !important; font-weight: 700 !important;
  color: #93A49C !important; margin: 0 !important; line-height: 1.25 !important; }
.st-key-cd_view [data-testid="stRadio"] label:has(input:checked) {
  background: rgba(198,242,78,.14); border-color: #546E28; }
.st-key-cd_view [data-testid="stRadio"] label:has(input:checked) p { color: #E4FBA6 !important; }

@media (max-width: 430px) {
  .cd-head { padding: .78rem .78rem .7rem .78rem; }
  .cd-price { font-size: 1.55rem; }
  .cd-score-gauge { width: 136px; }
  .cd-gauge-arc { width: 136px; height: 78px; }
  .cd-score-num { font-size: 1.42rem; }
  .cd-tg-v { font-size: .7rem; }
  .st-key-cd_view [data-testid="stRadio"] label { padding: .24rem .38rem; }
}
</style>
"""
