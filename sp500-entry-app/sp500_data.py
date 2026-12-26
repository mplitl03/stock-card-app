"""S&P 500 선물(MES=F → ES=F) 타점 데이터·판정 로직.

Streamlit 화면(app.py)과 분리된 순수 파이썬 모듈이다. 외부 라이브러리는 필요 없다
(표준 라이브러리 urllib로 Yahoo Finance chart API를 읽고, 설치돼 있으면 yfinance를
폴백으로 쓴다). 모든 계산은 요청 안에서 스레드로 동시 조회해 만든다.

- 거시 5종(VIX·SKEW·MOVE·DXY·미 10년물) + 일봉/주봉 = 5분 캐시 대상(fetch_slow)
- 15m·1h·1분봉→3분봉 리샘플·원/달러 환율 = 15초 자동갱신 대상(fetch_live)
- 100점 만점 방향 판정(기본 50점 + 추세 4항목 각 ±10점 + 거시 방어 5항목) · 20선 · ATR 1:2 OCO

2026-12-26: 기존 미니앱 `sp500-entry/app.py`(Flask)의 검증된 100점 로직·데이터 로직을
그대로 옮겨 와 Streamlit 웹앱용으로 정리한 것.
"""

from __future__ import annotations

import json
import math
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

KST = ZoneInfo("Asia/Seoul")
NY = ZoneInfo("America/New_York")

MES_USD_PER_POINT = 5.0   # MES 1계약 = $5 / 1p

# 시드 계산기 기본값 — 공개 저장소용 일반 예시값(화면에서 자유롭게 수정 가능)
DEFAULT_SEED = {
    "balance": 6_000_000.0,   # 예시 시드(원)
    "stopline": 2_000_000.0,  # 예시 영구 중단선(원)
    "risk_pct": 0.02,         # 1회 최대 손실 2%
    "day_pct": 0.03,          # 일 최대 손실 3%
    "month_pct": 0.10,        # 월 최대 손실 -10%
}

KR_WD = ["월", "화", "수", "목", "금", "토", "일"]

MACRO_DEFS = [
    ("vix", "^VIX", "VIX", "공포지수", "idx"),
    ("skew", "^SKEW", "SKEW", "테일헤지", "idx"),
    ("move", "^MOVE", "MOVE", "채권 변동성", "idx"),
    ("dxy", "DX-Y.NYB", "DXY", "달러 인덱스", "idx"),
    ("tnx", "^TNX", "US 10Y", "미 10년물", "pct"),
]


# ---------------------------------------------------------------------------
# 계산 도우미
# ---------------------------------------------------------------------------
def _f(v):
    try:
        f = float(v)
        return f if math.isfinite(f) else None
    except Exception:
        return None


def _bars_from_df(df):
    """pandas DataFrame(yfinance) -> [(ts_ms, o, h, l, c, v), ...] (NaN 행 제거)."""
    out = []
    if df is None or len(df) == 0:
        return out
    try:
        o_arr = df["Open"].tolist()
        h_arr = df["High"].tolist()
        l_arr = df["Low"].tolist()
        c_arr = df["Close"].tolist()
        v_arr = df["Volume"].tolist() if "Volume" in df else None
        idx = df.index
    except Exception:
        return out
    for i in range(len(idx)):
        o, h, l, c = _f(o_arr[i]), _f(h_arr[i]), _f(l_arr[i]), _f(c_arr[i])
        if o is None or h is None or l is None or c is None:
            continue
        try:
            ts = idx[i].timestamp()
        except Exception:
            continue
        v = _f(v_arr[i]) if v_arr is not None and i < len(v_arr) else 0.0
        out.append((int(ts * 1000), o, h, l, c, v or 0.0))
    return out


def _bars_http(sym: str, period: str, interval: str):
    """표준 라이브러리만으로 Yahoo Finance chart API를 읽어 봉 목록을 만든다.

    period: 5d / 10d / 1y / 2y, interval: 1m / 15m / 1h(→60m) / 1d / 1wk
    """
    import urllib.parse
    import urllib.request

    rng = period
    iv = {"1h": "60m"}.get(interval, interval)
    url = "https://query1.finance.yahoo.com/v8/finance/chart/%s?range=%s&interval=%s" % (
        urllib.parse.quote(sym, safe=""),
        urllib.parse.quote(rng, safe=""),
        urllib.parse.quote(iv, safe=""),
    )
    # 긴 Chrome UA는 Yahoo가 429로 막는 경우가 있어 짧은 UA를 쓴다(실측).
    req = urllib.request.Request(url, headers={
        "User-Agent": "Mozilla/5.0",
        "Accept": "application/json",
        "Accept-Encoding": "identity",
    })
    with urllib.request.urlopen(req, timeout=8) as resp:
        raw = resp.read(3_000_000)
    data = json.loads(raw.decode("utf-8"))
    res_list = (data.get("chart") or {}).get("result") or []
    if not res_list:
        raise RuntimeError("yahoo chart 결과 없음: %s" % sym)
    res = res_list[0]
    ts = res.get("timestamp") or []
    q = ((res.get("indicators") or {}).get("quote") or [{}])[0]
    o_arr = q.get("open") or []
    h_arr = q.get("high") or []
    l_arr = q.get("low") or []
    c_arr = q.get("close") or []
    v_arr = q.get("volume") or []
    if len(v_arr) < len(ts):
        v_arr = list(v_arr) + [0.0] * (len(ts) - len(v_arr))
    out = []
    for t, o, h, l, c, v in zip(ts, o_arr, h_arr, l_arr, c_arr, v_arr):
        o, h, l, c = _f(o), _f(h), _f(l), _f(c)
        if o is None or h is None or l is None or c is None:
            continue
        out.append((int(t) * 1000, o, h, l, c, _f(v) or 0.0))
    return out


