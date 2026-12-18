"""외국인·기관 수급 그래프와 DART 공시·실적 요약 모듈.

국내 종목
  · 수급      : 네이버 금융 투자자별 매매동향(m.stock.naver.com/api/stock/{code}/trend)
                에서 최근 30거래일 외국인·기관·개인 순매수(주)를 받아 일별·누적 차트로 그린다.
  · 공시      : Open DART 키가 있으면 opendart.fss.or.kr/api/list.json,
                없으면 dart.fss.or.kr 공개 검색(dsab007/detailSearch.ax)을 긁어
                접수일·공시제목·제출인·DART 원문 링크(rcpNo)를 뽑는다. 키 없이도 동작한다.
                DART가 막힌 환경에서는 네이버 증권 공시 목록(m.stock.naver.com/api/stock/{code}/disclosure,
                인증 불필요)을 대신 쓴다 — fetch_naver_disclosures().
  · 실적      : 기본은 네이버 금융 요약 재무(finance/annual·quarter)로 최근 분기 5개·연간 3개.
                Open DART 키가 있으면 fnlttSinglAcntAll.json 공식 계정으로 다시 시도한다.

미국 종목
  · Yahoo Finance fundamentals-timeseries 의 분기 매출·영업이익·순이익이 있으면 실적으로 보여주고,
    없으면 국내 전용 기능임을 한 줄로 안내한다(수급·DART 는 국내 전용).
"""

from __future__ import annotations

import html
import re
import threading
import time
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from typing import Any, Dict, Iterable, List, Optional, Tuple

import plotly.graph_objects as go
from plotly.subplots import make_subplots

from data_fetcher import AUX_TIMEOUT, DataError, _get, _parse_number

# --------------------------------------------------------------------------
# 디자인 토큰 (app.py CSS 와 같은 값)
# --------------------------------------------------------------------------
BG = "#0A0C0B"
PANEL = "#101413"
LINE = "#1E2624"
GOLD = "#C6F24E"
TEXT = "#EDF4EF"
MUTED = "#8E9E96"
DIM = "#5E6F67"
UP = "#FF4D4D"          # 상승·순매수 = 빨강(한국식 등락색)
DOWN = "#4DA3FF"        # 하락·순매도 = 밝은 파랑
FONT = "system-ui, -apple-system, 'Apple SD Gothic Neo', 'Malgun Gothic', sans-serif"

SUPPLY_DAYS = 30        # 수급 그래프 기본 거래일 수
SUPPLY_SHORT = 5        # 요약 배지 — 단기
SUPPLY_MID = 20         # 요약 배지 — 중기
DART_PAGES = 3          # 키 없이 훑을 DART 검색 페이지(15건/쪽)
DISC_LIMIT = 14         # 화면에 보여줄 주요 공시 최대 개수
FIN_QUARTERS = 5        # 보여줄 분기 수
FIN_ANNUALS = 3         # 보여줄 연간 수
SD_CACHE_SECONDS = 600

NAVER_TREND = "https://m.stock.naver.com/api/stock/{code}/trend"
NAVER_FINANCE = "https://m.stock.naver.com/api/stock/{code}/finance/{period}"
DART_SEARCH = "https://dart.fss.or.kr/dsab007/detailSearch.ax"
DART_VIEW = "https://dart.fss.or.kr/dsaf001/main.do?rcpNo={rcp}"
# DART 대체 경로 — 네이버 증권 공시 목록(로그인·키 불필요). 한 번에 100건까지 준다.
NAVER_DISC = "https://m.stock.naver.com/api/stock/{code}/disclosure"
NAVER_DISC_VIEW = "https://m.stock.naver.com/domestic/stock/{code}/disclosure"
NAVER_DISC_PAGE_SIZE = 100
NAVER_DISC_GAP = 0.2    # 요청 사이 최소 간격(초) — 종목을 연달아 훑어도 과도하지 않게
OPENDART_LIST = "https://opendart.fss.or.kr/api/list.json"
OPENDART_ACNT = "https://opendart.fss.or.kr/api/fnlttSinglAcntAll.json"

# 개인·지분 변동처럼 반복적으로 쏟아지는 공시 — 기본 목록에서는 접는다
ROUTINE_MARKERS = (
    "소유상황보고서",
    "소유주식변동신고서",
    "특수관계인과의보험거래",
    "주식선물ㆍ주식옵션",
    "주식선물·주식옵션",
    "임원ㆍ주요주주",
)
# 정기보고서(실적이 담기는 공시) — 목록에서 눈에 띄게 표시한다
PERIODIC_MARKERS = ("사업보고서", "반기보고서", "분기보고서")
ETF_NAME_HINTS = ("KODEX", "TIGER", "ARIRANG", "KBSTAR", "HANARO", "RISE ", "PLUS ",
                  "KIWOOM", "TIMEFOLIO", "히어로즈", "SOL ", "ACE ", "1Q ", "TRUSTON",
                  "마이티", "WON ")


# --------------------------------------------------------------------------
# 수급
# --------------------------------------------------------------------------
@dataclass(frozen=True)
class SupplyDay:
    """하루치 투자자별 순매수(주)."""

    day: date
    foreign: float
    organ: float
    individual: float = 0.0
    close: Optional[float] = None

    @property
    def label(self) -> str:
        return self.day.strftime("%m.%d")


@dataclass
class SupplySnapshot:
    """최근 거래일 수급 묶음(날짜 오름차순)."""

    code: str
    days: List[SupplyDay]
    source: str = "네이버 금융 투자자별 매매동향"

    @property
    def asof(self) -> Optional[date]:
        return self.days[-1].day if self.days else None

    @property
    def count(self) -> int:
        return len(self.days)

    def window(self, n: int) -> List[SupplyDay]:
        return self.days[-n:] if n else list(self.days)

    def total(self, who: str, n: int) -> float:
        return float(sum(getattr(d, who) for d in self.window(n)))

    def buy_days(self, who: str, n: int) -> int:
        return sum(1 for d in self.window(n) if getattr(d, who) > 0)

    def cumulative(self, who: str) -> List[float]:
        total = 0.0
        out: List[float] = []
        for d in self.days:
            total += getattr(d, who)
            out.append(total)
        return out


