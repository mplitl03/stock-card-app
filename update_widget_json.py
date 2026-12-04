"""아이폰 Scriptable 홈 화면 위젯용 JSON — 6대 지수의 주봉·일봉·15분봉 롱/숏 판정.

2026-12-02에 위젯을 만들 때는 주봉·일봉만 담았고, 2026-12-05 사용자가
"위젯에 15분봉도 같이 보이게 해 줘"라고 해 15분봉(`m15`)을 더했다.
15분봉 조회·판정은 추세 차트와 같은 경로(trend_chart.load_intraday_bars ·
judge_trend)를 쓰므로 앱 2번 탭에서 보는 값과 같다. 미국 3대 지수는
24시간 선물(ES=F·NQ=F·YM=F) 기준이다.

15분봉은 하루가 지나면 앞 봉이 사라지고 최근 5거래일만 남는 데이터라
(Yahoo 제약) 조회가 실패하거나 봉이 60개보다 적을 수 있다. 그때는
전체 위젯을 깨뜨리지 않고 그 지수의 `m15`만 "-"로 비워 둔다.
"""

import sys
import os
import json
from datetime import datetime, timezone, timedelta

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import trend_chart

# 판정 → 위젯 배지 문구
SHORT_LABELS = {"long": "롱", "short": "숏", "neutral": "중립"}
M15_MISSING = "-"          # 15분봉을 못 받았을 때 배지 문구
M15_TIMEFRAME = "15분봉"


def short_label(verdict) -> str:
    """TrendVerdict → '롱'/'숏'/'중립'."""
    return SHORT_LABELS.get(verdict.verdict, "중립")


def intraday_verdict(sym) -> tuple:
    """한 지수의 15분봉 판정 — (배지 문구, 점수 '롱/전체').

    실패해도 예외를 올리지 않는다(위젯 JSON 전체가 비는 것을 막는다).
    """
    try:
        bars, _source = trend_chart.load_intraday_bars(sym)
        verdict = trend_chart.judge_trend(bars, M15_TIMEFRAME)
        return short_label(verdict), f"{verdict.long}/{verdict.total}"
    except Exception as exc:  # noqa: BLE001 — 15분봉은 참고용이라 실패를 삼킨다
        print(f"15분봉 skip {sym.name}: {exc}", file=sys.stderr)
        return M15_MISSING, ""


def build_item(sym) -> dict:
    """지수 한 개의 위젯 항목 — 일봉·주봉·15분봉 판정과 현재가."""
    bars_d, bars_w, _ = trend_chart.load_timeframes(sym)
    vd = trend_chart.judge_trend(bars_d, "일봉")
    vw = trend_chart.judge_trend(bars_w, "주봉")
    last_close = bars_d[-1].close
    prev_close = bars_d[-2].close if len(bars_d) >= 2 else last_close
    chg = ((last_close - prev_close) / prev_close) * 100 if prev_close else 0.0
    m15, m15_score = intraday_verdict(sym)

    return {
        "name": sym.name,
        "price": f"{last_close:,.2f}",
        "chg": f"{chg:+.2f}%",
        "weekly": short_label(vw),
        "weekly_score": f"{vw.long}/{vw.total}",
        "daily": short_label(vd),
        "daily_score": f"{vd.long}/{vd.total}",
        "m15": m15,
        "m15_score": m15_score,
    }


def main():
    kst = timezone(timedelta(hours=9))
    now_str = datetime.now(kst).strftime("%m/%d %H:%M")

    items = []
    for sym in trend_chart.TREND_SYMBOLS:
        try:
            items.append(build_item(sym))
        except Exception as e:
            print(f"Error {sym.name}: {e}", file=sys.stderr)

    if not items:
        raise RuntimeError("No index items fetched for widget JSON")

    order = {"코스피": 0, "S&P500": 1, "나스닥100": 2, "다우": 3, "코스닥": 4, "코스피200": 5}
    items.sort(key=lambda x: order.get(x["name"], 99))

    data_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")
    os.makedirs(data_dir, exist_ok=True)
    out_path = os.path.join(data_dir, "trend_widget.json")
    out = {"updated_at": now_str, "items": items}
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=2)
    print(f"Updated {out_path} ({len(items)} items) at {now_str}")


if __name__ == "__main__":
    main()
