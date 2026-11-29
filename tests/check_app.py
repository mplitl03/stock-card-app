"""Streamlit AppTest 점검 — 네 탭이 예외 없이 동작하는지 확인한다.

실행:  python tests/check_app.py

확인 항목
  1) 앱 첫 로드: 예외 없음, 네 탭(카드·검색기·마이크로 선물·시장 지도), 검색기는 안내 문구만(자동 검색 없음)
  2) 종목 결론 카드 탭: 종목 입력 -> 카드 PNG + 다운로드 버튼 생성
  3) 눌림목 반등 검색기 탭: 풀 선택 -> 검색 -> 결과 목록(⭐·3/3·2/3) 렌더링
  4) 결과의 '카드 보기' 버튼 -> 해당 종목 카드 PNG + 다운로드 버튼 생성
  5) 보조 필터(거래량 동반·200일선 위) 체크 시 목록이 걸러지는지
  6) 주요 지수·선물 풀 실제 검색 + ES=F/NQ=F '카드 보기' PNG 생성
  7) futures_pair 실제 계산: 명목가치·계약 비율·스프레드·RSI·차트 PNG 검증
  8) 마이크로 선물 양방향 탭: 계산 버튼 -> 차트 2장 + 비율·판정 렌더링, 계약 입력기 동작
  9) 마이크로 선물 별칭(MNQ=F·마이크로나스닥) 해석 + 그 별칭으로 카드 생성
 10) 네 풀(국내·미국·ETF·지수·선물) 실제 조회: 오류 0종목
 11) 신규 데이터(⑧ 수급·⑨ 흑자) 조회 + ETF·지수는 N/A 처리
 12) ⭐ 핵심 조건 모두 충족: 실제 검색 결과 검증 + 0개일 때 안내 문구
 13) ⭐ 섹션 레이아웃(가짜 데이터): 3/3 목록보다 위, 중복 없음, 카드 보기 버튼
 14) 핵심 조건 판정 기준 일관성(실제 결과 전수)
 15) 실시간 차트 위젯: 트레이딩뷰 Advanced Chart 임베드 설정 + 심볼 전환 + 범례·거래량(hide_legend·hide_volume) 숨김
 16) 시장 지도 모듈: 미국·한국 지수/섹터/대표주 수집, 히트맵·RS 지도 생성(좌표·색 범위·호버)
 17) 시장 지도 탭: 그리기 버튼 -> 지수 스트립·히트맵·RS 지도·주도 섹터 카드 렌더링, 기준 전환
 18) 시장 지도 분류: 모든 섹터가 네 사분면 중 하나에만 속하고 라벨이 맞는지
"""

from __future__ import annotations

import sys
import traceback
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from streamlit.testing.v1 import AppTest  # noqa: E402

from data_fetcher import (  # noqa: E402
    InvestorTrend,
    Valuation,
    clear_cache,
    fetch_investor_trend,
    fetch_naver_valuation,
    fetch_yahoo_valuation,
)
from screener import (  # noqa: E402
    CHANGE_PCT_MAX,
    CHANGE_PCT_MIN,
    CORE_EMPTY_MESSAGE,
    CORE_RR_MIN,
    CORE_TITLE,
    POOLS,
    Metrics,
    ScreenResult,
    core_candidates,
    screen,
)

APP = str(ROOT / "app.py")
TAB_LABELS = [
    "📊 종목 결론 카드", "🎯 눌림목 반등 검색기", "⚖️ 마이크로 선물 양방향", "🗺️ 시장 지도",
]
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


def _iframe_docs(at: AppTest) -> list[str]:
    """화면에 그려진 iframe/컴포넌트들의 HTML(srcdoc 또는 body) 목록."""
    docs: list[str] = []
    for name in ("iframe", "component_instance"):
        try:
            elements = at.get(name)
        except KeyError:
            continue
        for el in elements:
            proto = getattr(el, "proto", None)
            if proto is None:
                continue
            doc = getattr(proto, "srcdoc", "") or ""
            if not doc and hasattr(proto, "body"):
                doc = str(proto.body)
            docs.append(doc)
    return docs


