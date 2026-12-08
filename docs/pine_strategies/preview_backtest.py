"""A / B1 / B2 / C 네 안의 예비 참고치 — Yahoo ES=F 15분봉(최근 60일)으로 대략 돌려 본다.

TradingView 전략 테스터(MES1! · 15분봉 · 백조정 ON · 1만 봉 ≈ 5개월)와 완전히 같지는
않다. 여기서는 **최근 60일치**(Yahoo 15분봉 제공 한계)만 쓰므로 표본이 짧고, 체결도
'신호 봉 종가 → 다음 봉 시가'로 단순화했다. 전략끼리 같은 조건으로 재어 상대 비교만
하기 위한 값이다.

규칙(각 Pine 파일과 같은 뜻)
  A  : 15분 20선 상승 + 20선 터치 후 위 마감 → 롱 / 종가 20선 이탈 → 청산 (숏 대칭), KST 16-01
  B1 : A + 60분 20선 방향 일치 + 손절 1.5×ATR14 + 지표 ±30분 제외, 청산 20선 이탈
  B2 : B1 + OCO(손절 1.5×ATR · 익절 3.0×ATR)
  C  : KST 09-15, 전일 고가 터치 숏 / 저가 터치 롱, 손절 1.0×ATR14, 익절 당일 VWAP

비용: 수수료 $0.75/계약/편도 + 슬리피지 0.25p/편도(1틱) → 왕복 $4.00.

실행:  python3 docs/pine_strategies/preview_backtest.py
"""

from __future__ import annotations

import sys
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

import futures_pair as fp  # noqa: E402
from data_fetcher import Bar, fetch_yahoo_daily, fetch_yahoo_intraday  # noqa: E402

KST = ZoneInfo("Asia/Seoul")
ET = ZoneInfo("America/New_York")
MULT = 5.0            # MES $5/포인트
COMMISSION = 0.75     # 편도 $/계약
SLIP = 0.25           # 편도 틱(포인트)
EVENT_WINDOW_MIN = 30


# --------------------------------------------------------------------------
# 지표
# --------------------------------------------------------------------------
def sma_series(values: list[float], period: int) -> list[float | None]:
    out: list[float | None] = [None] * len(values)
    run = 0.0
    for i, v in enumerate(values):
        run += v
        if i >= period:
            run -= values[i - period]
        if i >= period - 1:
            out[i] = run / period
    return out


def atr_series(bars: list[Bar], period: int = 14) -> list[float | None]:
    out: list[float | None] = [None] * len(bars)
    trs: list[float] = []
    for i in range(1, len(bars)):
        prev, cur = bars[i - 1], bars[i]
        trs.append(max(cur.high - cur.low, abs(cur.high - prev.close), abs(cur.low - prev.close)))
    if len(trs) < period:
        return out
    atr = sum(trs[:period]) / period
    out[period] = atr
    for i in range(period + 1, len(bars)):
        atr = (atr * (period - 1) + trs[i - 1]) / period
        out[i] = atr
    return out


def in_session(ts: datetime, start: str, end: str) -> bool:
    """KST 세션 판정 — 자정을 넘는 세션(16:00~01:00)도 처리한다."""
    if ts.weekday() >= 5:
        return False
    sh, sm = map(int, start.split(":"))
    eh, em = map(int, end.split(":"))
    minutes = ts.hour * 60 + ts.minute
    s, e = sh * 60 + sm, eh * 60 + em
    if s <= e:
        return s <= minutes < e
    return minutes >= s or minutes < e


def event_blocked(ts: datetime) -> bool:
    moment = ts.replace(tzinfo=KST)
    for ev in fp.MACRO_EVENTS:
        if abs((moment - ev.when.astimezone(KST)).total_seconds()) <= EVENT_WINDOW_MIN * 60:
            return True
    return False


# --------------------------------------------------------------------------
# 체결·성적
# --------------------------------------------------------------------------
@dataclass
class Trade:
    side: int          # +1 롱, -1 숏
    entry_time: datetime
    exit_time: datetime
    entry: float       # 슬리피지 반영 체결가
    exit: float
    reason: str

    @property
    def pnl(self) -> float:
        gross = (self.exit - self.entry) * self.side * MULT
        return gross - 2 * COMMISSION


def stats(trades: list[Trade], label: str) -> str:
    if not trades:
        return f"{label:<4} |   0  |  -   |  -   |       0 |       0"
    wins = [t for t in trades if t.pnl > 0]
    gross_win = sum(t.pnl for t in wins)
    gross_loss = -sum(t.pnl for t in trades if t.pnl < 0)
    pf = (gross_win / gross_loss) if gross_loss else float("inf")
    equity = peak = mdd = 0.0
    for t in trades:
        equity += t.pnl
        peak = max(peak, equity)
        mdd = min(mdd, equity - peak)
    total = sum(t.pnl for t in trades)
    return (f"{label:<4} | {len(trades):>3}  | {len(wins) / len(trades) * 100:>4.0f}% "
            f"| {pf:>4.2f} | {total:>8,.0f} | {mdd:>8,.0f}")