def _naver_date(stamp: Any) -> Optional[date]:
    text = str(stamp or "").strip()
    if len(text) == 8 and text.isdigit():
        try:
            return datetime.strptime(text, "%Y%m%d").date()
        except ValueError:
            return None
    return None


def fetch_supply(code: str, days: int = SUPPLY_DAYS) -> SupplySnapshot:
    """국내 종목의 최근 N거래일 외국인·기관 순매수(주). 실패하면 DataError."""
    resp = _get(NAVER_TREND.format(code=code), {"pageSize": max(days, 10)}, timeout=AUX_TIMEOUT)
    rows = resp.json()
    if not isinstance(rows, list):
        raise DataError("수급 데이터 형식이 예상과 다릅니다.")
    parsed: Dict[date, SupplyDay] = {}
    for row in rows:
        if not isinstance(row, dict):
            continue
        day = _naver_date(row.get("bizdate"))
        if day is None:
            continue
        foreign = _parse_number(row.get("foreignerPureBuyQuant"))
        organ = _parse_number(row.get("organPureBuyQuant"))
        individual = _parse_number(row.get("individualPureBuyQuant"))
        if foreign is None and organ is None:
            continue
        parsed[day] = SupplyDay(
            day=day,
            foreign=foreign or 0.0,
            organ=organ or 0.0,
            individual=individual or 0.0,
            close=_parse_number(row.get("closePrice")),
        )
    ordered = [parsed[d] for d in sorted(parsed)][-days:]
    if len(ordered) < 5:
        raise DataError(f"수급 데이터가 {len(ordered)}일치뿐입니다.")
    return SupplySnapshot(code=code, days=ordered)


def format_shares(value: Optional[float]) -> str:
    """주 수를 '+123.4만주' 처럼 짧게. 0·None 은 '-'. """
    if value is None:
        return "-"
    sign = "+" if value > 0 else ("-" if value < 0 else "")
    size = abs(value)
    if size >= 1e8:
        return f"{sign}{size / 1e8:,.1f}억주"
    if size >= 1e4:
        return f"{sign}{size / 1e4:,.1f}만주"
    return f"{sign}{size:,.0f}주"


def _base_layout(fig: go.Figure, height: int) -> go.Figure:
    """앱 다크 테마 공통 레이아웃."""
    fig.update_layout(
        height=height,
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        margin=dict(l=6, r=6, t=34, b=4),
        font=dict(family=FONT, size=10, color="#AEC0B8"),
        hoverlabel=dict(bgcolor=PANEL, bordercolor=LINE, font=dict(color=TEXT, size=11)),
        hovermode="x unified",
        showlegend=True,
        legend=dict(
            orientation="h", yanchor="bottom", y=1.02, x=0.0,
            bgcolor="rgba(0,0,0,0)", font=dict(size=9.5, color="#AEC0B8"),
            itemsizing="constant",
        ),
    )
    fig.update_xaxes(
        showgrid=False, zeroline=False, linecolor=LINE,
        tickfont=dict(size=9, color=MUTED), ticks="",
    )
    fig.update_yaxes(
        showgrid=True, gridcolor="rgba(140,158,148,.13)", zeroline=True,
        zerolinecolor="rgba(140,158,148,.30)", zerolinewidth=1,
        linecolor=LINE, tickfont=dict(size=9, color=MUTED),
    )
    return fig


def _padded(values: List[Optional[float]], frac: float = 0.12,
            include_zero: bool = True) -> List[float]:
    """위아래에 여백을 준 y축 범위(선이 테두리에 붙지 않게)."""
    clean = [v for v in values if v is not None]
    if not clean:
        return [0.0, 1.0]
    pool = clean + [0.0] if include_zero else clean
    lo, hi = min(pool), max(pool)
    span = (hi - lo) or abs(hi) or 1.0
    return [lo - span * frac, hi + span * frac]


def build_supply_figure(supply: SupplySnapshot, height: int = 430) -> go.Figure:
    """위: 일별 외국인·기관 순매수 막대 / 아래: 누적 순매수 선."""
    labels = [d.label for d in supply.days]
    unit = 10000.0      # 만주 단위
    foreign = [d.foreign / unit for d in supply.days]
    organ = [d.organ / unit for d in supply.days]
    cum_f = [v / unit for v in supply.cumulative("foreign")]
    cum_o = [v / unit for v in supply.cumulative("organ")]

    fig = make_subplots(
        rows=2, cols=1, shared_xaxes=True,
        row_heights=[0.56, 0.44], vertical_spacing=0.10,
    )
    fig.add_trace(
        go.Bar(
            x=labels, y=foreign, name="외국인",
            marker=dict(color=UP, opacity=0.82, line=dict(width=0)),
            hovertemplate="%{x} · 외국인 %{y:+,.1f}만주<extra></extra>",
        ),
        row=1, col=1,
    )
    fig.add_trace(
        go.Bar(
            x=labels, y=organ, name="기관",
            marker=dict(color=DOWN, opacity=0.80, line=dict(width=0)),
            hovertemplate="%{x} · 기관 %{y:+,.1f}만주<extra></extra>",
        ),
        row=1, col=1,
    )
    fig.add_trace(
        go.Scatter(
            x=labels, y=cum_f, name="외국인 누적", mode="lines",
            line=dict(color=UP, width=2.0),
            hovertemplate="%{x} · 누적 %{y:+,.1f}만주<extra></extra>",
        ),
        row=2, col=1,
    )
    fig.add_trace(
        go.Scatter(
            x=labels, y=cum_o, name="기관 누적", mode="lines",
            line=dict(color=DOWN, width=2.0),
            hovertemplate="%{x} · 누적 %{y:+,.1f}만주<extra></extra>",
        ),
        row=2, col=1,
    )
    fig.update_layout(barmode="group", bargap=0.22, bargroupgap=0.06)
    _base_layout(fig, height)
    fig.update_yaxes(title_text="일별(만주)", title_font=dict(size=9, color=DIM),
                     row=1, col=1, tickformat=",.0f", range=_padded(foreign + organ))
    fig.update_yaxes(title_text="누적(만주)", title_font=dict(size=9, color=DIM),
                     row=2, col=1, tickformat=",.0f", range=_padded(cum_f + cum_o))
    fig.update_xaxes(nticks=7, tickangle=0, row=2, col=1)
    return fig