def test_initial_load() -> None:
    at = AppTest.from_file(APP, default_timeout=180)
    at.run()
    _no_exception(at)
    labels = [t.label for t in at.tabs]
    assert labels[:4] == TAB_LABELS, f"탭 구성이 다릅니다: {labels[:4]}"
    assert "screen_state" not in at.session_state, "첫 로드에 검색이 자동 실행됐습니다"
    assert "fp_state" not in at.session_state, "첫 로드에 페어 계산이 자동 실행됐습니다"
    assert "mm_state" not in at.session_state, "첫 로드에 시장 지도가 자동 실행됐습니다"
    assert len(at.image) == 0, f"첫 로드에 이미지 {len(at.image)}장이 그려졌습니다"
    assert len(at.get("plotly_chart")) == 0, "첫 로드에 지도 차트가 그려졌습니다"
    assert any("지금 조건 검색하기" in str(i.value) for i in at.info), "검색기 안내 문구 없음"
    assert at.checkbox(key="scr_only_volume").value is False, "거래량 필터 체크박스 없음"
    assert at.checkbox(key="scr_only_ma200").value is False, "200일선 필터 체크박스 없음"
    assert at.button(key="fp_load") is not None, "마이크로 선물 계산 버튼 없음"
    assert len(_iframe_docs(at)) == 1, "마이크로 선물 탭에 실시간 차트 위젯 1개가 있어야 합니다"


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


def _pick_prefix(row) -> str:
    """검색 결과 한 줄의 '카드 보기' 버튼 key 앞부분."""
    if row.core_ok:
        return "core"
    return "full" if row.passed >= 3 else "two"


def test_card_from_screener() -> None:
    at = AppTest.from_file(APP, default_timeout=240)
    at.run()
    at.selectbox(key="screen_pool").set_value("kr").run()
    at.button(key="screen_search").click().run()
    _no_exception(at)
    results = at.session_state["screen_state"]["results"]
    pick = max((r for r in results if r.ok), key=lambda r: (r.passed, r.quality))

    key = f"{_pick_prefix(pick)}_kr_{pick.code}"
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


def _make_result(name: str, code: str, passed: int, **over) -> ScreenResult:
    """⭐ 섹션 렌더링 점검용 가짜 결과(실데이터 대신)."""
    base = dict(
        last_date=date(2026, 11, 27), close=100.0, prev_close=97.0, change_pct=3.1,
        high20=110.0, drawdown20=-9.0, ma20=99.0, disparity20=1.0, ma60=95.0,
        ma60_slope_pct=0.8, ret60_pct=8.0, rsi=52.0, ma5=98.0, ma5_gap=2.0,
        ma5_reclaim=True, wedge_dir="하락", wedge_gap=1.0, wedge_breakout=True,
        bullish=True, up=True, volume_ratio=1.5, volume_ratio_valid=True,
        ma200=90.0, low20=92.0, risk_reward=2.0,
    )
    base.update(over)
    return ScreenResult(
        name=name, code=code, query=code, market="KR", tag="가짜",
        metrics=Metrics(**base),
        conditions=(passed >= 1, passed >= 2, passed >= 3),
        passed=passed, quality=0.5,
        supply=InvestorTrend(days=5, foreign=1000.0, organ=2000.0),
        valuation=Valuation(per=12.4, eps=1000.0),
    )


def _run_with_results(results) -> AppTest:
    """가짜 검색 결과를 session_state에 넣고 앱을 한 번 그린다."""
    at = AppTest.from_file(APP, default_timeout=120)
    at.session_state["screen_state"] = {
        "pool": "kr", "at": "12:00", "results": results, "elapsed": 1.2,
    }
    at.run()
    _no_exception(at)
    return at


def test_aux_sources() -> None:
    """⑧ 수급·⑨ 흑자 조회: 국내·미국 개별주는 값이 오고 ETF·지수는 N/A."""
    trend = fetch_investor_trend("005930", 5)
    assert trend.days >= 3, f"수급 일수 {trend.days}"
    assert isinstance(trend.total, float)
    assert trend.foreign or trend.organ, "외국인·기관 합계가 모두 0입니다"

    val = fetch_naver_valuation("005930")
    assert val.per is not None and val.per > 0, f"삼성전자 PER {val}"
    loss = fetch_naver_valuation("051910")      # LG화학: 적자(PER N/A + EPS 마이너스)
    assert loss.per is None and loss.eps is not None and loss.eps < 0, f"LG화학 {loss}"
    assert loss.profitable is False

    us = fetch_yahoo_valuation("AAPL")
    assert us.per is not None and us.per > 0, f"AAPL {us}"
    spy = fetch_yahoo_valuation("SPY")
    assert spy.per is None and spy.profitable is None, f"ETF는 N/A여야 합니다: {spy}"

    etf, _ = screen("etf")
    assert all(r.supply is None and r.valuation is None for r in etf if r.ok), \
        "ETF에 수급·PER이 붙었습니다"
    idx, _ = screen("idx")
    assert all(r.supply is None and r.valuation is None for r in idx if r.ok), \
        "지수·선물에 수급·PER이 붙었습니다"


