"""결론 카드 PNG 생성 모듈.

계산(지표) -> 한국어 결론 문장 -> 1080px 다크 카드 렌더링(PNG 바이트) 순서로 동작한다.
폰트는 로컬 개발 환경과 Streamlit Cloud 양쪽에서 한국어 폰트를 자동으로 찾는다.
"""

from __future__ import annotations

import io
import math
import os
import re
from dataclasses import dataclass
from datetime import date
from typing import Dict, List, Optional, Sequence, Tuple

import matplotlib

matplotlib.use("Agg")
matplotlib.rcParams["text.parse_math"] = False  # '$' 통화 기호를 수식으로 파싱하지 않게
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
from matplotlib import patheffects as pe  # noqa: E402
from matplotlib.font_manager import FontProperties, fontManager  # noqa: E402
from matplotlib.ticker import FixedLocator  # noqa: E402
from PIL import ImageFont  # noqa: E402

try:  # 패키지로 쓸 때와 스크립트로 쓸 때 모두 동작
    from data_fetcher import NewsItem, StockData, quote_clause
except ImportError:  # pragma: no cover
    from .data_fetcher import NewsItem, StockData, quote_clause  # type: ignore


# --------------------------------------------------------------------------
# 디자인 토큰
# --------------------------------------------------------------------------
W = 1080                # 카드 폭(px)
DPI = 100
M = 60                  # 좌우 여백
PT = DPI / 72.0         # 1pt -> px

BG = "#0A0C0B"
TEXT = "#EDF4EF"
WHITE = "#F4FAF6"
GOLD = "#C6F24E"
GOLD_DIM = "#B3C39A"
UP = "#FF4D4D"          # 상승 = 빨강(한국식 등락색)
DOWN = "#4DA3FF"        # 하락 = 밝은 파랑
GRAY = "#93A49C"
MUTED = "#74857D"
LINE = "#1C2420"
LINE_SOFT = "#161D1A"
WEDGE = "#C6F24E"
GAUGE_BLUE = "#1E4E8C"
GAUGE_MID = "#242D28"
GAUGE_MID2 = "#1C2420"
GAUGE_RED = "#8E2A2A"

CHART_BARS = 24         # 차트에 그리는 최근 거래일 수


# --------------------------------------------------------------------------
# 폰트 탐색
# --------------------------------------------------------------------------
_FONT_FILE_HINTS = [
    # 이 환경(픽클 워크스페이스)
    "/usr/share/fonts/pickle-hwp/NotoSansCJKkr-Regular.otf",
    # Debian/Ubuntu fonts-noto-cjk (Streamlit Cloud packages.txt)
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
    "/usr/share/fonts/opentype/noto/NotoSansCJKkr-Regular.otf",
    "/usr/share/fonts/truetype/noto/NotoSansCJK-Regular.ttc",
    "/usr/share/fonts/truetype/noto/NotoSansCJKkr-Regular.otf",
    "/usr/share/fonts/opentype/noto/NotoSansCJK-VF.otf.ttc",
    # 나눔/은글꼴
    "/usr/share/fonts/truetype/nanum/NanumGothic.ttf",
    "/usr/share/fonts/truetype/nanum/NanumBarunGothic.ttf",
    "/usr/share/fonts/truetype/unfonts-core/UnDotum.ttf",
    # macOS / Windows
    "/System/Library/Fonts/AppleSDGothicNeo.ttc",
    "/System/Library/Fonts/AppleGothic.ttf",
    "/Library/Fonts/AppleGothic.ttf",
    "C:/Windows/Fonts/malgun.ttf",
    "C:/Windows/Fonts/gulim.ttc",
    # 앱 폴더에 동봉한 경우
    "fonts/NotoSansCJKkr-Regular.otf",
]

_BOLD_FILE_HINTS = [
    "/usr/share/fonts/pickle-hwp/NotoSansCJKkr-Bold.otf",
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc",
    "/usr/share/fonts/opentype/noto/NotoSansCJKkr-Bold.otf",
    "/usr/share/fonts/truetype/noto/NotoSansCJK-Bold.ttc",
    "/usr/share/fonts/truetype/noto/NotoSansCJKkr-Bold.otf",
    "/usr/share/fonts/truetype/nanum/NanumGothicBold.ttf",
    "/System/Library/Fonts/AppleSDGothicNeo.ttc",
    "C:/Windows/Fonts/malgunbd.ttf",
]

_CJK_FONT_NAMES = (
    "Noto Sans CJK KR", "Noto Sans KR", "Noto Sans CJK JP", "NanumGothic",
    "Malgun Gothic", "AppleGothic", "Apple SD Gothic Neo", "UnDotum",
    "NanumBarunGothic", "Source Han Sans KR", "IPAGothic",
)


def _exists(path: str) -> bool:
    try:
        return os.path.exists(path) and os.path.getsize(path) > 1024
    except OSError:
        return False


def _scan_font_dirs() -> List[str]:
    """폰트 디렉터리를 훑어 한글 폰트 파일을 찾는다(배포 환경 대비)."""
    found: List[str] = []
    roots = [
        "/usr/share/fonts", "/usr/local/share/fonts", os.path.expanduser("~/.fonts"),
        os.path.expanduser("~/.local/share/fonts"), "/Library/Fonts", "/System/Library/Fonts",
        "C:/Windows/Fonts", os.path.join(os.path.dirname(os.path.abspath(__file__)), "fonts"),
    ]
    pattern = re.compile(r"(Noto(Sans|Serif).*(CJK|KR|Kor)|Nanum|Malgun|AppleGothic|AppleSDGothic|UnDotum)", re.I)
    for root in roots:
        if not os.path.isdir(root):
            continue
        for dirpath, _dirnames, filenames in os.walk(root):
            for name in filenames:
                if name.lower().endswith((".otf", ".ttf", ".ttc")) and pattern.search(name):
                    found.append(os.path.join(dirpath, name))
            if len(found) > 40:
                return found
    return found