class Engine:
    """봉 하나씩 보며 '신호=종가, 체결=다음 봉 시가', 손절·목표는 봉 안에서 먼저 닿는 쪽."""

    def __init__(self, bars: list[Bar]):
        self.bars = bars
        self.pos: dict | None = None
        self.pending: dict | None = None
        self.done: list[Trade] = []

    def open(self, i: int, side: int, reason: str = "") -> None:
        bar = self.bars[i]
        price = bar.open + SLIP * side
        self.pos = {"side": side, "entry": price, "stop": None, "target": None,
                    "time": bar.date, "reason": reason}

    def close(self, i: int, reason: str) -> None:
        bar = self.bars[i]
        assert self.pos is not None
        price = bar.open - SLIP * self.pos["side"]
        self.done.append(Trade(self.pos["side"], self.pos["time"], bar.date,
                               self.pos["entry"], price, reason))
        self.pos = None

    def run(self, decide) -> list[Trade]:
        """decide(i) -> None. 매 봉 끝에서 호출된다(신호·청산 예약은 decide가 한다)."""
        for i in range(1, len(self.bars) - 1):
            bar = self.bars[i]
            # 1) 지난 봉에서 예약한 주문을 이 봉 시가에 체결
            if self.pending == "close" and self.pos:
                self.close(i, "신호 청산")
            elif isinstance(self.pending, dict) and self.pos is None:
                self.open(i, self.pending["side"], self.pending.get("reason", ""))
                self.pos["stop"] = self.pending.get("stop")
                self.pos["target"] = self.pending.get("target")
            self.pending = None

            # 2) 봉 안에서 손절·목표(둘 다 닿으면 손절 먼저 — 보수적)
            if self.pos:
                side, stop, target = self.pos["side"], self.pos["stop"], self.pos["target"]
                hit_stop = stop is not None and (
                    (side > 0 and bar.low <= stop) or (side < 0 and bar.high >= stop))
                hit_tgt = target is not None and (
                    (side > 0 and bar.high >= target) or (side < 0 and bar.low <= target))
                if hit_stop:
                    price = stop - SLIP * side
                    self.done.append(Trade(side, self.pos["time"], bar.date,
                                           self.pos["entry"], price, "손절"))
                    self.pos = None
                elif hit_tgt:
                    price = target - SLIP * side
                    self.done.append(Trade(side, self.pos["time"], bar.date,
                                           self.pos["entry"], price, "익절"))
                    self.pos = None

            # 3) 이 봉 종가 기준 판단
            decide(i)

        # 마지막 봉 종가로 정리
        if self.pos:
            self.done.append(Trade(self.pos["side"], self.pos["time"], self.bars[-1].date,
                                   self.pos["entry"], self.bars[-1].close, "종료"))
        return self.done


# --------------------------------------------------------------------------
# 전략 4종
# --------------------------------------------------------------------------
def run_A(bars, sess=("16:00", "01:00"), htf_up=None) -> list[Trade]:
    closes = [b.close for b in bars]
    sma = sma_series(closes, 20)
    eng = Engine(bars)

    def decide(i: int) -> None:
        s, s_prev = sma[i], sma[i - 1]
        if s is None or s_prev is None:
            return
        bar = bars[i]
        if not in_session(bar.date, *sess):
            if eng.pos and eng.pending is None:
                eng.pending = "close"
            return
        rising, falling = s > s_prev, s < s_prev
        long_sig = rising and bar.low <= s and bar.close > s
        short_sig = falling and bar.high >= s and bar.close < s
        if eng.pos is None and eng.pending is None:
            if long_sig:
                eng.pending = {"side": 1}
            elif short_sig:
                eng.pending = {"side": -1}
        elif eng.pos and eng.pending is None:
            side = eng.pos["side"]
            if (side > 0 and bar.close < s) or (side < 0 and bar.close > s):
                eng.pending = "close"

    return eng.run(decide)


