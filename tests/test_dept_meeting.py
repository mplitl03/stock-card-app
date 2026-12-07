"""🏢 6부서 회의(관문형) 단위 점검 — 관문 규칙이 숫자대로 서는지 확인한다.

실행:  python tests/test_dept_meeting.py

 1) ADX(14): 추세에서 올라가고 횡보에서 낮게 머무는지
 2) 관문 1 마켓: 정상(둘 다 20선 위)·절반(해당 시장만 아래)·중단(지수 -2% 이하)
 3) 관문 2 스크리닝: 일 거래대금 100억 미만·20선 아래·5일 +30% 급등을 각각 걸러내는지
 4) 관문 4 기술: KODEX 규칙 3조건(20일선 우상향 · 종가>20선 · ADX 하락 뒤 상승 전환)만 판정,
    밴드·거래량은 참고(D안)로만 남는지
 5) 관문 3 펀더멘털(배제): 2년 연속 영업적자·관리종목·유증/CB 탈락, 자료가 없으면 '보류'(후보 아님)
 6) 관문 5 수량: 손절 = 20선×0.97, 수량 = 허용손실 ÷ (진입가-손절가), 절반·계좌 한도·0주
 7) 관문 순서: 처음 걸린 관문이 기록되는지
 8) 정렬: 통과 종목은 기술 순위 하나로만 줄 세우는지
 9) 성적표: 1·3·5·10·20거래일 수익률 계산과 관문별 묶기
10) 기록 JSON 저장·재읽기(탈락 사유 포함)
11) 실데이터: 발굴 1회 + 직접 검색(삼성전자·KODEX 200)

앞의 10개는 네트워크 없이 도는 계산 점검이고, 11번만 실제 시세를 쓴다.
"""

from __future__ import annotations

import json
import re
import sys
import tempfile
import traceback
from datetime import date, timedelta
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import dept_meeting as dm  # noqa: E402
import supply_dart as sd  # noqa: E402
from data_fetcher import Bar  # noqa: E402
from screener import Candidate  # noqa: E402

failures: list[str] = []


def check(name: str, fn) -> None:
    try:
        fn()
        print(f"  ✅ {name}")
    except Exception as exc:  # noqa: BLE001
        failures.append(f"{name}: {exc}")
        print(f"  ❌ {name} — {exc}")
        traceback.print_exc()


# --------------------------------------------------------------------------
# 가짜 일봉
# --------------------------------------------------------------------------
def make_bars(closes: list[float], volumes: list[float] | None = None,
              spread: float = 0.01) -> list[Bar]:
    start = date(2026, 1, 2)
    return [Bar(start + timedelta(days=i), c, c * (1 + spread), c * (1 - spread), c,
                (volumes[i] if volumes and i < len(volumes) else 1000.0))
            for i, c in enumerate(closes)]


def flat_price(n: int, price: float = 60000.0) -> list[float]:
    return [price] * n


def cand(name: str = "가짜종목", symbol: str = "000001", market: str = "KR") -> Candidate:
    return Candidate(name, symbol, market, "테스트")


def row_of(closes: list[float], volumes: list[float] | None = None,
           name: str = "가짜종목") -> dm.StockRow:
    return dm.screen_metrics(cand(name), make_bars(closes, volumes))


def falling_row(name: str = "하락추세") -> dm.StockRow:
    """20일선이 하루 전 대비 **하락**하는 가짜 종목(종가는 20선 위).

    20봉 전 값이 높아서 빠져나가면 MA20이 내려간다 — 규칙과 같은 '하루 전 대비' 판정을 검사한다.
    """
    closes = flat_price(100) + [12000.0] + [9000.0] * 19 + [9100.0]
    volumes = [2_000_000.0] * 120 + [1_500_000.0]
    return row_of(closes, volumes, name)


def passing_row(name: str = "통과종목", last_volume: float = 1_500_000.0,
                last_gap: float = 1.005) -> dm.StockRow:
    """관문 2·4를 통과하는 가짜 종목 — 거래대금 100억 이상, 20선 위·우상향, 당일 거래량 축소, 20선 +0.5%."""
    flat = flat_price(120)
    closes = flat + [flat[-1] * last_gap]
    volumes = [2_000_000.0] * 120 + [last_volume]
    return row_of(closes, volumes, name)


