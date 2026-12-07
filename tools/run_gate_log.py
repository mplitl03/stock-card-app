"""관문 발굴을 한 번 돌려 오늘 기록(data/dept-log/YYYY-MM-DD.json)을 남기고 요약을 출력한다.

스케줄 실행(평일 14:50)에서 쓴다. 데이터 소스가 죽어 계산이 불가능하면 종료코드 1.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import dept_meeting as dm  # noqa: E402


def main() -> int:
    try:
        d = dm.discover(capital=dm.CAPITAL_DEFAULT, save=True)
    except Exception as exc:  # noqa: BLE001
        print(f"FAIL 실행 불가: {type(exc).__name__}: {exc}")
        return 1

    print(f"asof={d.asof} market={d.switch.state} ({d.switch.reason})")
    print(f"universe={d.universe} screened={d.screened} deepened={d.deepened} picks={len(d.picks)}")
    print("funnel=" + ", ".join(f"{k}:{v}" for k, v in (d.funnel or {}).items()))
    for r in d.picks[:3]:
        p = r.position
        if p is None:
            print(f"  후보 {r.row.cand.name}({r.row.cand.code})")
            continue
        print(f"  후보 {r.row.cand.name}({r.row.cand.code}) 진입 {p.entry:,.0f} 손절 {p.stop:,.0f} "
              f"수량 {p.qty}주 손실 {p.risk_amount:,.0f}원")
    near = d.failed(4)[:5]
    if near:
        print("대기(관문4): " + ", ".join(r.row.cand.name for r in near))
    pend = [r for r in d.reviews if r.status == "pending"]
    if pend:
        print(f"보류 {len(pend)}종목(후보 아님): " + ", ".join(
            f"{r.row.cand.name} — {r.pending_reason[:60]}" for r in pend))
    print(f"saved={d.saved_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