# --------------------------------------------------------------------------
# 실적 (분기·연간)
# --------------------------------------------------------------------------
@dataclass(frozen=True)
class PeriodResult:
    """한 기간(분기 또는 연도)의 손익 요약."""

    label: str                     # "2026.09" · "2025" · "FY2026.09"
    revenue: Optional[float] = None
    op_profit: Optional[float] = None
    net_income: Optional[float] = None
    op_margin: Optional[float] = None   # %
    consensus: bool = False

    @property
    def margin(self) -> Optional[float]:
        """영업이익률 — 제공값이 없으면 매출 대비로 계산."""
        if self.op_margin is not None:
            return self.op_margin
        if self.revenue and self.op_profit is not None and self.revenue != 0:
            return self.op_profit / self.revenue * 100.0
        return None


@dataclass
class FinanceSnapshot:
    """실적 묶음. unit 은 표시 단위(예: 억원 · 억 달러)."""

    quarters: List[PeriodResult] = field(default_factory=list)
    annuals: List[PeriodResult] = field(default_factory=list)
    unit: str = "억원"
    decimals: int = 0
    source: str = "네이버 금융 요약 재무"
    currency: str = "KRW"
    note: str = ""

    @property
    def empty(self) -> bool:
        return not self.quarters and not self.annuals

    @property
    def latest(self) -> Optional[PeriodResult]:
        return self.quarters[-1] if self.quarters else (self.annuals[-1] if self.annuals else None)


_NAVER_REVENUE_TITLES = ("매출액", "영업수익", "수익(매출액)", "순영업수익")
_NAVER_OP_TITLES = ("영업이익", "영업이익(손실)")
_NAVER_NET_TITLES = ("당기순이익", "분기순이익", "반기순이익", "당기순이익(손실)")
_NAVER_MARGIN_TITLES = ("영업이익률",)


def _pick_row(row_list: Iterable[dict], titles: Tuple[str, ...]) -> Optional[dict]:
    for row in row_list or []:
        if str(row.get("title") or "").strip() in titles:
            return row
    return None


def _row_value(row: Optional[dict], key: str) -> Optional[float]:
    if not row:
        return None
    cell = (row.get("columns") or {}).get(key) or {}
    return _parse_number(cell.get("value"))


def _naver_periods(code: str, period: str) -> List[PeriodResult]:
    """네이버 금융 annual/quarter 응답 -> 기간별 손익(오래된 순)."""
    resp = _get(NAVER_FINANCE.format(code=code, period=period), timeout=AUX_TIMEOUT)
    payload = resp.json() or {}
    info = payload.get("financeInfo") or {}
    titles = info.get("trTitleList") or []
    rows = info.get("rowList") or []
    if not titles or not rows:
        return []
    rev_row = _pick_row(rows, _NAVER_REVENUE_TITLES)
    op_row = _pick_row(rows, _NAVER_OP_TITLES)
    net_row = _pick_row(rows, _NAVER_NET_TITLES)
    margin_row = _pick_row(rows, _NAVER_MARGIN_TITLES)
    out: List[PeriodResult] = []
    for title in titles:                    # 응답 순서가 곧 시간 순서
        key = str(title.get("key") or "")
        label = str(title.get("title") or "").rstrip(".")
        if not key or not label:
            continue
        revenue = _row_value(rev_row, key)
        op = _row_value(op_row, key)
        net = _row_value(net_row, key)
        margin = _row_value(margin_row, key)
        if revenue is None and op is None and net is None:
            continue
        out.append(PeriodResult(
            label=label, revenue=revenue, op_profit=op, net_income=net,
            op_margin=margin, consensus=str(title.get("isConsensus") or "N") == "Y",
        ))
    return out


def fetch_finance(code: str) -> FinanceSnapshot:
    """네이버 금융 요약 재무로 최근 분기·연간 실적. 값이 없으면 빈 묶음."""
    quarters_raw: List[PeriodResult] = []
    annuals_raw: List[PeriodResult] = []
    errors: List[str] = []
    for period, bucket in (("quarter", "q"), ("annual", "a")):
        try:
            rows = _naver_periods(code, period)
        except Exception as exc:  # noqa: BLE001
            errors.append(f"{period} {exc.__class__.__name__}")
            rows = []
        if bucket == "q":
            quarters_raw = rows
        else:
            annuals_raw = rows
    quarters = [r for r in quarters_raw if not r.consensus][-FIN_QUARTERS:]
    annuals = [r for r in annuals_raw if not r.consensus][-FIN_ANNUALS:]
    if not quarters and not annuals:
        return FinanceSnapshot(note="네이버 금융에 실적 자료가 없습니다.")
    return FinanceSnapshot(
        quarters=quarters, annuals=annuals, unit="억원", decimals=0,
        source="네이버 금융 요약 재무", currency="KRW",
        note=("일부 조회 실패: " + ", ".join(errors)) if errors else "",
    )


