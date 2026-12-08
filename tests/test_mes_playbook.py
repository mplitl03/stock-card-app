"""🎯 4번 탭 상단 보조판 단위 점검 — 지표 30분 판정과 MES 작전판 계산.

실행:  python3 -m pytest tests/test_mes_playbook.py -q

네트워크 없이 도는 계산 점검만 둔다(시세 조회는 봉 목록을 주입해 대신한다).
 1) 이벤트 30분 판정: 발표 전·후·경계(정확히 30분)·지난 뒤
 2) 오늘 예정 지표 한 줄 표시 / 예정 없음 + 48시간 안 다음 이벤트
 3) 시간 표기('27시간 21분'·'43분'·'1일 3시간')
 4) Wilder ATR(14) — 고저폭·갭 포함, 봉 부족이면 None
 5) 직전(전일) 세션 고르기 — 진행 중 봉은 건너뛰고 16:00 ET 마감 뒤에는 그 봉
 6) 야간(전일 미국장 마감 → 당일 개장) 범위 — 창 밖 봉 제외, 개장 전이면 진행 중
 7) 작전판 계산 — 주입 봉으로 전일·야간·ATR·달러 환산
 8) 조회 실패 시 예외 없이 ok=False + 안내(note)
"""

from __future__ import annotations

import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import futures_pair as fp  # noqa: E402
from data_fetcher import Bar  # noqa: E402

KST = ZoneInfo("Asia/Seoul")


def _kst(y, m, d, hh=0, mm=0):
    return datetime(y, m, d, hh, mm, tzinfo=KST)


def _bars(start_close: float = 100.0, count: int = 20, span: float = 10.0,
          start: date = date(2026, 11, 2)) -> list[Bar]:
    """고저폭이 span인 단순 일봉 묶음(TR = span)."""
    out: list[Bar] = []
    day = start
    for i in range(count):
        close = start_close
        out.append(Bar(day, close, close + span / 2, close - span / 2, close, 0.0))
        day = day + timedelta(days=1)
        while day.weekday() >= 5:
            day = day + timedelta(days=1)
    return out


# --------------------------------------------------------------------------
# 1) 이벤트 30분 판정
# --------------------------------------------------------------------------
EVENTS = (
    fp.MacroEvent("fomc", "FOMC 금리 결정", _kst(2026, 12, 10, 4, 0)),
    fp.MacroEvent("cpi", "미국 CPI(11월)", _kst(2026, 12, 10, 22, 30)),
)


def test_event_blocked_before_and_after() -> None:
    before = fp.event_status(now=_kst(2026, 12, 10, 3, 45), events=EVENTS)
    assert before.blocked and before.tone == "block"
    assert "진입 금지" in before.line and "FOMC" in before.line
    assert "15분 전" in before.line
    assert abs(before.active_delta_minutes + 15) < 1e-6

    after = fp.event_status(now=_kst(2026, 12, 10, 4, 20), events=EVENTS)
    assert after.blocked and "20분 지남" in after.line


def test_event_window_edges() -> None:
    edge = fp.event_status(now=_kst(2026, 12, 10, 3, 30), events=EVENTS)
    assert edge.blocked, "정확히 30분 전도 진입 금지 구간이다"

    just_out = fp.event_status(now=_kst(2026, 12, 10, 3, 29), events=EVENTS)
    assert not just_out.blocked

    just_out_after = fp.event_status(now=_kst(2026, 12, 10, 4, 31), events=EVENTS)
    assert not just_out_after.blocked, "31분 지나면 금지 구간이 아니다"