def snap(kospi_above: bool, kosdaq_above: bool,
         kospi_chg: float = 0.0, kosdaq_chg: float = 0.0) -> dm.MarketSnapshot:
    return dm.MarketSnapshot(asof="2026-12-08 02:00", indices=[
        dm.IndexRow("코스피", 5000.0, 4900.0 if kospi_above else 5100.0, 4800.0, 1.0, kospi_chg),
        dm.IndexRow("코스닥", 700.0, 690.0 if kosdaq_above else 720.0, 680.0, 1.0, kosdaq_chg),
        dm.IndexRow("S&P500", 7200.0, 7100.0, 7000.0, 1.0, 0.0),
        dm.IndexRow("나스닥100", 26300.0, 26000.0, 25000.0, 1.0, 0.0),
    ])


# --------------------------------------------------------------------------
# 1) ADX
# --------------------------------------------------------------------------
def test_adx_unit() -> None:
    up = dm.adx(make_bars([10000.0 * (1.006 ** i) for i in range(160)]))
    flat = dm.adx(make_bars(flat_price(160)))
    assert up[-1] is not None and flat[-1] is not None
    assert up[-1] > 40, f"강한 추세인데 ADX {up[-1]:.1f}"
    assert up[-1] > flat[-1] + 20, (up[-1], flat[-1])
    assert dm.adx(make_bars(flat_price(20)))[-1] is None


# --------------------------------------------------------------------------
# 2) 관문 1 — 마켓 스위치
# --------------------------------------------------------------------------
def test_market_switch_unit() -> None:
    normal = dm.market_switch(snap(True, True))
    assert normal.state == dm.MARKET_OK and not normal.halted
    assert normal.half_for("KS") is False and normal.half_for("KQ") is False

    kospi_below = dm.market_switch(snap(False, True))
    assert kospi_below.state == dm.MARKET_HALF
    assert kospi_below.half_for("KS") is True, "코스피가 20선 아래면 코스피 종목은 절반"
    assert kospi_below.half_for("KQ") is False, "코스닥은 20선 위라 절반이 아니어야 합니다"

    both_below = dm.market_switch(snap(False, False))
    assert both_below.state == dm.MARKET_HALF
    assert both_below.half_for("KS") is True and both_below.half_for("KQ") is True

    halted = dm.market_switch(snap(True, True, kospi_chg=-2.4))
    assert halted.state == dm.MARKET_HALT and halted.halted
    assert "전면 중단" in halted.reason
    # -2% 는 중단, -1.9%는 정상
    assert dm.market_switch(snap(True, True, kospi_chg=-1.9)).state == dm.MARKET_OK


# --------------------------------------------------------------------------
# 3) 관문 2 — 스크리닝
# --------------------------------------------------------------------------
def test_screen_filter_unit() -> None:
    # 거래대금 100억 미만: 종가 6만 × 거래량 1만주 = 6억
    low_value = row_of([60000.0 * (1.002 ** i) for i in range(120)], [10000.0] * 120)
    assert low_value.value_today < dm.VALUE_MIN_WON
    assert any("거래대금" in f for f in dm.filter_reasons(low_value)), low_value.fails

    # 20일선 아래 100억 이상
    down = make_bars([100000.0 * (0.995 ** i) for i in range(120)], [200000.0] * 120)
    down_row = dm.screen_metrics(cand("하락"), down)
    assert any("20일선" in f for f in dm.filter_reasons(down_row)), down_row.fails

    # 5일 +30% 급등
    base = [70000.0 * (1.001 ** i) for i in range(115)]
    surge = base + [base[-1] * (1.06 ** k) for k in range(1, 6)]
    surge_row = row_of(surge, [200000.0] * 120)
    assert surge_row.ret5_pct > 30
    assert any("급등" in f for f in dm.filter_reasons(surge_row)), surge_row.fails

    # 통과: 20선 위·거래대금 충분·급등 아님
    ok = row_of([70000.0 * (1.002 ** i) for i in range(120)], [200000.0] * 120)
    assert dm.filter_reasons(ok) == [], ok.fails
    assert ok.value_today >= dm.VALUE_MIN_WON


