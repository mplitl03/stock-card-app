"""Streamlit AppTest 점검 — 세 탭이 예외 없이 동작하는지 확인한다.

실행:  python tests/check_app.py

확인 항목
  1) 앱 첫 로드: 예외 없음, 세 탭(카드·검색기·마이크로 선물 양방향), 검색기는 안내 문구만(자동 검색 없음)
  2) 종목 결론 카드 탭: 종목 입력 -> 카드 PNG + 다운로드 버튼 생성
  3) 눌림목 반등 검색기 탭: 풀 선택 -> 검색 -> 결과 목록(3/3·2/3) 렌더링
  4) 결과의 '카드 보기' 버튼 -> 해당 종목 카드 PNG + 다운로드 버튼 생성
  5) 보조 필터(거래량 동반·200일선 위) 체크 시 목록이 걸러지는지
  6) 주요 지수·선물 풀 실제 검색 + ES=F/NQ=F '카드 보기' PNG 생성
  7) futures_pair 실제 계산: 명목가치·계약 비율·스프레드·RSI·차트 PNG 검증
  8) 마이크로 선물 양방향 탭: 계산 버튼 -> 차트 2장 + 비율·판정 렌더링, 계약 입력기 동작
  9) 마이크로 선물 별칭(MNQ=F·마이크로나스닥) 해석 + 그 별칭으로 카드 생성
 10) 네 풀(국내·미국·ETF·지수·선물) 실제 조회: 오류 0종목
"""

from __future__ import annotations

import sys
import traceback
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from streamlit.testing.v1 import AppTest  # noqa: E402

from screener import POOLS, screen  # noqa: E402

APP = str(ROOT / "app.py")
TAB_LABELS = ["📊 종목 결론 카드", "🎯 눌림목 반등 검색기", "⚖️ 마이크로 선물 양방향"]
failures: list[str] = []


def check(name: str, fn) -> None:
    try:
        fn()
        print(f"  ✅ {name}")
    except Exception as exc:  # noqa: BLE001
        failures.append(f"{name}: {exc}")
        print(f"  ❌ {name} — {exc}")
        traceback.print_exc()


def _no_exception(at: AppTest) -> None:
    if at.exception:
        raise AssertionError("; ".join(str(e.value) for e in at.exception))


def test_initial_load() -> None:
    at = AppTest.from_file(APP, default_timeout=180)
    at.run()
    _no_exception(at)
    labels = [t.label for t in at.tabs]
    assert labels[:3] == TAB_LABELS, f"탭 구성이 다릅니다: {labels[:3]}"
    assert "screen_state" not in at.session_state, "첫 로드에 검색이 자동 실행됐습니다"
    assert "fp_state" not in at.session_state, "첫 로드에 페어 계산이 자동 실행됐습니다"
    assert len(at.image) == 0, f"첫 로드에 이미지 {len(at.image)}장이 그려졌습니다"
    assert any("지금 조건 검색하기" in str(i.value) for i in at.info), "검색기 안내 문구 없음"
    assert at.checkbox(key="scr_only_volume").value is False, "거래량 필터 체크박스 없음"
    assert at.checkbox(key="scr_only_ma200").value is False, "200일선 필터 체크박스 없음"
    assert at.button(key="fp_load") is not None, "마이크로 선물 계산 버튼 없음"


def test_card_tab() -> None:
    at = AppTest.from_file(APP, default_timeout=180)
    at.run()
    at.text_input(key="query").set_value("삼성전자").run()
    _no_exception(at)
    assert len(at.image) == 1, f"카드 이미지 {len(at.image)}개"
    assert len(at.download_button) == 1, "PNG 다운로드 버튼 없음"
    assert any("삼성전자" in str(m.value) for m in at.markdown), "카드 메타 정보 없음"