def test_event_today_line_and_clear_line() -> None:
    today = fp.event_status(now=_kst(2026, 12, 10, 4, 31), events=EVENTS)
    assert today.tone == "today"
    assert "22:30" in today.line and "뒤" in today.line

    clear_now = fp.event_status(now=_kst(2026, 12, 9, 0, 39), events=EVENTS)
    assert not clear_now.blocked and clear_now.tone == "clear"
    assert "오늘 주요 거시 지표 없음" in clear_now.line
    assert "FOMC" in clear_now.line and "뒤)" in clear_now.line, "48시간 안 다음 이벤트는 덧붙인다"

    far = (fp.MacroEvent("nfp", "비농업고용(NFP)", _kst(2027, 1, 8, 22, 30)),)
    only_far = fp.event_status(now=_kst(2026, 12, 9, 0, 39), events=far)
    assert "오늘 주요 거시 지표 없음" in only_far.line
    assert "NFP" not in only_far.line, "48시간 밖 이벤트는 한 줄에 넣지 않는다"


def test_event_passed_today() -> None:
    passed = fp.event_status(now=_kst(2026, 12, 10, 23, 15), events=EVENTS)
    assert passed.tone == "today" and "22:30" in passed.line and "발표 지남" in passed.line


def test_default_table_is_usable() -> None:
    status = fp.event_status(now=_kst(2026, 12, 9, 0, 39))
    assert status.line
    assert any(ev.key == "fomc" for ev in fp.MACRO_EVENTS)


def test_humanize_minutes() -> None:
    assert fp.humanize_minutes(0) == "곧"
    assert fp.humanize_minutes(43) == "43분"
    assert fp.humanize_minutes(120) == "2시간"
    assert fp.humanize_minutes(1637) == "1일 3시간"
    assert fp.humanize_minutes(-90) == "1시간 30분"


# --------------------------------------------------------------------------
# 2) ATR · 전일 · 야간
# --------------------------------------------------------------------------
def test_atr_constant_range() -> None:
    atr = fp.atr_wilder(_bars(span=10.0, count=20))
    assert atr is not None and abs(atr - 10.0) < 1e-9


def test_atr_includes_gap() -> None:
    bars = [Bar(date(2026, 11, 2) + timedelta(days=i), 100, 105, 95, 100, 0)
            for i in range(14)]
    bars.append(Bar(date(2026, 11, 16), 120, 120, 110, 115, 0))   # 갭 상승
    atr = fp.atr_wilder(bars)
    assert atr is not None and atr > 10.0


def test_atr_needs_enough_bars() -> None:
    assert fp.atr_wilder(_bars(count=5)) is None


def test_previous_session_skips_running_bar() -> None:
    bars = _bars(count=3)                      # 11-02 · 11-03 · 11-04
    # 2026-11-04 10:00 ET = 아직 장중 — 마지막 봉은 진행 중이라 그 앞 봉
    during = datetime(2026, 11, 4, 15, 0, tzinfo=timezone.utc)
    prev = fp.previous_session(bars, during)
    assert prev is not None and prev.date == date(2026, 11, 3)

    # 2026-11-04 17:00 ET(마감 뒤·재개 전) = 그날 봉이 이미 완성
    after_close = datetime(2026, 11, 4, 22, 30, tzinfo=timezone.utc)
    done = fp.previous_session(bars, after_close)
    assert done is not None and done.date == date(2026, 11, 4)


def test_session_bounds_weekday() -> None:
    close_utc, open_utc = fp.us_session_bounds(datetime(2026, 12, 8, 15, 39, tzinfo=timezone.utc))
    # 2026-12-08 10:39 ET → 직전 마감 12-07 16:00 ET, 개장 12-08 09:30 ET
    assert close_utc == datetime(2026, 12, 7, 21, 0, tzinfo=timezone.utc)
    assert open_utc == datetime(2026, 12, 8, 14, 30, tzinfo=timezone.utc)