# --------------------------------------------------------------------------
# 4) 관문 4 — 기술적 방아쇠
# --------------------------------------------------------------------------
def test_trigger_unit() -> None:
    # ① 20선 우상향 ② 종가>20선 ③ ADX 하락 후 상승 전환 — 셋이면 통과
    near = passing_row()
    assert dm.GAP_MIN <= near.ma20_gap_pct <= dm.GAP_MAX, near.ma20_gap_pct
    with patch.object(dm, "adx", return_value=[None] * 118 + [40.0, 38.0, 39.0]):
        turned = dm.trigger_analysis(near)
    assert turned.ok, turned.reason
    assert turned.reason.startswith(dm.TRIGGER_LABEL), turned.reason
    assert "20선 우상향" in turned.reason and "종가>20선" in turned.reason \
        and "ADX 전환" in turned.reason, turned.reason
    assert any("참고(D안)" in line for line in turned.detail), turned.detail

    # 20선 대비 +5%(밴드 밖)·거래량 많은 날도 규칙 3조건만 서면 통과한다 — 밴드·거래량은 판정에서 뺐다
    far = passing_row(last_gap=1.05)
    busy = passing_row(last_volume=3_000_000.0)
    assert not (dm.GAP_MIN <= far.ma20_gap_pct <= dm.GAP_MAX)
    assert busy.vol_today_ratio > 1.0
    with patch.object(dm, "adx", return_value=[None] * 118 + [40.0, 38.0, 39.0]):
        far_trigger = dm.trigger_analysis(far)
        busy_trigger = dm.trigger_analysis(busy)
    assert far_trigger.ok, far_trigger.reason
    assert busy_trigger.ok, busy_trigger.reason
    far_ref = next(line for line in far_trigger.detail if "참고(D안)" in line)
    assert "✗" in far_ref, far_ref

    # ADX가 하락 뒤 상승 전환이 아니면 탈락
    with patch.object(dm, "adx", return_value=[None] * 118 + [38.0, 40.0, 39.0]):
        not_turned = dm.trigger_analysis(near)
    assert not not_turned.ok and "ADX" in not_turned.reason, not_turned.reason
    # 상승 중이기만 하고 '하락 뒤'가 아니면(전전값이 전일보다 낮지 않음) 탈락
    with patch.object(dm, "adx", return_value=[None] * 118 + [36.0, 37.0, 38.0]):
        rising_only = dm.trigger_analysis(near)
    assert not rising_only.ok, rising_only.reason

    # 20일선이 하루 전 대비 아래로 향하면 탈락(종가가 20선 위여도)
    down = falling_row()
    assert not dm.ma20_up(down), "이 행은 20선이 하락해야 합니다"
    with patch.object(dm, "adx", return_value=[None] * 118 + [40.0, 38.0, 39.0]):
        down_trigger = dm.trigger_analysis(down)
    assert not down_trigger.ok and "20선 우상향" in down_trigger.reason, down_trigger.reason

    # 종가가 20선 아래면 탈락
    below = passing_row("20선아래")
    below.close = below.ma20 * 0.995
    with patch.object(dm, "adx", return_value=[None] * 118 + [40.0, 38.0, 39.0]):
        below_trigger = dm.trigger_analysis(below)
    assert not below_trigger.ok and "종가>20선" in below_trigger.reason, below_trigger.reason

    # 순위는 0~100이고 20선에 가까울수록·거래량이 적을수록 높다(판정과 별개)
    with patch.object(dm, "adx", return_value=[None] * 119 + [30.0, 31.0]):
        rank_near = dm.trigger_analysis(near).tech_rank
        rank_far = dm.trigger_analysis(far).tech_rank
    assert 0 <= rank_near <= 100 and rank_near > rank_far, (rank_near, rank_far)