def find_korean_font() -> Tuple[str, Optional[str]]:
    """(본문용 한글 폰트 경로, 굵은 폰트 경로 또는 None)를 돌려준다."""
    regular = ""
    for path in _FONT_FILE_HINTS:
        if _exists(path):
            regular = path
            break
    if not regular:
        scanned = _scan_font_dirs()
        # 가능하면 굵기 없는(Regular) 파일을 고른다.
        regular_candidates = [p for p in scanned if not re.search(r"(bold|black|heavy)", p, re.I)]
        regular = (regular_candidates or scanned or [""])[0]
    if not regular:
        # matplotlib에 등록된 폰트 이름으로 마지막 시도
        for name in _CJK_FONT_NAMES:
            try:
                path = fontManager.findfont(FontProperties(family=name), fallback_to_default=False)
                if path and _exists(path):
                    regular = path
                    break
            except Exception:  # noqa: BLE001
                continue
    if not regular:
        raise RuntimeError(
            "한글 폰트를 찾지 못했습니다. `packages.txt`에 fonts-noto-cjk를 추가하거나 "
            "fonts/ 폴더에 NotoSansCJKkr-Regular.otf를 넣어 주세요."
        )

    bold = ""
    for path in _BOLD_FILE_HINTS:
        if _exists(path):
            bold = path
            break
    if not bold and regular:
        directory = os.path.dirname(regular)
        try:
            for name in os.listdir(directory):
                if re.search(r"(bold|black)", name, re.I) and name.lower().endswith((".otf", ".ttf", ".ttc")):
                    bold = os.path.join(directory, name)
                    break
        except OSError:
            pass
        if not bold:
            scanned = [p for p in _scan_font_dirs() if re.search(r"(bold|black)", p, re.I)]
            bold = scanned[0] if scanned else ""
    return regular, (bold or None)


_FONT_CACHE: Dict[str, str] = {}


def font_paths() -> Tuple[str, Optional[str]]:
    if "regular" not in _FONT_CACHE:
        reg, bold = find_korean_font()
        _FONT_CACHE["regular"] = reg
        _FONT_CACHE["bold"] = bold or ""
    return _FONT_CACHE["regular"], (_FONT_CACHE.get("bold") or None)


# --------------------------------------------------------------------------
# 텍스트 측정 / 줄바꿈
# --------------------------------------------------------------------------
class Measurer:
    """PIL로 실제 폰트 폭을 재서 줄바꿈과 카드 높이를 계산한다."""

    def __init__(self, path: str):
        self.path = path
        self._fonts: Dict[int, ImageFont.FreeTypeFont] = {}

    def _font(self, px: int) -> ImageFont.FreeTypeFont:
        px = max(4, int(round(px)))
        if px not in self._fonts:
            self._fonts[px] = ImageFont.truetype(self.path, px)
        return self._fonts[px]

    def width(self, text: str, size_pt: float, bold: bool = False) -> float:
        px = size_pt * PT
        try:
            w = self._font(px).getlength(text)
        except Exception:  # noqa: BLE001
            w = len(text) * px * 0.9
        if bold:  # 가짜 굵기(stroke)만큼 살짝 넓게 잡는다
            w += max(1.0, px * 0.05)
        return float(w)

    def wrap(self, text: str, size_pt: float, max_width: float) -> List[str]:
        if not text:
            return [""]
        lines: List[str] = []
        for para in text.split("\n"):
            tokens = re.findall(r"\S+\s*", para) or [""]
            current = ""
            for token in tokens:
                candidate = current + token
                if self.width(candidate.rstrip(), size_pt) <= max_width or not current:
                    if self.width(candidate.rstrip(), size_pt) > max_width and not current:
                        # 한 덩어리가 한 줄보다 길면 글자 단위로 쪼갠다
                        for ch in token:
                            if self.width((current + ch), size_pt) <= max_width or not current:
                                current += ch
                            else:
                                lines.append(current.rstrip())
                                current = ch
                        continue
                    current = candidate
                else:
                    lines.append(current.rstrip())
                    current = token
            if current.strip():
                lines.append(current.rstrip())
        return lines or [""]


# --------------------------------------------------------------------------
# 지표 계산
# --------------------------------------------------------------------------
@dataclass
class Indicators:
    dates: List[date]
    closes: np.ndarray
    highs: np.ndarray
    lows: np.ndarray
    volumes: np.ndarray
    ma20_series: np.ndarray
    ma20: float
    disparity: float
    rsi_series: np.ndarray
    rsi: float
    support: float
    support_date: date
    resistance: float
    resistance_date: date
    wedge_slope: float
    wedge_points: Tuple[int, int]
    wedge_value: float
    wedge_direction: str
    wedge_gap_pct: float
    wedge_crossed_recently: bool
    weekly_pct: float
    weekly_abs: float
    week_streak: int
    day_changes: np.ndarray
    avg_volume20: float
    last_volume_ratio: float


def _sma(values: np.ndarray, window: int) -> np.ndarray:
    out = np.full(len(values), np.nan)
    if len(values) < window:
        return out
    kernel = np.ones(window) / window
    valid = np.convolve(values, kernel, mode="valid")
    out[window - 1:] = valid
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


def _find_wedge(highs: np.ndarray, closes: np.ndarray, window: int = 20) -> Tuple[float, Tuple[int, int], str]:
    """최근 window(20거래일) 안의 주요 두 고점(종가 기준)을 잇는 빗각 추세선.

    종가 고점을 쓰면 장중 한 번 튜는 꼬리(스파이크)에 선이 휘지 않아 카드의 가격 흐름과
    선이 자연스럽게 붙는다. 장중 고점은 저항선 계산에만 쓴다.
    반환: (기울기(봉당), (첫 점 인덱스, 둘째 점 인덱스), '하락'|'상승')
    """
    highs = closes
    n = len(highs)
    start = max(1, n - window)
    peaks = [
        i for i in range(start, n - 1)
        if highs[i] >= highs[i - 1] and highs[i] >= highs[i + 1]
    ]
    # 둘째 점은 마지막 봉보다 앞서야 추세선이 현재가까지 연장된다.
    peaks = [i for i in peaks if i <= n - 3]

    best_pair: Optional[Tuple[int, int, float]] = None
    if len(peaks) >= 2:
        i2 = peaks[-1]                      # 가장 최근 고점
        earlier = [i for i in peaks[:-1] if i2 - i >= 2]
        if earlier:
            i1 = max(earlier, key=lambda i: highs[i])   # 그 앞의 가장 높은 고점
            slope = (highs[i2] - highs[i1]) / (i2 - i1)
            best_pair = (i1, i2, slope)
    if best_pair is None and len(peaks) == 1:
        i2 = peaks[0]
        window_slice = highs[start:i2]
        if len(window_slice) >= 2:
            i1 = int(np.argmax(window_slice)) + start
            if i2 - i1 >= 2:
                best_pair = (i1, i2, (highs[i2] - highs[i1]) / (i2 - i1))
    if best_pair is None:
        # 고점이 부족하면 최근 10봉 회귀로 대체(마지막 봉은 제외해 연장 여지를 남긴다)
        xs = np.arange(max(0, n - 11), n - 1)
        ys = highs[max(0, n - 11): n - 1]
        if len(xs) >= 2:
            slope = float(np.polyfit(xs, ys, 1)[0])
            return slope, (int(xs[0]), int(xs[-1])), ("상승" if slope >= 0 else "하락")
        return 0.0, (n - 3, n - 2), "하락"

    i1, i2, slope = best_pair
    return float(slope), (i1, i2), ("상승" if slope > 0 else "하락")