def _sma(vals, n):
    if len(vals) < n:
        return None
    return sum(vals[-n:]) / float(n)


def _atr_wilder(bars, period=14):
    """15분봉 ATR(14) — Wilder 평활."""
    if len(bars) < period + 2:
        return None
    trs = []
    for i in range(1, len(bars)):
        h, l, pc = bars[i][2], bars[i][3], bars[i - 1][4]
        trs.append(max(h - l, abs(h - pc), abs(l - pc)))
    atr = sum(trs[:period]) / float(period)
    for tr in trs[period:]:
        atr = (atr * (period - 1) + tr) / float(period)
    return atr


def _resample(bars, step_sec):
    """분봉을 정확히 step_sec초 단위 OHLCV(ts,o,h,l,c,v)로 리샘플한다.

    버킷은 epoch 경계에 맞춰 3분이면 :00·:03·:06 … :15·:30 처럼 15분봉과 같은 경계로 정렬된다.
    """
    step_ms = int(step_sec) * 1000
    out = []
    cur = None
    for b in bars:
        ts = int(b[0])
        key = ts - (ts % step_ms)
        o, h, l, c = b[1], b[2], b[3], b[4]
        v = b[5] if len(b) > 5 else 0.0
        if cur is None or key != cur[0]:
            cur = [key, o, h, l, c, v]
            out.append(cur)
        else:
            if h > cur[2]:
                cur[2] = h
            if l < cur[3]:
                cur[3] = l
            cur[4] = c
            cur[5] += v
    return [tuple(x) for x in out]


def _rsi_wilder(closes, period=14):
    """Wilder RSI(14) — closes와 같은 길이의 리스트, 초반(period 미만)은 None."""
    n = len(closes)
    out = [None] * n
    if n <= period:
        return out
    gains = []
    losses = []
    for i in range(1, n):
        ch = closes[i] - closes[i - 1]
        if ch >= 0:
            gains.append(ch)
            losses.append(0.0)
        else:
            gains.append(0.0)
            losses.append(-ch)
    ag = sum(gains[:period]) / float(period)
    al = sum(losses[:period]) / float(period)

    def _val(ag, al):
        if al == 0:
            return 100.0 if ag > 0 else 50.0
        return 100.0 - (100.0 / (1.0 + ag / al))

    out[period] = _val(ag, al)
    for i in range(period + 1, n):
        ag = (ag * (period - 1) + gains[i - 1]) / float(period)
        al = (al * (period - 1) + losses[i - 1]) / float(period)
        out[i] = _val(ag, al)
    return out


def _macro_tag(key: str, pct: float):
    """1년 백분위 -> (태그, 레벨). 레벨: calm | normal | warn | alert."""
    if key == "vix":
        if pct <= 20:
            return "안정", "calm"
        if pct <= 40:
            return "보통", "normal"
        if pct <= 60:
            return "주의", "warn"
        if pct <= 80:
            return "경계", "warn"
        return "공포", "alert"
    if pct >= 80:
        return {
            "skew": "테일 경계",
            "move": "변동 경계",
            "dxy": "강달러 경계",
            "tnx": "고금리 경계",
        }.get(key, "경계"), "alert"
    if pct >= 60:
        return "높음", "warn"
    if pct <= 20:
        return "낮음", "calm"
    return "보통", "normal"