# --------------------------------------------------------------------------
# 5) 관문 3 — 펀더멘털 배제(점수 없음)
# --------------------------------------------------------------------------
def test_fund_gate_unit() -> None:
    etf = dm.fund_opinion if hasattr(dm, "fund_opinion") else None
    assert etf is None, "점수형 펀더멘털(fund_opinion)이 남아 있으면 안 됩니다"
    assert not hasattr(dm, "operate"), "점수 합산(operate)이 남아 있으면 안 됩니다"

    # 탈락 — 확정된 것
    loss2 = dm.FundData(op_annuals=[("2024", -1.0e9), ("2025", -2.0e9)])
    ok, reason, _ = dm.fundamental_gate(cand(), loss2, None)
    assert ok is False and "2년 연속" in reason

    managed = dm.FundData(op_annuals=[("2024", 1.0e8), ("2025", 2.0e8)], market_warning=True)
    ok, reason, _ = dm.fundamental_gate(cand(), managed, (True, "공시 없음"))
    assert ok is False and "관리종목" in reason

    cb = dm.FundData(op_annuals=[("2024", 1.0e8), ("2025", 2.0e8)], market_warning=False)
    ok, reason, _ = dm.fundamental_gate(cand(), cb, (False, "2026-11-20 [기재정정]주요사항보고서(전환사채권발행결정)"))
    assert ok is False and ("CB" in reason or "유상증자" in reason), reason

    # 통과 — 재무 2개년 + 공시 확인 + 관리종목 아님
    clean = dm.FundData(op_annuals=[("2024", 5.0e8), ("2025", -2.0e9)], market_warning=False)
    ok, reason, _ = dm.fundamental_gate(cand(), clean, (True, "최근 3개월 유증·CB·BW 없음"))
    assert ok is True and "통과" in reason and "보류" not in reason, reason

    # 보류 — 공시를 확인하지 못했다(None은 이제 '통과'가 아니라 '보류')
    ok, reason, _ = dm.fundamental_gate(cand(), clean, None)
    assert ok is None, "공시 미확인은 보류여야 합니다(통과로 두면 안 됨)"
    assert "보류" in reason and "공시" in reason, reason
    ok, reason, _ = dm.fundamental_gate(cand(), clean, (None, "DART 공시 조회 실패"))
    assert ok is None and "DART 공시 미확인" in reason, reason

    # 보류 — 연간 영업이익 2개년 자료 없음(1개년만 있어도)
    one_year = dm.FundData(op_annuals=[("2025", 2.0e8)], market_warning=False)
    ok, reason, _ = dm.fundamental_gate(cand(), one_year, (True, "공시 없음"))
    assert ok is None and "2개년" in reason, reason

    # 보류 — ETF·지수는 재무가 없다(지수 ETF는 유증 공시 대상도 아니라는 점을 사유에 적는다)
    empty = dm.FundData(note="ETF·지수는 개별 기업 재무제표 대상이 아닙니다"
                             "(지수 ETF는 유상증자·CB·BW 공시 대상도 아닙니다).")
    ok, reason, _ = dm.fundamental_gate(cand("KODEX 200"), empty, (True, "공시 없음"))
    assert ok is None and "보류" in reason and "ETF" in reason, reason

    # 관리종목 미확인은 보류가 아니라 경고만 붙는다(필드가 없어 항상 미확인)
    unknown_managed = dm.FundData(op_annuals=[("2024", 1.0e8), ("2025", 2.0e8)])
    ok, reason, _ = dm.fundamental_gate(cand(), unknown_managed, (True, "공시 없음"))
    assert ok is True, f"관리종목 미확인으로 보류되면 전 종목이 영구 보류가 됩니다: {reason}"
    assert "관리종목 여부 미확인(정보 없음)" in reason, reason


# --------------------------------------------------------------------------
# 5-c) 공시 — DART 막힘 시 네이버 폴백
# --------------------------------------------------------------------------
def naver_payload(*titles: str, days_ago: int = 10) -> list[dict]:
    """네이버 증권 공시 API 응답 흉내 — [{itemCode, disclosureId, title, datetime, author}]."""
    stamp = (dm.now_kst().date() - timedelta(days=days_ago)).isoformat() + "T15:30:00"
    return [{"itemCode": "000001", "disclosureId": 1000 + i, "title": title,
             "datetime": stamp, "author": "KOSCOM"} for i, title in enumerate(titles)]


def dart_row(title: str, days_ago: int = 10) -> sd.Disclosure:
    return sd.Disclosure(day=dm.now_kst().date() - timedelta(days=days_ago), title=title,
                         submitter="테스트", url="", receipt_no="1")


def _disc_lab(tmp: str) -> None:
    """공시 캐시·DART 상태를 테스트마다 깨끗하게."""
    dm.clear_cache()
    dm.DISC_CACHE_DIR = Path(tmp)
    dm._DART_STATE["blocked_until"] = 0.0


def test_naver_rights_issue_drop() -> None:
    """① 네이버 목록에 유상증자(정정 포함)가 있으면 탈락 — DART는 막힘."""
    with tempfile.TemporaryDirectory() as tmp:
        _disc_lab(tmp)
        with patch.object(dm, "fetch_disclosures", side_effect=TimeoutError("dart 차단")), \
                patch.object(sd, "_naver_disc_json", return_value=naver_payload(
                    "가짜종목 (정정)유상증자결정(주주배정 후 실권주 일반공모)",
                    "가짜종목 기업설명회(IR) 개최(안내공시)")), \
                patch.object(sd, "NAVER_DISC_GAP", 0.0):
            ok, why = dm._disclosures(cand())
    assert ok is False, why
    assert "유상증자" in why and "네이버" in why, why
    assert "정정" in why, f"정정 표시가 사유에 있어야 합니다: {why}"


def test_naver_cb_drop() -> None:
    """② 네이버 목록에 전환사채(CB)가 있으면 탈락."""
    with tempfile.TemporaryDirectory() as tmp:
        _disc_lab(tmp)
        with patch.object(dm, "fetch_disclosures", side_effect=TimeoutError("dart 차단")), \
                patch.object(sd, "_naver_disc_json", return_value=naver_payload(
                    "가짜종목 주요사항보고서(전환사채권발행결정)")), \
                patch.object(sd, "NAVER_DISC_GAP", 0.0):
            ok, why = dm._disclosures(cand())
    assert ok is False, why
    assert "전환사채" in why and "네이버" in why, why