def compute_indicators(data: StockData) -> Indicators:
    bars = data.bars
    if len(bars) < 30:
        raise ValueError("지표를 계산하려면 최소 30거래일의 일봉이 필요합니다.")
    dates = [b.date for b in bars]
    closes = np.array([b.close for b in bars], dtype=float)
    highs = np.array([b.high for b in bars], dtype=float)
    lows = np.array([b.low for b in bars], dtype=float)
    volumes = np.array([b.volume for b in bars], dtype=float)

    ma20_series = _sma(closes, 20)
    ma20 = float(ma20_series[-1])
    disparity = (closes[-1] / ma20 - 1.0) * 100.0

    rsi_series = _rsi_wilder(closes[-60:] if len(closes) >= 60 else closes, 14)
    rsi = float(rsi_series[-1])

    recent = slice(max(0, len(bars) - 20), len(bars))
    support = float(lows[recent].min())
    support_idx = int(np.argmin(lows[recent])) + (len(bars) - 20 if len(bars) > 20 else 0)
    resistance = float(highs[recent].max())
    resistance_idx = int(np.argmax(highs[recent])) + (len(bars) - 20 if len(bars) > 20 else 0)

    slope, (i1, i2), direction = _find_wedge(highs, closes)
    # 빗각은 종가 고점을 연결하므로, 기준점도 종가 라인을 쓴다.
    base = closes
    wedge_value = float(base[i2] + slope * (len(bars) - 1 - i2))
    wedge_gap = (closes[-1] - wedge_value) / wedge_value * 100.0 if wedge_value else 0.0
    crossed_recently = False
    if len(bars) >= 4:
        prev_vals = [base[i2] + slope * (len(bars) - 1 - k - 1 - i2) for k in range(3)]
        prev_above = [closes[-2 - k] > v for k, v in enumerate(prev_vals)]
        now_above = closes[-1] > wedge_value
        crossed_recently = now_above != prev_above[0]

    day_changes = np.zeros(len(closes))
    day_changes[1:] = np.diff(closes) / closes[:-1] * 100.0

    if len(closes) >= 6:
        weekly_pct = (closes[-1] / closes[-6] - 1.0) * 100.0
        weekly_abs = closes[-1] - closes[-6]
    else:
        weekly_pct = (closes[-1] / closes[0] - 1.0) * 100.0
        weekly_abs = closes[-1] - closes[0]

    # 주간 흐름이 몇 주 연속 같은 방향인지
    streak = 0
    sign = 0
    k = 0
    while len(closes) - 6 * (k + 1) >= 0 and k < 8:
        end = len(closes) - 1 - 5 * k
        start = end - 5
        if start < 0:
            break
        pct = closes[end] / closes[start] - 1.0
        s = 1 if pct > 0 else -1
        if k == 0:
            sign = s
            streak = 1
        elif s == sign:
            streak += 1
        else:
            break
        k += 1

    avg_volume20 = float(volumes[-20:].mean()) if len(volumes) >= 20 else float(volumes.mean())
    last_volume_ratio = float(volumes[-1] / avg_volume20) if avg_volume20 else 0.0

    return Indicators(
        dates=dates, closes=closes, highs=highs, lows=lows, volumes=volumes,
        ma20_series=ma20_series, ma20=ma20, disparity=disparity,
        rsi_series=rsi_series, rsi=rsi,
        support=support, support_date=dates[support_idx],
        resistance=resistance, resistance_date=dates[resistance_idx],
        wedge_slope=slope, wedge_points=(i1, i2), wedge_value=wedge_value,
        wedge_direction=direction, wedge_gap_pct=wedge_gap,
        wedge_crossed_recently=crossed_recently,
        weekly_pct=weekly_pct, weekly_abs=weekly_abs, week_streak=streak,
        day_changes=day_changes, avg_volume20=avg_volume20,
        last_volume_ratio=last_volume_ratio,
    )


# --------------------------------------------------------------------------
# 숫자 포맷 / 결론 문장
# --------------------------------------------------------------------------
def fmt_num(value: float, data: StockData) -> str:
    """단위 없는 숫자 표기."""
    if data.kind == "index" or data.market != "KR":
        if abs(value) >= 1000:
            return f"{value:,.2f}"
        return f"{value:,.2f}"
    return f"{value:,.0f}"


def fmt_price(value: float, data: StockData, unit: bool = True) -> str:
    body = fmt_num(value, data)
    if not unit:
        return body
    if data.kind == "index":
        return body  # 지수는 카드 상단에서 단위 없이 보여 준다
    if data.market == "KR":
        return f"{body}원"
    return f"${body}"


def fmt_unit(data: StockData) -> str:
    if data.kind == "index":
        return "pt"
    return "원" if data.market == "KR" else "달러"


def _rsi_zone(rsi: float) -> str:
    if rsi >= 70:
        return "과매수권"
    if rsi >= 60:
        return "강세 쪽 상단"
    if rsi >= 50:
        return "중립 상단"
    if rsi >= 45:
        return "약세 쪽 중립"
    if rsi >= 35:
        return "중립 하단"
    if rsi >= 30:
        return "약세권"
    return "과매도권"


def _md(d: date) -> str:
    return f"{d.month:02d}/{d.day:02d}"


_NAME_SUFFIX = re.compile(
    r"[,\s]+(inc\.?|incorporation|corporation|corp\.?|co\.?|ltd\.?|limited|plc|n\.v\.|ag|se|s\.a\.|b\.v\.|new|class [a-c])$",
    re.I,
)


def clean_name(name: str, limit: int = 30) -> str:
    """'Berkshire Hathaway Inc. New' 처럼 긴 영문 상호에서 군더더기를 덜어 낸다."""
    out = (name or "").strip()
    for _ in range(4):
        trimmed = _NAME_SUFFIX.sub("", out).strip()
        if trimmed == out or len(trimmed) < 3:
            break
        out = trimmed
    if len(out) > limit:
        out = out[: limit - 1].rstrip() + "…"
    return out