def run_B(bars, mode="B1", sess=("16:00", "01:00")) -> list[Trade]:
    closes = [b.close for b in bars]
    sma = sma_series(closes, 20)
    atr = atr_series(bars, 14)
    # 60분봉 20선 방향 — 15분봉을 4개씩 묶어 60분 종가를 만든 뒤 방향을 본다(근사)
    htf_closes: list[float] = []
    htf_index: list[int] = []
    for i in range(len(bars) - 1, -1, -4):
        htf_closes.append(bars[i].close)
        htf_index.append(i)
    htf_closes.reverse()
    htf_index.reverse()
    htf_sma = sma_series(htf_closes, 20)
    htf_dir = {idx: (None if htf_sma[k] is None or htf_sma[k - 1] is None
                     else (1 if htf_sma[k] > htf_sma[k - 1] else -1))
               for k, idx in enumerate(htf_index) if k >= 1}

    def htf_at(i: int) -> int | None:
        best = None
        for idx in htf_index:
            if idx <= i:
                best = idx
            else:
                break
        return htf_dir.get(best) if best is not None else None

    eng = Engine(bars)

    def decide(i: int) -> None:
        s, s_prev = sma[i], sma[i - 1]
        a = atr[i]
        if s is None or s_prev is None or a is None:
            return
        bar = bars[i]
        if not in_session(bar.date, *sess):
            if eng.pos and eng.pending is None:
                eng.pending = "close"
            return
        direction = htf_at(i)
        rising, falling = s > s_prev, s < s_prev
        base_long = rising and bar.low <= s and bar.close > s
        base_short = falling and bar.high >= s and bar.close < s
        long_sig = base_long and direction == 1 and not event_blocked(bar.date)
        short_sig = base_short and direction == -1 and not event_blocked(bar.date)

        if eng.pos is None and eng.pending is None:
            if long_sig:
                eng.pending = {"side": 1, "stop": bar.close - 1.5 * a,
                               "target": (bar.close + 3.0 * a) if mode == "B2" else None}
            elif short_sig:
                eng.pending = {"side": -1, "stop": bar.close + 1.5 * a,
                               "target": (bar.close - 3.0 * a) if mode == "B2" else None}
        elif eng.pos and eng.pending is None and mode == "B1":
            side = eng.pos["side"]
            if (side > 0 and bar.close < s) or (side < 0 and bar.close > s):
                eng.pending = "close"

    return eng.run(decide)


def run_C(bars, daily: list[Bar], sess=("09:00", "15:00")) -> list[Trade]:
    atr = atr_series(bars, 14)
    by_date = {b.date: b for b in daily}
    et_dates = [b.date for b in daily]

    def prev_day(ts: datetime) -> Bar | None:
        et_date = ts.replace(tzinfo=KST).astimezone(ET).date()
        best = None
        for d in et_dates:
            if d < et_date:
                best = by_date[d]
            else:
                break
        return best

    eng = Engine(bars)
    vwap_sum = vwap_vol = 0.0
    anchor_day = None
    vwap_now = None

    def decide(i: int) -> None:
        nonlocal vwap_sum, vwap_vol, anchor_day, vwap_now
        bar = bars[i]
        day = bar.date.date()
        if day != anchor_day:
            anchor_day, vwap_sum, vwap_vol = day, 0.0, 0.0
        typ = (bar.high + bar.low + bar.close) / 3
        vol = max(bar.volume, 1.0)
        vwap_sum += typ * vol
        vwap_vol += vol
        vwap_now = vwap_sum / vwap_vol

        a = atr[i]
        prev = prev_day(bar.date)
        if a is None or prev is None:
            return
        if not in_session(bar.date, *sess):
            if eng.pos and eng.pending is None:
                eng.pending = "close"
            return
        if eng.pos is not None or eng.pending is not None:
            return
        touch_high = bar.high >= prev.high
        touch_low = bar.low <= prev.low
        if touch_high and not touch_low and vwap_now < bar.close:
            eng.pending = {"side": -1, "stop": bar.close + 1.0 * a, "target": vwap_now}
        elif touch_low and not touch_high and vwap_now > bar.close:
            eng.pending = {"side": 1, "stop": bar.close - 1.0 * a, "target": vwap_now}

    return eng.run(decide)


def main() -> None:
    print("ES=F 15분봉 내려받는 중…")
    bars = fetch_yahoo_intraday("ES=F", "15m", "60d")
    daily = fetch_yahoo_daily("ES=F", "6mo")
    bars = [b for b in bars if isinstance(b.date, datetime)]
    print(f"15분봉 {len(bars)}개 · {bars[0].date:%Y-%m-%d %H:%M} ~ {bars[-1].date:%Y-%m-%d %H:%M} KST")

    results = [
        stats(run_A(bars), "A"),
        stats(run_B(bars, "B1"), "B1"),
        stats(run_B(bars, "B2"), "B2"),
        stats(run_C(bars, daily), "C"),
    ]
    print()
    print("전략 | 거래 | 승률  |  PF  |  순손익($) |  MDD($)")
    print("-----+------+-------+------+-----------+---------")
    for line in results:
        print(line)
    print()
    print("※ 60일 표본 · 체결 단순화(신호 종가 → 다음 봉 시가) · 왕복 $4.00 반영한 참고치")


if __name__ == "__main__":
    main()