def test_naver_clean_pass_and_day_cache() -> None:
    """③ 깨끗한 목록이면 통과(사유에 네이버·건수), 같은 날 두 번째는 다시 긁지 않는다."""
    with tempfile.TemporaryDirectory() as tmp:
        _disc_lab(tmp)
        with patch.object(dm, "fetch_disclosures", side_effect=TimeoutError("dart 차단")), \
                patch.object(sd, "_naver_disc_json", return_value=naver_payload(
                    "가짜종목 기업설명회(IR) 개최", "가짜종목 분기보고서",
                    "가짜종목 자기주식 취득 결정")) as fake, \
                patch.object(sd, "NAVER_DISC_GAP", 0.0):
            ok, why = dm._disclosures(cand())
            assert ok is True, why
            assert "네이버" in why and "3건" in why and "유증·CB·BW 없음" in why, why
            # 하루 캐시 — 두 번째 호출은 네트워크를 다시 타지 않는다
            fake.side_effect = RuntimeError("다시 부르면 안 됩니다")
            again = dm._disclosures(cand())
            assert again == (True, why), again
        # 메모리 캐시를 비워도 그날 파일 캐시가 받아 준다
        dm.clear_cache()
        assert dm._disclosures(cand()) == (True, why)


def test_naver_failure_pending() -> None:
    """④ DART도 네이버도 실패하면 보류(None) — 네이버는 한 번만 재시도."""
    with tempfile.TemporaryDirectory() as tmp:
        _disc_lab(tmp)
        with patch.object(dm, "fetch_disclosures", side_effect=TimeoutError("dart 차단")), \
                patch.object(sd, "_naver_disc_json", side_effect=sd.DataError("네이버도 실패")) as fake, \
                patch.object(sd, "NAVER_DISC_GAP", 0.0), \
                patch.object(dm, "NAVER_RETRY_GAP", 0.0):
            ok, why = dm._disclosures(cand())
            assert fake.call_count == 2, f"재시도 1회여야 합니다: {fake.call_count}"
    assert ok is None, why
    assert "네이버" in why and "DART" in why, why
    # 관문 사유에는 '보류'로 적히고, 어느 소스까지 봤는지 남는다
    fund = dm.FundData(op_annuals=[("2024", 1.0e8), ("2025", 2.0e8)], market_warning=False)
    gate_ok, reason, _ = dm.fundamental_gate(cand(), fund, (None, why))
    assert gate_ok is None and "보류" in reason and "네이버" in reason, reason


def test_junior_company_warning() -> None:
    """종속회사 유증 공시는 탈락이 아니라 경고 — 본주 공시가 섞이면 탈락(2026-12-08 오탑 수정)."""
    from datetime import date, timedelta
    day = date.today() - timedelta(days=5)

    def mk(title: str):
        return sd.Disclosure(day=day, title=title, submitter="x", url="")

    ok, why = dm.judge_disclosures([mk("유상증자결정(종속회사의 주요경영사항)")], "네이버")
    assert ok is True and "경고" in why and "종속회사" in why, why
    ok2, why2 = dm.judge_disclosures([mk("유상증자결정(제3자배정-전환우선주)")], "네이버")
    assert ok2 is False and "제3자배정" in why2, why2
    mixed, why3 = dm.judge_disclosures(
        [mk("유상증자결정(종속회사의 주요경영사항)"), mk("전환사채권발행결정")], "네이버")
    assert mixed is False and "전환사채" in why3, why3


def test_dart_success_skips_naver() -> None:
    """⑤ DART가 되면 네이버를 부르지 않는다(기존 경로 우선)."""
    with tempfile.TemporaryDirectory() as tmp:
        _disc_lab(tmp)
        with patch.object(dm, "fetch_disclosures", return_value=[
                    dart_row("가짜종목 분기보고서")]) as dart, \
                patch.object(sd, "_naver_disc_json") as naver:
            ok, why = dm._disclosures(cand())
    assert ok is True, why
    assert "DART" in why and "네이버" not in why, why
    assert dart.called and not naver.called, "DART 성공 시 네이버를 부르면 안 됩니다"