def _signed(value: float, digits: int = 2, suffix: str = "%") -> str:
    return f"{value:+.{digits}f}{suffix}"


def _iro(token: str) -> str:
    """숫자·문자열 뒤에 붙는 조사 '로'/'으로'를 골라 준다."""
    s = str(token).strip().rstrip("%").replace(",", "")
    if not s:
        return "로"
    ch = s[-1]
    if ch.isdigit():
        # 0(영)·3(삼)·6(육)은 받침이 있어 '으로', 나머지는 '로'
        return "으로" if ch in "036" else "로"
    code = ord(ch) - 0xAC00
    if 0 <= code < 11172:
        jong = code % 28
        return "로" if jong in (0, 8) else "으로"  # 8 = ㄹ
    return "로"


def pick_quote_news(news: Sequence[NewsItem], limit: int = 2) -> List[NewsItem]:
    """결론 문단에 인용할 기사를 고른다(점수 0 이상, 같은 사안은 하나만)."""
    picked: List[NewsItem] = []
    keys: List[str] = []
    for item in news or []:
        if item.score < 0:
            continue
        key = re.sub(r"[^0-9a-z가-힣]", "", item.title.lower())[:4]
        if key and key in keys:
            continue
        keys.append(key)
        picked.append(item)
        if len(picked) >= limit:
            break
    return picked


def _news_sentence(news: Sequence[NewsItem], limit: int = 2) -> str:
    """선별된 주요 뉴스 1~2건을 한 문장으로 정리한다(규칙 기반)."""
    picked = pick_quote_news(news, limit)
    if not picked:
        return ""
    parts = [
        f'{_md(item.date)} {clean_name(item.source, 16)}의 “{quote_clause(item.title, 44)}”'
        for item in picked
    ]
    return "뉴스로는 " + ", ".join(parts) + " 보도가 있었습니다."


def _news_footnote(data: StockData) -> str:
    """각주用 뉴스 출처·기간 문구."""
    news = list(getattr(data, "news", None) or [])
    if not news:
        return "뉴스: 최근 주요 기사 없음."
    feeds = sorted({n.feed for n in news if n.feed})
    dates = sorted(n.date for n in news)
    span = _md(dates[0]) if dates[0] == dates[-1] else f"{_md(dates[0])}~{_md(dates[-1])}"
    return f"뉴스: {'·'.join(feeds) or '언론 보도'}({span})."


def build_conclusion(data: StockData, ind: Indicators) -> Tuple[str, str]:
    """지표를 근거로 자연스러운 한국어 결론 2문단을 만든다."""
    d = _md(data.last.date)
    close = fmt_price(ind.closes[-1], data)
    ma20 = fmt_price(ind.ma20, data)
    sup = fmt_price(ind.support, data)
    res = fmt_price(ind.resistance, data)
    wedge = fmt_price(ind.wedge_value, data)

    above_ma = ind.closes[-1] >= ind.ma20
    ma_word = "위" if above_ma else "아래"
    sup_gap = (ind.closes[-1] / ind.support - 1) * 100
    res_gap = (ind.resistance - ind.closes[-1]) / ind.resistance * 100
    abs_gap = abs(ind.disparity)

    if ind.wedge_gap_pct >= 0.3:
        cross_phrase = (
            f"종가가 {abs(ind.wedge_gap_pct):.1f}% 웃돌아 상향 돌파"
            if ind.wedge_crossed_recently
            else f"종가가 {abs(ind.wedge_gap_pct):.1f}% 웃돌아 상방 우위"
        )
    elif ind.wedge_gap_pct <= -0.3:
        cross_phrase = (
            f"종가가 {abs(ind.wedge_gap_pct):.1f}% 밑돌아 하향 이탈"
            if ind.wedge_crossed_recently
            else f"종가가 {abs(ind.wedge_gap_pct):.1f}% 밑돌아 하방 압력"
        )
    else:
        cross_phrase = "종가가 선에 붙어 있어 방향성 판단이 어려운"

    rsi_txt = f"{ind.rsi:.1f}"
    para1 = (
        f"{d} 종가는 {close}{_iro(close)} 20일선 {ma20}보다 {abs_gap:.1f}% {ma_word}이고 "
        f"RSI14는 {rsi_txt}{_iro(rsi_txt)} {_rsi_zone(ind.rsi)}입니다. "
        f"20거래일 지지선 {sup}({_md(ind.support_date)} 장중)보다 {sup_gap:.1f}% 위, "
        f"저항선 {res}({_md(ind.resistance_date)} 장중)보다 {res_gap:.1f}% 아래입니다. "
        f"{ind.wedge_direction} 빗각(기준일 약 {wedge})은 {cross_phrase} "
        f"{'상태입니다' if ind.wedge_crossed_recently else '구간입니다'}."
    )

    # --- 2문단: 주간 흐름, 최근 5거래일, 위치, 판단
    if ind.week_streak >= 2 and ind.weekly_pct > 0:
        week_desc = f"{ind.week_streak}주 연속 상승했습니다."
    elif ind.week_streak >= 2 and ind.weekly_pct < 0:
        week_desc = f"{ind.week_streak}주 연속 하락했습니다."
    elif ind.weekly_pct >= 0:
        week_desc = "한 주 만에 반등했습니다." if ind.day_changes[-1] >= 0 else "주간으로는 올랐습니다."
    else:
        week_desc = "주간 기준으로 밀렸습니다."

    window = slice(max(0, len(ind.day_changes) - 5), len(ind.day_changes))
    recent_changes = ind.day_changes[window]
    up_days = int((recent_changes > 0).sum())
    big_idx = int(np.argmax(np.abs(recent_changes))) + (len(ind.day_changes) - len(recent_changes))
    big_day = ind.dates[big_idx]
    big_pct = float(ind.day_changes[big_idx])

    # 최근 5거래일 중 장중 급등 후 밀린 날이 있으면 그 장면을 먼저 짚는다
    spike_idx = None
    spike_ratio = 0.0
    for k in range(len(ind.day_changes) - 5, len(ind.day_changes)):
        if k < 0 or k >= len(ind.closes) or ind.closes[k] <= 0:
            continue
        ratio = ind.highs[k] / ind.closes[k] - 1
        if ratio > spike_ratio:
            spike_ratio = ratio
            spike_idx = k

    if spike_idx is not None and spike_ratio >= 0.05:
        flow = (
            f"{_md(ind.dates[spike_idx])} 장중 {fmt_price(ind.highs[spike_idx], data)}까지 "
            f"올랐다가 차익 매물로 밀렸습니다."
        )
    elif abs(big_pct) >= 2.5:
        verb = "올랐습니다" if big_pct > 0 else "밀렸습니다"
        flow = (
            f"최근 5거래일 중 {up_days}일 상승했고, {_md(big_day)} {_signed(big_pct)}로 "
            f"가장 크게 {verb}."
        )
    else:
        flow = f"최근 5거래일 중 {up_days}일 상승하며 완만하게 움직였습니다."

    if above_ma:
        position = f"20일선({ma20}) 위를 지키고 있습니다."
    else:
        position = f"20일선({ma20})은 아직 회복하지 못했습니다."

    if ind.rsi >= 70:
        judgement = (
            f"RSI가 {rsi_txt}{_iro(rsi_txt)} 단기 과열권이라 추격 매수보다 눌림 대응이 유리하고, "
            f"조정 시 20일선({ma20})이 1차 지지 역할을 할 것으로 보입니다."
        )
    elif above_ma and ind.rsi >= 55:
        if ind.wedge_gap_pct < -1:
            judgement = (
                f"이 선을 지키는 동안은 상승 흐름이 유지되지만, {ind.wedge_direction} 빗각({wedge})을 "
                f"넘어서야 상단이 열리는 구간입니다."
            )
        else:
            judgement = (
                "이 선을 지키는 동안은 상승 흐름이 유지되고, 조정이 나와도 20일선 부근이 "
                "1차 지지로 작동할 가능성이 큽니다."
            )
    elif above_ma:
        judgement = (
            f"다만 RSI가 {rsi_txt}{_iro(rsi_txt)} 힘이 약해, "
            f"저항선 {res}을 넘어서기 전까지는 박스권으로 보는 편이 안전합니다."
        )
    elif ind.rsi <= 30:
        judgement = (
            f"과매도권이라 기술적 반등 여지는 있으나, 반등이 나와도 20일선({ma20})을 "
            f"넘기 전까지는 추세 전환으로 보기 어렵습니다."
        )
    elif ind.rsi < 45:
        judgement = (
            f"20일선을 회복하기 전까지는 반등보다 조정 연장 쪽에 무게를 두는 편이 "
            f"안전하고, 지지선 {sup}이 무너지면 낙폭이 커질 수 있습니다."
        )
    else:
        judgement = (
            f"{ma20}을 되찾지 못해 추세 전환으로 단정하기는 이르고, {ind.wedge_direction} 빗각을 "
            f"확실히 웃돌며 저항선 {res}에 다가서야 중기 흐름이 바뀝니다."
        )

    para2 = (
        f"주간 {_signed(ind.weekly_pct)}로 {week_desc} {flow} {_news_sentence(getattr(data, 'news', None) or [])} "
        f"{position} {judgement}"
    )
    para2 = re.sub(r"\s{2,}", " ", para2).strip()
    return para1, para2