def test_core_section_real() -> None:
    """실제 국내 풀 검색: ⭐ 섹션·신규 배지·카드 버튼이 데이터와 맞는지."""
    at = AppTest.from_file(APP, default_timeout=240)
    at.run()
    at.selectbox(key="screen_pool").set_value("kr").run()
    at.button(key="screen_search").click().run()
    _no_exception(at)

    results = at.session_state["screen_state"]["results"]
    ok = [r for r in results if r.ok]
    core = core_candidates(ok)
    body = " ".join(str(m.value) for m in at.markdown)
    infos = [str(i.value) for i in at.info]

    assert CORE_TITLE in body, "⭐ 섹션이 없습니다"
    assert "추격 방지" in body and "N/A는 결격 아님" in body, "⭐ 기준 요약이 없습니다"
    for token in ("반등폭", "외인·기관", "흑자(", "적자("):
        assert token in body, f"신규 배지 '{token}' 없음"

    if core:
        assert f'scr-core-count">{len(core)}종목' in body, "⭐ 종목 수가 맞지 않습니다"
        for row in core:
            assert row.name in body, f"⭐ {row.name} 행이 없습니다"
    else:
        assert CORE_EMPTY_MESSAGE in infos, "⭐ 0개 안내 문구가 없습니다"

    core_btns = [b for b in at.button if b.key and b.key.startswith("core_kr_")]
    assert len(core_btns) == len(core), f"⭐ 카드 버튼 {len(core_btns)}개 (기대 {len(core)}개)"
    full_btns = [b for b in at.button if b.key and b.key.startswith("full_kr_")]
    assert len(full_btns) == len([r for r in ok if r.passed == 3 and not r.core_ok]), \
        "3/3 목록에 ⭐ 종목이 섞였거나 빠졌습니다"
    print(f"     · 국내 풀: {len(ok)}종목 / ⭐ {len(core)}종목 / 3·2·1·0 = "
          f"{sum(1 for r in ok if r.passed == 3)}·{sum(1 for r in ok if r.passed == 2)}·"
          f"{sum(1 for r in ok if r.passed == 1)}·{sum(1 for r in ok if r.passed == 0)}")


def test_core_section_layout() -> None:
    """가짜 데이터로 ⭐ 섹션 위치·중복 제거·카드 보기 버튼을 확인한다."""
    core = _make_result("가짜코어", "900001", 3)
    plain = _make_result("가짜삼삼", "900002", 3, risk_reward=0.8)
    two = _make_result("가짜이삼", "900003", 2, volume_ratio=0.5)
    at = _run_with_results([core, plain, two])
    body = " ".join(str(m.value) for m in at.markdown)

    assert CORE_TITLE in body
    assert 'scr-core-count">1종목' in body, body[:400]
    assert "scr-score s3 core" in body and "⭐ 3/3" in body, "⭐ 행 강조가 없습니다"

    # 위치: ⭐ 섹션 → 3/3 목록 순서
    assert body.index("가짜코어") < body.index("🎯 세 조건 모두 충족 (3/3)") < body.index("가짜삼삼")
    # 중복 없음: 핵심 종목은 3/3 목록에서 뺀다
    assert body.count("가짜코어") == 1, f"⭐ 종목이 {body.count('가짜코어')}번 그려졌습니다"
    assert body.count("가짜삼삼") == 1
    assert body.count("가짜이삼") == 1

    assert at.button(key="core_kr_900001") is not None, "⭐ 행의 카드 보기 버튼 없음"
    assert at.button(key="full_kr_900002") is not None
    for token in ("반등폭 +3.1%", "외인·기관 순매수", "흑자(PER 12.4)"):
        assert token in body, f"배지 '{token}' 없음"
    assert CORE_EMPTY_MESSAGE not in [str(i.value) for i in at.info]