# ---- Open DART 공식 재무계정 ------------------------------------------------
def opendart_corp_code(name: str, timeout: float = 10.0) -> str:
    """DART 공개 검색 결과의 기업개황 링크에서 8자리 고유번호(corp_code)를 얻는다."""
    resp = _get(DART_SEARCH, {"textCrpNm": name, "currentPage": 1, "finalReport": "recent"},
                timeout=timeout)
    for corp_name, corp_code in _dart_row_names(resp.text):
        if _name_matches(corp_name, name):
            return corp_code
    raise DataError("DART에서 회사 고유번호를 찾지 못했습니다.")


def _opendart_status(payload: dict) -> str:
    return str(payload.get("status") or "")


# 요청 URL·쿼리스트링에 붙는 인증키 파라미터 — 이름째로 통째 가린다(화면·로그로 나가기 전).
_SECRET_PARAM_RE = re.compile(
    r"(?i)\b(?:crtfc_key|api_?key|service_?key|auth_?key)\s*=\s*[^&\s'\"<>]*"
)


def _mask_secrets(text: Any, *secrets: str) -> str:
    """문자열에 섞인 인증키를 `***` 로 가린다.

    requests 의 HTTPError 는 메시지에 요청 URL 을 그대로 담기 때문에
    `...?crtfc_key=46f9…` 처럼 키가 예외 원문을 타고 화면 경고문까지 올라온다.
    """
    out = str(text or "")
    for secret in secrets:
        secret = (secret or "").strip()
        if len(secret) >= 6:
            out = out.replace(secret, "***")
    return _SECRET_PARAM_RE.sub("***", out)


def _safe_exc_label(exc: BaseException, *secrets: str) -> str:
    """예외에서 내보내도 되는 이름만 — 원문 메시지는 URL·키를 물고 올 수 있다."""
    return _mask_secrets(exc.__class__.__name__, *secrets) or "Exception"


def fetch_opendart_finance(api_key: str, corp_code: str,
                           today: Optional[date] = None) -> FinanceSnapshot:
    """Open DART 정기보고서 계정으로 분기 4개·연간 2개를 만든다(키 필요)."""
    today = today or date.today()
    year = today.year
    wanted: List[Tuple[str, int, str]] = [
        (f"{year}.03", year, "11013"),          # 1분기
        (f"{year}.06", year, "11012"),          # 반기
        (f"{year}.09", year, "11014"),          # 3분기
        (f"{year - 1}.09", year - 1, "11014"),
    ]
    quarters: List[PeriodResult] = []
    for label, bsns, code in wanted:
        result = _opendart_period(api_key, corp_code, bsns, code)
        if result is not None:
            quarters.append(PeriodResult(label=label, revenue=result[0], op_profit=result[1],
                                         net_income=result[2]))
    annuals: List[PeriodResult] = []
    for offset in (1, 2):
        result = _opendart_period(api_key, corp_code, year - offset, "11011")
        if result is not None and result[0] is not None:
            annuals.append(PeriodResult(label=str(year - offset), revenue=result[0],
                                        op_profit=result[1], net_income=result[2]))
    if not quarters and not annuals:
        return FinanceSnapshot(note="Open DART에서 실적 계정을 받지 못했습니다.")
    return FinanceSnapshot(
        quarters=sorted(quarters, key=lambda r: r.label)[-FIN_QUARTERS:],
        annuals=sorted(annuals, key=lambda r: r.label)[-FIN_ANNUALS:],
        unit="억원", decimals=0, currency="KRW", source="Open DART 정기보고서",
    )


def _opendart_period(api_key: str, corp_code: str, bsns_year: int,
                     reprt_code: str) -> Optional[Tuple[Optional[float], Optional[float], Optional[float]]]:
    """Open DART 단일보고서 주요계정 -> (매출, 영업이익, 순이익). 단위 억원."""
    params = {
        "crtfc_key": api_key, "corp_code": corp_code, "bsns_year": str(bsns_year),
        "reprt_code": reprt_code, "fs_div": "CFS",
    }
    for fs_div in ("CFS", "OFS"):
        params["fs_div"] = fs_div
        try:
            payload = _get(OPENDART_ACNT, params, timeout=AUX_TIMEOUT).json()
        except Exception:  # noqa: BLE001
            return None
        status = _opendart_status(payload)
        if status not in {"000", "013"}:
            return None
        if status == "013":          # 조회 데이터 없음 -> 비연결로 한 번 더
            continue
        rows = payload.get("list") or []
        if not rows:
            continue
        revenue = _dart_account(rows, ("매출액", "수익(매출액)", "영업수익"))
        op = _dart_account(rows, ("영업이익", "영업이익(손실)"))
        net = _dart_account(rows, ("당기순이익", "당기순이익(손실)", "분기순이익", "반기순이익"))
        if revenue is None and op is None and net is None:
            continue

        def to_eok(value: Optional[float]) -> Optional[float]:
            return None if value is None else value / 1e8     # 원 -> 억원

        return to_eok(revenue), to_eok(op), to_eok(net)
    return None


def _dart_account(rows: List[dict], names: Tuple[str, ...]) -> Optional[float]:
    for row in rows:
        if str(row.get("sj_div") or "") not in {"IS", "CIS"}:
            continue
        if str(row.get("account_nm") or "").strip() in names:
            return _parse_number(row.get("thstrm_amount"))
    return None


# --------------------------------------------------------------------------
# 공시
# --------------------------------------------------------------------------
@dataclass(frozen=True)
class Disclosure:
    """공시 한 건."""

    day: Optional[date]
    title: str
    submitter: str
    url: str
    receipt_no: str = ""
    routine: bool = False

    @property
    def periodic(self) -> bool:
        return any(mark in self.title for mark in PERIODIC_MARKERS)

    @property
    def date_text(self) -> str:
        return self.day.isoformat() if self.day else ""


def _is_routine(title: str) -> bool:
    return any(mark in title for mark in ROUTINE_MARKERS)