def test_screener_tab() -> None:
    at = AppTest.from_file(APP, default_timeout=240)
    at.run()
    at.selectbox(key="screen_pool").set_value("kr").run()
    at.button(key="screen_search").click().run()
    _no_exception(at)

    state = at.session_state["screen_state"]
    results = state["results"]
    assert len(results) == POOLS["kr"].size, f"결과 {len(results)}개"
    errors = [r for r in results if not r.ok]
    assert not errors, f"조회 실패: {[(r.name, r.error) for r in errors]}"
    assert max(r.passed for r in results) >= 2, "2/3 이상 후보가 하나도 없습니다"

    # 3/3 또는 2/3 목록이 화면에 그려졌는지
    body = " ".join(str(m.value) for m in at.markdown)
    assert "3/3" in body and "고점대비" in body, "결과 카드 목록이 렌더링되지 않았습니다"


def test_card_from_screener() -> None:
    at = AppTest.from_file(APP, default_timeout=240)
    at.run()
    at.selectbox(key="screen_pool").set_value("kr").run()
    at.button(key="screen_search").click().run()
    _no_exception(at)
    results = at.session_state["screen_state"]["results"]
    pick = max((r for r in results if r.ok), key=lambda r: (r.passed, r.quality))

    key = f"{'full' if pick.passed >= 3 else 'two'}_kr_{pick.code}"
    at.button(key=key).click().run()
    _no_exception(at)
    assert at.session_state["scr_card_query"] == pick.code
    assert len(at.image) == 1, "검색기에서 만든 카드 이미지가 없습니다"
    assert any(str(d.label).startswith("PNG 다운로드") for d in at.download_button), "다운로드 버튼 없음"


def test_screener_filters() -> None:
    at = AppTest.from_file(APP, default_timeout=240)
    at.run()
    at.selectbox(key="screen_pool").set_value("kr").run()
    at.button(key="screen_search").click().run()
    _no_exception(at)

    at.checkbox(key="scr_only_volume").check().run()
    at.checkbox(key="scr_only_ma200").check().run()
    _no_exception(at)

    results = at.session_state["screen_state"]["results"]
    kept = [r for r in results if r.passes_filters(True, True)]
    expected = len([r for r in kept if r.passed >= 2])
    body = (" ".join(str(m.value) for m in at.markdown)
            + " " + " ".join(str(c.value) for c in at.caption))
    shown = body.count('class="scr-name"')
    assert "필터" in body, "필터 적용 안내가 없습니다"
    assert shown == expected, f"필터 후 표시 {shown}줄, 기대 {expected}줄"
    for row in kept:
        assert row.metrics.above_ma200 is True
        assert row.metrics.volume_ok is True

    # 필터 해제하면 원래 목록으로 돌아온다
    at.checkbox(key="scr_only_volume").uncheck().run()
    at.checkbox(key="scr_only_ma200").uncheck().run()
    _no_exception(at)
    body = " ".join(str(m.value) for m in at.markdown)
    base = len([r for r in results if r.ok and r.passed >= 2])
    assert body.count('class="scr-name"') == base, "필터 해제 후 목록이 복원되지 않았습니다"


def test_index_pool_card() -> None:
    """주요 지수·선물 풀 검색 + 선물(ES=F/NQ=F) 카드 PNG 생성."""
    at = AppTest.from_file(APP, default_timeout=300)
    at.run()
    at.selectbox(key="screen_pool").set_value("idx").run()
    at.button(key="screen_search").click().run()
    _no_exception(at)

    results = at.session_state["screen_state"]["results"]
    assert len(results) == POOLS["idx"].size, f"결과 {len(results)}개"
    errors = [r for r in results if not r.ok]
    assert not errors, f"조회 실패: {[(r.name, r.error) for r in errors]}"
    assert {r.code for r in results} >= {"ES=F", "NQ=F", "YM=F", "^KS200"}

    candidates = [r for r in results if r.ok and r.passed >= 2 and r.code in ("ES=F", "NQ=F")]
    pick = candidates[0] if candidates else max((r for r in results if r.ok), key=lambda r: r.passed)
    prefix = "full" if pick.passed >= 3 else "two"
    at.button(key=f"{prefix}_idx_{pick.code}").click().run()
    _no_exception(at)
    assert at.session_state["scr_card_query"] == pick.code
    assert len(at.image) == 1, f"{pick.code} 카드 이미지가 없습니다"
    assert any(str(d.label).startswith("PNG 다운로드") for d in at.download_button)