def _next_open_et(now_ny: datetime):
    """다음 선물 개장 시각(ET). Sun 18:00 ~ Fri 17:00, 평일 17~18시 브레이크."""
    wd = now_ny.weekday()
    if wd < 5 and 17 <= now_ny.hour < 18:
        return now_ny.replace(hour=18, minute=0, second=0, microsecond=0)
    d0 = now_ny.date()
    for add in range(0, 9):
        day = d0 + timedelta(days=add)
        w = day.weekday()
        if w == 6:  # 일요일 18:00
            cand = datetime(day.year, day.month, day.day, 18, 0, tzinfo=NY)
            if cand > now_ny:
                return cand
        elif w < 5:  # 월~금 00:00 개장(17:00 마감)
            day_open = datetime(day.year, day.month, day.day, 0, 0, tzinfo=NY)
            day_close = datetime(day.year, day.month, day.day, 17, 0, tzinfo=NY)
            if day_open <= now_ny < day_close:
                return now_ny
            if day_open > now_ny:
                return day_open
    return None


def _fmt_kst(dt: datetime) -> str:
    k = dt.astimezone(KST)
    return "%s %02d:%02d KST" % (KR_WD[k.weekday()], k.hour, k.minute)


# ---------------------------------------------------------------------------
# 시세 조회 — Yahoo chart API(표준 라이브러리) 우선, 실패하면 yfinance 폴백
# ---------------------------------------------------------------------------
def _make_hist():
    """(hist, engines) — hist(sym, period, interval)은 [(ts_ms,o,h,l,c,v), ...].

    yahoo-http가 먼저, 비거나 실패하면 설치돼 있는 경우에 한해 yfinance를 쓴다.
    engines["last"]에 마지막으로 데이터를 준 엔진 이름이 남는다.
    """
    try:
        import yfinance as yf  # 무거운 라이브러리 — 있을 때만 폴백으로 쓴다
    except Exception:  # noqa: BLE001
        yf = None
    engines = {"last": "yahoo-http"}

    def hist(sym, period, interval):
        err = None
        try:
            bars = _bars_http(sym, period, interval)
            if bars:
                engines["last"] = "yahoo-http"
                return bars
            err = RuntimeError("yahoo-http 빈 응답: %s" % sym)
        except Exception as e:  # noqa: BLE001
            err = e
        if yf is not None:
            try:
                df = yf.Ticker(sym).history(period=period, interval=interval, auto_adjust=False)
                bars = _bars_from_df(df)
                if bars:
                    engines["last"] = "yfinance"
                    return bars
                err = err or RuntimeError("yfinance 빈 응답: %s" % sym)
            except Exception as e:  # noqa: BLE001
                err = err or e
        raise RuntimeError("시세 조회 실패 %s (%s, %s): %r" % (sym, period, interval, err))

    return hist, engines


def _run_parallel(jobs):
    """jobs: [(name, fn)] — 스레드로 동시에 조회해 {name: (value, error)}로 돌려준다."""
    from concurrent.futures import ThreadPoolExecutor

    out = {}
    if not jobs:
        return out
    ex = ThreadPoolExecutor(max_workers=min(8, len(jobs)))
    try:
        futs = [(ex.submit(fn), name) for name, fn in jobs]
        for fu, name in futs:
            try:
                out[name] = (fu.result(), None)
            except Exception as e:  # noqa: BLE001
                out[name] = (None, e)
    finally:
        ex.shutdown(wait=False)
    return out


def _fetch_bars_3m(hist, sym):
    """1분봉 → 정확히 3분 단위 OHLCV로 리샘플 (Yahoo는 3m 인터벌을 직접 주지 않는다)."""
    bars3 = []
    note_3m = ""
    try:
        _b1 = hist(sym, "5d", "1m")
        if len(_b1) < 30:
            try:
                _b1b = hist(sym, "1d", "1m")
                if len(_b1b) > len(_b1):
                    _b1 = _b1b
            except Exception:  # noqa: BLE001
                pass
        if _b1:
            _b1.sort(key=lambda b: b[0])
            bars3 = _resample(_b1, 180)
    except Exception:  # noqa: BLE001
        note_3m = "3분봉 원천(1분봉) 조회 실패 — 잠시 뒤 새로고침"
    if len(bars3) < 20:
        note_3m = note_3m or "Yahoo 1분봉 데이터가 비어 3분봉을 만들지 못했습니다 — 잠시 뒤 새로고침"
    return bars3, note_3m


def _fetch_fx(hist):
    """원/달러 환율(KRW=X) 최신값 — (fx 또는 None, 오류 문자열 또는 None)."""
    try:
        fb = hist("KRW=X", "5d", "1d")
        fs = [b[4] for b in fb if b[4] is not None]
        if fs:
            return round(fs[-1], 2), None
    except Exception as e:  # noqa: BLE001
        return None, "KRW=X 조회 실패: %r" % e
    return None, None