def _clean(fragment: str) -> str:
    text = html.unescape(re.sub(r"<[^>]+>", " ", fragment or ""))
    return re.sub(r"\s+", " ", text).strip()


def _norm_name(name: str) -> str:
    text = re.sub(r"\s+", "", name or "")
    text = text.replace("(주)", "").replace("㈜", "").replace("주식회사", "")
    return text.upper()


def _name_matches(row_name: str, target: str) -> bool:
    row, want = _norm_name(row_name), _norm_name(target)
    if not row or not want:
        return False
    if row == want:
        return True
    # 우선주(삼성전자우)·구형 표기를 기본 종목명으로 되돌려 비교
    for suffix in ("2우B", "1우B", "3우B", "우B", "1우", "2우", "3우", "우"):
        if want.endswith(suffix) and row == want[: -len(suffix)]:
            return True
    return False


_ROW_RE = re.compile(r"<tr>(.*?)</tr>", re.S)
_TD_RE = re.compile(r"<td[^>]*>(.*?)</td>", re.S)
_RCP_RE = re.compile(r"rcpNo=(\d{14})")
_CORP_RE = re.compile(r"openCorpInfoNew\('(\d{8})'")
_CORP_NAME_RE = re.compile(r'title="([^"]+?)\s*기업개황')
_DATE_RE = re.compile(r"(\d{4})\.(\d{2})\.(\d{2})")


def _dart_row_names(page_html: str) -> List[Tuple[str, str]]:
    """검색 결과 HTML -> [(회사명, corp_code)] (행 순서 유지)."""
    out: List[Tuple[str, str]] = []
    for block in _ROW_RE.findall(page_html):
        corp = _CORP_RE.search(block)
        if not corp:
            continue
        name_match = _CORP_NAME_RE.search(block)
        name = name_match.group(1).strip() if name_match else ""
        out.append((name, corp.group(1)))
    return out


def _parse_dart_page(page_html: str, target: str) -> Tuple[List[Disclosure], Optional[int]]:
    """검색 결과 한 쪽 -> (해당 회사 공시 목록, 전체 건수)."""
    total = None
    m = re.search(r"\[총 ([\d,]+)건\]", page_html)
    if m:
        try:
            total = int(m.group(1).replace(",", ""))
        except ValueError:
            total = None
    items: List[Disclosure] = []
    for block in _ROW_RE.findall(page_html):
        rcp = _RCP_RE.search(block)
        if not rcp:
            continue
        name_match = _CORP_NAME_RE.search(block)
        if name_match and not _name_matches(name_match.group(1), target):
            continue
        tds = _TD_RE.findall(block)
        title = _clean(tds[2]) if len(tds) > 2 else ""
        submitter = _clean(tds[3]) if len(tds) > 3 else ""
        date_match = _DATE_RE.search(_clean(tds[4]) if len(tds) > 4 else "")
        day = None
        if date_match:
            try:
                day = date(int(date_match.group(1)), int(date_match.group(2)), int(date_match.group(3)))
            except ValueError:
                day = None
        if not title:
            continue
        receipt = rcp.group(1)
        items.append(Disclosure(
            day=day, title=title, submitter=submitter,
            url=DART_VIEW.format(rcp=receipt), receipt_no=receipt,
            routine=_is_routine(title),
        ))
    return items, total


def _name_variants(name: str) -> List[str]:
    """DART 검색에 쓸 이름 후보 — 우선주는 기본 종목명으로도 찾아본다."""
    out = [name]
    core = re.sub(r"\s+", "", name or "")
    for suffix in ("2우B", "1우B", "3우B", "우B", "1우", "2우", "3우", "우"):
        if core.endswith(suffix) and len(core) > len(suffix) + 1:
            out.append(core[: -len(suffix)])
            break
    return out


def fetch_disclosures(name: str, code: str = "", pages: int = DART_PAGES,
                      timeout: Optional[float] = None) -> List[Disclosure]:
    """DART 공개 검색(키 불필요)으로 최근 공시 목록. 최신순."""
    for query in _name_variants(name):
        items = _fetch_disclosures_once(query, pages=pages, timeout=timeout)
        if items:
            return items
    return []


def _fetch_disclosures_once(name: str, pages: int = DART_PAGES,
                            timeout: Optional[float] = None) -> List[Disclosure]:
    """DART 검색 한 이름으로 여러 쪽을 훑어 공시를 모은다."""
    found: Dict[str, Disclosure] = {}
    total: Optional[int] = None
    for page in range(1, max(1, pages) + 1):
        resp = _get(DART_SEARCH,
                    {"textCrpNm": name, "currentPage": page, "finalReport": "recent"},
                    timeout=timeout or AUX_TIMEOUT)
        page_items, page_total = _parse_dart_page(resp.text, name)
        if page_total is not None:
            total = page_total
        for item in page_items:
            found[item.receipt_no] = item
        if not page_items and page == 1:
            break
        if total is not None and page * 15 >= total:
            break
    return sorted(found.values(), key=lambda d: (d.day or date.min, d.receipt_no), reverse=True)


# --------------------------------------------------------------------------
# 네이버 증권 공시 — DART가 막힌 환경의 대체 경로(인증·키 불필요)
# --------------------------------------------------------------------------
_NAVER_DISC_LOCK = threading.Lock()
_NAVER_DISC_LAST = 0.0


def _naver_disc_json(code: str, page: int = 1,
                     timeout: Optional[float] = None) -> List[dict]:
    """네이버 증권 공시 목록 JSON 한 쪽.

    응답: [{"itemCode", "disclosureId", "title", "datetime", "author"}, …] 최신순.
    여러 스레드가 동시에 불러도 요청 간 최소 간격(NAVER_DISC_GAP)을 둔다.
    """
    global _NAVER_DISC_LAST
    with _NAVER_DISC_LOCK:
        wait = NAVER_DISC_GAP - (time.time() - _NAVER_DISC_LAST)
        if wait > 0:
            time.sleep(wait)
        _NAVER_DISC_LAST = time.time()
    resp = _get(NAVER_DISC.format(code=code),
                {"pageSize": NAVER_DISC_PAGE_SIZE, "page": page},
                timeout=timeout or AUX_TIMEOUT)
    payload = resp.json()
    if not isinstance(payload, list):
        raise DataError("네이버 공시 응답 형식이 예상과 다릅니다.")
    return payload