def test_futures_pair_module() -> None:
    """futures_pair 실제 계산: 명목가치·비율·스프레드·차트."""
    from futures_pair import CONTRACTS, compute_pair_snapshot

    snap = compute_pair_snapshot()
    assert set(snap.instruments) == {"MNQ", "MES", "MYM"}, set(snap.instruments)
    for code, inst in snap.instruments.items():
        contract = CONTRACTS[code]
        assert inst.ticker == contract.ticker
        assert inst.bars >= 60, f"{code} 일봉 {inst.bars}개"
        assert abs(inst.notional - inst.close * contract.multiplier) < 1e-6
        assert 0 < inst.ret_std_pct < 30, f"{code} σ {inst.ret_std_pct}"
        assert 0 < inst.atr_pct < 30, f"{code} 일중폭 {inst.atr_pct}"
        assert abs(inst.dollar_atr - inst.notional * inst.atr_pct / 100) < 1e-6
    assert [p.base for p in snap.pairs] == ["MNQ", "MES"]
    assert all(p.quote == "MYM" for p in snap.pairs)

    for pair in snap.pairs:
        assert pair.chart_png.startswith(b"\x89PNG"), f"{pair.title} 차트가 PNG가 아닙니다"
        assert len(pair.chart_png) > 20_000, f"{pair.title} 차트가 너무 작습니다"
        assert 0 <= pair.spread_rsi <= 100, f"{pair.title} RSI {pair.spread_rsi}"
        assert pair.verdict_key in {"low", "high", "neutral"}, pair.verdict_key
        assert pair.verdict_title and pair.verdict_action and pair.verdict_note
        assert pair.spread_points >= 40, f"{pair.title} 스프레드 {pair.spread_points}일"
        assert pair.spread_min <= pair.spread_now <= pair.spread_max

        for name, plan in (("money", pair.money), ("vol", pair.vol), ("atr", pair.atr)):
            assert plan.base_n in (1, 2), f"{name} 기준 계약 {plan.base_n}"
            assert 1 <= plan.quote_n <= 8, f"{name} 상대 계약 {plan.quote_n}"
            # 고른 1:N·2:N 중 가장 가까운지 (더 가까운 조합이 없어야 한다)
            best = min(
                abs((p * plan.base_exp - q * plan.quote_exp) / (p * plan.base_exp))
                for p in (1, 2) for q in range(1, 9)
            )
            assert abs(abs(plan.mismatch_pct) / 100 - best) < 1e-6, f"{name} 비율이 최선이 아님"
            assert abs(plan.mismatch_pct) < 30, f"{name} 차이 {plan.mismatch_pct:.1f}%"

        # 판정 규칙이 브리프와 같은지
        low = pair.spread_dev_pct <= -1.0 or pair.spread_rsi < 42
        high = pair.spread_dev_pct >= 1.0 and pair.spread_rsi > 62
        expected = "high" if high else ("low" if low else "neutral")
        if ((pair.spread_dev_pct >= 1.0 and pair.spread_rsi < 42)
                or (pair.spread_dev_pct <= -1.0 and pair.spread_rsi > 62)):
            expected = "neutral"
        assert pair.verdict_key == expected, (
            f"{pair.title} 판정 {pair.verdict_key}, 기대 {expected} "
            f"(괴리 {pair.spread_dev_pct:+.2f}%, RSI {pair.spread_rsi:.1f})"
        )
        print(f"     · {pair.title}: {pair.money.ratio_text} / {pair.vol.ratio_text} / "
              f"{pair.atr.ratio_text} · 괴리 {pair.spread_dev_pct:+.2f}% · "
              f"RSI {pair.spread_rsi:.1f} · {pair.verdict_title}")