# --------------------------------------------------------------------------
# 최근 5거래일 표 / 비고
# --------------------------------------------------------------------------
def _table_rows(data: StockData, ind: Indicators, count: int = 5) -> List[Dict[str, str]]:
    rows = []
    n = len(ind.closes)
    eps = 1e-6
    for offset in range(count - 1, -1, -1):
        i = n - 1 - offset
        if i < 0:
            continue
        chg = float(ind.day_changes[i])
        note = ""
        five_high = float(ind.highs[max(0, i - 4): i + 1].max())
        if ind.highs[i] >= ind.resistance - eps:
            note = "20일 고점"
        elif ind.lows[i] <= ind.support + eps:
            note = "20일 저점"
        elif i == n - 1:
            if ind.closes[i] > ind.ma20:
                note = "20일선 회복"
            elif ind.wedge_gap_pct > 0:
                note = "빗각 상회"
            elif ind.last_volume_ratio >= 1.8:
                note = "거래량 급증"
            elif ind.closes[i] > ind.closes[i - 1] and ind.closes[i] >= ind.closes[i - 4: i].max():
                note = "단기 반등"
        elif ind.highs[i] >= five_high - eps and ind.closes[i] < ind.highs[i]:
            note = f"장중 고점 {fmt_num(ind.highs[i], data)}"
        elif abs(chg) >= 5:
            note = "급등" if chg > 0 else "급락"
        rows.append({
            "date": _md(ind.dates[i]),
            "close": fmt_num(ind.closes[i], data),
            "chg": _signed(chg),
            "note": note,
            "up": chg >= 0,
        })
    return rows


def _stats_rows(data: StockData, ind: Indicators) -> List[str]:
    unit = fmt_unit(data)
    rows = [
        f"지지 {fmt_num(ind.support, data)} · 저항 {fmt_num(ind.resistance, data)} · "
        f"빗각 약 {fmt_num(ind.wedge_value, data)} ({unit})",
        f"RSI14 {ind.rsi:.1f} · MA20 {fmt_num(ind.ma20, data)} · 괴리율 {ind.disparity:+.2f}%",
    ]
    week_unit = "원" if (data.market == "KR" and data.kind == "stock") else ""
    third = [f"주간 {ind.weekly_abs:+,.0f}{week_unit}({ind.weekly_pct:+.2f}%)"
             if data.market == "KR" and data.kind == "stock"
             else f"주간 {ind.weekly_abs:+,.2f}({ind.weekly_pct:+.2f}%)"]
    fund = {k: v for k, v in (data.fundamentals or {}).items()
            if v and v.upper() not in {"N/A", "NA", "-", "0"}}
    if fund.get("marketValue"):
        third.append(f"시총 {fund['marketValue']}")
    if fund.get("per"):
        third.append(f"PER {fund['per']}")
    elif fund.get("pbr"):
        third.append(f"PBR {fund['pbr']}")
    rows.append(" · ".join(third))
    return rows