def test_night_range_filters_window() -> None:
    now = datetime(2026, 12, 8, 15, 39, tzinfo=timezone.utc)       # KST 12-09 00:39
    bars = [
        Bar(datetime(2026, 12, 8, 5, 45), 7240, 9999, 7000, 7240, 0),   # 창 밖(마감 전)
        Bar(datetime(2026, 12, 8, 6, 15), 7240, 7250, 7200, 7245, 0),
        Bar(datetime(2026, 12, 8, 20, 0), 7245, 7280, 7150, 7260, 0),
        Bar(datetime(2026, 12, 8, 23, 45), 7260, 9999, 7000, 7260, 0),  # 창 밖(개장 뒤)
    ]
    night = fp.night_range(bars, now)
    assert night is not None
    assert night.high == 7280 and night.low == 7150 and night.bars == 2
    assert night.live is False
    assert night.window_text.startswith("12-08 06:00~23:30")


def test_night_range_live_before_open() -> None:
    now = datetime(2026, 12, 8, 11, 0, tzinfo=timezone.utc)        # ET 06:00, 개장 전
    bars = [Bar(datetime(2026, 12, 8, 6, 30), 7240, 7255, 7230, 7250, 0),
            Bar(datetime(2026, 12, 8, 19, 45), 7250, 7260, 7240, 7255, 0)]
    night = fp.night_range(bars, now)
    assert night is not None and night.live is True
    assert night.high == 7260 and night.low == 7230


def test_night_range_empty() -> None:
    now = datetime(2026, 12, 8, 11, 0, tzinfo=timezone.utc)
    assert fp.night_range([], now) is None


# --------------------------------------------------------------------------
# 3) 작전판 계산
# --------------------------------------------------------------------------
def test_playbook_from_injected_bars() -> None:
    now = datetime(2026, 12, 8, 15, 39, tzinfo=timezone.utc)       # KST 12-09 00:39
    daily = [
        Bar(date(2026, 12, 4), 7413.5, 7420.25, 7278.25, 7305.0, 0),
        Bar(date(2026, 12, 7), 7300.0, 7331.0, 7209.5, 7231.25, 0),
        Bar(date(2026, 12, 8), 7235.75, 7277.5, 7212.25, 7245.25, 0),   # 진행 중
    ]
    intraday = [
        Bar(datetime(2026, 12, 8, 6, 15), 7240, 7250, 7200, 7245, 0),
        Bar(datetime(2026, 12, 8, 20, 0), 7245, 7280, 7150, 7260, 0),
    ] + [Bar(datetime(2026, 12, 8, 20, 15) + timedelta(minutes=15 * i),
             7260, 7265, 7255, 7260, 0) for i in range(20)]
    book = fp.compute_mes_playbook(now=now, daily_bars=daily, intraday_bars=intraday)
    assert book.ok
    assert book.prev is not None and book.prev.date == date(2026, 12, 7)
    assert book.night is not None and (book.night.high, book.night.low) == (7280, 7150)
    assert book.fast is not None and book.fast.atr > 10.0
    # 포인트 → MES 1계약 달러($5 × pt)
    assert abs(book.fast.dollars(1.5) - book.fast.atr * 1.5 * 5.0) < 1e-9
    assert abs(fp.OcoPlan("x", 10.0).dollars(1.5) - 75.0) < 1e-9
    assert "손절 1.0×" in book.fast.text and "익절 3.0×" in book.fast.text


def test_playbook_without_data_is_safe() -> None:
    book = fp.compute_mes_playbook(now=_kst(2026, 12, 9, 0, 39),
                                   daily_bars=[], intraday_bars=[])
    assert book.ok is False
    assert book.note, "무엇이 비었는지 note로 남긴다"


def test_playbook_fetch_failure_is_safe() -> None:
    def boom(*args, **kwargs):
        raise RuntimeError("시세 조회 실패")

    with patch.object(fp, "fetch_yahoo_daily", boom), \
         patch.object(fp, "fetch_yahoo_intraday", boom):
        book = fp.compute_mes_playbook(now=_kst(2026, 12, 9, 0, 39))
    assert book.ok is False
    assert "실패" in book.note