# --------------------------------------------------------------------------
# 6) 관문 5 — 수량
# --------------------------------------------------------------------------
def test_sizing_unit() -> None:
    closes = [70000.0 * (1.001 ** i) for i in range(120)]
    row = row_of(closes, [200000.0] * 120)
    capital = 1_000_000
    pos = dm.size_position(row, capital, half=False)
    assert pos.ok, pos.reason
    assert abs(pos.stop - row.ma20 * dm.STOP_LINE_FACTOR) < 1e-6, (pos.stop, row.ma20)
    expected_qty = int((capital * dm.RISK_PCT) // (row.close - pos.stop))
    assert pos.qty == min(expected_qty, int(capital // row.close)), (pos.qty, expected_qty)
    assert abs(pos.risk_amount - pos.qty * (row.close - pos.stop)) < 1e-6
    assert pos.risk_amount <= capital * dm.RISK_PCT + 1e-6, pos.risk_amount

    half = dm.size_position(row, capital, half=True)
    assert half.qty == max(1, pos.qty // 2) or half.qty <= pos.qty

    # 계좌 한도: 손절폭이 아주 좁아도 계좌 금액보다 많이 사지 않는다
    tight = row_of([70000.0 * (1.002 ** i) for i in range(120)], [200000.0] * 120)
    tight.ma20 = tight.close * 0.999
    tight_pos = dm.size_position(tight, capital)
    assert tight_pos.qty * tight_pos.entry <= capital, tight_pos.qty

    # 손절폭이 허용손실보다 크면 수량 0 → 탈락
    wide = row_of([100000.0] * 120, [200000.0] * 120)
    wide.close = wide.ma20 * 1.40      # 20선×0.97 손절까지 30%+
    wide_pos = dm.size_position(wide, capital)
    assert not wide_pos.ok and "수량 0" in wide_pos.reason


# --------------------------------------------------------------------------
# 7~8) 관문 순서·정렬
# --------------------------------------------------------------------------
def test_gate_order_unit() -> None:
    capital = 1_000_000
    market = dm.market_switch(snap(True, True))
    fund = dm.FundData(op_annuals=[("2024", 1.0e8), ("2025", 2.0e8)], market_warning=False)
    TURNED = [None] * 118 + [40.0, 38.0, 39.0]

    below = row_of([100000.0 * (0.995 ** i) for i in range(120)], [3_000_000.0] * 120)
    review = dm.evaluate(below, market, fund, None, capital)
    assert review.failed_gate == 2 and not review.passed and review.status == "fail"

    quiet = passing_row()
    with patch.object(dm, "adx", return_value=TURNED):
        passed = dm.evaluate(quiet, market, fund, (True, "공시 없음"), capital)
    assert passed.passed and passed.status == "pass", [g.reason for g in passed.gates]
    assert passed.position is not None and passed.position.qty >= 1
    assert passed.tech_rank == passed.trigger.tech_rank > 0

    # 관문 3 보류 — 공시를 모르면 기술 조건이 서도 후보가 아니다(탈락도 아니다)
    with patch.object(dm, "adx", return_value=TURNED):
        pending = dm.evaluate(quiet, market, fund, None, capital)
    assert pending.status == "pending" and not pending.passed, pending.first_fail
    assert pending.failed_gate is None, "보류는 탈락 관문을 적지 않는다"
    assert [g.gate for g in pending.pending_gates] == [3]
    assert pending.position is None and "보류" in pending.first_fail
    assert "공시" in pending.pending_reason
    assert "🔶" in dm._gate_rows(pending), "보류 관문은 🔶로 표시되어야 합니다"
    assert "판정 불가(통과로 둠)" not in dm._gate_rows(pending)

    # 기술이 안 섰으면 보류가 아니라 관문 4 탈락으로 적는다(진단용)
    blocked = falling_row("기술미충족")
    with patch.object(dm, "adx", return_value=TURNED):
        tech_fail = dm.evaluate(blocked, market, fund, None, capital)
    assert tech_fail.status == "fail" and tech_fail.failed_gate == 4, tech_fail.first_fail

    # 후보(picks)에서는 보류를 뺐다
    ordered = dm._sort_picks([r for r in (passed, pending) if r.passed])
    assert [r.cand.name for r in ordered] == [quiet.cand.name]


def test_ranking_unit() -> None:
    capital = 1_000_000
    market = dm.market_switch(snap(True, True))
    fund = dm.FundData(op_annuals=[("2024", 1.0e8), ("2025", 2.0e8)])
    closes = [70000.0 * (1.001 ** i) for i in range(120)]

    def review(last_volume: float, name: str) -> dm.Review:
        row = passing_row(name, last_volume=last_volume)
        with patch.object(dm, "adx", return_value=[None] * 118 + [30.0, 29.0, 31.0]):
            return dm.evaluate(row, market, fund, (True, "공시 없음"), capital)

    a, b = review(1_200_000.0, "A"), review(2_400_000.0, "B")
    ordered = dm._sort_picks([a, b])
    assert [r.cand.name for r in ordered] == ["A", "B"], [(r.cand.name, r.tech_rank) for r in ordered]
    assert ordered[0].tech_rank >= ordered[1].tech_rank


# --------------------------------------------------------------------------
# 9) 성적표
# --------------------------------------------------------------------------
def test_forward_return_unit() -> None:
    bars = [Bar(date(2026, 12, 1) + timedelta(days=i), 100.0 + i, 101.0 + i, 99.0 + i, 100.0 + i, 1000.0)
            for i in range(25)]
    day = "2026-12-01"
    for horizon in dm.FORWARD_HORIZONS:
        value = dm.forward_return(bars, day, horizon)
        expected = ((100.0 + horizon) / 100.0 - 1.0) * 100.0
        assert abs(value - expected) < 1e-9, (horizon, value, expected)
    assert dm.forward_return(bars, day, 30) is None, "봉이 모자라면 None(기록 중)"
    assert dm.forward_return(bars, "2027-01-01", 5) is None


def test_scoreboard_unit() -> None:
    dm.clear_cache()
    original = dm.LOG_DIR
    with tempfile.TemporaryDirectory() as tmp:
        dm.LOG_DIR = Path(tmp)
        try:
            day = (date.today() - timedelta(days=40)).isoformat()
            payload = {"date": day, "runs": [{"time": day + " 15:10", "candidates": [
                {"name": "통과주", "code": "000001", "result": "pass", "failed_gate": None},
                {"name": "관문4주", "code": "000002", "result": "fail", "failed_gate": 4},
                {"name": "관문2주", "code": "000003", "result": "fail", "failed_gate": 2},
                {"name": "보류주", "code": "000004", "result": "pending", "failed_gate": None},
            ]}]}
            (Path(tmp) / f"{day}.json").write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")

            # 그날 이후 30거래일 봉 — 모든 종목이 +10% 오른 것으로 가정
            start = date.fromisoformat(day)
            bars = [Bar(start + timedelta(days=i), 100.0, 101.0, 99.0,
                        100.0 * (1.004 ** i), 1000.0) for i in range(0, 35)]
            with patch.object(dm, "_load_bars", return_value=(bars, "")):
                rows = dm.scoreboard(days=[day])
            by_group = {r.group: r for r in rows}
            assert by_group["통과"].total.n == 1, by_group["통과"]
            assert by_group["보류"].total.n == 1, "보류 기록이 '통과' 성적에 섞이면 안 됩니다"
            assert by_group["관문 4 탈락"].total.n == 1 and by_group["관문 2 탈락"].total.n == 1
            assert by_group["통과"].total.win_rate == 100.0
            assert by_group["통과"].total.expectancy is not None
            for horizon in dm.FORWARD_HORIZONS:
                assert horizon in by_group["통과"].horizons
        finally:
            dm.LOG_DIR = original
            dm.clear_cache()


# --------------------------------------------------------------------------
# 10) 기록 JSON
# --------------------------------------------------------------------------
def test_log_roundtrip_unit() -> None:
    dm.clear_cache()
    capital = 1_000_000
    market = dm.market_switch(snap(True, True))
    fund = dm.FundData(op_annuals=[("2024", 1.0e8), ("2025", 2.0e8)], market_warning=False)
    quiet = passing_row("통과종목")
    unknown = passing_row("보류종목")
    failing = row_of([100000.0 * (0.995 ** i) for i in range(120)], [3_000_000.0] * 120, "탈락종목")
    with patch.object(dm, "adx", return_value=[None] * 118 + [40.0, 38.0, 39.0]):
        ok_review = dm.evaluate(quiet, market, fund, (True, "공시 없음"), capital)
        pending_review = dm.evaluate(unknown, market, fund, None, capital)
        fail_review = dm.evaluate(failing, market, fund, None, capital)
    assert pending_review.status == "pending"
    result = dm.Discovery(asof="2026-12-08 02:00", universe=38, skipped=[], screened=18, deepened=18,
                          market=snap(True, True), switch=market,
                          reviews=[ok_review, pending_review, fail_review], picks=[ok_review],
                          funnel={"gate2": 20, "gate3": 0, "gate4": 1, "gate5": 0,
                                  "pending": 1, "pass": 1})

    original = dm.LOG_DIR
    with tempfile.TemporaryDirectory() as tmp:
        dm.LOG_DIR = Path(tmp)
        try:
            path = dm.save_day(result, capital)
            assert path.endswith(".json"), path
            day = dm.now_kst().date().isoformat()
            payload = dm.load_day(day)
            run = payload["runs"][0]
            assert run["funnel"]["gate2"] == 20 and run["capital"] == capital
            assert run["funnel"]["pending"] == 1
            cands = {c["name"]: c for c in run["candidates"]}
            assert cands["통과종목"]["result"] == "pass"
            assert cands["통과종목"]["qty"] >= 1 and cands["통과종목"]["stop"] < cands["통과종목"]["entry"]
            assert cands["보류종목"]["result"] == "pending"
            assert cands["보류종목"]["qty"] is None
            assert "보류" in cands["보류종목"]["pending_reason"]
            assert cands["탈락종목"]["failed_gate"] == 2
            assert "관문 2" in cands["탈락종목"]["failed_reason"]
            dm.save_day(result, capital)
            assert len(dm.load_day(day)["runs"]) == 2
        finally:
            dm.LOG_DIR = original
            dm.clear_cache()


# --------------------------------------------------------------------------
# 11) 실데이터
# --------------------------------------------------------------------------
def test_real_discovery() -> None:
    dm.clear_cache()
    result = dm.discover(capital=1_000_000, save=False)
    assert result.universe == 38, result.universe
    assert result.switch.state in (dm.MARKET_OK, dm.MARKET_HALF, dm.MARKET_HALT, "판정 불가")
    assert result.reviews or result.switch.halted
    assert len(result.picks) <= dm.SHOW_LIMIT
    for review in result.reviews:
        assert review.first_fail
        assert 0 <= review.tech_rank <= 100
    for pick in result.picks:
        assert pick.passed and pick.position and pick.position.qty >= 1
        assert pick.position.stop == round(pick.row.ma20 * dm.STOP_LINE_FACTOR, 10)
    for review in result.reviews:
        if review.status == "pending":
            assert not review.passed and review.pending_reason
    counts = sum(result.funnel.get(k, 0) for k in ("gate3", "gate4", "gate5", "pending", "pass"))
    assert counts == len(result.reviews), (counts, len(result.reviews))
    print("      switch", result.switch.state, "| 1차 통과", result.screened,
          "| funnel", result.funnel)
    for review in result.reviews:
        if review.status == "pending":
            print("      보류", review.cand.name, "-", review.pending_reason[:80])
    for review in result.picks:
        print("      ", review.cand.name, review.position.qty, "주",
              f"진입 {review.position.entry:,.0f} 손절 {review.position.stop:,.0f}")


def test_real_direct() -> None:
    dm.clear_cache()
    result = dm.discover(capital=1_000_000, save=False)
    for query in ("삼성전자", "KODEX 200"):
        review = dm.review_one(query, result, 1_000_000)
        assert review.gates and review.first_fail
        if review.status == "pending":
            assert review.pending_reason, "보류면 무엇이 미확인인지 한 줄이 있어야 합니다"
        print(f"      {query}: {review.row.close:,.0f} → {review.first_fail[:70]}")


def main() -> int:
    print("🏢 6부서 회의(관문형) 점검")
    check("ADX(14) 단위", test_adx_unit)
    check("관문 1 마켓 스위치(정상·절반·중단)", test_market_switch_unit)
    check("관문 2 스크리닝(100억·20선·+30% 급등)", test_screen_filter_unit)
    check("관문 4 기술(KODEX 3조건·참고 D안)", test_trigger_unit)
    check("관문 3 펀더멘털 배제(보류 포함)", test_fund_gate_unit)
    check("공시 ① 네이버 유증 → 탈락", test_naver_rights_issue_drop)
    check("공시 ② 네이버 CB → 탈락", test_naver_cb_drop)
    check("공시 ③ 네이버 깨끗 → 통과·하루 캐시", test_naver_clean_pass_and_day_cache)
    check("공시 ④ 둘 다 실패 → 보류", test_naver_failure_pending)
    check("공시 ⑤ DART 성공 시 네이버 미호출", test_dart_success_skips_naver)
    check("공시 ⑥ 종속회사 유증 → 경고(통과)", test_junior_company_warning)
    check("관문 5 수량(20선×0.97·1%·절반·한도)", test_sizing_unit)
    check("관문 순서·기록", test_gate_order_unit)
    check("정렬은 기술 순위 하나로", test_ranking_unit)
    check("성적표 수익률(1·3·5·10·20거래일)", test_forward_return_unit)
    check("성적표 관문별 묶기", test_scoreboard_unit)
    check("기록 JSON 저장·재읽기", test_log_roundtrip_unit)
    check("실데이터 발굴 1회", test_real_discovery)
    check("실데이터 직접 검색(삼성전자·KODEX 200)", test_real_direct)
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