# --------------------------------------------------------------------------
# 그리기
# --------------------------------------------------------------------------
class _Canvas:
    def __init__(self, height_px: int):
        self.H = height_px
        reg, bold = font_paths()
        self._reg_path = reg
        self._bold_path = bold
        self._faux_bold = bold is None
        self.fig = plt.figure(figsize=(W / DPI, height_px / DPI), dpi=DPI, facecolor=BG)
        self.ax = self.fig.add_axes([0, 0, 1, 1], facecolor=BG)
        self.ax.set_xlim(0, W)
        self.ax.set_ylim(height_px, 0)
        self.ax.set_axis_off()
        self.ax.set_facecolor(BG)

    def _fp(self, size: float, bold: bool) -> FontProperties:
        path = self._bold_path if (bold and self._bold_path) else self._reg_path
        return FontProperties(fname=path, size=size)

    def text(self, x: float, y: float, s: str, size: float, color: str,
             bold: bool = False, ha: str = "left", va: str = "center",
             alpha: float = 1.0, zorder: int = 5):
        t = self.ax.text(x, y, s, fontproperties=self._fp(size, bold), color=color,
                         ha=ha, va=va, alpha=alpha, zorder=zorder)
        if bold and self._faux_bold:
            t.set_path_effects([pe.withStroke(linewidth=max(0.45, size * 0.05), foreground=color)])
        return t

    def line(self, x0: float, y0: float, x1: float, y1: float, color: str,
             lw: float = 1.0, ls: str = "-", zorder: int = 2, alpha: float = 1.0):
        self.ax.plot([x0, x1], [y0, y1], color=color, lw=lw, ls=ls, alpha=alpha,
                     zorder=zorder, solid_capstyle="butt", dash_capstyle="butt")

    def rect(self, x: float, y: float, w: float, h: float, color: str, zorder: int = 2):
        self.ax.add_patch(plt.Rectangle((x, y), w, h, facecolor=color, edgecolor="none", zorder=zorder))

    def save(self, path: Optional[str]) -> bytes:
        buf = io.BytesIO()
        self.fig.savefig(buf, format="png", dpi=DPI, facecolor=BG, edgecolor=BG,
                         bbox_inches=None, pad_inches=0)
        plt.close(self.fig)
        data = buf.getvalue()
        if path:
            with open(path, "wb") as fh:
                fh.write(data)
        return data


def _nice_ticks(lo: float, hi: float, count: int = 5) -> List[float]:
    span = hi - lo
    if span <= 0:
        return [lo]
    raw = span / max(1, count - 1)
    mag = 10 ** math.floor(math.log10(raw))
    step = mag
    for mult in (1, 2, 2.5, 5, 10):
        if mag * mult >= raw:
            step = mag * mult
            break
    start = math.floor(lo / step) * step
    ticks = []
    value = start
    while value <= hi + step * 0.001:
        ticks.append(round(value, 6))
        value += step
    return ticks


def _tick_label(value: float) -> str:
    if abs(value) >= 100:
        return f"{value:,.0f}"
    return f"{value:,.1f}"


def _draw_chart(canvas: _Canvas, data: StockData, ind: Indicators,
                rect: Tuple[float, float, float, float]) -> None:
    x0, y0, w, h = rect
    left_pad = 46  # y축 라벨 자리
    ax = canvas.fig.add_axes([(x0 + left_pad) / W, 1 - (y0 + h) / canvas.H,
                              (w - left_pad) / W, h / canvas.H], facecolor=BG)
    n = len(ind.closes)
    start = max(0, n - CHART_BARS)
    xs = np.arange(start, n)
    closes = ind.closes[start:]
    ma = ind.ma20_series[start:]

    wedge_x = np.array([max(start, ind.wedge_points[0]), n - 1])
    base = ind.closes
    i2 = ind.wedge_points[1]
    wedge_y = np.array([base[i2] + ind.wedge_slope * (x - i2) for x in wedge_x])

    lo = min(float(closes.min()), ind.support, float(wedge_y.min()), float(ind.lows[start:].min()))
    hi = max(float(closes.max()), ind.resistance, float(wedge_y.max()), float(ind.highs[start:].max()))
    span = max(hi - lo, 1e-6)
    lo -= span * 0.05
    hi += span * 0.06
    ticks = _nice_ticks(lo, hi, 6)
    if len(ticks) >= 2:
        step = ticks[1] - ticks[0]
        ax_top = ticks[-1] + step * 0.55
        ax_bottom = ticks[0] - step * 0.22
    else:
        ax_top, ax_bottom = hi, lo

    ax.set_ylim(ax_bottom, ax_top)
    ax.set_xlim(start - 0.6, n - 0.4)

    ax.axhline(ind.resistance, color=UP, lw=1.0, ls=(0, (4, 4)), alpha=0.85, zorder=1)
    ax.axhline(ind.support, color=DOWN, lw=1.0, ls=(0, (4, 4)), alpha=0.85, zorder=1)
    ax.plot(wedge_x, wedge_y, color=WEDGE, lw=1.7, zorder=3)
    ax.plot(xs, ma, color=GOLD, lw=1.9, zorder=4)
    ax.plot(xs, closes, color=WHITE, lw=2.1, zorder=5, solid_joinstyle="round")

    up_last = closes[-1] >= closes[-2] if len(closes) > 1 else True
    point_color = UP if up_last else DOWN
    ax.scatter([n - 1], [closes[-1]], s=34, color=point_color, zorder=6, linewidths=0)

    ax.yaxis.set_major_locator(FixedLocator(ticks))
    ax.set_yticklabels([_tick_label(t) for t in ticks])
    tick_positions = [start, start + 6, start + 12, start + 18, n - 1]
    tick_positions = sorted({p for p in tick_positions if start <= p <= n - 1})
    ax.set_xticks(tick_positions)
    ax.set_xticklabels([_md(ind.dates[p]) for p in tick_positions])

    for spine in ("top", "right", "left"):
        ax.spines[spine].set_visible(False)
    ax.spines["bottom"].set_color(LINE_SOFT)
    ax.spines["bottom"].set_linewidth(1.2)
    ax.tick_params(axis="y", colors=GRAY, labelsize=11, length=0, pad=8)
    ax.tick_params(axis="x", colors=GRAY, labelsize=11.5, length=0, pad=10)

    # 주석: 저항 / 지지 / 빗각 / 마지막 종가
    pad = (ax_top - ax_bottom) * 0.012
    min_gap = (ax_top - ax_bottom) * 0.035
    res_y = ind.resistance + pad
    close_y = closes[-1] + pad * 2.2
    wedge_y_lab = ind.wedge_value - pad * 1.2
    if close_y - wedge_y_lab < min_gap:  # 두 라벨이 겹치면 벌려 놓는다
        push = (min_gap - (close_y - wedge_y_lab)) / 2
        close_y += push
        wedge_y_lab -= push
    wedge_va = "top"
    if wedge_y_lab < ax_bottom + (ax_top - ax_bottom) * 0.08:
        wedge_y_lab = ind.wedge_value + pad * 1.2
        wedge_va = "bottom"
    box = dict(facecolor=BG, edgecolor="none", pad=1.2)

    # 저항 라벨: 마지막 종가 라벨과 겹치면 왼쪽으로 옮긴다
    if abs(close_y - res_y) < min_gap:
        ax.text(start - 0.1, res_y, f"저항 {fmt_num(ind.resistance, data)}",
                color=UP, fontsize=12.5, ha="left", va="bottom", clip_on=False,
                fontproperties=_fp(data), bbox=box)
    else:
        ax.text(n - 0.6, res_y, f"저항 {fmt_num(ind.resistance, data)}",
                color=UP, fontsize=12.5, ha="right", va="bottom", clip_on=False,
                fontproperties=_fp(data), bbox=box)
    ax.text(start + 0.3, ind.support - pad * 1.6, f"지지 {fmt_num(ind.support, data)}",
            color=DOWN, fontsize=12.5, ha="left", va="top", clip_on=False,
            fontproperties=_fp(data), bbox=box)
    ax.text(n - 0.6, wedge_y_lab, f"빗각 {fmt_num(ind.wedge_value, data)}",
            color=WEDGE, fontsize=12.0, ha="right", va=wedge_va, clip_on=False,
            fontproperties=_fp(data), bbox=box)
    ax.text(n - 1.4, close_y, fmt_num(closes[-1], data),
            color=point_color, fontsize=13.0, ha="right", va="bottom", clip_on=False,
            fontproperties=_fp(data), bbox=box)