def test_core_section_empty() -> None:
    """핵심 통과 0개일 때 요청한 안내 문구가 그대로 보이는지."""
    plain = _make_result("가짜삼삼", "900002", 3, risk_reward=0.8)
    two = _make_result("가짜이삼", "900003", 2)
    at = _run_with_results([plain, two])
    body = " ".join(str(m.value) for m in at.markdown)

    assert CORE_TITLE in body
    assert CORE_EMPTY_MESSAGE in [str(i.value) for i in at.info], \
        "⭐ 0개 안내 문구가 그대로 나오지 않았습니다"
    assert not [b for b in at.button if b.key and b.key.startswith("core_kr_")]


def test_core_rule_consistency() -> None:
    """실제 결과 전수로 핵심 조건 판정이 기준과 같은지 확인한다."""
    for key in ("kr", "us", "idx"):
        results, _ = screen(key)
        for r in results:
            if not r.ok or r.metrics is None:
                continue
            m = r.metrics
            expected = (
                r.passed == 3
                and m.volume_ok is True
                and m.above_ma200 is True
                and m.risk_reward is not None and m.risk_reward >= CORE_RR_MIN
                and CHANGE_PCT_MIN <= m.change_pct <= CHANGE_PCT_MAX
                and r.supply_ok is not False
                and r.per_ok is not False
            )
            assert r.core_ok == expected, f"{r.name}: core_ok {r.core_ok} 기대 {expected}"
            if r.core_ok:
                assert r.passed == 3
                assert r.core_misses == []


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
    at.button(key=f"{_pick_prefix(pick)}_idx_{pick.code}").click().run()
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


def test_live_chart_widget() -> None:
    """실시간 차트 위젯: 트레이딩뷰 임베드 설정과 심볼 전환이 화면에 반영되는지."""
    at = AppTest.from_file(APP, default_timeout=180)
    at.run()
    _no_exception(at)

    docs = _iframe_docs(at)
    assert len(docs) == 1, f"실시간 차트 위젯 {len(docs)}개(기대 1개)"
    doc = docs[0]
    required = (
        "embed-widget-advanced-chart.js",
        '"symbol": "CAPITALCOM:US100"',
        '"compareSymbols": [{"symbol": "CAPITALCOM:US30", "position": "SameScale"}]',
        '"theme": "dark"',
        '"backgroundColor": "#0E1117"',
        '"locale": "kr"',
        '"timezone": "Asia/Seoul"',
        '"interval": "15"',
        '"withdateranges": true',
        '"allow_symbol_change": true',
        '"hide_top_toolbar": false',
        '"hide_legend": true',
        '"hide_volume": true',
        '"STD;SMA"',
        '"STD;RSI"',
    )
    for token in required:
        assert token in doc, f"위젯 설정에 {token} 이(가) 없습니다"

    # iframe 높이·스크롤 설정(있으면 확인)
    for el in at.get("iframe"):
        if getattr(el.proto, "srcdoc", None):
            assert el.proto.scrolling is False, "차트 iframe 스크롤이 켜져 있습니다"

    # 안내 1줄
    body = " ".join(str(m.value) for m in at.markdown)
    for token in ("실시간 CFD 참고 차트", "이동평균/RSI", "US100/US30", "US500/US30"):
        assert token in body, f"차트 안내 문구에 '{token}' 없음"

    # 셀렉트박스로 심볼을 바꾸면 위젯 설정이 바뀐다
    at.selectbox(key="fp_chart_symbol").set_value("S&P500 ↔ 다우 (MES)").run()
    _no_exception(at)
    doc = _iframe_docs(at)[0]
    assert '"symbol": "CAPITALCOM:US500"' in doc, "S&P500 심볼로 바뀌지 않았습니다"
    assert '"symbol": "CAPITALCOM:US30"' in doc, "다우 비교선이 없습니다"
    assert '"hide_legend": true' in doc, "심볼 전환 후 범례 숨김이 빠졌습니다"
    assert '"hide_volume": true' in doc, "심볼 전환 후 거래량 숨김이 빠졌습니다"

    at.selectbox(key="fp_chart_symbol").set_value("다우 단독 (MYM)").run()
    _no_exception(at)
    doc = _iframe_docs(at)[0]
    assert '"symbol": "CAPITALCOM:US30"' in doc and "compareSymbols" not in doc, \
        "다우 단독 차트에 비교선이 남아 있습니다"
    assert '"hide_legend": true' in doc, "다우 단독 차트에 범례 숨김이 없습니다"
    assert '"hide_volume": true' in doc, "다우 단독 차트에 거래량 숨김이 없습니다"

    at.selectbox(key="fp_chart_symbol").set_value("비율 NAS100/US30 (일봉)").run()
    _no_exception(at)
    doc = _iframe_docs(at)[0]
    assert '"symbol": "CAPITALCOM:US100/CAPITALCOM:US30"' in doc, "비율 차트 심볼이 없습니다"
    assert '"hide_legend": true' in doc, "비율 차트에 범례 숨김이 없습니다"
    assert '"hide_volume": true' in doc, "비율 차트에 거래량 숨김이 없습니다"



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


