"""새로고침 도구 — 캐시 비우기와 KST 기준 시각 표기.

2026-12-01 사용자 요청("이 앱에서 주식을 새로고침 하는 게 있으면 좋을 거 같애")으로
app.py 상단과 각 탭 아래에 붙는 🔄 새로고침이 쓰는 함수를 모았다.

화면에 찍히는 시각은 서버 시간대와 무관하게 항상 한국 시간(KST)이어야 한다.
Streamlit Community Cloud는 UTC로 돌기 때문에 `datetime.now()`를 그대로 쓰면
사용자에게 9시간 전 시각이 보인다.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Callable

KST = timezone(timedelta(hours=9), "KST")


def now_kst() -> datetime:
    """지금 시각(시간대 포함)."""
    return datetime.now(timezone.utc).astimezone(KST)


def kst_stamp(moment: datetime | None = None) -> str:
    """HH:MM:SS 한국 시간 문자열.

    시간대가 붙지 않은 값(naive)은 서버 기준(UTC)으로 해석한다.
    """
    base = moment or datetime.now(timezone.utc)
    if base.tzinfo is None:
        base = base.replace(tzinfo=timezone.utc)
    return base.astimezone(KST).strftime("%H:%M:%S")


def kst_hm(moment: datetime | None = None) -> str:
    """HH:MM 한국 시간 문자열.

    스냅샷 카드의 '기준·계산' 시각처럼 분까지만 보여 주는 곳에 쓴다.
    `datetime.now()`(서버=UTC)를 그대로 쓰면 9시간 전 시각이 찍힌다.
    """
    base = moment or datetime.now(timezone.utc)
    if base.tzinfo is None:
        base = base.replace(tzinfo=timezone.utc)
    return base.astimezone(KST).strftime("%H:%M")


def clear_caches(*clearers: Callable[[], None]) -> list[str]:
    """캐시 비우기 함수를 차례로 호출한다.

    하나가 실패해도 나머지는 계속 비운다(새로고침이 통째로 막히지 않게).
    돌려주는 값은 실패한 함수 이름 목록이다.
    """
    failed: list[str] = []
    for clearer in clearers:
        try:
            clearer()
        except Exception:  # noqa: BLE001 — 실패는 기록만 하고 넘어간다
            failed.append(getattr(clearer, "__qualname__", None)
                          or getattr(clearer, "__name__", None) or repr(clearer))
    return failed