def _fp(data: StockData) -> FontProperties:
    reg, _bold = font_paths()
    return FontProperties(fname=reg, size=12)


def _legend(canvas: _Canvas, x_right: float, y: float, items: Sequence[Tuple[str, str]],
            size: float = 13.0) -> None:
    meas = Measurer(canvas._reg_path)
    seg = 22
    gap_line_text = 8
    gap_items = 26
    total = sum(seg + gap_line_text + meas.width(label, size) for label, _ in items) + gap_items * (len(items) - 1)
    x = x_right - total
    for label, color in items:
        canvas.line(x, y, x + seg, y, color=color, lw=2.0)
        canvas.text(x + seg + gap_line_text, y, label, size, GRAY)
        x += seg + gap_line_text + meas.width(label, size) + gap_items


def _draw_rsi_gauge(canvas: _Canvas, ind: Indicators, y_top: float, height: float = 14) -> None:
    x0, x1 = M, W - M
    width = x1 - x0
    def px(value: float) -> float:
        return x0 + width * max(0.0, min(100.0, value)) / 100.0

    canvas.rect(x0, y_top, px(30) - x0, height, GAUGE_BLUE)
    canvas.rect(px(30), y_top, px(50) - px(30), height, GAUGE_MID2)
    canvas.rect(px(50), y_top, px(70) - px(50), height, GAUGE_MID)
    canvas.rect(px(70), y_top, x1 - px(70), height, GAUGE_RED)
    # 현재 RSI 눈금
    tick_x = px(ind.rsi)
    canvas.rect(tick_x - 2, y_top - 8, 4, height + 16, GOLD)
    for value in (0, 30, 50, 70, 100):
        ha = "left" if value == 0 else ("right" if value == 100 else "center")
        canvas.text(px(value), y_top + height + 22, str(value), 13.5, GRAY, ha=ha)