def parse_naver_disclosures(payload: Iterable[dict], code: str = "") -> List[Disclosure]:
    """네이버 공시 JSON -> Disclosure 목록(받은 순서 유지)."""
    out: List[Disclosure] = []
    for row in payload or []:
        if not isinstance(row, dict):
            continue
        title = _clean(str(row.get("title") or ""))
        if not title:
            continue
        day = None
        stamp = str(row.get("datetime") or "")
        try:
            day = datetime.fromisoformat(stamp).date()
        except ValueError:
            match = _DATE_RE.search(stamp)
            if match:
                try:
                    day = date(int(match.group(1)), int(match.group(2)), int(match.group(3)))
                except ValueError:
                    day = None
        out.append(Disclosure(
            day=day, title=title, submitter=_clean(str(row.get("author") or "")),
            url=NAVER_DISC_VIEW.format(code=code), receipt_no=str(row.get("disclosureId") or ""),
            routine=_is_routine(title),
        ))
    return out


def fetch_naver_disclosures(code: str, months: int = 3, pages: int = 2,
                            timeout: Optional[float] = None) -> List[Disclosure]:
    """네이버 증권 공시 목록(로그인·키 불필요). 최신순.

    최근 months개월을 덮을 때까지만 다음 쪽을 부른다 — 보통 종목당 1회 요청으로 끝난다.
    """
    if not code or not code.isdigit() or len(code) != 6:
        raise DataError("네이버 공시는 국내 6자리 종목 코드만 됩니다.")
    cutoff = date.today() - timedelta(days=31 * max(1, months))
    found: Dict[str, Disclosure] = {}
    for page in range(1, max(1, pages) + 1):
        items = parse_naver_disclosures(_naver_disc_json(code, page, timeout), code)
        for item in items:
            found[item.receipt_no or f"{item.day}:{item.title}"] = item
        oldest = min((i.day for i in items if i.day), default=None)
        if len(items) < NAVER_DISC_PAGE_SIZE or (oldest is not None and oldest <= cutoff):
            break
    return sorted(found.values(), key=lambda d: (d.day or date.min), reverse=True)


def fetch_opendart_disclosures(api_key: str, corp_code: str, months: int = 12) -> List[Disclosure]:
    """Open DART 공식 공시 목록(키 필요). 최신순."""
    today = date.today()
    params = {
        "crtfc_key": api_key, "corp_code": corp_code, "bld": "1",
        "bgn_de": (today - timedelta(days=31 * months)).strftime("%Y%m%d"),
        "end_de": today.strftime("%Y%m%d"),
        "sort": "date", "sort_mth": "desc", "page_count": "100", "page_no": "1",
    }
    payload = _get(OPENDART_LIST, params, timeout=AUX_TIMEOUT).json()
    status = _opendart_status(payload)
    if status == "013":
        return []
    if status != "000":
        raise DataError(_mask_secrets(str(payload.get("message") or "Open DART 공시 조회 실패"),
                                      api_key))
    items: List[Disclosure] = []
    for row in payload.get("list") or []:
        receipt = str(row.get("rcept_no") or "")
        title = _clean(str(row.get("report_nm") or ""))
        day = None
        stamp = str(row.get("rcept_dt") or "")
        if len(stamp) == 8 and stamp.isdigit():
            try:
                day = datetime.strptime(stamp, "%Y%m%d").date()
            except ValueError:
                day = None
        if not receipt or not title:
            continue
        items.append(Disclosure(
            day=day, title=title, submitter=_clean(str(row.get("flr_nm") or "")),
            url=DART_VIEW.format(rcp=receipt), receipt_no=receipt, routine=_is_routine(title),
        ))
    return items


def is_etf_name(name: str) -> bool:
    upper = f"{(name or '').upper()} "
    return any(hint in upper for hint in ETF_NAME_HINTS)


# --------------------------------------------------------------------------
# 미국 실적 (Yahoo Finance)
# --------------------------------------------------------------------------
YAHOO_TS = "https://query1.finance.yahoo.com/ws/fundamentals-timeseries/v1/finance/timeseries/{sym}"
_YAHOO_FIELDS = {
    "quarterly": ("quarterlyTotalRevenue", "quarterlyOperatingIncome", "quarterlyNetIncome"),
    "annual": ("annualTotalRevenue", "annualOperatingIncome", "annualNetIncome"),
}


def _yahoo_series(symbol: str, field: str, days: int = 900) -> List[Tuple[date, float]]:
    now = int(time.time())
    try:
        payload = _get(
            YAHOO_TS.format(sym=symbol),
            {"symbol": symbol, "type": field, "merge": "false",
             "period1": now - days * 86400, "period2": now + 86400},
            timeout=AUX_TIMEOUT,
        ).json()
    except Exception:  # noqa: BLE001
        return []
    out: List[Tuple[date, float]] = []
    for block in ((payload.get("timeseries") or {}).get("result") or []):
        for entry in block.get(field) or []:
            if not isinstance(entry, dict):
                continue
            value = _parse_number((entry.get("reportedValue") or {}).get("raw"))
            stamp = str(entry.get("asOfDate") or "")
            if value is None or len(stamp) != 10:
                continue
            try:
                out.append((datetime.strptime(stamp, "%Y-%m-%d").date(), value))
            except ValueError:
                continue
    return sorted(dict(out).items())