def _fetch_macro(hist):
    """거시 5종 1년 백분위 — (macro 목록, macro_pct 사전, 오류 목록)."""
    macro = []
    macro_pct = {}
    errs = []
    for key, sym, name, note, unit in MACRO_DEFS:
        try:
            mb = hist(sym, "1y", "1d")
            ser = [b[4] for b in mb if b[4] is not None]
            if len(ser) < 30:
                raise RuntimeError("1년 데이터 부족(%d)" % len(ser))
            val = ser[-1]
            prev = ser[-2] if len(ser) >= 2 else val
            chg = (val / prev - 1.0) * 100.0 if prev else 0.0
            pct = sum(1 for x in ser if x <= val) / float(len(ser)) * 100.0
            tag, level = _macro_tag(key, pct)
            last_dt = datetime.fromtimestamp(mb[-1][0] / 1000.0, tz=timezone.utc).astimezone(NY)
            macro.append({
                "key": key, "name": name, "note": note, "unit": unit,
                "value": round(val, 2), "change_pct": round(chg, 2),
                "pct": round(pct, 1), "tag": tag, "level": level,
                "n": len(ser),
                "last_date": last_dt.strftime("%Y-%m-%d"),
            })
            macro_pct[key] = pct
        except Exception as e:  # noqa: BLE001
            errs.append("%s 조회 실패: %r" % (sym, e))
    return macro, macro_pct, errs


def _fetch_spx(hist):
    """S&P500 현물 참고값 — (spx_spot, spx_chg, 오류 문자열 또는 None)."""
    try:
        sb = hist("^GSPC", "10d", "1d")
        ss = [b[4] for b in sb]
        if len(ss) >= 2:
            return round(ss[-1], 2), round((ss[-1] / ss[-2] - 1.0) * 100.0, 2), None
        if ss:
            return round(ss[-1], 2), None, None
    except Exception as e:  # noqa: BLE001
        return None, None, "^GSPC 조회 실패: %r" % e
    return None, None, None


def _fast_quotes(hist, sym):
    """단기 시세 — 15m(5d)·1h(10d)·1m→3m(5d)·원/달러(KRW=X)를 동시에 조회한다."""
    res = _run_parallel([
        ("15m", lambda: hist(sym, "5d", "15m")),
        ("1h", lambda: hist(sym, "10d", "1h")),
        ("3m", lambda: _fetch_bars_3m(hist, sym)),
        ("fx", lambda: _fetch_fx(hist)),
    ])
    bars15, e15 = res["15m"]
    bars1h, e1h = res["1h"]
    if e15 is not None:
        raise e15
    if e1h is not None:
        raise e1h
    if res["3m"][1] is None:
        bars3, note_3m = res["3m"][0]
    else:
        bars3, note_3m = [], "3분봉 원천(1분봉) 조회 실패 — 잠시 뒤 새로고침"
    if res["fx"][1] is None:
        fx, fx_err = res["fx"][0]
    else:
        fx, fx_err = None, "KRW=X 조회 실패: %r" % (res["fx"][1],)
    return {"bars15": bars15, "bars1h": bars1h, "bars3": bars3, "note_3m": note_3m,
            "fx": fx, "fx_err": fx_err}


def _slow_quotes(hist, sym):
    """거시 5종(VIX·SKEW·MOVE·DXY·US10Y) + S&P500 현물 + 일봉(1y)·주봉(2y) — 5분 캐시 대상."""
    res = _run_parallel([
        ("1d", lambda: hist(sym, "1y", "1d")),
        ("1wk", lambda: hist(sym, "2y", "1wk")),
        ("macro", lambda: _fetch_macro(hist)),
        ("spx", lambda: _fetch_spx(hist)),
    ])
    bars1d, ed = res["1d"]
    bars1w, ew = res["1wk"]
    if ed is not None:
        raise ed
    if ew is not None:
        raise ew
    if res["macro"][1] is None:
        macro, macro_pct, macro_errs = res["macro"][0]
    else:
        macro, macro_pct, macro_errs = [], {}, ["거시 조회 실패: %r" % (res["macro"][1],)]
    if res["spx"][1] is None:
        spx_spot, spx_chg, spx_err = res["spx"][0]
    else:
        spx_spot, spx_chg, spx_err = None, None, "^GSPC 조회 실패: %r" % (res["spx"][1],)
    return {"bars1d": bars1d, "bars1w": bars1w, "macro": macro, "macro_pct": macro_pct,
            "macro_errs": macro_errs, "spx_spot": spx_spot, "spx_chg": spx_chg, "spx_err": spx_err}