def generate_card(data: StockData, out_path: Optional[str] = None) -> bytes:
    """StockData를 받아 결론 카드 PNG를 만들고 바이트로 돌려준다."""
    ind = compute_indicators(data)
    para1, para2 = build_conclusion(data, ind)
    table = _table_rows(data, ind)
    stats = _stats_rows(data, ind)

    reg, _bold = font_paths()
    meas = Measurer(reg)

    # ---- 1단계: 텍스트 줄 수를 먼저 계산해 카드 높이를 정한다
    S_TITLE, S_CODE, S_SUB = 24.0, 16.0, 13.5
    S_PRICE, S_CHG = 47.0, 20.0
    S_H2, S_BODY, S_STAT = 20.0, 17.0, 15.0
    S_TABLE, S_FOOT = 16.0, 11.8
    LSP_BODY, LSP_STAT, LSP_FOOT = 1.62, 1.66, 1.66

    content_w = W - 2 * M
    p1_lines = meas.wrap(para1, S_BODY, content_w)
    p2_lines = meas.wrap(para2, S_BODY, content_w)
    foot_line1 = (f"출처: {data.source} 일봉, {data.last.date.isoformat()} 종가 기준. "
                  f"{_news_footnote(data)} "
                  "지수·주가는 지연될 수 있으며 투자 판단 참고용입니다.")
    foot_line2 = ("RSI는 최근 60거래일 일봉 기준 Wilder 산출, 빗각은 최근 20거래일 내 "
                  "주요 두 고점 연결 추세선, 지지·저항은 20거래일 장중 저점·고점입니다.")
    foot_lines = meas.wrap(foot_line1, S_FOOT, content_w) + meas.wrap(foot_line2, S_FOOT, content_w)

    body_lh = S_BODY * PT * LSP_BODY
    stat_lh = S_STAT * PT * LSP_STAT
    foot_lh = S_FOOT * PT * LSP_FOOT
    chart_h = 296
    table_row_h = 42.0

    # ---- 2단계: y 커서를 앞으로 굴리며 좌표를 확정
    pos: Dict[str, float] = {}
    y = 42.0
    name_h = S_TITLE * PT
    pos["name"] = y + name_h / 2
    y += name_h + 16
    price_h = S_PRICE * PT
    pos["price"] = y + price_h / 2
    y += price_h + 24
    pos["divider1"] = y
    y += 34

    pos["h_conclusion"] = y + (S_H2 * PT) / 2
    y += S_H2 * PT + 20
    pos["p1"] = y
    y += len(p1_lines) * body_lh + body_lh * 0.55
    pos["p2"] = y
    y += len(p2_lines) * body_lh + body_lh * 0.75
    pos["stats"] = y
    y += len(stats) * stat_lh + 26

    pos["divider2"] = y
    y += 30
    pos["h_chart"] = y + (S_H2 * PT) / 2
    y += S_H2 * PT + 44
    pos["chart"] = y
    y += chart_h + 34
    pos["divider3"] = y
    y += 30

    pos["h_table"] = y + (S_H2 * PT) / 2
    y += S_H2 * PT + 18
    pos["table_head"] = y + (S_TABLE * PT) / 2
    y += S_TABLE * PT + 12
    pos["table_rows"] = y + 8
    y += len(table) * table_row_h + 18
    pos["divider4"] = y
    y += 30

    pos["h_rsi"] = y + (S_H2 * PT) / 2
    y += S_H2 * PT + 22
    pos["gauge"] = y
    y += 14 + 40
    pos["divider5"] = y
    y += 26
    pos["foot"] = y
    y += len(foot_lines) * foot_lh + 6
    total_h = int(math.ceil(y + 30))

    # ---- 3단계: 실제 렌더링
    c = _Canvas(total_h)

    # 헤더
    display_name = clean_name(data.name)
    subtitle = f"{data.last.date.isoformat()}({data.market_label}) 종가 기준"
    sub_w = meas.width(subtitle, S_SUB)
    avail_name = W - 2 * M - sub_w - 34 - meas.width(data.code, S_CODE) - 14
    name_size = S_TITLE
    while name_size > 15 and meas.width(display_name, name_size, bold=True) > avail_name:
        name_size -= 0.5
    c.text(M, pos["name"], display_name, name_size, WHITE, bold=True)
    name_w = meas.width(display_name, name_size, bold=True)
    c.text(M + name_w + 14, pos["name"] + 2, data.code, S_CODE, GRAY)
    c.text(W - M, pos["name"] + 2, subtitle, S_SUB, MUTED, ha="right")

    # 가격
    last = ind.closes[-1]
    prev = data.prev_close if data.prev_close else ind.closes[-2]
    change = last - prev
    change_pct = (last / prev - 1) * 100 if prev else 0.0
    color = UP if change > 0 else (DOWN if change < 0 else GRAY)
    price_text = fmt_price(last, data)
    sign = "+" if change > 0 else ("-" if change < 0 else "")
    if data.market == "KR" and data.kind == "stock":
        chg_text = f"{sign}{abs(change):,.0f} ({sign}{abs(change_pct):.2f}%)"
    else:
        chg_text = f"{sign}{abs(change):,.2f} ({sign}{abs(change_pct):.2f}%)"
    price_size = S_PRICE
    while price_size > 30 and (
        meas.width(price_text, price_size, bold=True) + meas.width(chg_text, S_CHG, bold=True) + 20
        > W - 2 * M
    ):
        price_size -= 1
    c.text(M, pos["price"], price_text, price_size, WHITE, bold=True)
    price_w = meas.width(price_text, price_size, bold=True)
    c.text(M + price_w + 20, pos["price"] + 6, chg_text, S_CHG, color, bold=True)
    c.line(M, pos["divider1"], W - M, pos["divider1"], LINE, lw=1.4)

    # 결론
    c.text(M, pos["h_conclusion"], "결론", S_H2, GOLD, bold=True)
    yy = pos["p1"]
    for line in p1_lines:
        c.text(M, yy + body_lh / 2, line, S_BODY, TEXT)
        yy += body_lh
    yy = pos["p2"]
    for line in p2_lines:
        c.text(M, yy + body_lh / 2, line, S_BODY, TEXT)
        yy += body_lh

    yy = pos["stats"]
    for line in stats:
        c.text(M, yy + stat_lh / 2, line, S_STAT, GRAY)
        yy += stat_lh

    c.line(M, pos["divider2"], W - M, pos["divider2"], LINE, lw=1.2)

    # 차트
    c.text(M, pos["h_chart"], "종가 vs 20일선", S_H2, GOLD, bold=True)
    _legend(c, W - M, pos["h_chart"], [
        (f"{ind.wedge_direction} 빗각", WEDGE),
        ("종가", WHITE),
        ("20일선(MA20)", GOLD),
    ])
    _draw_chart(c, data, ind, (M, pos["chart"], W - 2 * M, chart_h))
    c.line(M, pos["divider3"], W - M, pos["divider3"], LINE, lw=1.2)

    # 최근 5거래일 표
    c.text(M, pos["h_table"], "최근 5거래일 종가", S_H2, GOLD, bold=True)
    col_x = [M, M + 190, M + 400, M + 570]
    header_y = pos["table_head"]
    for x, label in zip(col_x, ["날짜", "종가", "등락률", "비고"]):
        c.text(x, header_y, label, S_TABLE - 1, MUTED)
    yy = pos["table_rows"]
    for row in table:
        c.text(col_x[0], yy + table_row_h / 2, row["date"], S_TABLE, TEXT)
        c.text(col_x[1], yy + table_row_h / 2, row["close"], S_TABLE, WHITE)
        c.text(col_x[2], yy + table_row_h / 2, row["chg"], S_TABLE,
               UP if row["up"] else DOWN)
        if row["note"]:
            c.text(col_x[3], yy + table_row_h / 2, row["note"], S_TABLE - 1, GRAY)
        yy += table_row_h
    c.line(M, pos["divider4"], W - M, pos["divider4"], LINE, lw=1.2)

    # RSI
    c.text(M, pos["h_rsi"], "RSI(14, Wilder)", S_H2, GOLD, bold=True)
    c.text(W - M, pos["h_rsi"], f"{ind.rsi:.1f}", 28.0, GOLD, bold=True, ha="right")
    _draw_rsi_gauge(c, ind, pos["gauge"])
    c.line(M, pos["divider5"], W - M, pos["divider5"], LINE, lw=1.2)

    # 각주
    yy = pos["foot"]
    for line in foot_lines:
        c.text(M, yy + foot_lh / 2, line, S_FOOT, MUTED)
        yy += foot_lh

    return c.save(out_path)


def generate_card_file(data: StockData, path: str) -> str:
    generate_card(data, out_path=path)
    return path


def suggest_filename(data: StockData) -> str:
    safe = re.sub(r'[\\/:*?"<>|]+', "", clean_name(data.name)).strip() or data.code
    return f"{safe}_결론카드_{data.last.date.strftime('%Y%m%d')}.png"


if __name__ == "__main__":  # 수동 점검: python card_generator.py 티와이홀딩스
    import sys

    try:
        from data_fetcher import get_stock
    except ImportError:  # pragma: no cover
        from stock_card_app.data_fetcher import get_stock  # type: ignore

    queries = sys.argv[1:] or ["티와이홀딩스"]
    for q in queries:
        stock = get_stock(q)
        out = suggest_filename(stock)
        generate_card(stock, out_path=out)
        print(f"{q} -> {out} ({os.path.getsize(out)} bytes)")