def test_futures_pair_tab() -> None:
    """마이크로 선물 양방향 탭: 계산 -> 차트 2장·판정, 계약 입력기."""
    at = AppTest.from_file(APP, default_timeout=300)
    at.run()
    _no_exception(at)
    at.button(key="fp_load").click().run()
    _no_exception(at)

    assert len(at.image) == 2, f"스프레드 차트 {len(at.image)}장(기대 2장)"
    body = " ".join(str(m.value) for m in at.markdown)
    for token in ("금액 중립", "변동성 중립", "ATR 중립", "하루 예상 흔들림",
                  "1계약 하루 예상", "호가 얇음", "NQ/YM", "ES/YM", "손절선"):
        assert token in body, f"화면에 '{token}' 없음"
    assert "MNQ ↔ MYM" in [t.label for t in at.tabs], "페어 탭(MNQ ↔ MYM) 없음"
    assert "MES ↔ MYM" in [t.label for t in at.tabs], "페어 탭(MES ↔ MYM) 없음"

    snap = at.session_state["fp_state"]["snap"]
    plan = snap.pair("MNQ").money
    expected = max(1, round(plan.quote_contracts(3)))
    at.number_input(key="fp_n_MNQ").set_value(3).run()
    _no_exception(at)
    body = " ".join(str(m.value) for m in at.markdown)
    assert f"MNQ 3 → MYM **{expected}계약**" in body, f"입력기 결과 없음(기대 MYM {expected}계약)"


def test_micro_aliases() -> None:
    """마이크로 선물 티커·별칭이 기초 E-mini로 해석되는지."""
    from data_fetcher import get_stock, resolve

    cases = {
        "MNQ=F": "NQ=F",
        "mes=f": "ES=F",
        "MyM=F": "YM=F",
        "마이크로나스닥": "NQ=F",
        "마이크로 S&P 500": "ES=F",
        "마이크로다우": "YM=F",
    }
    for query, symbol in cases.items():
        res = resolve(query)
        assert res.symbol == symbol and res.code == symbol, f"{query} -> {res.symbol}"

    data = get_stock("MNQ=F", with_news=False)
    assert data.code == "NQ=F" and data.kind == "index", f"{data.code} {data.kind}"
    assert len(data.bars) >= 60, f"일봉 {len(data.bars)}개"


def test_card_from_micro_alias() -> None:
    """검색창에 마이크로 별칭을 넣어도 같은 결론 카드가 나오는지."""
    at = AppTest.from_file(APP, default_timeout=300)
    at.run()
    at.text_input(key="query").set_value("마이크로나스닥").run()
    _no_exception(at)
    assert len(at.image) == 1, f"카드 이미지 {len(at.image)}개"
    assert any("NQ=F" in str(m.value) and "선물" in str(m.value) for m in at.markdown), \
        "마이크로 별칭 카드 메타 정보가 없습니다"


def test_all_pools_fetch() -> None:
    for key, pool in POOLS.items():
        results, elapsed = screen(key)
        errors = [r for r in results if not r.ok]
        assert not errors, f"{pool.label} 조회 실패 {len(errors)}: " + ", ".join(
            f"{r.name}({r.error})" for r in errors[:3]
        )
        best = sorted((r for r in results if r.ok), key=lambda r: -r.passed)
        counts = {n: sum(1 for r in best if r.passed == n) for n in (3, 2, 1, 0)}
        print(f"     · {pool.label}: {len(results)}종목 / {elapsed:.1f}초 / "
              f"3·2·1·0 = {counts[3]}·{counts[2]}·{counts[1]}·{counts[0]} / "
              f"최고 {best[0].name} {best[0].passed}/3")


def main() -> int:
    print("Streamlit AppTest 점검 시작")
    check("앱 첫 로드(세 탭·자동 실행 없음)", test_initial_load)
    check("종목 결론 카드 탭", test_card_tab)
    check("눌림목 반등 검색기 탭", test_screener_tab)
    check("검색기 → 카드 보기", test_card_from_screener)
    check("보조 필터(거래량·200일선)", test_screener_filters)
    check("지수·선물 풀 + 선물 카드 PNG", test_index_pool_card)
    check("마이크로 선물 페어 계산(futures_pair)", test_futures_pair_module)
    check("마이크로 선물 양방향 탭 + 계약 입력기", test_futures_pair_tab)
    check("마이크로 선물 별칭 해석", test_micro_aliases)
    check("마이크로 별칭으로 카드 생성", test_card_from_micro_alias)
    check("네 풀 실제 조회", test_all_pools_fetch)
    print()
    if failures:
        print(f"실패 {len(failures)}건")
        for item in failures:
            print(" -", item)
        return 1
    print("모든 점검 통과")
    return 0


if __name__ == "__main__":
    sys.exit(main())