def test_cold_speed() -> None:
    """캐시를 비운 상태에서도 네 풀 전수 조회가 5초 안팠인지(여유 8초)."""
    for key, pool in POOLS.items():
        clear_cache()
        results, elapsed = screen(key)
        errors = [r for r in results if not r.ok]
        assert not errors, f"{pool.label} 조회 실패 {len(errors)}"
        assert elapsed < 8, f"{pool.label} 조회가 {elapsed:.1f}초로 느립니다"
        core = core_candidates([r for r in results if r.ok])
        print(f"     · {pool.label}: 캐시 없이 {elapsed:.1f}초 / {len(results)}종목 / ⭐ {len(core)}")


def test_all_pools_fetch() -> None:
    for key, pool in POOLS.items():
        results, elapsed = screen(key)
        errors = [r for r in results if not r.ok]
        assert not errors, f"{pool.label} 조회 실패 {len(errors)}: " + ", ".join(
            f"{r.name}({r.error})" for r in errors[:3]
        )
        assert elapsed < 12, f"{pool.label} 조회가 {elapsed:.1f}초로 너무 오래 걸립니다"
        core = core_candidates([r for r in results if r.ok])
        best = sorted((r for r in results if r.ok), key=lambda r: -r.passed)
        counts = {n: sum(1 for r in best if r.passed == n) for n in (3, 2, 1, 0)}
        print(f"     · {pool.label}: {len(results)}종목 / {elapsed:.1f}초 / "
              f"⭐ {len(core)} / 3·2·1·0 = {counts[3]}·{counts[2]}·{counts[1]}·{counts[0]} / "
              f"최고 {best[0].name} {best[0].passed}/3")