def fetch_us_finance(symbol: str) -> FinanceSnapshot:
    """Yahoo 분기·연간 매출·영업이익·순이익(억 달러)."""
    quarters: List[PeriodResult] = []
    annuals: List[PeriodResult] = []
    for period, fields in _YAHOO_FIELDS.items():
        is_quarter = period == "quarterly"
        rev = dict(_yahoo_series(symbol, fields[0]))
        op = dict(_yahoo_series(symbol, fields[1]))
        net = dict(_yahoo_series(symbol, fields[2]))
        stamps = sorted(set(rev) | set(net) | set(op))
        bucket: List[PeriodResult] = []
        for stamp in stamps:
            revenue = rev.get(stamp)
            profit = op.get(stamp)
            income = net.get(stamp)
            if revenue is None and income is None:
                continue
            label = stamp.strftime("%Y.%m") if is_quarter else f"FY{stamp.year}"
            bucket.append(PeriodResult(
                label=label,
                revenue=None if revenue is None else revenue / 1e8,
                op_profit=None if profit is None else profit / 1e8,
                net_income=None if income is None else income / 1e8,
            ))
        if is_quarter:
            quarters = bucket[-FIN_QUARTERS:]
        else:
            annuals = bucket[-FIN_ANNUALS:]
    if not quarters and not annuals:
        return FinanceSnapshot(unit="억 달러", decimals=0, currency="USD",
                               source="Yahoo Finance",
                               note="Yahoo Finance에서 분기 실적을 찾지 못했습니다.")
    return FinanceSnapshot(quarters=quarters, annuals=annuals, unit="억 달러", decimals=0,
                           source="Yahoo Finance", currency="USD")


def build_finance_figure(finance: FinanceSnapshot, period: str = "quarter",
                         height: int = 470) -> go.Figure:
    """세 단으로 나눠 그린다 — 매출액 / 이익 / 이익률(단위가 달라 축을 섞지 않는다)."""
    rows = finance.quarters if period == "quarter" else finance.annuals
    if not rows:
        raise DataError("그릴 실적이 없습니다.")
    labels = [r.label for r in rows]
    revenue = [r.revenue for r in rows]
    profit = [r.op_profit if finance.currency == "KRW" else r.net_income for r in rows]
    profit_name = "영업이익" if finance.currency == "KRW" else "순이익"
    rate = [r.margin if finance.currency == "KRW" else
            (None if not r.revenue or r.net_income is None else r.net_income / r.revenue * 100.0)
            for r in rows]
    rate_name = "영업이익률" if finance.currency == "KRW" else "순이익률"

    fig = make_subplots(
        rows=3, cols=1, shared_xaxes=True,
        row_heights=[0.34, 0.34, 0.32], vertical_spacing=0.085,
    )
    fig.add_trace(
        go.Bar(
            x=labels, y=revenue, name="매출액",
            marker=dict(color=DOWN, opacity=0.62, line=dict(width=0)),
            hovertemplate="%{x} · 매출 %{y:,.0f}" + finance.unit + "<extra></extra>",
        ),
        row=1, col=1,
    )
    fig.add_trace(
        go.Bar(
            x=labels, y=profit, name=profit_name,
            marker=dict(color=GOLD, opacity=0.92, line=dict(width=0)),
            hovertemplate="%{x} · " + profit_name + " %{y:,.0f}" + finance.unit + "<extra></extra>",
        ),
        row=2, col=1,
    )
    fig.add_trace(
        go.Scatter(
            x=labels, y=rate, name=rate_name, mode="lines+markers",
            line=dict(color=UP, width=1.8), marker=dict(size=5, color=UP),
            hovertemplate="%{x} · " + rate_name + " %{y:,.1f}%<extra></extra>",
        ),
        row=3, col=1,
    )
    _base_layout(fig, height)
    fig.update_layout(margin=dict(l=10, r=8, t=30, b=2), bargap=0.42)
    short_unit = "억원" if finance.currency == "KRW" else "억$"
    fig.update_yaxes(title_text=f"매출({short_unit})", title_font=dict(size=9, color="#8FA39C"),
                     range=_padded(revenue), nticks=4, tickformat=",.0f", row=1, col=1)
    fig.update_yaxes(title_text=f"{profit_name}({short_unit})", title_font=dict(size=9, color=GOLD),
                     range=_padded(profit), nticks=4, tickformat=",.0f", row=2, col=1)
    fig.update_yaxes(title_text="이익률(%)", title_font=dict(size=9, color=DIM),
                     range=_padded(rate, 0.28, include_zero=False), nticks=4, row=3, col=1)
    fig.update_xaxes(tickfont=dict(size=9, color=MUTED), row=3, col=1)
    return fig


def finance_table_html(finance: FinanceSnapshot) -> str:
    """실적 표(HTML). 첫 열 기간, 나머지 숫자 우측 정렬."""
    def cell(value: Optional[float]) -> str:
        if value is None:
            return '<td class="sd-num dim">-</td>'
        cls = "sd-num" + (" down" if value < 0 else "")
        return f'<td class="{cls}">{value:,.{finance.decimals}f}</td>'

    def block(title: str, rows: List[PeriodResult]) -> str:
        if not rows:
            return ""
        head = (
            f'<div class="sd-sub">{title}<span>단위 {finance.unit}</span></div>'
            '<div class="sd-table-wrap"><table class="sd-table"><thead><tr>'
            "<th>기간</th><th>매출액</th>"
            f"<th>{'영업이익' if finance.currency == 'KRW' else '순이익'}</th>"
            f"<th>{'당기순이익' if finance.currency == 'KRW' else '영업이익'}</th>"
            "<th>이익률</th></tr></thead><tbody>"
        )
        body = ""
        for row in rows:
            second = row.op_profit if finance.currency == "KRW" else row.net_income
            third = row.net_income if finance.currency == "KRW" else row.op_profit
            margin = row.margin if finance.currency == "KRW" else (
                None if not row.revenue or row.net_income is None
                else row.net_income / row.revenue * 100.0
            )
            margin_html = ('<td class="sd-num dim">-</td>' if margin is None else
                           f'<td class="sd-num">{margin:,.1f}%</td>')
            body += (
                f'<tr><td class="sd-per">{row.label}</td>'
                f"{cell(row.revenue)}{cell(second)}{cell(third)}{margin_html}</tr>"
            )
        return head + body + "</tbody></table></div>"

    parts = [block(f"최근 {len(finance.quarters)}분기", finance.quarters),
             block(f"연간 {len(finance.annuals)}개년", finance.annuals)]
    return "".join(p for p in parts if p)