def fetch_slow() -> dict:
    """거시 5종 + 일봉/주봉 + S&P500 현물 + 환율 — Streamlit 캐시 TTL 300초 대상."""
    hist, engines = _make_hist()
    errors = []
    for sym in ("MES=F", "ES=F"):
        try:
            sq = _slow_quotes(hist, sym)
            if len(sq["bars1d"]) >= 60 and len(sq["bars1w"]) >= 20:
                errs = list(sq["macro_errs"])
                if sq["spx_err"]:
                    errs.append(sq["spx_err"])
                fx, fx_err = _fetch_fx(hist)
                if fx_err:
                    errs.append(fx_err)
                return {
                    "ok": True, "src": sym, "engine": engines["last"],
                    "bars1d": sq["bars1d"], "bars1w": sq["bars1w"],
                    "macro": sq["macro"], "macro_pct": sq["macro_pct"],
                    "spx_spot": sq["spx_spot"], "spx_chg": sq["spx_chg"],
                    "fx": fx, "errors": errs,
                }
            errors.append("%s 장기 데이터 부족 (1d=%d, 1wk=%d)" % (sym, len(sq["bars1d"]), len(sq["bars1w"])))
        except Exception as e:  # noqa: BLE001
            errors.append("%s 장기 조회 실패: %r" % (sym, e))
    return {"ok": False, "errors": errors or ["거시·장기 데이터를 불러오지 못했습니다"]}


def fetch_live(slow_src: str = "MES=F") -> dict:
    """15m·1h·1분봉→3분봉 리샘플·환율 — Streamlit 캐시 TTL 15초 대상."""
    hist, engines = _make_hist()
    errors = []
    src = None
    fq = None
    cands = [slow_src] + [s for s in ("MES=F", "ES=F") if s != slow_src]
    for sym in cands:
        try:
            f = _fast_quotes(hist, sym)
            if len(f["bars15"]) >= 30 and len(f["bars1h"]) >= 20:
                src, fq = sym, f
                break
            errors.append("%s 단기 데이터 부족 (15m=%d, 1h=%d)" % (sym, len(f["bars15"]), len(f["bars1h"])))
        except Exception as e:  # noqa: BLE001
            errors.append("%s 단기 조회 실패: %r" % (sym, e))
    if src is None:
        return {"ok": False, "errors": errors or ["MES=F/ES=F 단기 데이터를 불러오지 못했습니다"]}
    if fq["fx_err"]:
        errors.append(fq["fx_err"])
    return {
        "ok": True, "src": src, "engine": engines["last"],
        "bars15": fq["bars15"], "bars1h": fq["bars1h"], "bars3": fq["bars3"],
        "note_3m": fq["note_3m"], "fx": fq["fx"], "errors": errors,
    }