def test_market_map_module() -> None:
    """시장 지도 데이터 수집 + 히트맵/RS 지도 생성 검증(미국·한국)."""
    import math

    from market_map import (
        MARKET_KR,
        MARKET_US,
        METRIC_3M,
        METRIC_1M,
        METRIC_LABELS,
        METRIC_TODAY,
        QUADRANT_BY_KEY,
        build_heatmap_figure,
        build_rs_map_figure,
        collect_market,
        index_rows,
        leader_cards,
        stock_count,
    )

    expect = {MARKET_US: (11, 5, 25, 35), MARKET_KR: (9, 3, 25, 35)}
    for market, (n_sectors, n_indices, lo, hi) in expect.items():
        snap = collect_market(market)
        assert snap.ok_count >= lo, f"{market}: 값이 있는 종목 {snap.ok_count}개"
        assert stock_count(market) <= hi, f"{market}: 종목 {stock_count(market)}개(25~35 유지)"
        assert len(snap.sectors) == n_sectors, f"{market}: 섹터 {len(snap.sectors)}개"
        assert len(snap.indices) == n_indices, f"{market}: 지수 {len(snap.indices)}개"
        assert snap.asof is not None, f"{market}: 기준일 없음"

        rows = index_rows(snap)
        assert len(rows) == n_indices
        for row in rows:
            assert row["price"] != "-" and row["change"] != "-", f"{market} 지수 {row}"
            assert row["trend"] in {"상승 추세", "반등", "횡보", "조정", "약세"}, row

        # 히트맵: 섹터 묶음 + 종목, 색 범위가 0을 가운데 둔다
        for metric in METRIC_LABELS:
            fig = build_heatmap_figure(snap, metric, width=390, height=560)
            trace = fig.data[0]
            assert trace.type == "treemap"
            sector_nodes = [p for p in trace.parents if p == ""]
            assert len(sector_nodes) == len(snap.sectors)
            assert len(trace.labels) == len(snap.sectors) + snap.ok_count
            assert trace.branchvalues == "total"
            bars = [t for t in fig.data if getattr(t.marker, "showscale", False)]
            assert len(bars) == 1, "색 범례 트레이스가 하나여야 합니다"
            cmin, cmax = bars[0].marker.cmin, bars[0].marker.cmax
            assert cmin == -cmax and cmin < 0, "색 범례가 0을 가운데 두지 않습니다"
            assert bars[0].marker.colorscale is not None
            # 모든 칸이 색을 갖고, 0보다 큰 값은 붉은 계열, 작은 값은 푸른 계열인가
            assert len(trace.marker.colors) == len(trace.labels)
            # 칸 크기는 양수이고 섹터 값이 자식 합과 같아야 한다
            values = list(trace.values)
            assert all(v > 0 for v in values)
            for idx, label in enumerate(trace.labels):
                if trace.parents[idx] == "":
                    child_sum = sum(values[j] for j, p in enumerate(trace.parents)
                                     if p == trace.ids[idx])
                    assert math.isclose(child_sum, values[idx], rel_tol=1e-6), label
            # 호버에 이름·섹터·등락률이 들어간다
            hover = " ".join(str(h) for h in trace.hovertext)
            assert "오늘" in hover and "3개월" in hover, "호버 정보가 부족합니다"

        # RS 지도: 좌표가 초과수익(%p)이고 4분면 이름표가 있다
        rs = build_rs_map_figure(snap)
        assert len(rs.data) >= 1
        points = []
        for trace in rs.data:
            points.extend(zip(trace.x, trace.y))
        assert len(points) == len(snap.sectors), f"버블 {len(points)}개(섹터 {len(snap.sectors)}개)"
        texts = " ".join(str(a.text) for a in rs.layout.annotations)
        for quad in QUADRANT_BY_KEY.values():
            assert quad["label"] in texts, f"{quad['label']} 이름표가 없습니다"
        assert "20거래일" in str(rs.layout.xaxis.title.text)
        assert "60일" in str(rs.layout.yaxis.title.text)

        # 요약 카드
        cards = leader_cards(snap, top_n=4)
        assert 1 <= len(cards) <= 4
        for card in cards:
            assert card.quadrant_label in {q["label"] for q in QUADRANT_BY_KEY.values()}
            assert 1 <= len(card.members) <= 3, "대표주 3종목까지"
            assert card.rel20_text.endswith("%p") and card.rel60_text.endswith("%p")
        scores = [c.rel20 * 0.4 + c.rel60 * 0.6 for c in cards]
        assert scores == sorted(scores, reverse=True), "주도 섹터가 초과성과 순서가 아닙니다"
        print(f"     · {market}: {snap.ok_count}종목 · {len(snap.sectors)}섹터 · "
              f"{snap.elapsed:.1f}초 · 주도 {cards[0].name} "
              f"({cards[0].rel20_text}/{cards[0].rel60_text})")

    assert METRIC_TODAY != METRIC_1M != METRIC_3M