# --------------------------------------------------------------------------
# 묶음 조회 (앱에서 호출)
# --------------------------------------------------------------------------
@dataclass
class DomesticSnapshot:
    """국내 종목의 수급 + 공시 + 실적."""

    supply: Optional[SupplySnapshot] = None
    finance: Optional[FinanceSnapshot] = None
    disclosures: List[Disclosure] = field(default_factory=list)
    official: bool = False           # Open DART 키 사용 여부
    corp_code: str = ""
    total_disclosures: Optional[int] = None
    warnings: List[str] = field(default_factory=list)
    etf: bool = False

    def main_disclosures(self, limit: int = DISC_LIMIT) -> List[Disclosure]:
        return [d for d in self.disclosures if not d.routine][:limit]

    def routine_count(self) -> int:
        return len([d for d in self.disclosures if d.routine])


def collect_domestic(code: str, name: str, api_key: str = "",
                     with_disclosures: bool = True) -> DomesticSnapshot:
    """국내 종목의 수급 + 공시 + 실적을 한 번에. 부분 실패는 warnings 로 남긴다."""
    snap = DomesticSnapshot(etf=is_etf_name(name))
    try:
        snap.supply = fetch_supply(code)
    except Exception as exc:  # noqa: BLE001
        snap.warnings.append(f"수급 자료를 받지 못했습니다({exc.__class__.__name__}).")
    if with_disclosures:
        _fill_dart(snap, code, name, api_key)
    return snap


def collect_dart(code: str, name: str, api_key: str = "") -> DomesticSnapshot:
    """국내 종목의 공시 + 실적만(수급 제외). 앱에서 따로 캐시하려고 나눠 둔다."""
    snap = DomesticSnapshot(etf=is_etf_name(name))
    _fill_dart(snap, code, name, api_key)
    return snap


def _fill_dart(snap: DomesticSnapshot, code: str, name: str, api_key: str = "") -> None:
    """공시 목록과 실적을 snap 에 채운다(키가 있으면 Open DART 우선)."""
    api_key = (api_key or "").strip()
    if snap.etf:
        snap.warnings.append("ETF는 개별 기업 공시·재무제표 대상이 아닙니다.")
        return

    corp_code = ""
    if api_key:
        try:
            corp_code = opendart_corp_code(name)
            snap.corp_code = corp_code
            snap.disclosures = fetch_opendart_disclosures(api_key, corp_code)
            snap.official = bool(snap.disclosures)
        except Exception as exc:  # noqa: BLE001
            # 예외 원문({exc})은 요청 URL·쿼리스트링(crtfc_key=…)을 물고 오므로 쓰지 않는다.
            snap.warnings.append(
                f"Open DART 공시 조회 실패({_safe_exc_label(exc, api_key)}) — 공개 검색으로 대체했습니다."
            )
    if not snap.disclosures:
        try:
            snap.disclosures = fetch_disclosures(name, code)
        except Exception as exc:  # noqa: BLE001
            snap.warnings.append(f"DART 공시 목록을 받지 못했습니다({exc.__class__.__name__}).")
    snap.disclosures = sorted(
        snap.disclosures, key=lambda d: (d.day or date.min, d.receipt_no), reverse=True,
    )

    if api_key and snap.corp_code:
        try:
            official_fin = fetch_opendart_finance(api_key, snap.corp_code)
        except Exception:  # noqa: BLE001
            official_fin = FinanceSnapshot()
        if not official_fin.empty:
            snap.finance = official_fin
            return
        snap.warnings.append("Open DART 실적 계정을 받지 못해 네이버 금융 자료로 표시합니다.")
    try:
        snap.finance = fetch_finance(code)
    except Exception as exc:  # noqa: BLE001
        snap.warnings.append(f"실적 자료를 받지 못했습니다({exc.__class__.__name__}).")


@dataclass
class OverseasSnapshot:
    """미국 종목의 실적(수급·DART 없음)."""

    finance: Optional[FinanceSnapshot] = None
    warnings: List[str] = field(default_factory=list)


def collect_overseas(symbol: str) -> OverseasSnapshot:
    snap = OverseasSnapshot()
    try:
        snap.finance = fetch_us_finance(symbol)
    except Exception as exc:  # noqa: BLE001
        snap.warnings.append(f"실적 자료를 받지 못했습니다({exc.__class__.__name__}).")
    return snap


if __name__ == "__main__":  # 수동 점검
    import sys

    for arg in sys.argv[1:] or ["005930"]:
        if arg.isdigit() and len(arg) == 6:
            snap = collect_domestic(arg, "삼성전자")
            if snap.supply:
                print(arg, "수급", snap.supply.count, "일",
                      "외국인 5일", format_shares(snap.supply.total("foreign", 5)),
                      "기관 5일", format_shares(snap.supply.total("organ", 5)))
            for d in snap.main_disclosures(5):
                print("  공시", d.date_text, d.title, "|", d.submitter, "|", d.url)
            if snap.finance:
                print("  실적", snap.finance.source, [(r.label, r.revenue, r.op_profit) for r in snap.finance.quarters])
        else:
            snap = collect_overseas(arg)
            if snap.finance:
                print(arg, snap.finance.source, [(r.label, r.revenue, r.net_income) for r in snap.finance.quarters])