# ---------------------------------------------------------------------------
# 페이로드 계산 (점수 0~100 · 20선 · ATR OCO · 시드)
# ---------------------------------------------------------------------------
def compute_payload(src, bars15, bars1h, bars1d, bars1w, bars3, note_3m,
                    macro, macro_pct, spx_spot, spx_chg, fx, errors, engine,
                    seed_cfg=None) -> dict:
    sc = dict(DEFAULT_SEED)
    if seed_cfg:
        for k in ("balance", "stopline", "risk_pct", "day_pct", "month_pct"):
            if seed_cfg.get(k) is not None:
                sc[k] = float(seed_cfg[k])
    if fx is None:
        fx = 1350.0  # 조회 실패 시 참고 기본값
    price = bars15[-1][4]                      # 15분봉 마지막 종가 = 현재가
    prev_day_close = bars1d[-2][4] if len(bars1d) >= 2 else bars1d[-1][4]
    price_chg_pct = (price / prev_day_close - 1.0) * 100.0 if prev_day_close else 0.0

    closes_d = [b[4] for b in bars1d]
    closes_w = [b[4] for b in bars1w]
    closes_h = [b[4] for b in bars1h]

    w20 = _sma(closes_w, 20)
    ma50 = _sma(closes_d, 50)
    ma200 = _sma(closes_d, 200)
    ma20h = _sma(closes_h, 20)

    diff_1h = (price - ma20h) if ma20h else 0.0
    if diff_1h > 5.0:
        gate_key, gate_label, gate_short = "LONG_ONLY", "매수만 가능", "매수만"
    elif diff_1h < -5.0:
        gate_key, gate_label, gate_short = "SHORT_ONLY", "매도만 가능", "매도만"
    else:
        gate_key, gate_label, gate_short = "NEUTRAL", "관망 — 1h 20선 ±5p 이내", "관망"

    # 5단계 방향 판정 — 100점 만점(기본 50점) + 추세 4항목(각 ±10점, 최대 ±40) + 거시 방어 5항목 → 0~100 클램프
    # 구간: 80↑ 무조건 롱 · 60~79 롱 위주 · 41~59 관망 · 21~40 숏 위주 · 20↓ 무조건 숏
    score = 50.0
    reasons = []
    trend_item_pts = {}

    def _add(pts, label, value, tone):
        nonlocal score
        score += pts
        reasons.append({"label": label, "value": value, "tone": tone, "pts": pts})

    if w20:
        d = (price / w20 - 1.0) * 100.0
        if d >= 0:
            trend_item_pts["w20"] = 10.0
            _add(10.0, "주봉 20주선 ▲", "%+.2f%%" % d, "up")
        else:
            trend_item_pts["w20"] = -10.0
            _add(-10.0, "주봉 20주선 ▼", "%+.2f%%" % d, "down")
    if ma50:
        d = (price / ma50 - 1.0) * 100.0
        if d >= 0:
            trend_item_pts["ma50"] = 10.0
            _add(10.0, "일봉 50일선 ▲", "%+.2f%%" % d, "up")
        else:
            trend_item_pts["ma50"] = -10.0
            _add(-10.0, "일봉 50일선 ▼", "%+.2f%%" % d, "down")
    if ma200:
        d = (price / ma200 - 1.0) * 100.0
        if d >= 0:
            trend_item_pts["ma200"] = 10.0
            _add(10.0, "일봉 200일선 ▲", "%+.2f%%" % d, "up")
        else:
            trend_item_pts["ma200"] = -10.0
            _add(-10.0, "일봉 200일선 ▼", "%+.2f%%" % d, "down")
    if gate_key == "LONG_ONLY":
        trend_item_pts["ma20h"] = 10.0
        _add(10.0, "1h 20선 ▲", "%+.1fp" % diff_1h, "up")
    elif gate_key == "SHORT_ONLY":
        trend_item_pts["ma20h"] = -10.0
        _add(-10.0, "1h 20선 ▼", "%+.1fp" % diff_1h, "down")
    else:
        trend_item_pts["ma20h"] = 0.0
        reasons.append({"label": "1h 20선", "value": "%+.1fp 관망" % diff_1h, "tone": "flat", "pts": 0.0})

    trend_pts = score - 50.0

    macro_pts = {}
    vix_pct = macro_pct.get("vix")
    if vix_pct is not None:
        if vix_pct <= 20:
            macro_pts["vix"] = 5.0
            _add(5.0, "VIX %d%%p" % round(vix_pct), "안정", "calm")
        elif vix_pct >= 80:
            macro_pts["vix"] = -10.0
            _add(-10.0, "VIX %d%%p" % round(vix_pct), "공포", "alert")
        elif vix_pct >= 60:
            macro_pts["vix"] = -5.0
            _add(-5.0, "VIX %d%%p" % round(vix_pct), "경계", "warn")
        else:
            macro_pts["vix"] = 0.0
            reasons.append({"label": "VIX %d%%p" % round(vix_pct), "value": "보통", "tone": "flat", "pts": 0.0})
    for key, w, nm, tone in (("skew", -2.5, "SKEW", "warn"), ("move", -2.5, "MOVE", "warn"),
                             ("dxy", -5.0, "DXY", "alert"), ("tnx", -5.0, "금리", "alert")):
        p = macro_pct.get(key)
        if p is None:
            continue
        if p >= 80:
            macro_pts[key] = w
            _add(w, "%s %d%%p" % (nm, round(p)), "경계", tone)
        elif p >= 60:
            macro_pts[key] = 0.0
            reasons.append({"label": "%s %d%%p" % (nm, round(p)), "value": "높음", "tone": "flat", "pts": 0.0})
        else:
            macro_pts[key] = 0.0
    macro_pts_total = score - 50.0 - trend_pts

    for m in macro:
        m["pts"] = round(macro_pts.get(m["key"], 0.0), 1)

    raw_score = score
    score100 = round(max(0.0, min(100.0, raw_score)), 1)

    SCORE_BANDS = [
        {"key": "strong_short", "label": "무조건 숏", "range": "0~20", "mark": "20↓"},
        {"key": "short_leaning", "label": "숏 위주", "range": "21~40", "mark": "21~40"},
        {"key": "neutral", "label": "관망", "range": "41~59", "mark": "41~59"},
        {"key": "long_leaning", "label": "롱 위주", "range": "60~79", "mark": "60~79"},
        {"key": "strong_long", "label": "무조건 롱", "range": "80~100", "mark": "80↑"},
    ]
    if score100 >= 80:
        vkey, vlabel, vemoji = "strong_long", "무조건 롱", "📈"
    elif score100 >= 60:
        vkey, vlabel, vemoji = "long_leaning", "롱 위주", "↗️"
    elif score100 > 40:
        vkey, vlabel, vemoji = "neutral", "관망", "⚖️"
    elif score100 > 20:
        vkey, vlabel, vemoji = "short_leaning", "숏 위주", "↘️"
    else:
        vkey, vlabel, vemoji = "strong_short", "무조건 숏", "📉"
    band_cur = next((b for b in SCORE_BANDS if b["key"] == vkey), SCORE_BANDS[2])

    # 정배열/역배열
    if ma50 and ma200:
        if price > ma50 > ma200:
            al = {"key": "bull", "label": "일봉 정배열", "detail": "가격 > 50일선 > 200일선", "tone": "up"}
        elif price < ma50 < ma200:
            al = {"key": "bear", "label": "일봉 역배열", "detail": "가격 < 50일선 < 200일선", "tone": "down"}
        elif ma50 > ma200:
            al = {"key": "bull_mixed", "label": "정배열 (가격 혼조)", "detail": "50일선 > 200일선", "tone": "up"}
        else:
            al = {"key": "bear_mixed", "label": "역배열 (가격 혼조)", "detail": "50일선 < 200일선", "tone": "down"}
    else:
        al = {"key": "na", "label": "혼조", "detail": "이평선 계산 불가", "tone": "flat"}
    if w20:
        al["detail"] += " · 주봉 20주선 " + ("위" if price >= w20 else "아래")

    # 가격 안전장치 — 15m ATR(14) 기반 1:2 OCO
    atr_raw = _atr_wilder(bars15, 14) or 0.0
    sl_p = min(14.0, max(10.0, round(atr_raw, 1)))
    tp_p = round(sl_p * 2.0, 1)
    if gate_key == "LONG_ONLY":
        side, side_label = "LONG", "롱 기준"
    elif gate_key == "SHORT_ONLY":
        side, side_label = "SHORT", "숏 기준"
    elif score100 >= 50:
        side, side_label = "LONG", "관망 · 롱 기준 참고"
    else:
        side, side_label = "SHORT", "관망 · 숏 기준 참고"
    sign = 1.0 if side == "LONG" else -1.0
    oco = {
        "side": side, "side_label": side_label,
        "atr14": round(atr_raw, 2),
        "atr_used": sl_p, "sl_p": sl_p, "tp_p": tp_p,
        "atr_clamped": bool(atr_raw < 10.0 or atr_raw > 14.0),
        "entry": round(price, 2),
        "stop": round(price - sign * sl_p, 2),
        "tp1": round(price + sign * sl_p, 2),
        "tp2": round(price + sign * tp_p, 2),
        "stop20": round(ma20h, 2) if ma20h else None,
    }

    # 시드·포지션 계산기
    bal = sc["balance"]
    stopline = sc["stopline"]
    one_risk = round(sl_p * MES_USD_PER_POINT * fx)
    one_risk_pct = (one_risk / bal * 100.0) if bal else 0.0
    risk1 = round(bal * sc["risk_pct"])
    seed = {
        "balance": bal,
        "stopline": stopline,
        "room": bal - stopline,
        "risk1": risk1,
        "day3": round(bal * sc["day_pct"]),
        "month10": round(bal * sc["month_pct"]),
        "risk_pct": sc["risk_pct"], "day_pct": sc["day_pct"], "month_pct": sc["month_pct"],
        "fx": fx, "usd_per_point": MES_USD_PER_POINT,
        "one_contract_risk": one_risk,
        "one_contract_risk_pct": round(one_risk_pct, 2),
        "max_contracts_by_risk": max(0, int(risk1 // one_risk)) if one_risk else 0,
        "stage_contracts": 1,
        "sl_p": sl_p,
    }

    # 시장 상태 · 데이터 기준 시각
    last_ms = bars15[-1][0]
    bar_end_utc = datetime.fromtimestamp((last_ms + 15 * 60 * 1000) / 1000.0, tz=timezone.utc)
    now_utc = datetime.now(timezone.utc)
    age_min = (now_utc - bar_end_utc).total_seconds() / 60.0
    is_open = age_min < 40.0
    now_ny = now_utc.astimezone(NY)
    if is_open:
        m_label, m_detail, m_reason = "거래 중", "실시간에 가까운 15분봉", "open"
    else:
        wd, hh = now_ny.weekday(), now_ny.hour
        if wd == 5 or (wd == 6 and hh < 18) or (wd == 4 and hh >= 17):
            m_reason, m_name = "weekend", "주말 휴장"
        elif wd < 5 and 17 <= hh < 18:
            m_reason, m_name = "break", "데일리 브레이크"
        else:
            m_reason, m_name = "holiday", "미국 휴일 휴장"
        nxt = _next_open_et(now_ny)
        m_detail = m_name + (" · 다음 개장 " + _fmt_kst(nxt) if nxt else "")
        m_label = "휴장 · 직전 기준"

    kst_now = now_utc.astimezone(KST)
    hm = kst_now.hour * 100 + kst_now.minute
    in_hours = (hm >= 850) or (hm < 100)
    window_open = bool(is_open and in_hours)
    if window_open:
        w_label = "진입 가능 시간"
    elif not is_open:
        w_label = "휴장 — 신규 진입 불가"
    else:
        w_label = "진입 마감 (01:00~08:50)"

    as_of_kst = bar_end_utc.astimezone(KST)
    last_bar_et = datetime.fromtimestamp(last_ms / 1000.0, tz=timezone.utc).astimezone(NY)

    market_status = {
        "is_open": bool(is_open),
        "label": m_label,
        "detail": m_detail,
        "reason": m_reason,
        "last_bar_kst": as_of_kst.strftime("%m-%d %H:%M"),
        "last_trade_date": last_bar_et.strftime("%Y-%m-%d"),
        "last_trade_date_kr": last_bar_et.strftime("%m-%d") + "(" + KR_WD[last_bar_et.weekday()] + ")",
        "window_open": window_open,
        "window_label": w_label,
    }

    # RSI(14) 현재값 (3분봉·15분봉·1h·일봉) — TradingView 차트와 대조용
    def _rsi_now(bars):
        r = _rsi_wilder([b[4] for b in bars], 14)
        return round(r[-1], 1) if r and r[-1] is not None else None

    rsi_now = {
        "3m": _rsi_now(bars3) if len(bars3) >= 20 else None,
        "15m": _rsi_now(bars15),
        "1h": _rsi_now(bars1h),
        "1d": _rsi_now(bars1d),
    }

    # 추세 필터 항목
    def _item(key, name, val, diff_pct=None, diff_p=None, note="", pts=None):
        above = (price >= val) if val else None
        return {
            "key": key, "name": name,
            "value": round(val, 2) if val else None,
            "diff_pct": round(diff_pct, 2) if diff_pct is not None else None,
            "diff_p": round(diff_p, 1) if diff_p is not None else None,
            "above": above,
            "note": note,
            "pts": round(pts, 1) if pts is not None else None,
        }

    trend_items = [
        _item("w20", "주봉 20주선", w20, diff_pct=(price / w20 - 1) * 100 if w20 else None, note="장기 추세",
              pts=trend_item_pts.get("w20")),
        _item("ma50", "일봉 50일선", ma50, diff_pct=(price / ma50 - 1) * 100 if ma50 else None, note="중기 추세",
              pts=trend_item_pts.get("ma50")),
        _item("ma200", "일봉 200일선", ma200, diff_pct=(price / ma200 - 1) * 100 if ma200 else None, note="장기 바닥",
              pts=trend_item_pts.get("ma200")),
        _item("ma20h", "1시간 20선", ma20h, diff_p=diff_1h, diff_pct=(price / ma20h - 1) * 100 if ma20h else None,
              note="±5p 기준 · " + gate_short, pts=trend_item_pts.get("ma20h")),
    ]
    for it in trend_items:
        if it["key"] == "ma20h":
            it["gate"] = gate_key
            it["gate_label"] = gate_label

    # 행동 결론 한 줄
    if gate_key == "LONG_ONLY":
        action = "매수만 가능 — 1h 20선 %+.1fp 위" % diff_1h
    elif gate_key == "SHORT_ONLY":
        action = "매도만 가능 — 1h 20선 %+.1fp 아래" % diff_1h
    else:
        action = "진입 대기 — 1h 20선 %+.1fp (±5p 이내)" % diff_1h

    payload = {
        "ok": True,
        "stale": False,
        "engine": engine,
        "symbol": {"ticker": src, "code": "MESH27" if src == "MES=F" else "ESH27",
                   "name": "MES 3월물" if src == "MES=F" else "ES 3월물"},
        "as_of": as_of_kst.isoformat(timespec="seconds"),
        "as_of_label": as_of_kst.strftime("%m-%d %H:%M KST"),
        "as_of_date": market_status["last_trade_date_kr"],
        "market_status": market_status,
        "hero": {
            "verdict_key": vkey, "verdict": vlabel, "emoji": vemoji,
            "score": score100,
            "score_max": 100,
            "score_base": 50,
            "score_raw": round(raw_score, 1),
            "score_clamped": bool(raw_score < 0 or raw_score > 100),
            "score_trend": round(trend_pts, 1),
            "score_macro": round(macro_pts_total, 1),
            "score_band": band_cur["range"] + " " + band_cur["label"],
            "score_bands": SCORE_BANDS,
            "action": action,
            "gate_key": gate_key, "gate_label": gate_label, "gate_short": gate_short,
            "diff_1h": round(diff_1h, 1),
            "warning": "1계약 고정 · 일 30건 이내",
            "price": round(price, 2),
            "price_chg_pct": round(price_chg_pct, 2),
            "stop20": round(ma20h, 2) if ma20h else None,
            "stop20_gap_p": round(ma20h - price, 1) if ma20h else None,
            "tp_oco": oco["tp2"],
            "tp_p": tp_p, "sl_p": sl_p,
            "reasons": reasons,
            "window_open": window_open,
            "window_label": w_label,
        },
        "macro": macro,
        "trend": {
            "price": round(price, 2),
            "items": trend_items,
            "alignment": al,
            "spx_spot": spx_spot,
            "spx_chg_pct": spx_chg,
        },
        "oco": oco,
        "seed": seed,
        "rsi": rsi_now,
        "errors": errors,
    }
    return payload