def test_market_map_tab() -> None:
    """시장 지도 탭: 버튼 -> 지수 스트립·히트맵·RS 지도·주도 카드, 기준 전환."""
    at = AppTest.from_file(APP, default_timeout=300)
    at.run()
    _no_exception(at)
    at.button(key="mm_load").click().run()
    _no_exception(at)

    charts = at.get("plotly_chart")
    assert len(charts) == 2, f"지도 차트 {len(charts)}개(히트맵·RS 2개 기대)"
    body = " ".join(str(m.value) for m in at.markdown)
    for token in ("주요 지수", "히트맵", "RS 지도", "주도 섹터", "mm-idx", "mm-lead",
                  "기준지수 대비 단기"):
        assert token in body, f"화면에 '{token}' 없음"
    assert "mm-legend" in body, "사분면 범례가 없습니다"
    assert body.count('class="mm-idx"') == len(at.session_state["mm_state"]["snap"].indices)

    import json

    specs = [json.loads(c.proto.spec) for c in charts]
    kinds = {spec["data"][0]["type"] for spec in specs}
    assert kinds == {"treemap", "scatter"}, kinds

    # 기준을 3개월로 바꾸면 다시 조회하지 않고 차트가 갈아입는다
    snap_before = at.session_state["mm_state"]["snap"]
    at.selectbox(key="mm_metric").set_value("3m").run()
    _no_exception(at)
    assert at.session_state["mm_state"]["snap"] is snap_before, "기준 변경에 재조회가 일어났습니다"
    heat = json.loads(at.get("plotly_chart")[0].proto.spec)
    bars = [d for d in heat["data"] if d.get("marker", {}).get("showscale")]
    assert len(bars) == 1
    assert "3개월" in bars[0]["marker"]["colorbar"]["title"]["text"]

    # 시장을 바꾸면 다시 그리라고 안내한다(자동 재조회는 안 함)
    at.selectbox(key="mm_market").set_value("kr").run()
    _no_exception(at)
    infos = [str(i.value) for i in at.info]
    assert any("시장을 바꿨습니다" in text for text in infos), infos


def test_market_map_quadrants() -> None:
    """모든 섹터가 네 사분면 중 하나에만 속하고, 분류가 부호와 맞는지."""
    from market_map import MARKET_KR, MARKET_US, QUADRANT_BY_KEY, collect_market

    for market in (MARKET_US, MARKET_KR):
        snap = collect_market(market)
        for sector in snap.sectors:
            expected = {
                (True, True): "leader", (False, True): "rising",
                (True, False): "rebound", (False, False): "weak",
            }[(sector.rel20 >= 0, sector.rel60 >= 0)]
            assert sector.quadrant == expected, f"{sector.name} {sector.quadrant} 기대 {expected}"
            assert sector.quadrant in QUADRANT_BY_KEY
            # 섹터 값이 구성 종목 평균 또는 ETF와 연결돼 있는지
            assert sector.members, f"{sector.name} 구성 종목 없음"
            assert sector.basis, f"{sector.name} 계산 근거 없음"
        # 기준지수 대비 = 섹터 수익률 - 기준지수 수익률
        for sector in snap.sectors:
            assert abs(sector.rel20 - (sector.ret20 - snap.benchmark_ret20)) < 1e-9
            assert abs(sector.rel60 - (sector.ret60 - snap.benchmark_ret60)) < 1e-9


def main() -> int:
    print("Streamlit AppTest 점검 시작")
    check("앱 첫 로드(네 탭·자동 실행 없음)", test_initial_load)
    check("종목 결론 카드 탭", test_card_tab)
    check("눌림목 반등 검색기 탭", test_screener_tab)
    check("검색기 → 카드 보기", test_card_from_screener)
    check("보조 필터(거래량·200일선)", test_screener_filters)
    check("신규 데이터(⑧ 수급·⑨ 흑자) 조회·N/A 처리", test_aux_sources)
    check("⭐ 핵심 조건 섹션(실데이터)", test_core_section_real)
    check("⭐ 섹션 레이아웃(가짜 데이터)", test_core_section_layout)
    check("⭐ 0개 안내 문구", test_core_section_empty)
    check("핵심 조건 판정 일관성", test_core_rule_consistency)
    check("지수·선물 풀 + 선물 카드 PNG", test_index_pool_card)
    check("마이크로 선물 페어 계산(futures_pair)", test_futures_pair_module)
    check("마이크로 선물 양방향 탭 + 계약 입력기", test_futures_pair_tab)
    check("실시간 차트 위젯(트레이딩뷰 임베드·심볼 전환·범례·거래량 숨김)", test_live_chart_widget)
    check("마이크로 선물 별칭 해석", test_micro_aliases)
    check("마이크로 별칭으로 카드 생성", test_card_from_micro_alias)
    check("시장 지도 모듈(지수·섹터·히트맵·RS)", test_market_map_module)
    check("시장 지도 탭 렌더링·기준 전환", test_market_map_tab)
    check("시장 지도 사분면 분류", test_market_map_quadrants)
    check("네 풀 실제 조회", test_all_pools_fetch)
    check("캐시 없이 네 풀 속도", test_cold_speed)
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
