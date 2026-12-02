import sys
import os
import json
from datetime import datetime, timezone, timedelta

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import trend_chart


def main():
    kst = timezone(timedelta(hours=9))
    now_str = datetime.now(kst).strftime("%m/%d %H:%M")

    items = []
    for sym in trend_chart.TREND_SYMBOLS:
        name = sym.name
        try:
            bars_d, bars_w, _ = trend_chart.load_timeframes(sym)
            vd = trend_chart.judge_trend(bars_d, "일봉")
            vw = trend_chart.judge_trend(bars_w, "주봉")
            last_close = bars_d[-1].close
            prev_close = bars_d[-2].close if len(bars_d) >= 2 else last_close
            chg = ((last_close - prev_close) / prev_close) * 100 if prev_close else 0.0

            def short_lbl(v):
                if v.verdict == "long":
                    return "롱"
                if v.verdict == "short":
                    return "숏"
                return "중립"

            items.append({
                "name": name,
                "price": f"{last_close:,.2f}",
                "chg": f"{chg:+.2f}%",
                "weekly": short_lbl(vw),
                "weekly_score": f"{vw.long}/{vw.total}",
                "daily": short_lbl(vd),
                "daily_score": f"{vd.long}/{vd.total}",
            })
        except Exception as e:
            print(f"Error {name}: {e}", file=sys.stderr)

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
