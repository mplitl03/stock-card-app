"""Streamlit AppTest 점검 — 여섯 탭이 예외 없이 동작하는지 확인한다.

실행:  python tests/check_app.py

확인 항목
  1) 앱 첫 로드: 예외 없음, 여섯 탭(카드·추세 차트·검색기·마이크로 선물·시장 지도·6부서 회의),
     다른 탭은 자동 조회 없음(6부서 회의만 오늘의 발굴을 자동 계산)
  2) 종목 결론 카드 탭: 종목 입력 -> 카드 PNG + 다운로드 버튼 생성
  3) 눌림목 반등 검색기 탭: 풀 선택 -> 검색 -> 결과 목록(⭐·3/3·2/3) 렌더링
  4) 결과의 '📊 상세 분석' 버튼 -> 그 카드 아래에 1번 탭과 같은 전체 분석 펼치기
  5) 보조 필터(거래량 동반·200일선 위) 체크 시 목록이 걸러지는지
  6) 주요 지수·선물 풀 실제 검색 + ES=F/NQ=F 카드 PNG 생성
  7) futures_pair 실제 계산: 명목가치·계약 비율·스프레드·RSI·차트 PNG 검증
  8) 마이크로 선물 양방향 탭: 계산 버튼 -> 차트 2장 + 비율·판정 렌더링, 계약 입력기 동작
  9) 마이크로 선물 별칭(MNQ=F·마이크로나스닥) 해석 + 그 별칭으로 카드 생성
 10) 네 풀(국내·미국·ETF·지수·선물) 실제 조회: 오류 0종목
 11) 신규 데이터(⑧ 수급·⑨ 흑자) 조회 + ETF·지수는 N/A 처리
 12) ⭐ 핵심 조건 모두 충족: 실제 검색 결과 검증 + 0개일 때 안내 문구
 13) ⭐ 섹션 레이아웃(가짜 데이터): 3/3 목록보다 위, 중복 없음, 상세 분석 버튼
 14) 핵심 조건 판정 기준 일관성(실제 결과 전수)
 15) 실시간 차트 위젯: 트레이딩뷰 Advanced Chart 임베드 설정 + 심볼 전환 + 범례·거래량(hide_legend·hide_volume) 숨김
 16) 시장 지도 모듈: 미국·한국 지수/섹터/대표주 수집, 히트맵·RS 지도 생성(좌표·색 범위·호버)
 17) 시장 지도 탭: 그리기 버튼 -> 지수 스트립·히트맵·RS 지도·주도 섹터 카드 렌더링, 기준 전환
 18) 시장 지도 분류: 모든 섹터가 네 사분면 중 하나에만 속하고 라벨이 맞는지
19) 📊 수급: 최근 30거래일 외국인·기관 순매수 조회, 합계·누적 일관성, 차트(막대2+선2)·축 범위
20) 📑 실적: 네이버 금융 분기 5·연간 3, 이익률 계산 일치, 표 HTML, 3단 차트
21) 📑 공시: DART 공개 검색(키 없이) 목록·원문 링크·최신순·반복 공시 접기·우선주·ETF 구분
22) Open DART 키를 넣었는데 틀리면 공개 검색·네이버 금융으로 대체되는지
23) 탭 1: 종목 헤더·알약 메뉴 5개·수급 차트·배지·공시 링크·실적 표·키 입력칸(가림) 렌더링
24) 미국 종목은 Yahoo 분기 실적, 지수는 국내 전용 안내 한 줄
25) 🏢 종목 종합 모듈: NVDA(미국)·005930(한국) 점수 0~100·4개 항목·과거/업종 위치·목표주가 밴드·차트
26) 🏢 탭 1: 개요·밸류에이션·목표주가·수급·실적 다섯 보기 전환 렌더링
27) 🏢 미국 종목(NVDA) 헤더·점수·기관 보유·목표주가 밴드 + 지수는 종목 종합 제외 안내
28) 🏢 국내 연간 실적 금액 단위: 네이버 /finance/annual의 억원을 원으로 환산해
    매출·영업이익·순이익이 '0억원'이 아니라 실제 금액으로 표시되는지(삼성전자·현대차)
28) 2번 탭 상세 분석: 카드의 📊 상세 분석을 누르면 1번 탭과 같은 헤더·52주 게이지·결론 카드·
    뉴스·5개 보기가 그 자리에 펼쳐지고, 보기를 바꿔도 선택 종목이 풀리지 않는다
29) 2번 탭 상세 분석 버튼: ⭐·3/3·2/3 모든 카드에 붙는지(가짜 데이터)
30) 탭 1과 2번 탭 상세가 동시에 떠도 위젯 키(cd_*·scr_*)가 부딪히지 않는지
31) 🔄 새로고침 버튼: 상단 1개 + 여섯 탭 아래 각 1개, 기준 시각 배지(HH:MM:SS KST)
32) 🕒 KST 시각 표기·🧹 캐시 비우기 단위 테스트(refresh_util)
33) 🔄 새로고침을 누르면 세션에 남은 검색·지도 결과를 버리고 새로 계산하는지
34) 🔄 새로고침 소스 가드: st.cache_data.clear() + st.rerun(), 세 탭 모두 토큰 검사
35) 🇰🇷 국내 지수(^KS11·^KQ11·^KS200)는 네이버 금융 우선 · 실패·봉 부족 시 Yahoo 되돌림
36) 🕒 카드 기준 시각은 KST HH:MM, app.py에 서버(UTC) datetime.now() 금지
37) ⚖️ 차트 위 괴리율·RSI 배지 단위: 세 페어(NQ/YM·ES/YM·ES/NQ) 값이 futures_pair 스냅샷과 같은지
38) ⚖️ 배지 화면: 탭을 열자마자 표시 + 심볼에 맞는 페어 강조(NQ↔YM·ES↔YM·ES↔NQ) + 다우 단독 + 차트 바로 위
39) ⚖️ 배지 예외 처리: 시세 조회 실패에도 차트·탭 본문 유지 + 재시도 쿨다운
40) ⚖️ 실시간 차트 옆 작은 🔄: 제목 줄 배치 · 누르면 배지 캐시·위젯 다시 로드 · 계산 결과 유지
41) ⚖️ 차트 새로고침 소스 가드(캐시 비우기·rerun·위젯 다시 로드·작은 버튼 CSS)
41-1) ⚖️ 차트 위 배지 1분 자동 갱신: 배지 함수가 fragment(run_every) · 배지 캐시 < 갱신 주기 ·
    시세는 짧은 창(PAIR_BADGE_CACHE_SECONDS)만 믿음 · 안내 문구 '1분마다 자동 갱신'
41-2) ⚖️ 배지 시세 신선도 창(단위): 창 안 재사용 / 창 밖 새 조회
42) 📈 추세 차트 지표 단위: SMA·EMA·볼린저(20,2)·MACD(12,26,9)·일목 전환/기준선, 일봉→주봉 묶기
43) 📈 심플 차트 그림: 기본 캔들+20선+볼린저+MACD+RSI(14) 세 칸(580px·주봉 52봉/일봉 90봉),
    상세 선을 켜면 예전 알상무 세팅 + RSI, 후행스팬·구름대 없음
43-1) 📈 RSI(14)·시그널(SMA14)·교차 화살표: Wilder 평활·골든(▲)/데드(▼) 봉 판정·교차 문구
43-2) 📈 15분봉: KST datetime·96봉·카테고리 축·RSI 화살표 마커·미국 3대 지수는 선물(ES=F·NQ=F·YM=F)
44) 📈 추세 차트 탭: 그리기·주봉↔일봉↔15분봉·지수 알약(6개)·종목 검색·상세 선·새로고침 초기화
45) 📈 추세 차트 실데이터: 코스피·삼성전자·나스닥100 일봉 → 주봉 변환·지표 순서(하단≤중심≤상단)
45-1) 📈 추세 차트 실데이터 15분봉: 코스피·S&P500(ES=F) 최근 봉·판정·RSI·차트
46) 📈 롱/숏 판정: 4기준(20선·60선·일목·MACD) 점수·임계값(3↔1)·주봉/일봉 대조·밴드 위치·행동 한 줄
46-1) 📈 추세 강도: 4/4 강한 롱(🔥)·3/4 롱·2/4 중립·1/4 숏·0/4 강한 숏(❄️), 제목·칩·미터·위젯 배지 색
47) 📈 롱/숏 스캔: 주요 지수 6개만(개별 종목 제외) 주봉·일봉 판정 + 표 렌더링
48) 🧩 4분할(?view=quad): 탭 없이 네 칸(왼쪽 위·아래 선택 · 추세 차트 · 시장 지도),
    기존 탭 렌더 함수를 compact로 재사용(복제 없음), 1분 자동 갱신은 칸별 fragment
49) 🏢 6부서 회의: 기본이 발굴 화면(상위 5개 자동)·더 보기·국내 슬롯 1 안내·봇 조건 한 줄·
    직접 검색 두 번째 경로·면책 문구, 6부서 카드와 운용부 근거 3줄 렌더링
50) 🎨 한국식 등락색(상승 빨강 #FF4D4D · 하락 파랑 #4DA3FF) 단일화 — 옛 민트·마젠타 잔여 0,
    경고·진입 금지 주황(#FFB020) 분리, 트레이딩뷰 색 안내 1줄, 히트맵 파랑↔빨강
"""

from __future__ import annotations

import ast
import re
import sys
import traceback
from datetime import date, datetime, timedelta, timezone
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

import company_dashboard as cd  # noqa: E402

APP = str(ROOT / "app.py")
TAB_LABELS = [
    "📊 종목 분석", "📈 추세 차트", "🎯 눌림목 반등 검색기", "⚖️ 마이크로 선물 양방향", "🗺️ 시장 지도",
    "🏢 6부서 회의",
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
    _guard_markdown(at)


# --------------------------------------------------------------------------
# 🧱 HTML 들여쓰기 가드 — Markdown 코드 블록(<pre><code>) 노출 방지
#   Markdown은 줄 앞 공백이 4칸 이상인 줄을 코드 블록으로 읽는다. 그래서
#   st.markdown(unsafe_allow_html=True)에 그런 줄이 섞이면 <div class=...>
#   태그가 글자 그대로 화면에 찍힌다(2026-11-29 cd-range 블록 사고).
# --------------------------------------------------------------------------
def _code_block_lines(text: str) -> list[str]:
    """줄 앞 공백 4칸 이상인 줄(= 코드 블록 유발 패턴) 목록."""
    return [line for line in str(text or "").split("\n")
            if len(line) - len(line.lstrip(" \t")) >= 4]


def _no_code_block(text: str, where: str) -> None:
    bad = _code_block_lines(text)
    if bad:
        sample = " | ".join(line.strip()[:70] for line in bad[:3])
        raise AssertionError(
            f"{where}: 줄 앞 4칸 이상 들여쓰기 {len(bad)}줄 → Markdown 코드 블록으로 노출됩니다 ({sample})"
        )


def _guard_markdown(at: AppTest) -> None:
    """화면에 그려진 모든 마크다운(HTML 포함) 본문을 검사한다."""
    for i, element in enumerate(at.markdown):
        _no_code_block(element.value, f"마크다운 #{i}")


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
    assert labels[:6] == TAB_LABELS, f"탭 구성이 다릅니다: {labels[:6]}"
    assert "dm_state" in at.session_state, "6부서 회의 탭이 오늘의 발굴을 자동 계산하지 않았습니다"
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
    """검색 결과 한 줄의 '📊 상세 분석' 버튼 key 앞부분."""
    if row.core_ok:
        return "core"
    if row.passed >= 3:
        return "full"
    return "two" if row.passed == 2 else "one"


def test_card_from_screener() -> None:
    """검색 결과 버튼 → 그 종목 카드 PNG(이제 1번 탭과 같은 전체 분석 패널)."""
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


def test_kr_annual_money_units() -> None:
    """국내 연간 실적 금액이 원 단위로 파싱되는지 — '0억원' 회귀 방지.

    네이버 /finance/annual의 매출액·영업이익·당기순이익은 **억원** 단위다.
    이걸 원으로 착각해 fmt_money()가 1e8을 또 나누면 0억원이 된다
    (2026-11-29 현대차 화면: 2025년 매출 1,862,545억원 -> 0억원).
    """
    cases = (("005930", "삼성전자", 1e14), ("005380", "현대차", 1e13))
    for code, name, floor in cases:
        points = [p for p in cd.naver_annual_points(code) if not p.consensus]
        assert len(points) >= 3, f"{code} 연간 실적 {len(points)}개"
        latest = points[-1]
        assert latest.revenue is not None and latest.revenue > floor, \
            f"{code} 연간 매출 {latest.revenue} (원 단위가 아닙니다)"
        assert latest.op_profit is not None and latest.op_profit > 0, \
            f"{code} 연간 영업이익 {latest.op_profit}"
        assert latest.net_income is not None and latest.net_income > 0, \
            f"{code} 연간 순이익 {latest.net_income}"
        # EPS·BPS·DPS는 원 단위 그대로 — 억원 환산을 곱하면 안 된다
        assert latest.eps and 100 < latest.eps < 1_000_000, f"{code} EPS {latest.eps}"

        snap = cd.build_kr_snapshot(code, name)
        cards = cd.earnings_cards_html(snap)
        table = cd.year_table_html(snap)
        assert cards and table, f"{code} 실적 카드·연간 표가 비었습니다"
        assert ">0억원<" not in cards, f"{code} 실적 카드에 0억원: {cards[:300]}"
        assert ">0억원<" not in table, f"{code} 연간 표에 0억원 칸이 있습니다"
        assert cd.fmt_money(latest.revenue, "KRW") != "0억원"
        assert cd.fmt_money(latest.op_profit, "KRW") != "0억원"
        print(f"     · {name} {latest.label}: 매출 {cd.fmt_money(latest.revenue, 'KRW')} · "
              f"영업이익 {cd.fmt_money(latest.op_profit, 'KRW')}")


def test_screener_detail_same_as_card_tab() -> None:
    """2번 탭 상세 분석: 1번 탭과 같은 헤더·52주 게이지·결론 카드·5개 보기가 펼쳐진다."""
    at = AppTest.from_file(APP, default_timeout=300)
    at.run()
    at.selectbox(key="screen_pool").set_value("kr").run()
    at.button(key="screen_search").click().run()
    _no_exception(at)

    results = at.session_state["screen_state"]["results"]
    pick = max((r for r in results if r.ok), key=lambda r: (r.passed, r.quality))
    key = f"{_pick_prefix(pick)}_kr_{pick.code}"
    assert "상세 분석" in str(at.button(key=key).label), \
        f"결과 카드 버튼 라벨이 '{at.button(key=key).label}'입니다"
    at.button(key=key).click().run()
    _no_exception(at)
    assert at.session_state["scr_card_query"] == pick.code

    body = _body(at)
    # 1) 종목 헤더 + 52주 범위 게이지 = 1번 탭과 같은 company_dashboard 조각
    assert 'class="cd-head"' in body and 'class="cd-range"' in body, "종목 헤더·52주 게이지 없음"
    assert "52주" in body and pick.name in body
    # 2) 결론 카드 PNG + 다운로드
    assert len(at.image) == 1, f"상세 분석 카드 이미지 {len(at.image)}장"
    assert [str(d.label) for d in at.download_button] == ["PNG 다운로드"]
    # 3) 참고 뉴스 목록
    labels = [str(getattr(e.proto, "label", "")) for e in at.get("expander")]
    assert any("참고한 최근 주요 뉴스" in label for label in labels), labels
    # 4) 알약형 세부 보기 5개 — 1번 탭과 같은 목록
    assert list(at.radio(key="scr_view").options) == cd.VIEWS, "알약 메뉴가 1번 탭과 다릅니다"
    assert at.radio(key="scr_view").value == cd.VIEWS[0]

    # 5) 보기를 바꿔도 패널과 선택 종목이 그대로 남는다(session_state 키 관리)
    at.radio(key="scr_view").set_value(cd.VIEWS[3]).run()   # 📊 수급·공시
    _no_exception(at)
    assert at.session_state["scr_card_query"] == pick.code, "보기를 바꾸자 선택 종목이 풀렸습니다"
    body = _body(at)
    assert 'class="cd-head"' in body and "scr-detail-head" in body, "보기를 바꾸자 패널이 사라졌습니다"
    assert body.count('class="sd-badge"') == 4, "수급 배지가 그려지지 않았습니다"
    assert at.text_input(key="scr_dart_key") is not None, "2번 탭 DART 키 칸이 없습니다"
    assert len(at.get("plotly_chart")) == 1, "수급 차트가 없습니다"

    at.radio(key="scr_view").set_value(cd.VIEWS[4]).run()   # 📑 실적
    _no_exception(at)
    body = _body(at)
    assert "sd-table" in body and "단위 억원" in body, "실적 표가 없습니다"
    assert "scr-detail-head" in body

    # 6) 버튼을 다시 누르면 접히고 목록이 그대로 돌아온다
    at.button(key=key).click().run()
    _no_exception(at)
    assert "scr_card_query" not in at.session_state, "접었는데 선택 종목이 남았습니다"
    body = _body(at)
    assert "scr-detail-head" not in body and "cd-head" not in body, "패널이 접히지 않았습니다"
    assert len(at.image) == 0
    shown = len([r for r in results if r.ok and r.passed >= 2])
    assert body.count('class="scr-name"') == shown, "목록이 원래대로 돌아오지 않았습니다"


def test_screener_detail_buttons_every_row() -> None:
    """⭐·3/3·2/3 모든 카드에 📊 상세 분석 버튼이 붙는지(가짜 데이터)."""
    core = _make_result("가짜코어", "900001", 3)
    plain = _make_result("가짜삼삼", "900002", 3, risk_reward=0.8)
    two = _make_result("가짜이삼", "900003", 2, volume_ratio=0.5)
    at = _run_with_results([core, plain, two])

    prefixes = ("core_kr_", "full_kr_", "two_kr_")
    btns = [b for b in at.button if b.key and b.key.startswith(prefixes)]
    assert len(btns) == 3, f"상세 분석 버튼 {len(btns)}개 (카드 3장)"
    for btn in btns:
        assert "상세 분석" in str(btn.label), f"{btn.key} 라벨 '{btn.label}'"
    assert _body(at).count('class="scr-name"') == 3
    # 2026-12-06 첫 화면 대시보드 개편 — 긴 안내는 탭 첫머리 한 줄 요약 + ℹ️ 사용법(expander)으로
    # 옮겼다. 기능(카드마다 상세 분석 버튼)은 그대로이고 설명 문구도 본문에 남아 있는지 본다.
    assert "상세 분석" in _body(at), "탭 2 안내 문구에 상세 분석 설명이 없습니다"


def test_detail_panel_key_isolation() -> None:
    """1번 탭(삼성전자)과 2번 탭 상세 분석이 동시에 떠도 위젯 키가 부딪히지 않는다."""
    at = AppTest.from_file(APP, default_timeout=300)
    at.run()
    at.text_input(key="query").set_value("삼성전자").run()
    at.selectbox(key="screen_pool").set_value("kr").run()
    at.button(key="screen_search").click().run()
    _no_exception(at)

    results = at.session_state["screen_state"]["results"]
    pick = max((r for r in results if r.ok and r.code != "005930"),
               key=lambda r: (r.passed, r.quality))
    at.button(key=f"{_pick_prefix(pick)}_kr_{pick.code}").click().run()
    _no_exception(at)

    body = _body(at)
    assert body.count('class="cd-head"') == 2, "두 화면의 종목 헤더가 모두 그려져야 합니다"
    assert len(at.image) == 2 and len(at.download_button) == 2
    assert at.radio(key="cd_view") is not None and at.radio(key="scr_view") is not None

    # 같은 보기(📊 수급·공시)를 두 화면에서 함께 열어도 키가 겹치지 않는다
    at.radio(key="cd_view").set_value("📊 수급·공시").run()
    at.radio(key="scr_view").set_value("📊 수급·공시").run()
    _no_exception(at)
    assert at.text_input(key="cd_dart_key") is not None, "1번 탭 DART 키 칸이 사라졌습니다"
    assert at.text_input(key="scr_dart_key") is not None, "2번 탭 DART 키 칸이 없습니다"
    assert len(at.get("plotly_chart")) == 2, "수급 차트가 화면마다 하나씩이어야 합니다"
    assert _body(at).count('class="sd-badge"') == 8, "수급 배지가 화면마다 넷이어야 합니다"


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
    """가짜 데이터로 ⭐ 섹션 위치·중복 제거·상세 분석 버튼을 확인한다."""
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

    assert at.button(key="core_kr_900001") is not None, "⭐ 행의 상세 분석 버튼 없음"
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

    # 목록에 실제로 그려지는 줄(⭐·3/3·2/3)만 버튼이 있다. 그날 2/3이 하나도 없으면
    # 앱은 1/3·0/3을 생략하므로 그 사실을 확인하고 끝낸다(지수 풀은 흔히 그렇다).
    candidates = [r for r in results if r.ok and r.passed >= 2 and r.code in ("ES=F", "NQ=F")]
    rendered = [r for r in results if r.ok and (r.core_ok or r.passed >= 2)]
    if not rendered:
        body = " ".join(str(m.value) for m in at.markdown)
        assert "생략했습니다" in body or "2/3" in body, "2/3·3/3이 없는데 안내도 없습니다"
        return
    pick = candidates[0] if candidates else rendered[0]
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
    assert [p.base for p in snap.pairs] == ["MNQ", "MES", "MES"], [p.base for p in snap.pairs]
    assert [p.quote for p in snap.pairs] == ["MYM", "MYM", "MNQ"], [p.quote for p in snap.pairs]
    assert [p.spread_label for p in snap.pairs] == ["NQ/YM", "ES/YM", "ES/NQ"]

    for pair in snap.pairs:
        assert pair.chart_png.startswith(b"\x89PNG"), f"{pair.title} 차트가 PNG가 아닙니다"
        assert len(pair.chart_png) > 20_000, f"{pair.title} 차트가 너무 작습니다"
        assert 0 <= pair.spread_rsi <= 100, f"{pair.title} RSI {pair.spread_rsi}"
        assert pair.verdict_key in {"low", "high", "neutral"}, pair.verdict_key
        assert pair.verdict_title and pair.verdict_action and pair.verdict_note
        assert pair.spread_points >= 40, f"{pair.title} 스프레드 {pair.spread_points}일"
        assert pair.spread_min <= pair.spread_now <= pair.spread_max

        for name, plan in (("money", pair.money), ("vol", pair.vol), ("atr", pair.atr)):
            assert plan.base_n in (1, 2, 3), f"{name} 기준 계약 {plan.base_n}"
            assert 1 <= plan.quote_n <= 8, f"{name} 상대 계약 {plan.quote_n}"
            # 고른 1:N·2:N 중 가장 가까운지 (더 가까운 조합이 없어야 한다)
            best = min(
                abs((p * plan.base_exp - q * plan.quote_exp) / (p * plan.base_exp))
                for p in (1, 2, 3) for q in range(1, 9)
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
        if pair.spread_label == "ES/NQ":
            # 판정 문구에 다우(다른 페어의 상대 지수)가 섞이면 안 된다
            assert "다우" not in pair.verdict_title + pair.verdict_action, \
                f"ES/NQ 판정 문구에 다우가 남았습니다: {pair.verdict_action}"
            # 1계약 값이 0.68배 차이라 1:N·2:N으로는 못 맞춘다 -> 기준 3계약까지 본다
            assert pair.money.base_n in (2, 3), pair.money.ratio_text
            assert abs(pair.money.mismatch_pct) < 5, pair.money.mismatch_pct
        print(f"     · {pair.title}: {pair.money.ratio_text} / {pair.vol.ratio_text} / "
              f"{pair.atr.ratio_text} · 괴리 {pair.spread_dev_pct:+.2f}% · "
              f"RSI {pair.spread_rsi:.1f} · {pair.verdict_title}")


def test_pair_verdict_labels_unit() -> None:
    """페어 판정 문구: 기준/상대 지수 이름을 그대로 써야 한다(다우 하드코딩 회귀 방지)."""
    from futures_pair import _verdict

    cases = ((1.5, 70.0, "high"), (-1.5, 30.0, "low"))
    for dev, rsi, expected in cases:
        key, title, action, note = _verdict("S&P", "나스닥", dev, rsi)
        assert key == expected, (dev, rsi, key)
        text = title + action + note
        assert "다우" not in text, text
        assert "S&P" in title and "나스닥" in action, text
    # 기존 두 페어 문구도 그대로 기준/상대를 쓴다
    for base, quote in (("나스닥", "다우"), ("S&P", "다우")):
        _, title, action, _ = _verdict(base, quote, -1.5, 30.0)
        assert base in title and quote in action, (title, action)
        assert "롱(" + base + ")" in action, action
        _, _, action, _ = _verdict(base, quote, 1.5, 70.0)
        assert "롱(" + quote + ")" in action, action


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
        '"backgroundColor": "#0A0C0B"',
        '"locale": "kr"',
        '"timezone": "Asia/Seoul"',
        '"interval": "15"',
        '"withdateranges": true',
        '"allow_symbol_change": true',
        '"hide_top_toolbar": false',
        '"hide_legend": true',
        '"hide_volume": true',
        '"MASimple@tv-basicstudies"',
        '"length": 20',
        '"length": 60',
        # RSI는 개체형 "STD;RSI"만 노란 시그널선까지 그린다(2026-12-03 위젯 실측)
        '"id": "STD;RSI"',
    )
    for token in required:
        assert token in doc, f"위젯 설정에 {token} 이(가) 없습니다"

    # 왼쪽 그리기 도구(십자선·추세선·T·자 등)는 4번 탭에서도 항상 접는다(2026-12-05)
    assert '"hide_side_toolbar": true' in doc, "4번 탭 왼쪽 그리기 도구가 다시 펼쳐졌습니다"

    # 2026-12-03 사용자 선택: 차트 선은 20·60 이평선 두 개만 — VWAP은 빼 둔다
    assert '"VWAP@tv-basicstudies"' not in doc, "VWAP 지표가 아직 붙어 있습니다"

    # RSI@tv-basicstudies(구 기본 지표)는 보라 RSI 한 줄만 그린다 → 시그널선이 사라진다
    assert '"RSI@tv-basicstudies"' not in doc, \
        "시그널선이 없는 구 RSI 지표가 남아 있습니다"
    # 문자열 id("STD;SMA")는 기간을 못 실어 9이평선에 고정되고, 문자열을 하나라도 섞으면
    # 그 뒤 지표가 통째로 빠진다(2026-12-03 실측)
    assert '"STD;SMA"' not in doc, "기간을 실을 수 없는 문자열 이평선 id가 남아 있습니다"
    assert '"MASimple@tv-basicstudies"' in doc, "이평선이 개체형으로 실리지 않았습니다"
    # 지표 배열에 맨 문자열이 섞이면 위젯이 뒤 지표를 버린다
    assert '"studies": ["' not in doc and '", "STD;RSI"' not in doc, \
        "지표 배열에 맨 문자열이 섞이면 뒤 지표가 사라집니다"
    # studies_overrides 는 이 무료 위젯에서 지표를 통째로 지워 버린다
    assert "studies_overrides" not in doc, \
        "studies_overrides가 들어가면 차트 지표가 모두 사라집니다"
    # 20·60 이평선이 각각 한 번씩, 같은 개체형으로 실렸는지
    assert doc.count('"id": "MASimple@tv-basicstudies"') == 2, "이평선이 20·60 두 개가 아닙니다"

    # iframe 높이·스크롤 설정(있으면 확인)
    for el in at.get("iframe"):
        if getattr(el.proto, "srcdoc", None):
            assert el.proto.scrolling is False, "차트 iframe 스크롤이 켜져 있습니다"

    # 안내 1줄
    body = " ".join(str(m.value) for m in at.markdown)
    for token in ("실시간 CFD 참고 차트", "20·60 이평선", "노란 시그널선",
                  "MA 20", "MA 60", "MA 20 · MA 60 · RSI",
                  "US100/US30", "US500/US30", "US500/US100"):
        assert token in body, f"차트 안내 문구에 '{token}' 없음"
    assert "VWAP" not in body, "빼기로 한 VWAP이 안내 문구에 남아 있습니다"

    # 🏷️ 버튼 — 누르면 범례(지표 이름·값)가 켜지고 다시 누르면 꺼진다
    assert '"hide_legend": true' in doc, "기본값은 범례 숨김이어야 합니다"
    at.button(key="fp_chart_legend_btn").click().run()
    _no_exception(at)
    doc = _iframe_docs(at)[0]
    assert '"hide_legend": false' in doc, "🏷️를 눌렀는데 범례가 켜지지 않았습니다"
    at.button(key="fp_chart_legend_btn").click().run()
    _no_exception(at)
    doc = _iframe_docs(at)[0]
    assert '"hide_legend": true' in doc, "🏷️를 다시 눌렀는데 범례가 꺼지지 않았습니다"

    # 셀렉트박스로 심볼을 바꾸면 위젯 설정이 바뀐다
    at.selectbox(key="fp_chart_symbol").set_value("S&P500 ↔ 다우 (MES)").run()
    _no_exception(at)
    doc = _iframe_docs(at)[0]
    assert '"symbol": "CAPITALCOM:US500"' in doc, "S&P500 심볼로 바뀌지 않았습니다"
    assert '"symbol": "CAPITALCOM:US30"' in doc, "다우 비교선이 없습니다"
    assert '"hide_legend": true' in doc, "심볼 전환 후 범례 숨김이 빠졌습니다"
    assert '"hide_volume": true' in doc, "심볼 전환 후 거래량 숨김이 빠졌습니다"

    at.selectbox(key="fp_chart_symbol").set_value("S&P500 ↔ 나스닥100 (ES/NQ)").run()
    _no_exception(at)
    doc = _iframe_docs(at)[0]
    assert '"symbol": "CAPITALCOM:US500"' in doc, "ES/NQ 차트 심볼이 없습니다"
    assert '"compareSymbols": [{"symbol": "CAPITALCOM:US100", "position": "SameScale"}]' in doc, \
        "나스닥100 비교선이 없습니다"
    assert '"hide_legend": true' in doc and '"hide_volume": true' in doc

    at.selectbox(key="fp_chart_symbol").set_value("비율 SPX500/NAS100 (일봉)").run()
    _no_exception(at)
    doc = _iframe_docs(at)[0]
    assert '"symbol": "CAPITALCOM:US500/CAPITALCOM:US100"' in doc, "ES/NQ 비율 심볼이 없습니다"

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



BADGE_ON = re.compile(r'<span class="g (low|high|neutral) on"><span class="t">([A-Z]+/[A-Z]+) 일봉</span>')
BADGE_ANY = re.compile(r'<span class="g (?:low|high|neutral) (?:on|off)"><span class="t">([A-Z]+/[A-Z]+) 일봉</span><span>괴리 <b>([+-]\d+\.\d{2})%</b></span><span>RSI <b>(\d+\.\d)</b></span><span class="st">(눌림|과열|중립)</span></span>')


def test_pair_badge_module() -> None:
    """futures_pair.compute_pair_badges — 세 페어 요약이 스냅샷 계산과 같은지(선물 모드)."""
    from futures_pair import (BADGE_STATES, SOURCE_MODE_FUTURES, compute_pair_badges,
                              compute_pair_snapshot)

    # 스냅샷은 선물(ES=F·NQ=F·YM=F)로 계산하므로 배지도 같은 시세로 맞춰 비교한다.
    badges = compute_pair_badges(source=SOURCE_MODE_FUTURES)
    assert badges.source_mode == SOURCE_MODE_FUTURES, badges.source_mode
    assert not badges.is_realtime_spot
    assert set(badges.badges) == {"NQ/YM", "ES/YM", "ES/NQ"}, sorted(badges.badges)
    assert badges.source == "Yahoo Finance"
    snap = compute_pair_snapshot()
    for base, badge in badges.badges.items():
        pair = next(p for p in snap.pairs if p.spread_label == badge.label)
        assert badge.label == pair.spread_label, f"{base}: {badge.label} != {pair.spread_label}"
        assert abs(badge.dev_pct - pair.spread_dev_pct) < 1e-9, f"{base} 괴리율 불일치"
        assert abs(badge.rsi - pair.spread_rsi) < 1e-9, f"{base} RSI 불일치"
        assert badge.key == pair.verdict_key, f"{base} 판정 불일치"
        assert badge.state == BADGE_STATES[badge.key], f"{base} 상태 문구 {badge.state}"
        assert badge.points >= 60, f"{base} 공통 거래일 {badge.points}"
        assert badge.asof == badges.asof
        print(f"     · {badge.label} 괴리 {badge.dev_pct:+.2f}% · RSI {badge.rsi:.1f} "
              f"· {badge.state} (기준일 {badge.asof})")


def _gap_badge(at: AppTest) -> str:
    """화면에 그려진 차트 위 배지 마크다운."""
    for markdown in at.markdown:
        text = str(markdown.value)
        if 'class="fp-gap"' in text:
            return text
    raise AssertionError("차트 위 괴리율·RSI 배지가 화면에 없습니다")


def test_live_chart_gap_badge() -> None:
    """⚖️ 차트 위 배지: 탭을 열자마자 표시 + 심볼에 맞는 페어 강조."""
    at = AppTest.from_file(APP, default_timeout=240)
    at.run()
    _no_exception(at)

    # 차트·탭 본문은 그대로이고 배지는 버튼을 누르지 않아도 이미 떠 있다
    assert len(_iframe_docs(at)) == 1, "실시간 차트 위젯이 사라졌습니다"
    assert at.button(key="fp_load") is not None, "계산 버튼이 사라졌습니다"
    assert "fp_state" not in at.session_state, "배지 때문에 페어 전체 계산이 자동 실행됐습니다"

    badge = _gap_badge(at)
    labels = BADGE_ANY.findall(badge)
    assert len(labels) == 3, f"배지 {len(labels)}개(기대 3개): {badge[:260]}"
    assert {lab[0] for lab in labels} == {"NQ/YM", "ES/YM", "ES/NQ"}, labels
    on = BADGE_ON.findall(badge)
    assert len(on) == 1 and on[0][1] == "NQ/YM", f"기본 심볼(나스닥100) 강조가 {on}"

    # 차트 바로 위에 붙어 있는지(소스 순서: 배지 -> 위젯)
    src = (ROOT / "app.py").read_text()
    body = src.split("def _embed_live_chart(", 1)[1].split("\ndef ", 1)[0]
    assert body.index("_render_gap_badge(") < body.index("_embed_html("), \
        "배지가 차트 위젯보다 아래에 그려집니다"

    # S&P500 차트로 바꾸면 ES/YM 이 맨 앞·강조
    at.selectbox(key="fp_chart_symbol").set_value("S&P500 ↔ 다우 (MES)").run()
    _no_exception(at)
    badge = _gap_badge(at)
    on = BADGE_ON.findall(badge)
    assert len(on) == 1 and on[0][1] == "ES/YM", f"S&P500 심볼 강조가 {on}"
    assert badge.index("ES/YM 일봉") < badge.index("NQ/YM 일봉"), "강조 페어가 맨 앞이 아닙니다"

    # S&P500 ↔ 나스닥100 차트로 바꾸면 ES/NQ 가 맨 앞·강조되고, 나머지는 PAIRS 순서
    at.selectbox(key="fp_chart_symbol").set_value("S&P500 ↔ 나스닥100 (ES/NQ)").run()
    _no_exception(at)
    badge = _gap_badge(at)
    on = BADGE_ON.findall(badge)
    assert len(on) == 1 and on[0][1] == "ES/NQ", f"S&P↔나스닥 심볼 강조가 {on}"
    order = [lab[0] for lab in BADGE_ANY.findall(badge)]
    assert order == ["ES/NQ", "NQ/YM", "ES/YM"], order

    # 비율 SPX500/NAS100(일봉) 도 ES/NQ 를 강조
    at.selectbox(key="fp_chart_symbol").set_value("비율 SPX500/NAS100 (일봉)").run()
    _no_exception(at)
    on = BADGE_ON.findall(_gap_badge(at))
    assert len(on) == 1 and on[0][1] == "ES/NQ", f"비율 ES/NQ 차트 강조가 {on}"

    # 비율 차트(일봉)도 같은 페어를 강조
    at.selectbox(key="fp_chart_symbol").set_value("비율 NAS100/US30 (일봉)").run()
    _no_exception(at)
    on = BADGE_ON.findall(_gap_badge(at))
    assert len(on) == 1 and on[0][1] == "NQ/YM", f"비율 차트 강조가 {on}"

    # 다우 단독은 세 페어 모두 참고용(강조 없음)
    at.selectbox(key="fp_chart_symbol").set_value("다우 단독 (MYM)").run()
    _no_exception(at)
    badge = _gap_badge(at)
    assert not BADGE_ON.findall(badge), "다우 단독 차트에 페어를 강조했습니다"
    assert badge.count(" off") == 3, badge[:260]
    assert "다우 단독" in badge, "다우 단독 안내가 없습니다"
    for label, dev, rsi, state in BADGE_ANY.findall(badge):
        assert label in ("NQ/YM", "ES/YM", "ES/NQ") and state in ("눌림", "과열", "중립")
        assert -20 < float(dev) < 20 and 0 <= float(rsi) <= 100, f"{label} {dev} {rsi}"


def test_gap_badge_failure_graceful() -> None:
    """⚖️ 배지 예외 처리: 시세 조회가 실패해도 차트·본문은 그대로, 잠시 재시도 안 함."""
    import streamlit as st

    import futures_pair

    def boom(*args, **kwargs):  # noqa: ARG001
        raise futures_pair.DataError("모의 시세 조회 실패")

    # 본장엔 현물, 장외엔 선물을 보므로 두 경로를 모두 막아 배지 실패를 만든다
    original = futures_pair.fetch_contract_bars
    original_spot = futures_pair.fetch_spot_bars
    st.cache_data.clear()
    futures_pair.fetch_contract_bars = boom
    futures_pair.fetch_spot_bars = boom
    try:
        at = AppTest.from_file(APP, default_timeout=240)
        at.run()
        _no_exception(at)
        body = " ".join(str(m.value) for m in at.markdown)
        assert "불러오지 못했습니다" in body, "실패 안내가 화면에 없습니다"
        assert len(_iframe_docs(at)) == 1, "실패 때 실시간 차트까지 사라졌습니다"
        assert at.button(key="fp_load") is not None, "실패 때 탭 본문이 사라졌습니다"
        assert "fp_badge_failed_at" in at.session_state, "재시도 쿨다운이 걸리지 않았습니다"

        # 쿨다운 안에서는 다시 네트워크를 때리지 않고 같은 안내를 유지한다
        before = at.session_state["fp_badge_failed_at"]
        at.run()
        _no_exception(at)
        assert at.session_state["fp_badge_failed_at"] == before, "쿨다운 중에 다시 조회했습니다"
        assert "불러오지 못했습니다" in " ".join(str(m.value) for m in at.markdown)
    finally:
        futures_pair.fetch_contract_bars = original
        futures_pair.fetch_spot_bars = original_spot
        st.cache_data.clear()


def test_chart_refresh_button() -> None:
    """⚖️ 실시간 차트 옆 작은 🔄: 제목 줄에 있고, 누르면 배지 캐시·차트 위젯을 다시 띄운다."""
    import streamlit as st

    import futures_pair

    calls = {"n": 0}
    original = futures_pair.fetch_contract_bars
    original_spot = futures_pair.fetch_spot_bars

    def counting(*args, **kwargs):  # noqa: ARG001
        calls["n"] += 1
        return original(*args, **kwargs)

    def counting_spot(*args, **kwargs):  # noqa: ARG001
        calls["n"] += 1
        return original_spot(*args, **kwargs)

    st.cache_data.clear()
    futures_pair.fetch_contract_bars = counting
    futures_pair.fetch_spot_bars = counting_spot
    try:
        at = AppTest.from_file(APP, default_timeout=300)
        at.run()
        _no_exception(at)

        button = at.button(key="fp_chart_refresh")
        assert button is not None, "실시간 차트 옆 새로고침 버튼이 없습니다"
        assert "🔄" in button.label, f"버튼 라벨: {button.label}"
        assert len(_iframe_docs(at)) == 1, "실시간 차트 위젯이 사라졌습니다"
        assert 'data-reload="0"' in _iframe_docs(at)[0], "위젯에 다시 로드 표식이 없습니다"
        assert calls["n"] > 0, "배지 시세를 한 번도 불러오지 않았습니다"

        # 탭에서 계산해 둔 계약 비율 표는 이 버튼으로 지우지 않는다
        at.button(key="fp_load").click().run()
        _no_exception(at)
        state = at.session_state["fp_state"]
        before = calls["n"]

        at.button(key="fp_chart_refresh").click().run()
        _no_exception(at)

        assert at.session_state["fp_chart_reload"] == 1, "다시 로드 횟수가 오르지 않았습니다"
        assert 'data-reload="1"' in _iframe_docs(at)[0], "차트 위젯 HTML이 새 문서로 바뀌지 않았습니다"
        assert calls["n"] > before, "배지·선물 시세 캐시를 비우지 않았습니다"
        assert len(BADGE_ANY.findall(_gap_badge(at))) == 3, "새로고침 뒤 배지가 사라졌습니다"
        assert "fp_badge_failed_at" not in at.session_state, "배지 재시도 쿨다운이 남아 있습니다"
        assert at.session_state.get("fp_state") is state, "탭의 계약 비율 결과까지 지웠습니다"
        assert at.session_state.get("refresh_token", 0) == 0, "전체 새로고침 토큰까지 올렸습니다"

        # 두 번째로 눌러도 예외 없이 또 한 번 다시 띄운다
        at.button(key="fp_chart_refresh").click().run()
        _no_exception(at)
        assert at.session_state["fp_chart_reload"] == 2
        assert 'data-reload="2"' in _iframe_docs(at)[0]
    finally:
        futures_pair.fetch_contract_bars = original
        futures_pair.fetch_spot_bars = original_spot
        st.cache_data.clear()


def test_side_toolbar_always_hidden() -> None:
    """🛠️ 왼쪽 그리기 도구는 4번 탭·4분할 모두 항상 숨긴다(compact 값에 따라 펼쳐지면 안 된다)."""
    src = (ROOT / "app.py").read_text()
    widget = src.split("def tradingview_chart_html(", 1)[1].split("\ndef ", 1)[0]
    assert '"hide_side_toolbar": True' in widget, \
        "hide_side_toolbar가 compact에 묶여 있습니다 — 4번 탭에서 왼쪽 그리기 도구가 펼쳐집니다"
    assert '"hide_side_toolbar": compact' not in widget, \
        "hide_side_toolbar가 아직 compact 값을 따릅니다"

    # compact=True(4분할)에서도 같은 값이 실리는지: 위젯 함수만 떼어 내 직접 불러 본다
    import json as _json

    ns: dict[str, object] = {"json": _json, "TV_EMBED_SRC": "embed-widget-advanced-chart.js"}
    exec("def tradingview_chart_html(" + widget, ns)   # noqa: S102 — 함수 하나만 실행한다
    make_html = ns["tradingview_chart_html"]

    spec = {"symbol": "CAPITALCOM:US100", "label": "나스닥100", "compare": "CAPITALCOM:US30"}
    for compact in (False, True):
        html = make_html(spec, 0, False, "cell", compact)
        assert '"hide_side_toolbar": true' in html, f"compact={compact}에서 그리기 도구가 숨겨지지 않음"
        if compact:
            assert '"hide_top_toolbar": true' in html, "4분할은 위 툴바도 접혀야 합니다"
            assert '"withdateranges": false' in html, "4분할은 아래 기간 막대도 빼야 합니다"
        else:
            assert '"hide_top_toolbar": false' in html, "4번 탭은 위 툴바가 남아야 합니다"
            assert '"withdateranges": true' in html, "4번 탭은 아래 기간 막대가 남아야 합니다"


def test_chart_refresh_source_guard() -> None:
    """⚖️ 차트 새로고침 구현: 제목 줄의 버튼·캐시 비우기·위젯 다시 로드·좁은 화면 CSS."""
    src = (ROOT / "app.py").read_text()
    body = src.split("def refresh_live_chart(", 1)[1].split("\ndef ", 1)[0]
    for token in ('st.cache_data.clear()', "clear_caches(", "st.rerun()",
                  "CHART_RELOAD_KEY", '"fp_badge_failed_at"'):
        assert token in body, f"refresh_live_chart에 {token} 이(가) 없습니다"
    assert "REFRESH_TOKEN_KEY" not in body, "차트 새로고침이 전체 토큰까지 올립니다"

    head = src.split("def _render_live_chart(", 1)[1].split("\ndef ", 1)[0]
    assert "CHART_REFRESH_KEY" in head, "제목 줄에 새로고침 버튼이 없습니다"
    assert "_embed_live_chart(choice)" in head, "탭이 공용 배지·차트 함수를 쓰지 않습니다"
    live = src.split("def _embed_live_chart(", 1)[1].split("\ndef ", 1)[0]
    assert live.index("_render_gap_badge(") < live.index("_embed_html("), \
        "버튼·배지·차트 순서가 아닙니다"
    assert "chart_reload_count()" in live, "위젯에 다시 로드 횟수를 넘기지 않습니다"

    widget = src.split("def tradingview_chart_html(", 1)[1].split("\ndef ", 1)[0]
    assert "data-reload=" in widget, "위젯 HTML에 다시 로드 표식이 없습니다"
    assert ".st-key-fp_chart_refresh" in src, "좁은 화면용 작은 버튼 CSS가 없습니다"


def test_badge_auto_refresh_source_guard() -> None:
    """⚖️ 차트 위 배지 1분 자동 갱신: fragment(run_every) + 갱신 주기보다 짧은 캐시 + 안내 문구."""
    src = (ROOT / "app.py").read_text()

    def const(name: str) -> int:
        found = re.search(rf"^{name}\s*=\s*(\d+)", src, re.M)
        assert found, f"{name} 상수가 없습니다"
        return int(found.group(1))

    period = const("BADGE_REFRESH_SECONDS")
    cache = const("BADGE_CACHE_SECONDS")
    assert 30 <= period <= 120, f"자동 갱신 주기 {period}초"
    assert 0 < cache < period, \
        f"배지 캐시 {cache}초가 갱신 주기 {period}초보다 길면 1분마다 다시 계산해도 같은 값이 나옵니다"

    # 배지 함수 자체가 fragment — 자동 갱신 때 아래 트레이딩뷰 위젯(iframe)은 다시 그리지 않는다
    parts = src.split("@st.fragment(run_every=BADGE_REFRESH_SECONDS)", 1)
    assert len(parts) == 2, "배지에 @st.fragment(run_every=...)가 없습니다"
    assert parts[1].lstrip().startswith("def _render_gap_badge("), "fragment가 배지 함수에 붙지 않았습니다"

    # 배지 요약은 배지 전용 캐시를 쓰고, 시세도 짧은 창(PAIR_BADGE_CACHE_SECONDS)만 믿는다
    head, loader = src.split("def load_pair_badges(", 1)
    assert "@st.cache_data(ttl=BADGE_CACHE_SECONDS" in head[-300:], "배지 캐시 TTL이 배지 전용 값이 아닙니다"
    assert "compute_pair_badges(max_age=PAIR_BADGE_CACHE_SECONDS)" in loader.split("\ndef ", 1)[0], \
        "배지 시세가 data_fetcher 기본 캐시(120초)에 막힙니다"

    # 배지 안내 문구도 실제 동작(1분 자동 갱신)에 맞는다
    badge = src.split("def _render_gap_badge(", 1)[1].split("\ndef ", 1)[0]
    assert "분마다 자동 갱신" in badge, "배지 안내에 자동 갱신 주기가 없습니다"
    assert "분 캐시" not in badge, "배지 안내가 아직 '5분 캐시'로 되어 있습니다"


def test_pair_badge_fresh_fetch_window() -> None:
    """⚖️ 배지 시세 창(단위): 창 안이면 캐시 재사용, 넘으면 새 조회(동시 조회는 한 번만)."""
    import inspect

    import data_fetcher as df
    import futures_pair as fp

    window = fp.PAIR_BADGE_CACHE_SECONDS
    assert 30 <= window <= 59, f"배지 시세 창 {window}초(1분 갱신보다 짧아야)"
    assert "max_age" in inspect.signature(df.fetch_yahoo_daily).parameters, "일봉 조회에 max_age 창이 없습니다"
    assert "max_age" in inspect.signature(fp.fetch_contract_bars).parameters
    assert "max_age" in inspect.signature(fp.compute_pair_badges).parameters

    calls = {"n": 0}
    real = df._fetch_yahoo_daily_uncached

    def counting(symbol, range_):  # noqa: ARG001 — 세는 것만 본다
        calls["n"] += 1
        return real(symbol, range_)

    df._fetch_yahoo_daily_uncached = counting
    try:
        df.clear_cache()
        df.fetch_yahoo_daily("NQ=F", "1y", max_age=window)
        df.fetch_yahoo_daily("NQ=F", "1y", max_age=window)
        assert calls["n"] == 1, f"같은 창 안에서 {calls['n']}번 조회했습니다(기대 1번)"

        key = "yahoo-daily:NQ=F:1y"
        with df._CACHE_LOCK:
            stamp, value = df._CACHE[key]
            df._CACHE[key] = (stamp - (window + 5), value)   # 창을 넘긴 오래된 값
        df.fetch_yahoo_daily("NQ=F", "1y", max_age=window)
        assert calls["n"] == 2, "창을 넘긴 값으로 그대로 계산했습니다(새 조회 없음)"
        print(f"     · 배지 시세 창 {window}초 · 창 안 재사용 1회 / 창 밖 재조회 {calls['n'] - 1}회")
    finally:
        df._fetch_yahoo_daily_uncached = real
        df.clear_cache()


def _fake_daily(start: float, step: float, count: int = 260):
    """전환 단위 테스트용 가짜 일봉(날짜는 공통 달력)."""
    from datetime import date, timedelta

    from data_fetcher import Bar

    base = date(2026, 3, 2)
    bars = []
    for i in range(count):
        close = start + step * i
        bars.append(Bar(base + timedelta(days=i), close, close * 1.002,
                        close * 0.998, close, 0.0))
    return bars


def test_pair_badge_source_switch_unit() -> None:
    """⚖️ 미국 본장 + 신선한 현물이면 현물, 장외·지연·누락이면 선물로 전환(단위·모의 시세)."""
    from datetime import datetime, timedelta, timezone

    import futures_pair as fp

    # 2026-12-04(금) 12:00 ET = 17:00 UTC → 정규장
    session = datetime(2026, 12, 4, 17, 0, tzinfo=timezone.utc)
    assert fp.us_regular_session(session), "본장 시간을 장외로 판정"
    assert not fp.us_regular_session(datetime(2026, 12, 4, 14, 0, tzinfo=timezone.utc)), "개장 전(09:00 ET)"
    assert not fp.us_regular_session(datetime(2026, 12, 4, 21, 0, tzinfo=timezone.utc)), "마감(16:00 ET)"
    assert not fp.us_regular_session(datetime(2026, 12, 5, 17, 0, tzinfo=timezone.utc)), "주말"
    # 서머타임(7월)에도 ET 기준 09:30~16:00을 지킨다 → 17:00 UTC = 13:00 ET
    assert fp.us_regular_session(datetime(2026, 7, 10, 17, 0, tzinfo=timezone.utc)), "서머타임 계산"

    fresh = {code: session - timedelta(seconds=4) for code in fp.SPOT_SYMBOLS}
    stale = {code: session - timedelta(minutes=11) for code in fp.SPOT_SYMBOLS}
    assert fp.spot_quotes_fresh(fresh, session)
    assert not fp.spot_quotes_fresh(stale, session), "10분 넘은 현물을 실시간으로 봤습니다"
    assert not fp.spot_quotes_fresh({**fresh, "MYM": None}, session), "시각 없는 종목이 있는데 통과"
    assert not fp.spot_quotes_fresh({"MNQ": fresh["MNQ"]}, session), "일부만 있는데 통과"

    assert fp.choose_badge_source(session, fresh) == fp.SOURCE_MODE_SPOT
    assert fp.choose_badge_source(session, stale) == fp.SOURCE_MODE_FUTURES
    assert fp.choose_badge_source(session, fresh, spot_ready=False) == fp.SOURCE_MODE_FUTURES
    assert fp.choose_badge_source(datetime(2026, 12, 4, 21, 0, tzinfo=timezone.utc),
                                  fresh) == fp.SOURCE_MODE_FUTURES, "장외엔 선물"

    # --- 모의 시세로 실제 모드 전환·계산 경로 확인 ---
    spot = {code: _fake_daily(1000 * (i + 1), 1.5) for i, code in enumerate(fp.SPOT_SYMBOLS)}
    futures = {c.ticker: _fake_daily(1000 * (i + 1), 1.0)
               for i, c in enumerate(fp.CONTRACTS.values())}
    calls = {"spot": 0, "futures": 0}
    real_spot, real_futures = fp.fetch_spot_bars, fp.fetch_contract_bars

    def fake_spot(max_age=None, _times=None):  # noqa: ARG001
        calls["spot"] += 1
        return dict(spot), dict(_times or {code: session - timedelta(seconds=3)
                                           for code in fp.SPOT_SYMBOLS})

    def fake_futures(ticker, period="1y", max_age=None):  # noqa: ARG001
        calls["futures"] += 1
        return futures[ticker]

    fp.fetch_spot_bars, fp.fetch_contract_bars = fake_spot, fake_futures
    try:
        badges = fp.compute_pair_badges(now=session)
        assert badges.source_mode == fp.SOURCE_MODE_SPOT, badges.source_mode
        assert badges.is_realtime_spot
        assert calls["futures"] == 0, "본장 현물 모드인데 선물을 조회했습니다"
        spot_by_symbol = {fp.SPOT_SYMBOLS[code]: bars for code, bars in spot.items()}
        for base, quote in fp.PAIRS:
            cb, cq = fp.CONTRACTS[base], fp.CONTRACTS[quote]
            label = f"{cb.ticker.replace('=F', '')}/{cq.ticker.replace('=F', '')}"
            stat = fp.compute_spread_stat(base, quote, spot_by_symbol, symbols=fp.SPOT_SYMBOLS)
            badge = badges.badges[label]
            assert abs(badge.dev_pct - stat.dev_pct) < 1e-9, f"{label} 현물 괴리율 불일치"
            assert abs(badge.rsi - stat.rsi) < 1e-9, f"{label} 현물 RSI 불일치"
        # 라벨은 현물 모드에서도 선물 페어 이름 그대로(앱이 이 라벨로 페어를 찾는다)
        assert set(badges.badges) == {"NQ/YM", "ES/YM", "ES/NQ"}, sorted(badges.badges)

        # 현물 시각이 11분 낡았으면(지연·휴장) 선물로 돌아간다
        calls.update(spot=0, futures=0)
        fp.fetch_spot_bars = lambda max_age=None: fake_spot(max_age, _times=stale)
        late = fp.compute_pair_badges(now=session)
        assert late.source_mode == fp.SOURCE_MODE_FUTURES, late.source_mode
        assert calls["futures"] == 3, f"선물 재조회 {calls['futures']}회(기대 3)"
        fut_by_ticker = {t: b for t, b in futures.items()}
        for base, quote in fp.PAIRS:
            cb, cq = fp.CONTRACTS[base], fp.CONTRACTS[quote]
            label = f"{cb.ticker.replace('=F', '')}/{cq.ticker.replace('=F', '')}"
            stat = fp.compute_spread_stat(base, quote, fut_by_ticker)
            assert abs(late.badges[label].dev_pct - stat.dev_pct) < 1e-9

        # 현물 조회가 통째로 실패해도 배지를 죽이지 않고 선물로 돌아간다
        calls.update(spot=0, futures=0)

        def boom_spot(max_age=None):  # noqa: ARG001
            calls["spot"] += 1
            raise fp.DataError("모의 현물 조회 실패")

        fp.fetch_spot_bars = boom_spot
        failed = fp.compute_pair_badges(now=session)
        assert failed.source_mode == fp.SOURCE_MODE_FUTURES, failed.source_mode
        assert calls["futures"] == 3, f"현물 실패 뒤 선물 재조회 {calls['futures']}회(기대 3)"

        # 장외 시간엔 현물 조회도 하지 않고 바로 선물
        calls.update(spot=0, futures=0)
        fp.fetch_spot_bars = fake_spot
        off = fp.compute_pair_badges(now=datetime(2026, 12, 4, 22, 0, tzinfo=timezone.utc))
        assert off.source_mode == fp.SOURCE_MODE_FUTURES
        assert calls["spot"] == 0, "장외인데 현물을 조회했습니다"

        # 강제 현물(점검용)도 동작한다
        forced = fp.compute_pair_badges(now=session, source=fp.SOURCE_MODE_SPOT)
        assert forced.is_realtime_spot and forced.source_mode == fp.SOURCE_MODE_SPOT
        print(f"     · 본장=현물({len(forced.badges)}페어) · 지연/장외=선물 전환 확인")
    finally:
        fp.fetch_spot_bars, fp.fetch_contract_bars = real_spot, real_futures


def test_pair_badge_spot_series() -> None:
    """⚖️ 현물 지수(^NDX·^GSPC·^DJI) 일봉·regularMarketTime 조회와 현물 배지 계산."""
    import futures_pair as fp

    spot_bars, times = fp.fetch_spot_bars(max_age=fp.PAIR_BADGE_CACHE_SECONDS)
    assert set(spot_bars) == set(fp.SPOT_SYMBOLS), f"현물 일봉 {sorted(spot_bars)}"
    for code, bars in spot_bars.items():
        assert len(bars) >= 60, f"{code} {len(bars)}봉"
        assert bars[-1].close > 0
    assert any(t is not None for t in times.values()), f"regularMarketTime 없음: {times}"

    badges = fp.compute_pair_badges(max_age=fp.PAIR_BADGE_CACHE_SECONDS,
                                    source=fp.SOURCE_MODE_SPOT)
    assert badges.source_mode == fp.SOURCE_MODE_SPOT and badges.is_realtime_spot
    assert set(badges.badges) == {"NQ/YM", "ES/YM", "ES/NQ"}, sorted(badges.badges)
    spot_by_symbol = {fp.SPOT_SYMBOLS[code]: bars for code, bars in spot_bars.items()}
    for base, quote in fp.PAIRS:
        cb, cq = fp.CONTRACTS[base], fp.CONTRACTS[quote]
        label = f"{cb.ticker.replace('=F', '')}/{cq.ticker.replace('=F', '')}"
        stat = fp.compute_spread_stat(base, quote, spot_by_symbol, symbols=fp.SPOT_SYMBOLS)
        badge = badges.badges[label]
        assert abs(badge.dev_pct - stat.dev_pct) < 1e-9, f"{label} 괴리율 불일치"
        assert abs(badge.rsi - stat.rsi) < 1e-9, f"{label} RSI 불일치"
        assert badge.points >= 60
        print(f"     · {label} 현물 괴리 {badge.dev_pct:+.2f}% · RSI {badge.rsi:.1f} · {badge.state}")


def test_badge_realtime_mode_note() -> None:
    """⚖️ 배지 안내: 본장 현물(초록)/장외 선물(노랑)을 구분해 표시하고 현물도 50초 창을 쓴다."""
    import inspect

    import data_fetcher as df
    import futures_pair as fp

    src = (ROOT / "app.py").read_text()
    body = src.split("def _render_gap_badge(", 1)[1].split("\ndef ", 1)[0]
    assert "🟢 미국 본장 실시간(현물 지수)" in body, "현물 모드 안내가 없습니다"
    assert "🟡 장외 선물(약 10분 지연)" in body, "선물 모드 안내가 없습니다"
    assert "data.is_realtime_spot" in body, "안내가 모드에 따라 바뀌지 않습니다"
    assert "분마다 자동 갱신" in body

    # 현물 조회도 배지 전용 신선도 창(50초)을 그대로 넘긴다
    assert "max_age" in inspect.signature(df.fetch_yahoo_daily_meta).parameters
    assert "max_age" in inspect.signature(fp.fetch_spot_bars).parameters
    spot_body = (ROOT / "futures_pair.py").read_text().split("def fetch_spot_bars(", 1)[1].split("\ndef ", 1)[0]
    assert "max_age=max_age" in spot_body, "현물 일봉에 배지 신선도 창이 안 걸립니다"
    auto_body = (ROOT / "futures_pair.py").read_text().split("def compute_pair_badges(", 1)[1].split("\ndef ", 1)[0]
    assert "fetch_spot_bars(max_age=max_age)" in auto_body, "배지가 현물 조회에 창을 안 넘깁니다"


def test_futures_pair_tab() -> None:
    """마이크로 선물 양방향 탭: 계산 -> 차트 2장·판정, 계약 입력기."""
    at = AppTest.from_file(APP, default_timeout=300)
    at.run()
    _no_exception(at)
    at.button(key="fp_load").click().run()
    _no_exception(at)

    assert len(at.image) == 3, f"스프레드 차트 {len(at.image)}장(기대 3장)"
    body = " ".join(str(m.value) for m in at.markdown)
    for token in ("금액 중립", "변동성 중립", "ATR 중립", "하루 예상 흔들림",
                  "1계약 하루 예상", "호가 얇음", "NQ/YM", "ES/YM", "ES/NQ", "손절선"):
        assert token in body, f"화면에 '{token}' 없음"
    for label in ("MNQ ↔ MYM", "MES ↔ MYM", "MES ↔ MNQ"):
        assert label in [t.label for t in at.tabs], f"페어 탭({label}) 없음"

    snap = at.session_state["fp_state"]["snap"]
    plan = snap.pair("MNQ").money
    expected = max(1, round(plan.quote_contracts(3)))
    at.number_input(key="fp_n_NQ_YM").set_value(3).run()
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
            # 이름은 넓이 추정으로 지우지 않는다 — 4분할 큰 칸에서 이름이 비던 회귀 방지
            assert all(str(label).strip() for label in trace.labels), "이름이 빈 칸이 있습니다"
            assert all(str(text).strip() for text in trace.text), "등락률이 빈 칸이 있습니다"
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

    # 기준 시각은 서버(UTC)가 아니라 KST로 찍힌다 (2026-12-01 09:19 → 00:19 사고)
    mm_state = at.session_state["mm_state"]
    assert re.fullmatch(r"\d{2}:\d{2}", mm_state["at"]), mm_state["at"]
    assert re.search(r"\d{2}:\d{2} KST</b> 기준", body), "시장 지도 기준 시각이 KST로 표기되지 않았습니다"

    import json

    specs = [json.loads(c.proto.spec) for c in charts]
    kinds = {spec["data"][0]["type"] for spec in specs}
    assert kinds == {"treemap", "scatter"}, kinds
    # 히트맵 바탕은 투명이 아니라 앱 테마색으로 못박는다(브라우저 강제 다크가 밝게 칠하던 자리)
    heat_spec = next(spec for spec in specs if spec["data"][0]["type"] == "treemap")
    assert heat_spec["layout"]["paper_bgcolor"] == "#0A0C0B", heat_spec["layout"]["paper_bgcolor"]
    assert heat_spec["layout"]["plot_bgcolor"] == "#0A0C0B"
    assert heat_spec["data"][0]["root"]["color"] == "#0A0C0B"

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


def test_supply_module() -> None:
    """📊 수급: 30거래일 조회·합계 일관성·차트 구성(막대 2 + 누적선 2)."""
    from supply_dart import (
        SUPPLY_DAYS, SupplyDay, SupplySnapshot, build_supply_figure,
        fetch_supply, format_shares,
    )

    snap = fetch_supply("005930")
    assert 20 <= snap.count <= SUPPLY_DAYS, f"수급 {snap.count}일"
    days = [d.day for d in snap.days]
    assert days == sorted(days), "수급 날짜가 오름차순이 아닙니다"
    assert len(set(days)) == len(days), "같은 날짜가 두 번 들어 있습니다"
    assert snap.days[-1].close and snap.days[-1].close > 0
    assert snap.buy_days("foreign", 5) <= 5
    manual = sum(d.foreign for d in snap.days[-5:])
    assert abs(snap.total("foreign", 5) - manual) < 1e-6
    assert abs(snap.cumulative("foreign")[-1] - snap.total("foreign", snap.count)) < 1e-6
    assert format_shares(1234567) == "+123.5만주", format_shares(1234567)
    assert format_shares(-500) == "-500주", format_shares(-500)

    fig = build_supply_figure(snap)
    kinds = [t.type for t in fig.data]
    assert kinds == ["bar", "bar", "scatter", "scatter"], kinds
    assert fig.data[0].name == "외국인" and fig.data[1].name == "기관"
    assert list(fig.data[0].x) == [d.label for d in snap.days]
    assert (fig.layout.legend.orientation or "v") == "h", "범례가 가로가 아닙니다"
    assert len(fig.layout.annotations) == 0, "글자가 겹치는 주석이 있습니다"
    assert fig.layout.paper_bgcolor.startswith("rgba(0,0,0,0)"), "차트 배경이 투명하지 않습니다"
    for axis_name in ("yaxis", "yaxis2"):
        rng = getattr(fig.layout, axis_name).range
        assert rng and rng[0] < 0 < rng[1], f"{axis_name} 범위 {rng}"

    # 짧은 데이터(가짜)에서도 그려지는지 — ETF·신규상장 대비
    fake = SupplySnapshot(code="000000", days=[
        SupplyDay(day=date(2026, 11, 20 - i), foreign=100.0 * i, organ=-50.0 * i,
                  individual=0.0, close=1000.0) for i in range(5)
    ])
    small = build_supply_figure(fake)
    assert len(small.data) == 4


def test_finance_module() -> None:
    """📑 실적: 네이버 금융 분기·연간 + 3단 차트 + 표 HTML."""
    from supply_dart import build_finance_figure, fetch_finance, finance_table_html

    fin = fetch_finance("005930")
    assert not fin.empty
    assert 4 <= len(fin.quarters) <= 5, f"분기 {len(fin.quarters)}개"
    assert len(fin.annuals) >= 2, f"연간 {len(fin.annuals)}개"
    assert fin.unit == "억원" and fin.currency == "KRW"
    last = fin.quarters[-1]
    assert last.revenue and last.revenue > 0, last
    assert last.op_profit is not None
    assert last.margin is not None and abs(last.margin - last.op_profit / last.revenue * 100) < 0.6
    labels = [r.label for r in fin.quarters]
    assert labels == sorted(labels), f"분기 순서 {labels}"
    assert not any(r.consensus for r in fin.quarters), "컨센서스가 분기 표에 섞였습니다"

    html = finance_table_html(fin)
    for token in ("sd-table", "매출액", "영업이익", "당기순이익", labels[-1], "단위 억원"):
        assert token in html, f"표에 '{token}' 없음"
    assert html.count("<table") == html.count("</table>") == 2, "분기·연간 두 표여야 합니다"

    fig = build_finance_figure(fin)
    assert [t.type for t in fig.data] == ["bar", "bar", "scatter"]
    assert len(fig.data[0].x) == len(fin.quarters)
    assert fig.layout.paper_bgcolor.startswith("rgba(0,0,0,0)")
    assert len(fig.layout.annotations) == 0

    # 미국 — Yahoo 분기 매출·순이익(억 달러)
    from supply_dart import fetch_us_finance

    us = fetch_us_finance("AAPL")
    assert not us.empty and us.currency == "USD" and us.unit == "억 달러"
    assert len(us.quarters) >= 4, f"AAPL 분기 {len(us.quarters)}개"
    assert us.quarters[-1].revenue and us.quarters[-1].revenue > 0
    us_fig = build_finance_figure(us)
    assert [t.type for t in us_fig.data] == ["bar", "bar", "scatter"]
    assert "순이익" in us_fig.data[1].name


def test_disclosures_module() -> None:
    """📑 공시: DART 공개 검색(키 없이)·원문 링크·반복 공시 접기·ETF 구분."""
    from supply_dart import collect_dart, fetch_disclosures, is_etf_name

    items = fetch_disclosures("삼성전자")
    assert len(items) >= 10, f"공시 {len(items)}건"
    assert all(i.url.startswith("https://dart.fss.or.kr/dsaf001/main.do?rcpNo=") for i in items)
    assert all(i.receipt_no and len(i.receipt_no) == 14 for i in items)
    assert all(i.title and i.submitter for i in items)
    stamps = [i.day for i in items]
    assert stamps == sorted(stamps, reverse=True), "공시가 최신순이 아닙니다"
    assert stamps[0] >= date(2026, 10, 1), f"가장 최근 공시 {stamps[0]}"

    snap = collect_dart("005930", "삼성전자")
    main = snap.main_disclosures()
    assert main and all(not d.routine for d in main), "반복 공시가 주요 목록에 섞였습니다"
    assert any(d.periodic for d in main), "정기보고서가 주요 공시에 없습니다"
    assert snap.finance is not None and not snap.finance.empty
    assert not snap.official, "키 없이 공식 API로 표시되었습니다"

    # 우선주는 기본 종목명으로 공시를 찾는다
    pref = fetch_disclosures("삼성전자우")
    assert len(pref) >= 5, f"우선주 공시 {len(pref)}건"

    assert is_etf_name("KODEX 200") and not is_etf_name("BNK금융지주")
    etf = collect_dart("069500", "KODEX 200")
    assert etf.etf and not etf.disclosures and etf.finance is None
    assert any("ETF" in w for w in etf.warnings)


def test_dart_api_key_fallback() -> None:
    """Open DART 키를 넣었는데 틀리면 공개 검색·네이버 금융으로 되돌아가는지."""
    from supply_dart import collect_dart

    snap = collect_dart("005930", "삼성전자", api_key="0" * 40)
    assert not snap.official, "틀린 키인데 공식 자료로 표시됐습니다"
    assert snap.disclosures, "키 실패 시 공개 검색으로 대체되지 않았습니다"
    assert snap.finance is not None and not snap.finance.empty, "실적 대체 실패"
    joined = " ".join(snap.warnings)
    assert "Open DART" in joined, joined


def test_supply_dart_tab() -> None:
    """탭 1 📊 수급·공시 / 📑 실적 보기 — 차트·배지·공시 링크·실적 표가 실제로 그려지는지."""
    import json

    at = AppTest.from_file(APP, default_timeout=300)
    at.run()
    at.text_input(key="query").set_value("삼성전자").run()
    _no_exception(at)
    assert list(at.radio(key="cd_view").options) == cd.VIEWS, "알약 메뉴 5개가 아닙니다"

    at.radio(key="cd_view").set_value("📊 수급·공시").run()
    _no_exception(at)
    body = _body(at)
    for token in ("외국인·기관 수급", "sd-badge", "dart.fss.or.kr/dsaf001",
                  "sd-disc-row", "정기보고서"):
        assert token in body, f"화면에 '{token}' 없음"
    assert body.count('class="sd-badge"') == 4, "5·20일 배지가 네 개가 아닙니다"
    assert body.count("target=\"_blank\"") >= 10, "공시 원문 링크가 부족합니다"
    assert at.text_input(key="cd_dart_key") is not None, "Open DART 키 입력칸이 없습니다"
    assert "PASSWORD" in str(at.text_input(key="cd_dart_key").proto), "키가 가려지지 않습니다"
    charts = at.get("plotly_chart")
    assert len(charts) == 1, f"수급 보기 차트 {len(charts)}개"
    supply = json.loads(charts[0].proto.spec)
    assert [d["type"] for d in supply["data"]] == ["bar", "bar", "scatter", "scatter"]
    assert supply["layout"]["paper_bgcolor"] == "rgba(0,0,0,0)"

    at.radio(key="cd_view").set_value("📑 실적").run()
    _no_exception(at)
    body = _body(at)
    assert "sd-table" in body and "단위 억원" in body, "실적 표가 없습니다"
    assert ">0억원<" not in body, "연간 실적 금액이 0억원으로 찍혔습니다"
    charts = at.get("plotly_chart")
    assert len(charts) == 1, f"실적 보기 차트 {len(charts)}개"
    finance = json.loads(charts[0].proto.spec)
    assert [d["type"] for d in finance["data"]] == ["bar", "bar", "scatter"]


def test_supply_dart_us_tab() -> None:
    """미국 종목: Yahoo 분기 실적 / 기관 보유 비중 / 지수: 안내 한 줄."""
    at = AppTest.from_file(APP, default_timeout=300)
    at.run()
    at.text_input(key="query").set_value("AAPL").run()
    _no_exception(at)
    at.radio(key="cd_view").set_value("📑 실적").run()
    _no_exception(at)
    body = _body(at)
    assert "분기·연간 실적" in body and "억 달러" in body, "AAPL 실적 섹션이 없습니다"
    assert body.count('class="sd-badge"') == 0, "미국에 수급 배지가 붙었습니다"
    assert 'class="sd-disc-row"' not in body, "미국에 공시 목록이 붙었습니다"
    assert len(at.get("plotly_chart")) == 1, "AAPL 실적 차트는 1장이어야 합니다"

    idx = AppTest.from_file(APP, default_timeout=300)
    idx.run()
    idx.text_input(key="query").set_value("S&P 500").run()
    _no_exception(idx)
    assert "종목 종합 분석을 제공하지 않습니다" in _body(idx), _body(idx)[-300:]
    assert len(idx.get("plotly_chart")) == 0, "지수에 차트가 붙었습니다"


# --------------------------------------------------------------------------
# 🏢 종목 종합 (company_dashboard)
# --------------------------------------------------------------------------
def _body(at: AppTest) -> str:
    """화면 마크다운 본문 — <style> 블록은 빼고 본다."""
    import re

    joined = " ".join(str(m.value) for m in at.markdown)
    return re.sub(r"<style>.*?</style>", "", joined, flags=re.S)


def test_company_dashboard_module() -> None:
    """미국·한국 스냅샷: 점수·밸류에이션 위치·목표주가 밴드·차트 데이터."""
    us = cd.build_us_snapshot("NVDA", "NVIDIA")
    assert us.market == "US" and us.price and us.price > 0
    assert us.exchange == "NASDAQ", us.exchange
    assert us.sector and us.industry, (us.sector, us.industry)
    card = us.score
    assert card is not None and card.total is not None, "미국 점수가 없습니다"
    assert 0 <= card.total <= 100
    assert len(card.items) == 4, "4대 항목이 아닙니다"
    for item in card.items:
        assert item.value is None or 0 <= item.value <= 100, item
        assert item.detail, f"{item.label} 산출 근거 없음"
    weights = sum(i.weight for i in card.items)
    assert abs(weights - 1.0) < 1e-9, weights
    weighted = sum(i.value * i.weight for i in card.items if i.value is not None)
    total_w = sum(i.weight for i in card.items if i.value is not None)
    assert abs(card.total - weighted / total_w) < 1e-6, "가중 평균이 아닙니다"

    assert us.per and us.forward_per and us.pbr, "밸류에이션 핵심 값 누락"
    assert us.pe_position is not None and 0 <= us.pe_position <= 100
    assert us.peer_median_per and us.peer_count >= 3, (us.peer_median_per, us.peer_count)
    assert us.peer_position is not None
    tgt = us.target
    assert tgt.mean and tgt.high and tgt.low, "목표주가 없음"
    assert tgt.low <= tgt.mean <= tgt.high, (tgt.low, tgt.mean, tgt.high)
    assert tgt.count > 0 and tgt.opinion, (tgt.count, tgt.opinion)
    assert us.range_pct is not None

    header = cd.header_html(us)
    assert "cd-head" in header and "52주" in header and "NVDA" in header
    assert "cd-score-num" in cd.score_html(us)
    positions = cd.position_rows_html(us)
    assert "과거 대비 PER" in positions and "동종업종 대비 PER" in positions
    assert "cd-badge" in positions and "cd-gauge-dot" in positions
    assert "cd-tg-grid" in cd.target_html(us)
    assert "상승여력" in cd.target_html(us)

    pe_fig = cd.build_pe_history_figure(us)
    band_fig = cd.build_target_band_figure(us)
    assert pe_fig is not None and len(pe_fig.data) >= 1
    assert band_fig is not None and len(band_fig.data) >= 2, "밴드 차트 트레이스 부족"
    band_shapes = [s for s in band_fig.layout.shapes if getattr(s, "type", "") == "line"]
    assert len(band_shapes) >= 3, f"목표가 선 {len(band_shapes)}개"

    kr = cd.build_kr_snapshot("005930", "삼성전자")
    assert kr.market == "KR" and kr.currency == "KRW"
    assert kr.exchange in {"KOSPI", "KOSDAQ"}, kr.exchange
    assert kr.per and kr.pbr and kr.roe, (kr.per, kr.pbr, kr.roe)
    assert kr.years and any(y.eps for y in kr.years), "연간 재무 없음"
    assert kr.score and kr.score.total is not None
    assert kr.pe_position is not None and kr.pbr_position is not None
    assert kr.peer_count >= 3 and kr.peer_median_per, (kr.peer_count, kr.peer_median_per)
    assert kr.target.high and kr.target.low and kr.target.mean, "한국 목표주가 없음"
    assert kr.target.high >= kr.target.mean >= kr.target.low
    assert kr.target.brokers, "증권사 의견 목록이 비었습니다"
    assert "원" in cd.target_html(kr)
    assert cd.build_target_band_figure(kr) is not None
    assert cd.dividend_html(kr), "배당 카드가 비었습니다"
    assert cd.naver_annual_points("005930"), "연간 재무 응답 없음"

    # 지수는 대상이 아니다
    try:
        cd.build_snapshot({"market": "미국", "code": "SPX", "kind": "지수", "symbol": "^GSPC"})
    except cd.DashboardError:
        pass
    else:
        raise AssertionError("지수인데 스냅샷이 만들어졌습니다")


def test_company_dashboard_tab() -> None:
    """탭 1: 다섯 보기 전환이 각각 무엇을 그리는지."""
    at = AppTest.from_file(APP, default_timeout=300)
    at.run()
    at.text_input(key="query").set_value("삼성전자").run()
    _no_exception(at)
    assert at.radio(key="cd_view").value == "🧭 개요·점수"

    body = _body(at)
    assert "cd-head" in body and "재무 건전성 점수" in body and "cd-score-row" in body
    assert body.count('class="cd-score-row"') == 4, "4대 세부 항목이 아닙니다"
    assert "cd-metrics" in body
    assert len(at.get("plotly_chart")) == 0, "개요에 차트가 붙었습니다"

    at.radio(key="cd_view").set_value("💎 밸류에이션").run()
    _no_exception(at)
    body = _body(at)
    assert "Forward PER" in body and "EV/EBITDA" in body
    assert "과거 대비 PER" in body and "동종업종 대비 PER" in body
    assert "cd-badge" in body and "낮음" in body and "높음" in body
    charts = at.get("plotly_chart")
    assert len(charts) == 1, f"밸류에이션 차트 {len(charts)}개"

    at.radio(key="cd_view").set_value("🎯 목표주가").run()
    _no_exception(at)
    body = _body(at)
    assert "애널리스트 목표주가" in body and "cd-tg-grid" in body
    assert "하단" in body and "평균" in body and "상단" in body and "현재가" in body
    charts = at.get("plotly_chart")
    assert len(charts) == 1, f"목표주가 차트 {len(charts)}개"
    import json

    spec = json.loads(charts[0].proto.spec)
    assert any(d["type"] == "scatter" for d in spec["data"])
    assert len(spec["layout"].get("shapes", [])) >= 3, "목표가 밴드 선이 없습니다"


def test_company_dashboard_us_tab() -> None:
    """미국 종목 탭: 헤더·점수·기관 보유·목표주가 / 지수는 제외 안내."""
    at = AppTest.from_file(APP, default_timeout=300)
    at.run()
    at.text_input(key="query").set_value("NVDA").run()
    _no_exception(at)
    body = _body(at)
    assert "NASDAQ" in body and "cd-head" in body
    assert "재무 건전성 점수" in body

    at.radio(key="cd_view").set_value("📊 수급·공시").run()
    _no_exception(at)
    body = _body(at)
    assert "cd-hold" in body and "기관" in body, "기관 보유 비중 카드가 없습니다"
    assert "국내 종목 전용" in body

    idx = AppTest.from_file(APP, default_timeout=300)
    idx.run()
    idx.text_input(key="query").set_value("S&P 500").run()
    _no_exception(idx)
    assert "종목 종합 분석을 제공하지 않습니다" in _body(idx)
    assert not idx.radio, "지수에 알약 메뉴가 붙었습니다"


def _fake_snapshot() -> cd.CompanySnapshot:
    """네트워크 없이 HTML 조각 전수 점검용 가짜 스냅샷(한국 종목 형태)."""
    years = [
        cd.YearPoint(year=2023, label="2023.12", revenue=258_935_494_000_000,
                     op_profit=6_567_000_000_000, net_income=15_487_100_000_000,
                     eps=2313, per=33.4, dps=361, roe=4.1, debt_ratio=25.7),
        cd.YearPoint(year=2024, label="2024.12", revenue=300_870_903_000_000,
                     op_profit=32_725_700_000_000, net_income=34_451_400_000_000,
                     eps=5117, per=10.4, dps=1416, roe=9.0, debt_ratio=24.4),
    ]
    score = cd.ScoreCard(
        total=72.4, grade=cd._grade(72.4), scored=4, note="부채비율·유동비율 양호",
        items=[
            cd.ScoreItem("profit", "💰", "수익성", 78.0, "ROE 9.0% · 영업이익률 10.9%", 0.30),
            cd.ScoreItem("growth", "📈", "성장성", 64.0, "매출 +16.2%", 0.25),
            cd.ScoreItem("safety", "🛡️", "안정성", 81.0, "부채비율 24.4% · 유동비율 258%", 0.25),
            cd.ScoreItem("return", "🎁", "주주환원", None, "자료 없음", 0.20),
        ],
    )
    target = cd.TargetConsensus(
        mean=105_000, high=130_000, low=80_000, count=12, opinion="매수",
        source="네이버 금융", asof="2026-11-27",
        brokers=[cd.Opinion(broker="미래에셋", date=date(2026, 11, 27), target=110_000, opinion="Buy"),
                 cd.Opinion(broker="KB증권", date=date(2026, 11, 26), target=100_000, opinion="Hold")],
    )
    return cd.CompanySnapshot(
        market="KR", code="005930", name="삼성전자", currency="KRW", exchange="KOSPI",
        sector="전기전자", industry="반도체", price=179_500, change_pct=4.79,
        prev_close=171_300, high52=220_000, low52=99_000, market_cap=1_049_407_000_000_000,
        volume=12_345_678, per=35.1, forward_per=9.8, pbr=1.9, roe=9.0, eps=5117, bps=94_000,
        dividend_yield=0.79, dividend_per_share=1416, payout_ratio=27.7, ex_dividend="2026-06-30",
        ev_ebitda=3.2, beta=1.1, op_margin=10.9, net_margin=11.5, revenue_growth=16.2,
        earnings_growth=122.5, debt_ratio=24.4, current_ratio=258.4, years=years,
        pe_position=41.0, pbr_position=63.0, peer_position=22.0, peer_median_per=18.4,
        peer_label="반도체 6종목", peer_count=6,
        peer_rows=[("SK하이닉스", 8.1), ("DB하이텍", 12.0)],
        score=score, target=target, institutions_pct=41.2, insiders_pct=1.3,
        asof="2026-11-27",
    )


def test_html_indent_guard_unit() -> None:
    """clean_html — 사고 화면(cd-range) 재현·정리·예외 처리."""
    from html_util import clean_html, has_code_block_indent

    broken = ('\n    <div class="cd-range">\n'
              '      <div class="cd-range-top">\n'
              '        <span class="cd-range-pct">현재 28%</span>\n'
              '      </div>\n'
              '    </div>')
    assert has_code_block_indent(broken), "4칸 들여쓰기를 잡지 못했습니다"
    fixed = clean_html(broken)
    assert not has_code_block_indent(fixed), fixed
    assert fixed.split("\n")[1].startswith('<div class="cd-range">'), fixed
    assert "<pre" not in fixed and "<code" not in fixed

    # 탭 들여쓰기도 코드 블록을 만든다
    assert not has_code_block_indent(clean_html("\n\t<div>\n\t\t<b>x</b>\n\n</div>"))

    # 1~3칸은 코드 블록이 아니므로 그대로 둔다
    gentle = "\n <div>\n   <b>x</b>\n </div>"
    assert clean_html(gentle) == gentle

    # HTML이 아닌 문자열은 건드리지 않는다
    assert clean_html("    plain text") == "    plain text"
    assert clean_html("") == ""


def test_html_indent_guard_sources() -> None:
    """소스 전수: HTML은 md() 한 곳으로만 st.markdown에 들어간다."""
    import re

    app_src = (ROOT / "app.py").read_text()
    assert "st.markdown(clean_html(html), unsafe_allow_html=True)" in app_src, \
        "md()가 clean_html을 거치지 않습니다"

    tree = ast.parse(app_src)
    raw_calls = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        func = node.func
        if (isinstance(func, ast.Attribute) and func.attr == "markdown"
                and isinstance(func.value, ast.Name) and func.value.id == "st"
                and any(k.arg == "unsafe_allow_html" for k in node.keywords)):
            raw_calls.append(node.lineno)
    assert len(raw_calls) == 1, \
        f"md() 밖에서 HTML을 직접 st.markdown에 넘깁니다: 줄 {raw_calls}"

    # 들여쓰기 방지 래퍼가 모듈 HTML 조각에도 걸려 있는지
    cd_src = (ROOT / "company_dashboard.py").read_text()
    producers = re.findall(r"^def ([a-z_]+_html)\(", cd_src, flags=re.M)
    assert producers, "company_dashboard HTML 함수를 찾지 못했습니다"
    for name in producers:
        body = cd_src.split(f"def {name}(", 1)[1].split("\ndef ", 1)[0]
        assert "clean_html" in body, f"{name}이 clean_html을 거치지 않습니다"


def test_html_indent_guard_module_html() -> None:
    """종합 분석 HTML 조각을 실제로 만들어 코드 블록 유발 들여쓰기가 없는지."""
    snap = _fake_snapshot()
    pieces = {
        "header_html": cd.header_html(snap),
        "score_html": cd.score_html(snap),
        "metric_cards_html": cd.metric_cards_html(snap),
        "position_rows_html": cd.position_rows_html(snap),
        "valuation_cards_html": cd.valuation_cards_html(snap),
        "target_html": cd.target_html(snap),
        "earnings_cards_html": cd.earnings_cards_html(snap),
        "dividend_html": cd.dividend_html(snap),
        "holders_html": cd.holders_html(snap),
        "year_table_html": cd.year_table_html(snap),
        "gauge_html": cd.gauge_html(41.0),
        "gauge_html(None)": cd.gauge_html(None),
    }
    for name, html in pieces.items():
        assert html, f"{name}가 빈 문자열입니다"
        _no_code_block(html, name)
    assert "cd-range" in pieces["header_html"], "52주 범위 블록이 사라졌습니다"
    assert "52주" in pieces["header_html"]


def test_html_indent_guard_card_tab() -> None:
    """실제 앱 탭1 렌더링: 화면의 모든 마크다운에 4칸 들여쓰기가 없다."""
    at = AppTest.from_file(APP, default_timeout=300)
    at.run()
    at.text_input(key="query").set_value("삼성전자").run()
    _no_exception(at)
    body = _body(at)
    assert "cd-range" in body, "52주 범위 블록이 화면에 없습니다"
    assert "cd-head" in body and "52주 최저" in body

    # 원시 태그가 코드 블록으로 감싸여 노출되는지(= 사고 화면) 직접 확인
    for markdown in at.markdown:
        text = str(markdown.value)
        if "<div class=\"cd-range\"" in text:
            assert not _code_block_lines(text), "cd-range가 코드 블록 들여쓰기로 들어갔습니다"
            break
    else:
        raise AssertionError("cd-range HTML을 화면에서 찾지 못했습니다")


def test_refresh_stamp_kst_unit() -> None:
    """🕒 서버가 UTC여도 화면 시각은 항상 KST(HH:MM:SS)."""
    from refresh_util import KST, kst_stamp, now_kst

    assert kst_stamp(datetime(2026, 11, 30, 16, 10, 52, tzinfo=timezone.utc)) == "01:10:52"
    assert kst_stamp(datetime(2026, 11, 30, 16, 10, 52)) == "01:10:52"      # naive → UTC
    assert kst_stamp(datetime(2026, 12, 1, 1, 10, 52, tzinfo=KST)) == "01:10:52"
    assert re.fullmatch(r"\d{2}:\d{2}:\d{2}", kst_stamp()), kst_stamp()
    assert now_kst().utcoffset() == timedelta(hours=9)


def test_refresh_clear_caches_unit() -> None:
    """🧹 캐시 비우기는 하나가 실패해도 나머지를 계속 비운다."""
    from refresh_util import clear_caches

    calls: list[str] = []

    def boom() -> None:
        raise RuntimeError("일부러 실패")

    failed = clear_caches(lambda: calls.append("a"), boom, lambda: calls.append("b"))
    assert calls == ["a", "b"], calls
    assert len(failed) == 1 and failed[0].endswith("boom"), failed


def _fake_bars(n: int, last: date = date(2026, 12, 1)) -> list:
    """테스트용 일봉 n개(날짜는 last에서 거슬러 올라간다)."""
    from data_fetcher import Bar

    out = []
    for i in range(n):
        d = last - timedelta(days=n - 1 - i)
        out.append(Bar(d, 100.0 + i, 101.0 + i, 99.0 + i, 100.0 + i, 1000.0))
    return out


def test_index_fetch_naver_first_unit() -> None:
    """국내 지수는 네이버 금융 우선 · 실패·부족할 때만 Yahoo (2026-12-01 수정).

    Yahoo ^KS11·^KQ11이 11-30 봉을 건너뛰어 11-27 종가에 멈추고 등락률이
    +7%대로 틀리게 나오던 문제의 회귀 방지.
    """
    import data_fetcher as df

    calls: list[str] = []
    naver_bars = _fake_bars(df.MIN_BARS + 10)
    yahoo_bars = _fake_bars(df.MIN_BARS + 5)

    real_kr, real_yahoo = df.fetch_kr_daily, df.fetch_yahoo_daily

    def fake_kr(code, count=140):
        calls.append(f"naver:{code}")
        return list(naver_bars)

    def fake_yahoo(symbol, range_="1y"):
        calls.append(f"yahoo:{symbol}")
        return list(yahoo_bars)

    def fake_kr_fail(code, count=140):
        calls.append(f"naver:{code}")
        raise RuntimeError("네이버 장애")

    def fake_kr_short(code, count=140):
        calls.append(f"naver:{code}")
        return _fake_bars(5)

    def fake_yahoo_fail(symbol, range_="1y"):
        calls.append(f"yahoo:{symbol}")
        raise RuntimeError("Yahoo 장애")

    df.fetch_kr_daily, df.fetch_yahoo_daily = fake_kr, fake_yahoo
    try:
        # ① 국내 지수: 네이버를 먼저 부르고 Yahoo는 부르지 않는다
        for symbol, code in (("^KS11", "KOSPI"), ("^KQ11", "KOSDAQ"), ("^KS200", "KPI200")):
            calls.clear()
            bars, source = df.fetch_index_daily(symbol)
            assert source == "네이버 금융", f"{symbol} 출처: {source}"
            assert calls == [f"naver:{code}"], f"{symbol} 호출 순서: {calls}"
            assert bars[-1].close == naver_bars[-1].close, symbol

        # ② 네이버가 터지면 Yahoo로 되돌아간다
        calls.clear()
        df.fetch_kr_daily = fake_kr_fail
        bars, source = df.fetch_index_daily("^KS11")
        assert source == "Yahoo Finance", source
        assert calls == ["naver:KOSPI", "yahoo:^KS11"], calls

        # ③ 네이버 봉이 모자라도 Yahoo로 되돌아간다
        calls.clear()
        df.fetch_kr_daily = fake_kr_short
        bars, source = df.fetch_index_daily("^KQ11")
        assert source == "Yahoo Finance", source
        assert calls == ["naver:KOSDAQ", "yahoo:^KQ11"], calls

        # ④ 해외 지수는 네이버를 건드리지 않는다
        calls.clear()
        df.fetch_kr_daily = fake_kr
        bars, source = df.fetch_index_daily("^GSPC")
        assert source == "Yahoo Finance", source
        assert calls == ["yahoo:^GSPC"], calls

        # ⑤ 둘 다 실패하면 두 경로의 시도가 오류 메시지에 남는다
        df.fetch_kr_daily, df.fetch_yahoo_daily = fake_kr_fail, fake_yahoo_fail
        try:
            df.fetch_index_daily("^KS11")
        except df.DataError as exc:
            text = str(exc)
            assert "네이버" in text and "Yahoo" in text, text
        else:
            raise AssertionError("두 경로 모두 실패했는데 DataError가 없습니다")
    finally:
        df.fetch_kr_daily, df.fetch_yahoo_daily = real_kr, real_yahoo


def test_index_fetch_naver_first_real() -> None:
    """실데이터: 코스피·코스피200·코스닥이 네이버 기준일·종가와 일치하는지."""
    from data_fetcher import fetch_index_daily, fetch_kr_daily

    for symbol, code in (("^KS11", "KOSPI"), ("^KS200", "KPI200"), ("^KQ11", "KOSDAQ")):
        bars, source = fetch_index_daily(symbol)
        ref = fetch_kr_daily(code, count=300)
        assert source == "네이버 금융", f"{symbol} 출처: {source}"
        assert bars[-1].date == ref[-1].date, f"{symbol} 기준일 {bars[-1].date} ≠ 네이버 {ref[-1].date}"
        assert abs(bars[-1].close - ref[-1].close) < 1.0, f"{symbol} 종가 {bars[-1].close} ≠ {ref[-1].close}"
        assert len(bars) >= 200, f"{symbol} 일봉 {len(bars)}개"


def test_kst_hm_source_guard() -> None:
    """스냅샷 카드 시각은 KST HH:MM — 앱에 서버(UTC) datetime.now() 금지."""
    from refresh_util import kst_hm

    assert kst_hm(datetime(2026, 12, 1, 0, 19, tzinfo=timezone.utc)) == "09:19"
    assert kst_hm(datetime(2026, 12, 1, 0, 19)) == "09:19"          # naive → UTC
    assert kst_hm(datetime(2026, 12, 1, 9, 19, tzinfo=timezone(timedelta(hours=9)))) == "09:19"
    assert re.fullmatch(r"\d{2}:\d{2}", kst_hm()), kst_hm()

    src = (ROOT / "app.py").read_text()
    assert "datetime.now()" not in src, "app.py에 서버(UTC) datetime.now()가 남아 있습니다"
    assert src.count('"at": kst_hm()') == 3, src.count('"at": kst_hm()')
    # 시장 지도 본문은 4분할과 같이 쓰려고 state["at"] 대신 asof_at 인자로 받는다
    assert src.count('{state["at"]} KST</b>') == 2, src.count('{state["at"]} KST</b>')
    # 시장 지도 본문은 4분할과 5번 탭이 같은 함수를 쓴다 — 4분할 제목은 render_quad_view가 kst_hm()으로 그린다
    assert src.count("kst_hm()") >= 3, src.count("kst_hm()")
    assert src.count("{asof_at} KST") == 1, src.count("{asof_at} KST")


def test_refresh_source_guard() -> None:
    """🔄 새로고침 구현: 캐시 전체 비우기 + rerun, 세 스냅샷 탭 모두 토큰 검사."""
    src = (ROOT / "app.py").read_text()
    body = src.split("def refresh_data(", 1)[1].split("\ndef ", 1)[0]
    assert "st.cache_data.clear()" in body, "st.cache_data.clear()가 없습니다"
    assert "st.rerun()" in body, "st.rerun()이 없습니다"
    assert "clear_caches(" in body, "모듈 내부 캐시를 비우지 않습니다"
    for state_key in ("screen_state", "fp_state", "mm_state"):
        assert f'_stale_state("{state_key}")' in src, f"{state_key}가 새로고침을 따르지 않습니다"
    assert "_stale_state(TREND_STATE_KEY)" in src, "추세 차트가 새로고침을 따르지 않습니다"


def test_refresh_controls() -> None:
    """🔄 새로고침 버튼 배치(상단 1개·탭마다 아래 1개) + 기준 시각 배지(KST)."""
    at = AppTest.from_file(APP, default_timeout=180)
    at.run()
    _no_exception(at)

    for key in ("refresh_top", "refresh_card", "refresh_trend", "refresh_screener",
                "refresh_pair", "refresh_map", "refresh_dept"):
        button = at.button(key=key)
        assert button is not None, f"{key} 버튼이 없습니다"
        assert "새로고침" in button.label, f"{key} 라벨: {button.label}"

    body = " ".join(str(m.value) for m in at.markdown)
    assert "rf-stamp" in body and "KST" in body, "기준 시각 배지가 화면에 없습니다"
    match = re.search(r"마지막 갱신 <b>(\d{2}:\d{2}:\d{2})</b> KST", body)
    assert match, "배지 형식이 'HH:MM:SS KST'가 아닙니다"

    # 배지가 KST인지: 서버가 UTC로 돌아도 화면에는 KST(UTC+9)가 찍혀야 한다
    kst_now = datetime.now(timezone.utc) + timedelta(hours=9)
    shown = int(match.group(1)[:2]) * 60 + int(match.group(1)[3:5])
    expected = kst_now.hour * 60 + kst_now.minute
    assert abs(shown - expected) <= 1, (
        f"배지 {match.group(1)}가 KST 현재 시각({kst_now:%H:%M})과 {abs(shown - expected)}분 차이"
    )


def test_refresh_reloads_snapshot_tabs() -> None:
    """🔄 새로고침: 세션에 남은 검색·지도 결과를 버리고 새로 계산한다."""
    at = AppTest.from_file(APP, default_timeout=300)
    at.run()
    at.selectbox(key="screen_pool").set_value("kr").run()
    at.button(key="screen_search").click().run()
    _no_exception(at)
    before = at.session_state["screen_state"]
    assert before["token"] == 0, f"검색 결과 토큰: {before['token']}"

    # 상단 새로고침 — 캐시를 비우고 화면을 다시 그린다
    at.button(key="refresh_top").click().run()
    _no_exception(at)
    assert at.session_state["refresh_token"] == 1, at.session_state["refresh_token"]
    after = at.session_state["screen_state"]
    assert after["token"] == 1, "새로고침 뒤에도 옛 검색 결과를 그대로 씁니다"
    assert after["results"] is not before["results"], "검색 결과가 새로 계산되지 않았습니다"
    assert len(after["results"]) == POOLS["kr"].size
    assert re.fullmatch(r"\d{2}:\d{2}:\d{2}", at.session_state["data_stamp"])

    # 시장 지도도 같은 규칙으로 다시 그린다
    at.button(key="mm_load").click().run()
    _no_exception(at)
    mm_before = at.session_state["mm_state"]
    assert mm_before["token"] == 1
    at.button(key="refresh_map").click().run()
    _no_exception(at)
    mm_after = at.session_state["mm_state"]
    assert at.session_state["refresh_token"] == 2
    assert mm_after["token"] == 2, "새로고침 뒤에도 옛 시장 지도를 그대로 씁니다"
    assert mm_after["snap"] is not mm_before["snap"], "시장 지도가 새로 수집되지 않았습니다"


def _trend_bars(days: int = 420, start: date = date(2025, 1, 6)) -> list:
    """테스트용 평일 일봉 — 완만한 상승 추세(주말은 건너뛴다)."""
    from data_fetcher import Bar

    out = []
    d = start
    i = 0
    while len(out) < days:
        if d.weekday() < 5:
            base = 100.0 + i * 0.4
            out.append(Bar(d, base, base + 1.2, base - 0.9, base + 0.5, 1000.0 + i))
            i += 1
        d += timedelta(days=1)
    return out


def _trend_intraday_bars(n: int = 320, start: datetime = datetime(2026, 12, 1, 9, 0)) -> list:
    """테스트용 15분봉 — 오르내리기를 되풀이해 RSI 교차가 여럿 생기게 만든다."""
    import math

    from data_fetcher import Bar

    out = []
    for i in range(n):
        base = 100.0 + 6.0 * math.sin(i / 6.0) + i * 0.02
        out.append(Bar(start + timedelta(minutes=15 * i),
                       base, base + 0.6, base - 0.5, base + 0.15, 100.0 + i))
    return out


def test_trend_indicators_unit() -> None:
    """📈 추세 차트 지표 — SMA·EMA·볼린저(20,2)·MACD(12,26,9)·일목 전환/기준선·주봉 묶기."""
    import statistics

    from data_fetcher import Bar
    from trend_chart import (
        BOLL_K, BOLL_N, KIJUN, TENKAN, bollinger, compute_indicators, ema, ichimoku,
        is_partial_week, macd, sma, to_weekly,
    )

    # SMA — 앞 n-1개는 None, 나머지는 구간 평균
    assert sma([1, 2, 3, 4, 5], 3) == [None, None, 2.0, 3.0, 4.0]

    # EMA — 첫 값은 앞 n개 단순평균(씨앗), 그 뒤로 2/(n+1) 가중
    vals = [1.0, 2.0, 3.0, 4.0, 5.0]
    line = ema(vals, 3)
    assert line[:2] == [None, None] and abs(line[2] - 2.0) < 1e-12
    k = 2 / 4
    assert abs(line[3] - (4.0 * k + 2.0 * (1 - k))) < 1e-12

    # 볼린저 (20, 2) — 값이 일정하면 폭이 0
    flat = [10.0] * 40
    mid, upper, lower = bollinger(flat)
    assert upper[-1] == lower[-1] == mid[-1] == 10.0
    # 1~20의 모집단 표준편차 × 2 만큼 벌어지는지
    series = [float(i) for i in range(1, 21)]
    mid, upper, lower = bollinger(series)
    sd = statistics.pstdev(series)
    assert abs(mid[-1] - 10.5) < 1e-12
    assert abs(upper[-1] - (10.5 + BOLL_K * sd)) < 1e-9
    assert abs(lower[-1] - (10.5 - BOLL_K * sd)) < 1e-9
    assert mid[BOLL_N - 2] is None, "20봉이 모자란 구간은 None이어야 합니다"

    # MACD (12, 26, 9) — 값이 일정하면 선·시그널·히스토그램 모두 0
    macd_line, signal, hist = macd([5.0] * 120)
    assert abs(macd_line[-1]) < 1e-9 and abs(signal[-1]) < 1e-9 and abs(hist[-1]) < 1e-9
    assert macd_line[24] is None, "26봉이 모자란 구간의 MACD선은 None이어야 합니다"
    assert hist[-1] == macd_line[-1] - signal[-1]

    # 일목 전환선(9)·기준선(26) = 최근 n봉 고가·저가 평균
    bars = _trend_bars(80)
    tenkan, kijun = ichimoku(bars)
    last = len(bars) - 1
    highs = [b.high for b in bars]
    lows = [b.low for b in bars]
    assert tenkan[TENKAN - 2] is None and kijun[KIJUN - 2] is None
    assert abs(tenkan[last] - ((max(highs[-TENKAN:]) + min(lows[-TENKAN:])) / 2)) < 1e-12
    assert abs(kijun[last] - ((max(highs[-KIJUN:]) + min(lows[-KIJUN:])) / 2)) < 1e-12

    # 일봉 → 주봉: 월~금 한 봉, 마지막 주는 진행 중 값
    week = [
        Bar(date(2026, 11, 23), 10.0, 11.0, 9.5, 10.5, 100),
        Bar(date(2026, 11, 24), 10.5, 13.0, 10.0, 12.0, 100),
        Bar(date(2026, 11, 25), 12.0, 12.5, 9.0, 9.5, 100),
        Bar(date(2026, 11, 26), 9.5, 10.0, 8.0, 8.5, 100),
        Bar(date(2026, 11, 27), 8.5, 12.5, 8.5, 12.0, 100),
        Bar(date(2026, 11, 30), 12.5, 14.0, 11.0, 13.0, 60),
        Bar(date(2026, 12, 1), 13.0, 13.5, 12.0, 12.2, 40),
    ]
    weekly = to_weekly(week)
    assert len(weekly) == 2, f"주봉 {len(weekly)}개(2개 기대)"
    first = weekly[0]
    assert first.date == date(2026, 11, 27)
    assert (first.open, first.high, first.low, first.close) == (10.0, 13.0, 8.0, 12.0)
    assert first.volume == 500
    second = weekly[1]
    assert second.date == date(2026, 12, 1)
    assert (second.open, second.high, second.low, second.close) == (12.5, 14.0, 11.0, 12.2)
    assert second.volume == 100
    assert is_partial_week(weekly) is True, "화요일에 끝난 주는 진행 중으로 표시돼야 합니다"
    assert is_partial_week(to_weekly(week[:5])) is False, "금요일로 끝난 주는 완결"

    # 한 번에 묶은 지표 — 봉과 길이가 같고, 충분한 봉이 있으면 상·중·하 순서가 맞는지
    ind = compute_indicators(weekly)
    assert len(ind["bb_upper"]) == len(weekly)
    weekly_long = to_weekly(_trend_bars(420))
    ind = compute_indicators(weekly_long)
    assert ind["bb_lower"][-1] <= ind["bb_mid"][-1] <= ind["bb_upper"][-1]
    assert len(ind["rsi"]) == len(weekly_long) and len(ind["rsi_signal"]) == len(weekly_long)


def test_trend_rsi_unit() -> None:
    """📈 RSI(14) — Wilder 평활·시그널(SMA14)·골든/데드크로스 봉·교차 문구."""
    from trend_chart import (
        RSI_N, RSI_SIGNAL_N, _sma_sparse, rsi, rsi_crosses, rsi_snapshot,
    )

    assert RSI_N == 14 and RSI_SIGNAL_N == 14

    # 계속 오르면 100, 계속 내리면 0, 변동이 없으면 50
    rising = [float(i) for i in range(1, 41)]
    line = rsi(rising)
    assert line[RSI_N - 1] is None and line[RSI_N] == 100.0, line[:16]
    falling = list(reversed(rising))
    assert rsi(falling)[-1] == 0.0
    assert rsi([5.0] * 40)[-1] == 50.0

    # Wilder 평활 — 첫 값은 14봉 단순평균, 다음 봉은 (이전×13 + 이번)/14
    closes = [44.34, 44.09, 44.15, 43.61, 44.33, 44.83, 45.10, 45.42, 45.84,
              46.08, 45.89, 46.03, 45.61, 46.28, 46.28, 46.00, 46.03, 46.41,
              46.22, 45.64]
    line = rsi(closes)
    diffs = [closes[i] - closes[i - 1] for i in range(1, 15)]
    gain = sum(d for d in diffs if d > 0) / 14
    loss = -sum(d for d in diffs if d < 0) / 14
    assert abs(line[14] - (100 - 100 / (1 + gain / loss))) < 1e-9, line[14]
    d = closes[15] - closes[14]
    gain2 = (gain * 13 + max(d, 0.0)) / 14
    loss2 = (loss * 13 + max(-d, 0.0)) / 14
    assert abs(line[15] - (100 - 100 / (1 + gain2 / loss2))) < 1e-9, line[15]

    # 시그널 = RSI의 14기간 단순이동평균(값이 있는 곳부터 평균)
    long_line = rsi(rising)
    sig = _sma_sparse(long_line, RSI_SIGNAL_N)
    first = RSI_N + RSI_SIGNAL_N - 1
    assert sig[first - 1] is None and sig[first] is not None, first
    assert abs(sig[first] - sum(long_line[RSI_N:first + 1]) / RSI_SIGNAL_N) < 1e-9

    # 교차 — 상향 돌파한 봉이 골든, 하향 이탈한 봉이 데드
    a = [None, 30.0, 36.0, 30.0, 20.0]
    b = [None, 34.0, 34.0, 34.0, 34.0]
    golden, dead = rsi_crosses(a, b)
    assert golden == [2] and dead == [3], (golden, dead)

    # 스냅샷 문구 — 최근 교차가 골든이면 ▲, 당봉이면 '이번 봉'
    snap = rsi_snapshot({"rsi": a + [24.0], "rsi_signal": b + [30.0]})
    assert snap.value == 24.0 and snap.cross == "dead", snap
    assert snap.bars_ago == 2 and "▼ 데드크로스" in snap.cross_text, snap.cross_text
    assert snap.zone_text == "침체"
    assert "▲ 골든" in rsi_snapshot({"rsi": a[:3], "rsi_signal": b[:3]}).cross_text
    assert rsi_snapshot({"rsi": [None], "rsi_signal": [None]}).value is None


def test_trend_figure_unit() -> None:
    """📈 심플 차트 — 캔들+20선+볼린저+MACD+RSI(14) 세 칸, 상세 선·화살표 마커."""
    from trend_chart import (
        CHART_HEIGHT, DISPLAY_BARS, DOWN as DOWN_COLOR, MA_PERIODS, RSI_N, RSI_SIGNAL_N,
        TENKAN, KIJUN, UP as UP_COLOR, build_trend_figure, legend_items, to_weekly,
    )

    bars = _trend_bars(420)
    fig = build_trend_figure(bars, "테스트", "주봉")
    kinds = [t.type for t in fig.data]
    assert kinds[0] == "candlestick", kinds
    names = [t.name for t in fig.data]
    # 기본 트레이스 8개(캔들·볼린저 2·20선·히스토그램·MACD·RSI·시그널) + 교차 화살표(있을 때만)
    base = {"캔들", "볼린저", f"볼린저(20,2)", "MA20", "MACD 히스토그램", "MACD",
            f"RSI({RSI_N})", f"RSI 시그널(SMA{RSI_SIGNAL_N})"}
    assert base <= set(names), names
    assert set(names) <= base | {"▲ 골든크로스", "▼ 데드크로스"}, names

    candle = fig.data[0]
    # 2026-12-18 한국식 등락색 — 상승 빨강 · 하락 파랑(민트·마젠타 폐기)
    assert candle.increasing.fillcolor == "#FF4D4D" == UP_COLOR, candle.increasing.fillcolor
    assert candle.decreasing.fillcolor == "#4DA3FF" == DOWN_COLOR, candle.decreasing.fillcolor
    assert len(candle.x) == DISPLAY_BARS["주봉"] == 52, f"화면 봉 수 {len(candle.x)}"

    assert names.count("MA20") == 1, names
    # 기본 가격 칸의 선은 20선·볼린저 상·하 세 개뿐
    price_lines = [t for t in fig.data[:4] if t.type == "scatter"]
    assert len(price_lines) == 3, names
    assert "MA5" not in names and "MA60" not in names and "MA120" not in names, names
    assert not any(name.startswith("전환선") for name in names), names
    assert any("볼린저" in name for name in names), names
    ma20 = [t for t in fig.data if t.name == "MA20"][0]
    assert ma20.line.width >= 2.4, "20선이 굵지 않습니다"
    # 영상 팁: 후행스팬·구름대(선행스팬)는 트레이스로도 없다
    for banned in ("후행", "구름", "선행", "Chikou", "Senkou"):
        assert not any(banned in str(name) for name in names), f"{banned} 트레이스가 있습니다: {names}"
    fill_traces = [t for t in fig.data if getattr(t, "fill", None) not in (None, "none")]
    assert len(fill_traces) == 1, "반투명 영역은 볼린저 하나뿐이어야 합니다"

    bars_trace = [t for t in fig.data if t.type == "bar"]
    assert len(bars_trace) == 1 and bars_trace[0].yaxis == "y2", "MACD 히스토그램이 아래 칸에 없습니다"
    assert fig.layout.yaxis2 is not None
    # RSI는 세 번째 칸(0~100)이고 30·70 가이드 점선이 있다
    rsi_trace = [t for t in fig.data if t.name == f"RSI({RSI_N})"][0]
    assert rsi_trace.yaxis == "y3", rsi_trace.yaxis
    assert tuple(fig.layout.yaxis3.range) == (0, 100), fig.layout.yaxis3.range
    guides = [s for s in fig.layout.shapes if getattr(s, "y0", None) in (30.0, 70.0)]
    assert len({s.y0 for s in guides}) == 2, [getattr(s, "y0", None) for s in fig.layout.shapes]
    assert all(s.line.dash == "dot" for s in guides), "30·70 가이드는 점선이어야 합니다"

    assert fig.layout.showlegend is False, "기본 범례는 끄고 색점 줄로 대신합니다"
    assert fig.layout.height == CHART_HEIGHT and 560 <= CHART_HEIGHT <= 600, CHART_HEIGHT

    # 범례 — 심플 7개(20선·밴드·MACD + RSI 2 + 화살표 2), 상세는 예전 9개 + RSI 4
    simple = legend_items()
    assert len(simple) == 7, simple
    assert dict(simple)["20선(중심)"].startswith("#")
    assert dict(simple)["▲ 골든"] == "#FF4D4D" and dict(simple)["▼ 데드"] == "#4DA3FF", simple
    detail_names = [label for label, _ in legend_items(True)]
    for n in MA_PERIODS:
        assert f"MA{n}" in detail_names, detail_names
    assert len(detail_names) == 13, detail_names

    # 상세 선을 켜면 예전 알상무 세팅 전체 + RSI 칸
    full = build_trend_figure(bars, "테스트", "주봉", detail=True)
    full_names = [t.name for t in full.data]
    assert 14 <= len(full.data) <= 16, full_names
    for n in MA_PERIODS:
        assert f"MA{n}" in full_names, full_names
    assert any(name.startswith(f"전환선({TENKAN})") for name in full_names), full_names
    assert any(name.startswith(f"기준선({KIJUN})") for name in full_names), full_names
    assert "시그널" in full_names, full_names

    # 일봉이면 주말 빈칸을 지우고 90봉, 주봉이면 52봉 그대로
    weekly = build_trend_figure(to_weekly(bars), "테스트", "주봉")
    daily = build_trend_figure(bars, "테스트", "일봉")
    assert not weekly.layout.xaxis.rangebreaks, "주봉에 주말 rangebreaks가 걸렸습니다"
    assert daily.layout.xaxis.rangebreaks, "일봉에 주말 빈칸 제거가 없습니다"
    assert len(daily.data[0].x) == DISPLAY_BARS["일봉"] == 90, len(daily.data[0].x)


def test_trend_intraday_unit() -> None:
    """📈 15분봉 — KST datetime·96봉·카테고리 축·RSI 교차 화살표·선물 심볼."""
    from trend_chart import (
        DISPLAY_BARS, INTRADAY_FUTURES, RSI_N, build_trend_figure, find_symbol,
        intraday_name, intraday_targets, judge_trend, resolve_trend_symbol, summarize,
    )

    bars = _trend_intraday_bars(320)
    assert all(isinstance(b.date, datetime) for b in bars[:3])

    summary = summarize(bars, "15분봉")
    assert summary["partial"] is False, "15분봉에 '이번 주 진행 중'이 붙었습니다"
    assert summary["rsi"].value is not None
    assert summary["ma_state"][0].startswith("20봉선"), summary["ma_state"]

    verdict = judge_trend(bars, "15분봉")
    assert verdict.timeframe == "15분봉" and verdict.total == 4, verdict.score_text
    assert verdict.rsi is not None and verdict.rsi.value is not None
    assert verdict.action

    fig = build_trend_figure(bars, "테스트", "15분봉")
    candle = fig.data[0]
    assert len(candle.x) == DISPLAY_BARS["15분봉"] == 96, len(candle.x)
    assert isinstance(candle.x[0], str) and len(candle.x[0]) == 11, candle.x[0]
    assert fig.layout.xaxis.type == "category", fig.layout.xaxis.type
    assert not fig.layout.xaxis.rangebreaks, "15분봉에 주말 rangebreaks가 걸렸습니다"
    assert tuple(fig.layout.yaxis3.range) == (0, 100)

    names = [t.name for t in fig.data]
    assert "▲ 골든크로스" in names and "▼ 데드크로스" in names, names
    for name, symbol, color in (("▲ 골든크로스", "triangle-up", "#FF4D4D"),
                                ("▼ 데드크로스", "triangle-down", "#4DA3FF")):
        trace = [t for t in fig.data if t.name == name][0]
        assert trace.marker.symbol == symbol and trace.marker.color == color, name
        assert trace.mode == "markers" and trace.yaxis == "y3", name
        assert all(0 <= yv <= 100 for yv in trace.y), name

    # 미국 3대 지수 15분봉은 24시간 선물을 먼저 본다(4번 탭과 같은 심볼)
    assert INTRADAY_FUTURES["S&P500"][0] == "ES=F"
    assert intraday_targets(find_symbol("S&P500"))[0] == "ES=F"
    assert intraday_targets(find_symbol("나스닥100"))[0] == "NQ=F"
    assert intraday_targets(find_symbol("다우"))[0] == "YM=F"
    assert intraday_name(find_symbol("S&P500")) == "S&P500 선물 (ES=F)"
    assert intraday_targets(find_symbol("코스피")) == ["^KS11"], intraday_targets(find_symbol("코스피"))
    # 국내 종목은 네이버 6자리 코드만 있어 .KS·.KQ로 Yahoo 심볼을 찾는다
    kr = resolve_trend_symbol("삼성전자")
    assert intraday_targets(kr) == ["005930.KS", "005930.KQ"], intraday_targets(kr)


def test_trend_judge_unit() -> None:
    """📈 롱/숏 판정 — 4기준 점수·임계값·주봉/일봉 대조·볼린저 위치."""
    from data_fetcher import Bar
    from trend_chart import (
        CRITERIA_LABELS, band_position, contrast_line, judge_trend, pair_labels,
    )

    up = _trend_bars(420)
    v = judge_trend(up, "주봉")
    assert [r.label for r in v.rows] == list(CRITERIA_LABELS), [r.label for r in v.rows]
    assert v.total == 4 and v.long + v.short == 4, v.score_text
    assert v.long == 4 and v.short == 0, v.score_text
    assert v.verdict == "long" and v.headline.startswith("📈"), v.headline
    assert v.rsi is not None and v.rsi.value is not None, v.rsi
    assert "롱 4 / 4" in v.score_text and "숏 0 / 4" in v.score_text, v.score_text
    assert v.action and "분할 매수" in v.action, v.action

    # 같은 지수를 위아래로 뒤집으면(고가↔저가, 종가 대칭 이동) 숏 우위
    base = up[0].close
    down = [Bar(b.date, 2 * base - b.open, 2 * base - b.low, 2 * base - b.high,
                2 * base - b.close, b.volume) for b in up]
    vd = judge_trend(down, "일봉")
    assert vd.short == 4 and vd.long == 0, vd.score_text
    assert vd.verdict == "short" and vd.headline.startswith("📉"), vd.headline
    assert "분할 매도" in vd.action, vd.action

    # 일봉(위) vs 주봉(아래)이 엇갈리면 대조 문구가 방향을 설명한다
    line, tone = contrast_line(v, vd)
    assert "주봉 롱" in line and "일봉 숏" in line and tone == "long", line
    assert pair_labels(v, vd) == ("롱 우위", "단기 숏 조정"), pair_labels(v, vd)
    line2, _ = contrast_line(vd, v)
    assert "단기 반등" in line2, line2

    # 볼린저 위치 — 과열/안착/반등 시도
    assert band_position(1.2).state.startswith("상단 돌파"), band_position(1.2)
    assert band_position(0.9).state == "상단 과열 주의", band_position(0.9)
    assert band_position(0.5).state == "중단 안착", band_position(0.5)
    assert band_position(0.1).state == "하단 반등 시도", band_position(0.1)
    assert band_position(None) is None
    assert v.band is not None and v.band.label == "볼린저 밴드"


def test_trend_strength_unit() -> None:
    """📈 추세 강도 — 4/4 강한 롱 · 3/4 롱 · 2/4 중립 · 1/4 숏 · 0/4 강한 숏."""
    from data_fetcher import Bar
    from trend_chart import (
        headline_for, judge_trend, pair_labels, pair_strength_labels, strength_of,
    )

    expect = {
        4: ("strong_long", "강한 롱", "롱4", 4, "long", "📈", "🔥"),
        3: ("long", "롱", "롱3", 3, "long", "📈", ""),
        2: ("neutral", "중립", "중립", 2, "neutral", "⚖", ""),
        1: ("short", "숏", "숏3", 3, "short", "📉", ""),
        0: ("strong_short", "강한 숏", "숏4", 4, "short", "📉", "❄️"),
    }
    for long_n, (key, label, badge, level, tone, emoji, spike) in expect.items():
        s = strength_of(long_n, 4)
        assert (s.key, s.label, s.badge, s.level, s.tone) == \
            (key, label, badge, level, tone), s
        assert s.css == f"s{level}", s.css
        assert len(s.color) == 7 and s.color.startswith("#"), s.color
        head = headline_for(long_n, 4)
        assert head.startswith(emoji), head
        assert label in head and f"({long_n}/4)" in head, head
        if spike:
            assert spike in head, head

    # 강도 4(진한 색)와 강도 3(밝은 색)은 서로 다른 색이다
    assert strength_of(4, 4).color != strength_of(3, 4).color
    assert strength_of(0, 4).color != strength_of(1, 4).color
    # 기준 수가 4가 아니어도 비율로 같은 규칙, 점수가 없으면 '-'
    assert strength_of(2, 3).key == "long" and strength_of(1, 3).key == "short"
    assert strength_of(2, 2).key == "strong_long" and strength_of(0, 3).key == "strong_short"
    assert strength_of(0, 0).key == "none" and strength_of(None, 4).key == "none"

    # 실제 판정 — 위로 가는 합성 봉은 4/4 강한 롱, 뒤집으면 0/4 강한 숏
    up = _trend_bars(420)
    v = judge_trend(up, "주봉")
    assert v.long == 4 and v.strength.key == "strong_long", v.score_text
    assert "강한 롱 (4/4)" in v.headline and v.strength_text == "강한 롱 (4/4)", v.headline
    base = up[0].close
    down = [Bar(b.date, 2 * base - b.open, 2 * base - b.low, 2 * base - b.high,
                2 * base - b.close, b.volume) for b in up]
    vd = judge_trend(down, "일봉")
    assert vd.strength.key == "strong_short" and "강한 숏 (0/4)" in vd.headline, vd.headline
    # 대조 칩은 강도 이름을 담되 숫자는 점수 줄에만 둔다(기존 pair_labels는 그대로)
    assert pair_strength_labels(v, vd) == ("강한 롱", "단기 강한 숏"), \
        pair_strength_labels(v, vd)
    assert pair_labels(v, vd) == ("롱 우위", "단기 숏 조정"), pair_labels(v, vd)


def test_trend_chart_tab() -> None:
    """📈 추세 차트 탭 — 그리기 → 판정 카드·심플 차트, 주기·지수 전환, 종목 검색, 새로고침."""
    import json

    at = AppTest.from_file(APP, default_timeout=300)
    at.run()
    _no_exception(at)
    # 처음에는 아무것도 조회하지 않는다(탭만 열어도 네트워크를 건드리지 않음)
    assert len(at.get("plotly_chart")) == 0, "첫 로드에 추세 차트를 그렸습니다"
    # 알약은 주요 지수 6개만 — 개별 종목은 검색창으로
    pills = at.get("pills")[0]
    assert list(pills.options) == ["코스피", "코스닥", "코스피200", "나스닥100", "S&P500", "다우"], pills.options
    assert "삼성전자" not in list(pills.options), "개별 종목 알약이 남아 있습니다"
    assert at.text_input(key="tc_query").placeholder.startswith("종목 직접 검색"), \
        at.text_input(key="tc_query").placeholder
    assert any("차트 그리기" in str(i.value) for i in at.info) or at.session_state.get("tc_state") is None

    at.button(key="tc_load").click().run()
    _no_exception(at)
    charts = at.get("plotly_chart")
    assert len(charts) == 1, f"추세 차트 {len(charts)}개"
    spec = json.loads(charts[0].proto.spec)
    assert spec["data"][0]["type"] == "candlestick", spec["data"][0]["type"]
    trace_names = [d.get("name") for d in spec["data"]]
    assert "RSI(14)" in trace_names and "RSI 시그널(SMA14)" in trace_names, trace_names
    assert 8 <= len(spec["data"]) <= 10, len(spec["data"])
    assert spec["layout"]["height"] == 580, spec["layout"]["height"]

    body = " ".join(str(m.value) for m in at.markdown)
    for token in ("tc-head", "tc-price", "tc-verdict", "tc-vd-title", "tc-vd-action",
                  "tc-lg", "20선(중심)", "볼린저 상·하단", "RSI(14)", "롱", "숏",
                  "20선 위치", "60선 추세", "일목 전환·기준", "MACD",
                  "볼린저 밴드 위치", "주봉 ·", "일봉 ·", "코스피"):
        assert token in body, f"화면에 '{token}' 없음"
    # 판정 제목·칩에 강도가 실리고, 점수 옆에 강도 미터가 붙는다
    assert re.search(r"(강한 롱|강한 숏|롱|숏|중립) \(\d/4\)", body), body[:400]
    assert re.search(r"(주봉|일봉) · (강한 롱|강한 숏|롱|숏|중립)", body), body[:400]
    assert "tc-pips" in body, "강도 미터가 없습니다"
    assert at.session_state["tc_state"]["timeframe"] == "주봉"
    assert at.session_state["tc_state"]["symbol"] == "코스피"

    # 주기를 바꾸면 버튼 없이 바로 다시 계산한다
    at.button_group(key="tc_tf").set_value("일봉").run()
    _no_exception(at)
    assert at.session_state["tc_state"]["timeframe"] == "일봉"
    daily = json.loads(at.get("plotly_chart")[0].proto.spec)
    assert daily["layout"]["xaxis"]["rangebreaks"], "일봉인데 주말 빈칸이 남아 있습니다"
    assert "일봉 기준" in " ".join(str(m.value) for m in at.markdown)

    # 상세 선을 켜면 예전 알상무 세팅 + RSI 칸
    at.toggle(key="tc_detail").set_value(True).run()
    _no_exception(at)
    detail = json.loads(at.get("plotly_chart")[0].proto.spec)
    assert 14 <= len(detail["data"]) <= 16, len(detail["data"])
    body = " ".join(str(m.value) for m in at.markdown)
    for token in ("MA5", "MA60", "MA120", "전환선(9)", "기준선(26)", "시그널"):
        assert token in body, f"상세 선 '{token}' 없음"

    # 15분봉 — RSI 칸·교차 화살표·선물 표기가 그대로 뜨고, 버튼 없이 다시 그린다
    at.button_group(key="tc_tf").set_value("15분봉").run()
    _no_exception(at)
    assert at.session_state["tc_state"]["timeframe"] == "15분봉"
    spec = json.loads(at.get("plotly_chart")[0].proto.spec)
    assert spec["layout"]["height"] == 580
    names = [d.get("name") for d in spec["data"]]
    assert "RSI(14)" in names, names
    body = " ".join(str(m.value) for m in at.markdown)
    assert "15분봉 기준" in body, body[:300]
    assert "15분봉 ·" in body and "일봉 ·" in body, body[:300]

    # 다시 일봉으로 돌아온다
    at.button_group(key="tc_tf").set_value("일봉").run()
    _no_exception(at)
    assert at.session_state["tc_state"]["timeframe"] == "일봉"

    # 개별 종목은 검색창으로 — 입력하면 그 종목의 판정·차트로 바뀐다
    at.text_input(key="tc_query").set_value("삼성전자").run()
    _no_exception(at)
    state = at.session_state["tc_state"]
    assert state["symbol"] == "삼성전자" and state["mode"] == "search", state
    body = " ".join(str(m.value) for m in at.markdown)
    assert "삼성전자" in body and "tc-verdict" in body, body[:200]
    assert len(at.get("plotly_chart")) == 1

    # 검색 뒤에도 지수 알약을 누르면 그 지수로 돌아온다
    at.pills(key="tc_pill").set_value("코스닥").run()
    _no_exception(at)
    assert at.session_state["tc_state"]["symbol"] == "코스닥"
    assert at.session_state["tc_state"]["mode"] == "index"

    # 새로고침을 누르면 그린 차트를 버리고 다시 그리기 전 상태로 돌아간다
    at.button(key="refresh_trend").click().run()
    _no_exception(at)
    assert "tc_state" not in at.session_state, "새로고침 뒤에도 옛 차트 상태가 남아 있습니다"
    assert len(at.get("plotly_chart")) == 0, "새로고침 뒤에도 옛 차트가 그려집니다"


def test_trend_scan() -> None:
    """📈 롱/숏 스캔 — 주요 지수 6개만, 주봉·일봉 판정 표."""
    from trend_chart import SYMBOL_NAMES, TREND_SYMBOLS, scan_long_short

    assert len(TREND_SYMBOLS) == 6, [s.name for s in TREND_SYMBOLS]
    assert all(s.market.endswith("지수") for s in TREND_SYMBOLS), [s.market for s in TREND_SYMBOLS]
    rows = scan_long_short()
    assert len(rows) == 6, len(rows)
    assert [r["name"] for r in rows] == list(SYMBOL_NAMES), [r["name"] for r in rows]
    for row in rows:
        assert row["error"] == "", f"{row['name']} 조회 실패: {row['error']}"
        for tf in ("weekly", "daily"):
            v = row[tf]
            assert v.verdict in {"long", "short", "neutral"}, v.verdict
            assert v.total == 4 and v.long + v.short == 4, v.score_text

    # 탭에서 토글을 켜면 표로 그린다(5분 캐시)
    at = AppTest.from_file(APP, default_timeout=300)
    at.run()
    at.toggle(key="tc_scan_open").set_value(True).run()
    _no_exception(at)
    body = " ".join(str(m.value) for m in at.markdown)
    assert "tc-scan-wrap" in body, "스캔표가 없습니다"
    table = body[body.find("tc-scan-wrap"):]
    table = table[:table.find("</table>")]
    for name in SYMBOL_NAMES:
        assert name in table, f"스캔표에 {name} 없음"
    assert "삼성전자" not in table, "스캔표에 개별 종목이 남아 있습니다"


def test_trend_chart_real() -> None:
    """📈 추세 차트 실데이터 — 코스피·삼성전자(검색)·나스닥100 일봉 → 주봉·지표·판정."""
    from trend_chart import (
        MIN_TREND_BARS, compute_indicators, judge_trend, load_bars, resolve_trend_symbol,
        summarize, to_weekly,
    )

    for name in ("코스피", "삼성전자", "나스닥100"):
        sym = resolve_trend_symbol(name)
        assert sym.name, name
        bars, source = load_bars(sym)
        assert len(bars) >= MIN_TREND_BARS, f"{name} 일봉 {len(bars)}개"
        assert bars[-1].date >= date.today() - timedelta(days=10), (
            f"{name} 최근 봉 {bars[-1].date}")
        weekly = to_weekly(bars)
        ratio = len(weekly) / len(bars)
        assert 0.15 < ratio < 0.25, f"{name} 주봉 비율 {ratio:.2f}"
        for bar in weekly[-3:]:
            assert bar.low <= min(bar.open, bar.close), f"{name} 주봉 저가 오류"
            assert bar.high >= max(bar.open, bar.close), f"{name} 주봉 고가 오류"
        summary = summarize(weekly, "주봉")
        assert summary["close"] == weekly[-1].close
        assert summary["ma_state"] and summary["macd_state"], summary
        ind = compute_indicators(weekly)
        i = len(weekly) - 1
        assert ind["bb_lower"][i] <= ind["bb_mid"][i] <= ind["bb_upper"][i]
        assert ind["ma5"][i] is not None and ind["tenkan"][i] is not None
        verdict = judge_trend(weekly, "주봉")
        assert verdict.total == 4 and verdict.long + verdict.short == 4, verdict.score_text
        assert verdict.headline[:1] in {"📈", "📉", "⚖"}, verdict.headline


def test_trend_intraday_real() -> None:
    """📈 15분봉 실데이터 — 코스피(^KS11)·S&P500 선물(ES=F) 최근 봉·판정·RSI·차트."""
    from trend_chart import (
        DISPLAY_BARS, INTRADAY_TF, build_trend_figure, find_symbol, judge_trend,
        load_intraday_bars, summarize,
    )

    for name, symbol in (("코스피", "^KS11"), ("S&P500", "ES=F")):
        sym = find_symbol(name)
        bars, source = load_intraday_bars(sym)
        assert len(bars) >= 60, f"{name} 15분봉 {len(bars)}봉"
        assert symbol in source, source
        assert isinstance(bars[-1].date, datetime), bars[-1].date
        assert bars[-1].date >= datetime.now() - timedelta(days=7), bars[-1].date
        assert all(b.low <= min(b.open, b.close) and b.high >= max(b.open, b.close)
                   for b in bars[-5:]), f"{name} 15분봉 고저 오류"

        verdict = judge_trend(bars, INTRADAY_TF)
        assert verdict.total == 4 and verdict.long + verdict.short == 4, verdict.score_text
        assert verdict.rsi is not None and verdict.rsi.value is not None, verdict.rsi
        assert verdict.timeframe == INTRADAY_TF

        summary = summarize(bars, INTRADAY_TF)
        assert summary["close"] == bars[-1].close
        fig = build_trend_figure(bars, name, INTRADAY_TF)
        assert len(fig.data[0].x) == min(DISPLAY_BARS[INTRADAY_TF], len(bars))
        assert tuple(fig.layout.yaxis3.range) == (0, 100)


def test_widget_json_m15_unit() -> None:
    """📱 위젯 JSON — 15분봉 판정(m15·m15_score)·실패 시 '-' fallback·배지 3개 소스 가드."""
    import update_widget_json as uw
    import trend_chart
    from trend_chart import find_symbol, judge_trend, to_weekly

    daily = _trend_bars(420)
    intraday = _trend_intraday_bars(320)
    original = (trend_chart.load_timeframes, trend_chart.load_intraday_bars)
    try:
        trend_chart.load_timeframes = lambda sym: (daily, to_weekly(daily), "테스트")
        trend_chart.load_intraday_bars = lambda sym: (intraday, "테스트 15m")
        item = uw.build_item(find_symbol("코스피"))
        expect = judge_trend(intraday, "15분봉")
        assert item["m15"] == uw.SHORT_LABELS[expect.verdict], item
        assert item["m15_score"] == f"{expect.long}/{expect.total}", item
        assert set(item) >= {"weekly", "weekly_score", "daily", "daily_score",
                             "m15", "m15_score", "price", "chg"}, item
        assert item["m15_score"].endswith("/4"), item
        # 강도 배지도 JSON에 실린다 — 위젯이 점수 없이도 강도를 바로 쓴다
        assert item["m15_strength"] == expect.strength.badge, item
        for key in ("weekly_strength", "daily_strength"):
            assert item[key] in {"롱4", "롱3", "중립", "숏3", "숏4"}, item

        # 15분봉 조회가 실패해도 주봉·일봉과 나머지 항목은 그대로 남는다
        def boom(sym):
            raise trend_chart.TrendChartError("15분봉 없음")

        trend_chart.load_intraday_bars = boom
        item = uw.build_item(find_symbol("S&P500"))
        assert item["m15"] == "-" and item["m15_score"] == "", item
        assert item["m15_strength"] == "-", item
        assert item["weekly"] in {"롱", "숏", "중립"} and item["daily_score"], item
    finally:
        trend_chart.load_timeframes, trend_chart.load_intraday_bars = original

    # 위젯 코드: 애플·토스 다크 — 그라데이션 + 고정 폭 칸(주·일·15) + 틴트 캡슐
    src = (ROOT / "widget_scriptable.js").read_text(encoding="utf-8")
    assert "LinearGradient" in src and '"#0A0E17"' in src and '"#121926"' in src, \
        "배경 다크 그라데이션이 없습니다"
    assert 'SHORT_NAMES' in src and '"나스닥100": "나스닥"' in src, src[:200]
    # 컬럼 헤더와 배지가 같은 고정 폭 칸을 쓴다(세로 정렬)
    for head in ('addHeadCell(cols, "주"', 'addHeadCell(cols, "일"', 'addHeadCell(cols, "15"'):
        assert head in src, head
    assert 'addBadgeCell(row, item.weekly' in src
    assert 'addBadgeCell(row, item.daily' in src
    assert 'addBadgeCell(row, item.m15 || "-"' in src
    assert "cell.size = new Size(width, height)" in src and "cellW" in src, "고정 폭 칸 정렬이 없습니다"
    # 틴트 캡슐 — 기호+강도 숫자, 롱 레드 / 숏 블루, 강도별 알파
    assert '"롱4": { label: "▲4"' in src and '"숏4": { label: "▼4"' in src, src[:400]
    assert '"롱3": { label: "▲3"' in src and '"숏3": { label: "▼3"' in src, src[:400]
    assert '"#F04452"' in src and '"#3182F6"' in src, "롱 레드·숏 블루 틴트가 사라졌습니다"
    assert '"#FF5A67"' in src and '"#FF8A93"' in src, "롱 글씨 색이 사라졌습니다"
    assert '"#4DA1FF"' in src and '"#7AB3FF"' in src, "숏 글씨 색이 사라졌습니다"
    assert 'a: 0.26' in src and 'a: 0.28' in src and 'a: 0.14' in src, "강도별 틴트 알파가 없습니다"
    assert "function strengthKey(" in src and "TONE[key] || TONE" in src, "점수 fallback이 없습니다"
    assert 'item.weekly_score' in src and 'item.m15_score' in src, "점수 fallback이 없습니다"
    assert 'weekly_strength' in src and 'm15_strength' in src, "미리 계산된 강도를 안 읽습니다"
    assert "lineLimit = 1" in src and "minimumScaleFactor" in src, "줄바꿈 방지가 없습니다"
    assert "refreshAfterDate" in src and "Script.setWidget" in src and "Script.complete()" in src

    # 중간 위젯(2단) — 오른쪽 페어 괴리율은 위젯이 야후 차트를 직접 받아 계산한다
    for label in ('"S&P/나스"', '"나스/다우"', '"S&P/다우"'):
        assert label in src, f"한글 페어명이 없습니다: {label}"
    assert 'PAIR_ROWS' in src and 'SPOT_SYMBOLS' in src and 'FUT_SYMBOLS' in src
    assert '"^GSPC"' in src and '"^NDX"' in src and '"^DJI"' in src, "현물 지수 심볼이 없습니다"
    assert "query1.finance.yahoo.com/v8/finance/chart/" in src, "야후 차트 조회가 없습니다"
    assert "Promise.all" in src, "세 심볼 병렬 조회가 없습니다"
    assert "function rsiWilder(" in src and "MA_WINDOW = 20" in src and "RSI_PERIOD = 14" in src
    assert "GAP_LOW = -1.0" in src and "GAP_HIGH = 1.0" in src, "눌림·과열 기준선이 없습니다"
    assert "RSI_LOW = 35" in src and "RSI_HIGH = 65" in src, "RSI 강조 기준이 없습니다"
    assert "usRegularSession" in src and "spotFresh" in src, "본장 현물 자동 전환이 없습니다"
    assert "시세 대기" in src, "네트워크 실패 문구가 없습니다"
    assert "w.presentMedium()" in src and "presentSmall" not in src, "미리보기는 medium"


# Scriptable API 목 — 위젯 스크립트를 실제로 돌려 트리(행·칸 폭·색·글자)를 확인한다
WIDGET_SHIM = r"""
var __W = null;
var __REQS = [];
class Size { constructor(w, h) { this.width = w; this.height = h; } }
class Color {
  constructor(hex, alpha) { this.hex = String(hex); this.alpha = alpha === undefined ? 1 : alpha; }
  static dynamic(a, b) { return new Color(a); }
}
class Font {
  constructor(size, weight, mono) { this.size = size; this.weight = weight; this.mono = !!mono; }
  static systemFont(s) { return new Font(s, "regular", false); }
  static lightSystemFont(s) { return new Font(s, "light", false); }
  static mediumSystemFont(s) { return new Font(s, "medium", false); }
  static semiboldSystemFont(s) { return new Font(s, "semibold", false); }
  static boldSystemFont(s) { return new Font(s, "bold", false); }
  static heavySystemFont(s) { return new Font(s, "heavy", false); }
  static regularMonospacedSystemFont(s) { return new Font(s, "regular", true); }
  static mediumMonospacedSystemFont(s) { return new Font(s, "medium", true); }
  static semiboldMonospacedSystemFont(s) { return new Font(s, "semibold", true); }
  static boldMonospacedSystemFont(s) { return new Font(s, "bold", true); }
}
class LinearGradient { constructor() { this.colors = []; this.locations = []; } }
class Node {
  constructor(kind) {
    this.kind = kind; this.children = []; this.pad = [0, 0, 0, 0]; this.spacing = 0;
    this.center = false; this.dir = kind === "widget" ? "v" : "h"; this._size = null;
    this.bg = null; this.grad = null; this.cornerRadius = 0; this.borderWidth = 0; this.border = null;
    this.text = null; this.font = null; this.tc = null; this.lineLimit = 0; this.scale = 1;
    this.align = kind === "text" ? "left" : null;
  }
  get backgroundColor() { return this.bg; } set backgroundColor(v) { this.bg = v; }
  get backgroundGradient() { return this.grad; } set backgroundGradient(v) { this.grad = v; }
  get textColor() { return this.tc; } set textColor(v) { this.tc = v; }
  get minimumScaleFactor() { return this.scale; } set minimumScaleFactor(v) { this.scale = v; }
  get borderColor() { return this.border; } set borderColor(v) { this.border = v; }
  setPadding(t, l, b, r) { this.pad = [t, l, b, r]; }
  centerAlignContent() { this.center = true; }
  layoutHorizontally() { this.dir = "h"; }
  layoutVertically() { this.dir = "v"; }
  centerAlignText() { this.align = "center"; }
  leftAlignText() { this.align = "left"; }
  rightAlignText() { this.align = "right"; }
  addStack() { const n = new Node("stack"); this.children.push(n); return n; }
  addText(s) {
    const n = new Node("text");
    n.text = String(s); n.font = Font.systemFont(12); n.tc = new Color("#ffffff");
    n.align = this.dir === "v" ? "left" : "center";
    this.children.push(n); return n;
  }
  addSpacer(len) {
    const n = new Node("spacer");
    n.len = (len === undefined || len === null) ? null : len;
    this.children.push(n); return n;
  }
  get size() { return this._size; } set size(v) { this._size = v; }
}
class ListWidget extends Node { constructor() { super("widget"); this.dir = "v"; } }
class Request {
  constructor(url) { this.url = url; this.timeoutInterval = 0; this.headers = {}; }
  async loadJSON() {
    const m = String(this.url).match(/\/chart\/([^?]+)/);
    if (m) {
      __REQS.push(this.url);
      const sym = decodeURIComponent(m[1]);
      if (!Object.prototype.hasOwnProperty.call(__CHARTS, sym)) throw new Error("no data " + sym);
      return __CHARTS[sym];
    }
    return __DATA;
  }
}
var Script = { setWidget(w) { __W = w; }, complete() {} };
var config = { widgetFamily: __FAMILY, runsInWidget: true };
var __DATA = __PAYLOAD;
var __CHARTS = __CHARTS_JSON;
if (__NOW_MS) { Date.now = function () { return __NOW_MS; }; }
function flat(n, out) {
  out.push({
    kind: n.kind, dir: n.dir, w: n.size ? n.size.width : 0, h: n.size ? n.size.height : 0,
    pad: n.pad, bg: n.bg ? n.bg.hex : null, alpha: n.bg ? n.bg.alpha : null,
    grad: n.grad ? n.grad.colors.map((c) => c.hex) : null,
    radius: n.cornerRadius, text: n.text, color: n.tc ? n.tc.hex : null,
    f: n.font ? n.font.size : null, align: n.align,
  });
  for (const c of n.children) flat(c, out);
  return out;
}
"""


# ── 중간 위젯 검증용 가짜 일봉 (결정적 · 눌림/과열/중립 세 자리를 모두 만든다) ──
def _widget_pair_arrays() -> dict:
    """지수 세 개의 종가 64개 — 페어 세 쌍이 눌림·과열·중립에 하나씩 걸리게 만든다."""
    import math

    n = 64

    def ratio(kick: float, amp: float) -> list:
        out = []
        for i in range(n):
            v = 1 + amp * math.sin(i * 1.3)
            if i >= n - 5:
                v += kick * (i - (n - 5) + 1) / 5
            out.append(v)
        return out

    q = ratio(0.018, 0.0015)     # 나스/다우 — 끝에서 +1.5% 튀어 과열·RSI 높음
    s = ratio(-0.004, 0.0012)    # S&P/다우 — 끝에서 -0.3% 내려 중립
    ym = [round(47000 * (1 + 0.004 * math.sin(i * 0.7)), 2) for i in range(n)]
    nq = [round(y * r, 2) for y, r in zip(ym, q)]
    sp = [round(y * r, 2) for y, r in zip(ym, s)]
    sox = [round(y * r, 2) for y, r in zip(nq, ratio(-0.010, 0.0009))]   # 반도/나스 — 눌림
    return {"^GSPC": sp, "^NDX": nq, "^DJI": ym, "^SOX": sox,
            "ES=F": sp, "NQ=F": nq, "YM=F": ym}


def _widget_chart(closes: list, market_time: int, start: int = 1764000000) -> dict:
    """야후 chart 응답 모양 — 일봉 64개 + meta.regularMarketTime."""
    times = [start + i * 86400 for i in range(len(closes))]
    return {
        "chart": {
            "result": [{
                "meta": {
                    "symbol": "MOCK",
                    "regularMarketTime": market_time,
                    "currentTradingPeriod": {
                        "regular": {"start": market_time - 3600, "end": market_time + 3600},
                    },
                },
                "timestamp": times,
                "indicators": {"quote": [{"close": list(closes)}]},
            }],
            "error": None,
        }
    }


def _wilder_rsi(values: list, period: int = 14) -> float:
    """futures_pair._rsi_wilder와 같은 식 — 위젯 계산과 대조한다."""
    gains = [max(values[i] - values[i - 1], 0.0) for i in range(1, period + 1)]
    losses = [max(values[i - 1] - values[i], 0.0) for i in range(1, period + 1)]
    avg_gain = sum(gains) / period
    avg_loss = sum(losses) / period
    for i in range(period + 1, len(values)):
        diff = values[i] - values[i - 1]
        avg_gain = (avg_gain * (period - 1) + max(diff, 0.0)) / period
        avg_loss = (avg_loss * (period - 1) + max(-diff, 0.0)) / period
    if avg_loss <= 0:
        return 100.0 if avg_gain > 0 else 50.0
    return 100.0 - 100.0 / (1.0 + avg_gain / avg_loss)


def _pair_expected(base: list, quote: list) -> tuple:
    """20일선 괴리율·Wilder RSI(14)·상태·강조 여부 (futures_pair 기준)."""
    ratio = [a / b for a, b in zip(base, quote)]
    ma20 = sum(ratio[-20:]) / 20
    gap = (ratio[-1] / ma20 - 1) * 100
    rsi = _wilder_rsi(ratio)
    if gap <= -1.0:
        state = "눌림"
    elif gap >= 1.0:
        state = "과열"
    else:
        state = "중립"
    hot = (state == "눌림" and rsi <= 35) or (state == "과열" and rsi >= 65)
    return gap, rsi, state, hot


def test_widget_script_runs() -> None:
    """📱 위젯 스크립트 실행 — small 그대로, medium은 2단(지수 4줄 + 페어 3장)."""
    try:
        import quickjs
    except ImportError:
        print("      (quickjs 없음 — 실행 검증 건너뜀)")
        return

    import json as _json
    import urllib.parse
    from datetime import datetime, timezone

    src = (ROOT / "widget_scriptable.js").read_text(encoding="utf-8")
    payload = (ROOT / "data" / "trend_widget.json").read_text(encoding="utf-8")
    data = _json.loads(payload)
    short = {"나스닥100": "나스닥", "S&P500": "S&P", "코스피200": "K200"}

    def run(family: str, charts=None, now_ms=None):
        ctx = quickjs.Context()
        ctx.set_time_limit(30)
        init = (
            WIDGET_SHIM.replace("__PAYLOAD", payload)
            .replace("__CHARTS_JSON", _json.dumps(charts or {}, ensure_ascii=False))
            .replace("__FAMILY", _json.dumps(family))
            .replace("__NOW_MS", str(int(now_ms)) if now_ms else "null")
        )
        ctx.eval(init)
        ctx.eval("(async () => {\n" + src + "\n})();")
        for _ in range(80):
            ctx.execute_pending_job()
        nodes = _json.loads(ctx.eval("JSON.stringify(flat(__W, []))"))
        reqs = [urllib.parse.unquote(r) for r in _json.loads(ctx.eval("JSON.stringify(__REQS)"))]
        return nodes, reqs

    def texts(nodes):
        return [n["text"] for n in nodes if n["kind"] == "text"]

    def caps(nodes, w, h):
        return [n for n in nodes if n["kind"] == "stack" and n["w"] == w and n["h"] == h]

    # ── small: 4행·배지 29×21·가격 없음 (기존 큰 글씨 버전 유지) ──
    nodes, reqs = run("small")
    assert reqs == [], reqs
    assert nodes[0]["grad"] == ["#0A0E17", "#121926"], nodes[0]
    shown = [t for t in texts(nodes) if t in {short.get(i["name"], i["name"]) for i in data["items"]}]
    assert len(shown) == 4, shown
    badges = caps(nodes, 29, 21)
    assert len(badges) == 12, len(badges)
    assert all(n["radius"] > 0 for n in badges), "캡슐 모서리가 없습니다"
    assert not any(t.endswith("%") and t[0].isdigit() for t in texts(nodes)), "small엔 가격이 없습니다"
    assert {n["f"] for n in nodes if n["kind"] == "text" and n["text"] in {"지수 추세"}} == {12.5}

    # ── medium: 2단 대시보드 ──
    arr = _widget_pair_arrays()
    now = datetime(2026, 12, 3, 15, 0, tzinfo=timezone.utc)     # 목 10:00 ET = 본장
    now_ms = int(now.timestamp() * 1000)
    fresh = int(now.timestamp()) - 60
    live_charts = {sym: _widget_chart(arr[sym], fresh) for sym in arr}

    med, reqs = run("medium", live_charts, now_ms=now_ms)
    assert med[0]["grad"] == ["#0A0E17", "#121926"], med[0]
    t = texts(med)
    assert "지수 추세" in t and "페어 괴리율" in t, t[:6]

    # 왼쪽 패널 — 코스피·S&P·나스닥·다우 4행 + 주·일·15 배지 3칸 × 4행
    for name in ("코스피", "S&P", "나스닥", "다우"):
        assert name in t, (name, t)
    assert "코스닥" not in t and "코스피200" not in t, "medium 왼쪽은 네 지수만"
    assert len(caps(med, 25, 17)) == 12, len(caps(med, 25, 17))
    assert "주" in t and "일" in t and "15" in t

    # 가운데 1pt 세로 구분선
    # 세로 구분선 — 줄마다 1pt 폭으로 같은 x에 그려져 한 줄로 이어진다
    lines = [n for n in med if n["kind"] == "stack" and n["bg"] == "#1E293B" and n["w"] == 1]
    assert len(lines) == 6 and {n["h"] for n in lines} == {16, 11, 25}, lines

    # 오른쪽 패널 — 카드 3장(높이 35) + 한글 페어명
    cards = [n for n in med if n["kind"] == "stack" and n["bg"] == "#141C29"]
    assert len(cards) == 4 and {c["h"] for c in cards} == {25}, cards
    labels = ("S&P/나스", "나스/다우", "S&P/다우", "반도/나스")
    assert all(lb in t for lb in labels), t
    assert "ES/NQ" not in " ".join(t) and "NQ/YM" not in " ".join(t), "영문 티커 표기가 남았습니다"

    # 위젯이 직접 계산한 괴리율·RSI가 파이썬 기준식과 같은지
    pairs = {"S&P/나스": ("^GSPC", "^NDX"), "나스/다우": ("^NDX", "^DJI"),
             "S&P/다우": ("^GSPC", "^DJI"), "반도/나스": ("^SOX", "^NDX")}
    expects = {lb: _pair_expected(arr[a], arr[b]) for lb, (a, b) in pairs.items()}
    for lb, (gap, rsi, state, _hot) in expects.items():
        gap_text = f"{gap:+.2f}%"
        assert gap_text in t, (lb, gap_text, [x for x in t if x.endswith("%")])
    rsi_texts = [x for x in t if x.replace(".", "").isdigit() and len(x) <= 5 and "." in x]
    assert len(rsi_texts) == 4, rsi_texts
    for got, (gap, rsi, state, hot) in zip(rsi_texts, expects.values()):
        assert abs(float(got) - rsi) < 0.06, (got, rsi)
    states = [x for x in t if x in {"눌림", "과열", "중립"}]
    assert states == [v[2] for v in expects.values()], (states, expects)

    # 상태 캡슐 색·알파(강조) — 눌림 블루·과열 레드·중립 그레이
    pair_caps = caps(med, 26, 17)
    assert len(pair_caps) == 4, pair_caps
    wants = []
    for _gap, _rsi, state, hot in expects.values():
        wants.append(({"눌림": ("#3182F6", 0.36), "과열": ("#F04452", 0.36),
                       "중립": ("#334155", 0.35)}[state]))
    for cap, (bg, alpha) in zip(pair_caps, wants):
        assert cap["bg"] == bg and abs(cap["alpha"] - alpha) < 1e-6, (cap["bg"], cap["alpha"], bg, alpha)
    fg = {n["text"]: n["color"] for n in med if n["kind"] == "text" and n["text"] in {"눌림", "과열", "중립"}}
    assert fg["눌림"] == "#7AB3FF" and fg["과열"] == "#FF8A93" and fg["중립"] == "#94A3B8", fg

    # 글씨 크기 — 괴리율 16pt 굵은 mono, 페어명 12pt, 상태 9.5pt
    gap_nodes = [n for n in med if n["kind"] == "text" and n["text"].endswith("%")]
    assert {n["f"] for n in gap_nodes} == {12.5}, {n["f"] for n in gap_nodes}
    name_nodes = [n for n in med if n["kind"] == "text" and n["text"] in labels]
    assert {n["f"] for n in name_nodes} == {11}, name_nodes
    assert {n["f"] for n in med if n["kind"] == "text" and n["text"] == "눌림"} == {8}

    # 본장 실시간 표시 + 현물 세 심볼만 조회
    assert any(x.startswith("● 실시간 ") for x in t), t
    assert sorted(r.rsplit("/", 1)[-1].split("?")[0] for r in reqs) == ["^DJI", "^GSPC", "^NDX", "^SOX"], reqs

    # ── 장외(토요일)엔 선물 세 개 ──
    weekend = datetime(2026, 12, 5, 12, 0, tzinfo=timezone.utc)
    fut_charts = {sym: _widget_chart(arr[sym], int(weekend.timestamp()) - 600) for sym in arr}
    med2, reqs2 = run("medium", fut_charts, now_ms=int(weekend.timestamp() * 1000))
    assert sorted(r.rsplit("/", 1)[-1].split("?")[0] for r in reqs2) == ["ES=F", "NQ=F", "YM=F", "^SOX"], reqs2
    assert any(x.startswith("● 선물 ") for x in texts(med2)), texts(med2)
    # 장외에도 계산은 같다
    assert f"{expects['S&P/나스'][0]:+.2f}%" in texts(med2)

    # ── 본장인데 현물 시세가 낡으면 선물로 fallback ──
    stale = {sym: _widget_chart(arr[sym], int(now.timestamp()) - 3600) for sym in arr}
    med3, reqs3 = run("medium", stale, now_ms=now_ms)
    assert len(reqs3) == 7, reqs3
    assert any("ES=F" in r for r in reqs3), reqs3
    assert any(x.startswith("● 선물 ") for x in texts(med3)), texts(med3)

    # ── 시세 실패: 오른쪽 패널에 '시세 대기', 왼쪽은 그대로 ──
    med4, reqs4 = run("medium", {}, now_ms=now_ms)
    t4 = texts(med4)
    assert "시세 대기" in t4 and "페어 괴리율" in t4, t4
    assert len([x for x in t4 if x in {"코스피", "S&P", "나스닥", "다우"}]) == 4, t4
    assert len(caps(med4, 32, 19)) == 0, "시세가 없으면 페어 카드를 그리지 않는다"

    # ── 가운데 위젯 쓰는 사용자: 앱에서 실행하면 medium 미리보기 ──
    assert "w.presentMedium()" in src and "presentSmall" not in src, "Scriptable 미리보기는 medium"


def _chart_iframes(at) -> list:
    """4분할 화면의 트레이딩뷰 임베드만 골라낸다.

    칸마다 iframe이 하나씩 있고, 화면 높이에 맞춰 플롯리를 다시 그리는
    크기 맞춤 iframe(_quad_frame_fitter)도 하나 있어 st.iframe 개수만으로는 못 센다.
    """
    return [e for e in at.get("iframe") if "tradingview-widget-container" in (e.proto.srcdoc or "")]

def test_korean_updown_palette() -> None:
    """한국식 등락색(빨강↑·파랑↓) 단일화 가드 — 2026-12-18 1단계.

    - 토큰·하드코딩이 모두 새 색을 쓰고, 옛 민트(#3BE8A0)/마젠타(#FF4FA3·#FF9FCF·#FF8AC2)가
      앱·테스트 코드에 남아 있지 않은지(문서 docs/pine_strategies는 참고용이라 제외)
    - 경고·진입 금지 배지가 상승 빨강이 아니라 주황 계열인지
    - 트레이딩뷰 위젯 위 '차트 색은 트레이딩뷰 기본' 안내 1줄이 있는지
    - 히트맵 색 스케일이 파랑(하락) ↔ 빨강(상승)인지
    """
    from market_map import HEAT_SCALE
    import trend_chart as tc

    app_src = (ROOT / "app.py").read_text(encoding="utf-8")
    assert "--up: #FF4D4D;" in app_src and "--down: #4DA3FF;" in app_src, "등락 토큰이 한국식이 아닙니다"
    assert "--up-soft: #FF9A9A;" in app_src and "--down-soft: #8CC4FF;" in app_src
    assert "민트" not in app_src.split(":root {", 1)[1].split("}", 1)[0], "토큰 주석에 옛 색 설명이 남았습니다"
    assert tc.UP == "#FF4D4D" and tc.DOWN == "#4DA3FF"
    assert tc.GOLDEN_COLOR == tc.UP and tc.DEAD_COLOR == tc.DOWN, "골든/데드 화살표 색"
    assert tc.STRENGTH_LONG.color == tc.UP and tc.STRENGTH_SHORT.color == tc.DOWN

    legacy = ("3BE8A0", "FF4FA3", "FF9FCF", "FF8AC2", "7AF3C3", "FF8CC4", "FF6AAE", "FF83BE")
    targets = ["app.py", "trend_chart.py", "company_dashboard.py", "dept_meeting.py",
               "supply_dart.py", "card_generator.py", "market_map.py", "futures_pair.py",
               "tests/check_app.py"]
    for name in targets:
        text = (ROOT / name).read_text(encoding="utf-8")
        if name.startswith("tests/"):
            # 이 점검 함수 자신은 옛 색 이름을 목록으로 들고 있으므로 몸통을 빼고 본다
            text = text.split("def test_korean_updown_palette", 1)[0]
        left = [hex_ for hex_ in legacy if hex_ in text]
        assert not left, f"{name}에 옛 등락색이 남았습니다: {left}"

    # 경고·진입 금지는 주황 — 상승 빨강과 구분
    block = re.search(r"\.mes-ev\.block \{[^}]*\}", app_src).group(0)
    assert "176, 32" in block or "FFB020" in block or "FFC061" in block, block
    assert "255, 77, 77" not in block and "FF4D4D" not in block, block

    # 트레이딩뷰 위젯 색 안내 1줄
    assert "차트 색은 트레이딩뷰 기본(초록 상승·빨강 하락)" in app_src
    note_pos = app_src.index("차트 색은 트레이딩뷰 기본")
    html_pos = app_src.index("_embed_html(", note_pos)
    assert 0 < html_pos - note_pos < 400, "안내가 위젯 바로 위에 있지 않습니다"

    # 히트맵 — 0.0이 파랑, 1.0이 빨강
    assert HEAT_SCALE[0][1].upper() != HEAT_SCALE[-1][1].upper()
    assert HEAT_SCALE[-1][1].upper() in ("#FF4D4D",), HEAT_SCALE[-1]
    assert HEAT_SCALE[0][1].upper() == "#1E4E8C", HEAT_SCALE[0]


def test_quad_mode_source_guard() -> None:
    """🧩 4분할 — ?view=quad 게이트, 네 칸 선택(실시간 차트·추세·지도), 탭 렌더 재사용(복제 없음)."""
    src = (ROOT / "app.py").read_text()
    for token in (
        'QUAD_VIEW_VALUE = "quad"',
        'QUAD_LIVE_TOP_KEY = "quad_live_top"',
        'QUAD_LIVE_BOTTOM_KEY = "quad_live_bottom"',
        'QUAD_LIVE_TOP_DEFAULT = "S&P500 ↔ 나스닥100 (ES/NQ)"',
        'QUAD_LIVE_BOTTOM_DEFAULT = "S&P500 단독"',
        "def quad_requested()",
        "def render_quad_view()",
        "def _quad_live_cell(",
        "def _embed_live_chart(",
        # 좌우 열 폭 비율 — 상단 막대의 selectbox(quad_split), 열은 그 비율을 그대로 받는다
        'QUAD_SPLIT_KEY = "quad_split"',
        'QUAD_SPLIT_OPTIONS = {"5:5": (5, 5), "6:4": (6, 4), "7:3": (7, 3)}',
        'QUAD_SPLIT_DEFAULT = "6:4"',
        "key=QUAD_SPLIT_KEY",
        'format_func=lambda k: f"좌우 {k}"',
        # 탭 ⇄ 4분할 전환 버튼(주소의 view 파라미터로 오간다)
        'st.button("🧩 4분할", key="to_quad"',
        'st.button("📑 탭으로", key="quad_to_tabs"',
        'st.query_params["view"] = QUAD_VIEW_VALUE',
        '"view" in st.query_params',
        # 오른쪽 위: 주기 하나 + 4대 지수를 얇은 카드 네 장으로 한 줄(같은 judge_trend·강도 규칙)
        'QUAD_TREND_NAMES = ("코스피", "S&P500", "나스닥100", "다우")',
        'key=QUAD_TREND_TF_KEY', 'def load_quad_trend_cards(', 'def _quad_trend_cards_html(',
        "judge_trend(bars, tf)", "_tc_pips(st_)",
        "md(_quad_trend_cards_html(rows, tf))",
        # 오른쪽 아래: 시장·기준 선택
        'key=QUAD_MARKET_KEY', 'key=QUAD_METRIC_KEY',
        "render_market_body(snap, metric, kst_hm(), compact=True, assume_width=assume_width)",
        # 왼쪽 두 칸은 4번 탭의 실시간 차트를 그대로 쓴다(같은 TV_CHARTS 9가지·같은 배지)
        "_quad_live_cell(\"top\", QUAD_LIVE_TOP_DEFAULT)",
        '_quad_live_cell("bottom", QUAD_LIVE_BOTTOM_DEFAULT)',
        "list(TV_CHARTS), index=list(TV_CHARTS).index(default_label)",
        "cell=f\"quad_{side}\"",
        # 왼쪽 칸은 차트 선택 + 봉 주기 선택이 같은 한 줄(2026-12-11 사용자 요청)
        'QUAD_LIVE_TF_TOP_KEY = "quad_live_top_tf"',
        'QUAD_LIVE_TF_BOTTOM_KEY = "quad_live_bottom_tf"',
        '"1분봉": "1", "3분봉": "3", "5분봉": "5",',
        '"15분봉": "15", "1시간": "60", "일봉": "D"',
        'QUAD_LIVE_TF_TOP_DEFAULT = "15분봉"',
        'QUAD_LIVE_TF_BOTTOM_DEFAULT = "3분봉"',
        'ch_col, tf_col = st.columns([3.0, 1.15], vertical_alignment="center", gap="small")',
        'interval=QUAD_LIVE_TF_OPTIONS[tf_label]',
        "legend=False",
        # 화면 높이를 꽉 채우는 구조 — 두 열(왼쪽 차트 2, 오른쪽 판정+지도), 뷰포트 높이 미디어 쿼리
        "left_col, right_col = st.columns(QUAD_SPLIT_OPTIONS[split], gap=\"small\")",
        "@media (min-width: 700px) and (min-height: 480px)",
        "height: 100dvh !important",
        ".st-key-quad_cell_map .js-plotly-plot",
        "def _quad_frame_fitter()",
        # 지도 배경은 투명이 아니라 앱 테마색 — 삼성 인터넷 자동 다크가 밝게 칠하는 자리
        'HEATMAP_BG = "#0A0C0B"',
        "background=HEATMAP_BG",
        ":root { color-scheme: dark; }",
        "QUAD_FITTER_HTML",
        "_quad_frame_fitter()",
    ):
        assert token in src, f"4분할 코드에 '{token}' 없음"

    # 노란 위·아래 배지(q-tag)는 2026-12-05에 없앴다 — 상수·CSS가 되살아나면 폰에서 한 줄을 또 먹는다
    assert "QUAD_SIDE_BADGES" not in src, "위·아래 배지 상수(QUAD_SIDE_BADGES)가 남아 있습니다"
    assert ".q-tag" not in src, "위·아래 배지 CSS(.q-tag)가 남아 있습니다"
    assert 'class="q-tag"' not in src, "위·아래 배지 마크업이 남아 있습니다"

    # 4분할 칸의 🏷️ 범례 버튼도 2026-12-05에 없앴다 — 범례 버튼은 4번 탭에만 둔다
    quad_live = src[src.index("def _quad_live_cell"):src.index("QUAD_FITTER_HTML")]
    assert "quad_legend" not in quad_live, "4분할 칸에 🏷️ 범례 버튼(quad_legend)이 남아 있습니다"
    # 제목 줄은 2026-12-11부터 차트 선택 + 봉 주기 두 칸 — 배지·범례용 칸은 여전히 없고,
    # 두 선택창은 같은 st.columns 한 줄에 나란힌다(줄이 늘면 그만큼 차트 높이가 줄어든다)
    assert quad_live.count("st.selectbox(") == 2, \
        "4분할 칸의 선택창이 차트·봉 주기 둘이 아닙니다"
    assert "ch_col, tf_col = st.columns([3.0, 1.15]" in quad_live, \
        "차트 선택과 봉 주기가 한 줄로 묶이지 않았습니다"
    assert "key=tf_key" in quad_live and "key=state_key" in quad_live, \
        "차트·봉 주기 선택이 각자 session_state 키를 쓰지 않습니다"
    assert "legend=False" in quad_live, "4분할 차트가 범례를 끄고 그려지지 않습니다"
    assert 'CHART_LEGEND_BTN_KEY' in src and 'key=CHART_LEGEND_BTN_KEY' in src, \
        "4번 탭의 🏷️ 범례 버튼까지 사라졌습니다"

    # 오른쪽 위는 얇은 카드 네 장이 가로 한 줄, 오른쪽 아래 지도가 남는 높이 전부를 갖는다
    # (2026-12-05 사용자 요청: "4개를 일렬로", 반반 지시를 대체)
    half = src[src.index("/* 칸 상자 — 왼쪽 두 칸(실시간 차트)은 남는 높이를 반씩"):]
    half = half[:half.index("/* 왼쪽 칸:")]
    for token in (
        ':has(> .st-key-quad_cell_top),', ':has(> .st-key-quad_cell_bottom),',
        ':has(> .st-key-quad_cell_map)',
        "flex: 1 1 0 !important",
        ':has(> .st-key-quad_cell_trend) {\n    flex: 0 0 auto !important',
        ".st-key-quad_cell_map {\n    height: 100% !important",
    ):
        assert token in half or token in src, f"오른쪽 카드 한 줄·지도 높이 CSS에 '{token}' 없음"
    # 카드 네 장은 4열 그리드 한 줄 — 2×2로 되돌아가면 안 된다
    cards_css = src[src.index("/* 오른쪽 위 — 4대 지수 판정을 얇은 카드 네 장으로"):]
    cards_css = cards_css[:cards_css.index("/* 좁은 카드 줄")]
    for token in (
        ".q-tc-row { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr));",
        "container-type: inline-size;",
        "min-height: 4.3rem;",
    ):
        assert token in cards_css, f"카드 한 줄 CSS에 '{token}' 없음"
    assert "q-tc-grid" not in src, "2×2 카드 그리드(q-tc-grid)가 남아 있습니다"
    # 판정 칸이 다시 절반 몫(1 1 0)을 받거나, 지도 위에 여백을 남기면 "카드 한 줄 + 지도 전부"가 깨진다
    assert "padding-bottom: 1.25rem" not in src, "판정 칸에 다시 여백이 생겨 지도가 밀립니다"
    assert "grid-template-rows: 1fr 1fr" not in src, "카드가 다시 두 줄(2×2)로 갈라집니다"

    # ?view=quad 일 때만, 탭을 그리기 전에 4분할 화면을 그리고 멈춘다
    gate = src.index("if quad_requested():")
    tabs = src.index("tab_card, tab_trend, tab_screener, tab_pair, tab_map, tab_dept = st.tabs(")
    assert gate < tabs, "4분할 분기가 탭 렌더보다 뒤에 있습니다"
    assert "render_quad_view()\n    st.stop()" in src, "4분할에서 탭을 그리지 않고 멈추지 않습니다"

    # 4분할은 새 구현이 아니라 기존 렌더에 compact 인자만 더해 쓴다
    assert "def render_trend_view(sym, tf, *, compact: bool = False)" in src
    assert "def render_market_body(snap, metric: str, asof_at: str, *, compact: bool = False,\n                       assume_width: int | None = None)" in src
    # 기존 탭도 같은 함수를 그대로 부른다(왼쪽 칸도 4번 탭과 같은 실시간 차트)
    assert "    render_trend_view(sym, tf)\n" in src
    assert "    _render_pair(pair)\n" in src
    assert "    render_market_body(snap, metric, state[\"at\"])" in src
    assert "    _embed_live_chart(choice)\n" in src

    # 배지(fragment)만 1분마다 돌고 iframe은 fragment 바깥에 있다 — 차트가 깜빡이지 않게
    assert "@st.fragment(run_every=BADGE_REFRESH_SECONDS)\ndef _render_gap_badge" in src
    badge = src[src.index("def _render_gap_badge"):src.index("def _render_live_chart")]
    assert "_embed_html" not in badge, "iframe이 배지 fragment 안에 들어가 1분마다 차트가 리셋됩니다"
    live = src[src.index("def _embed_live_chart"):]
    live = live[:live.index("def _quad_live_cell")]
    assert "_render_gap_badge(" in live and "_embed_html(" in live, \
        "배지(fragment)와 iframe을 함께 그리는 공용 함수가 없습니다"

    # 단독 칸 차트도 같은 build_trend_figure — 가격 칸 코드는 하나
    tc = (ROOT / "trend_chart.py").read_text()
    assert "compact: bool = False) -> go.Figure:" in tc
    assert "rows=1 if compact else 3" in tc
    assert "_add_price_panel(fig, 1, x, ind, start, view, detail)" in tc
    assert tc.count("def _add_price_panel") == 1, "가격 칸 코드가 둘로 갈렸습니다"
    assert tc.count("go.Candlestick(") == 1, "캔들 코드가 둘로 갈렸습니다"


def test_tradingview_interval_unit() -> None:
    """봉 주기 인자 — 기본은 15분(4번 탭 그대로), 넘기면 그 코드가 위젯 설정에 실린다."""
    import json as _json

    src = (ROOT / "app.py").read_text()
    widget = src.split("def tradingview_chart_html(", 1)[1].split("\ndef ", 1)[0]
    assert 'interval: str = "15"' in widget, \
        "tradingview_chart_html에 interval 인자(기본 15)가 없습니다"
    assert '"interval": interval' in widget, "interval 인자가 위젯 설정에 실리지 않습니다"

    ns: dict[str, object] = {"json": _json, "TV_EMBED_SRC": "embed-widget-advanced-chart.js"}
    exec("def tradingview_chart_html(" + widget, ns)   # noqa: S102 — 함수 하나만 실행한다
    make_html = ns["tradingview_chart_html"]

    spec = {"symbol": "CAPITALCOM:US500", "label": "SPX500", "compare": ""}
    # 4번 탭(compact=False)은 인자를 안 넘긴다 — 예전처럼 15분봉
    assert '"interval": "15"' in make_html(spec), "기본 봉 주기가 15분봉이 아닙니다"
    for code in ("1", "3", "5", "15", "60", "D"):
        html = make_html(spec, 0, False, "cell", True, code)
        assert f'"interval": "{code}"' in html, f"봉 주기 {code}이(가) 위젯에 안 실렸습니다"
    # 4분할 아래 칸처럼 compact에서도 넘긴 코드 그대로(칸 구분표도 살아 있다)
    bottom = make_html(spec, 0, False, "quad_bottom", True, "3")
    assert '"interval": "3"' in bottom and 'data-cell="quad_bottom"' in bottom, bottom[:200]

    # 4번 탭·4분할 호출부 — 4번 탭은 기본값 그대로(_render_live_chart), 4분할은 칸마다 넘긴다
    live = src.split("def _embed_live_chart(", 1)[1].split("\ndef ", 1)[0]
    assert "interval: str = \"15\"" in live, "_embed_live_chart가 봉 주기를 받지 않습니다"
    assert "interval=interval" in live, "봉 주기가 위젯 함수로 넘어가지 않습니다"
    assert "    _embed_live_chart(choice)\n" in src, "4번 탭이 기본값으로 그리지 않습니다"


def test_quad_auto_refresh_source_guard() -> None:
    """⏱️ 4분할 자동 갱신 — 판정 카드 1분 · 시장 지도 5분, 위젯은 fragment 바깥."""
    src = (ROOT / "app.py").read_text()

    def const(name: str) -> int:
        found = re.search(rf"^{name}\s*=\s*(\d+)", src, re.M)
        assert found, f"{name} 상수가 없습니다"
        return int(found.group(1))

    # ① 판정 카드: 1분마다 스스로 다시 계산, 캐시는 그보다 짧아 매번 새 값
    trend_period = const("QUAD_TREND_REFRESH_SECONDS")
    trend_cache = const("QUAD_TREND_CACHE_SECONDS")
    assert trend_period == 60, f"판정 카드 갱신 주기 {trend_period}초"
    assert 0 < trend_cache < trend_period, \
        f"판정 캐시 {trend_cache}초가 갱신 주기 {trend_period}초보다 길면 1분마다 같은 값이 나온다"
    assert "@st.fragment(run_every=QUAD_TREND_REFRESH_SECONDS)\ndef _quad_trend_cards(" in src, \
        "판정 카드가 fragment(run_every)로 감싸이지 않았습니다"
    cards = src.split("def _quad_trend_cards(", 1)[1].split("\ndef ", 1)[0]
    assert "st.session_state.get(QUAD_TREND_TF_KEY)" in cards, \
        "fragment가 주기를 세션에서 읽지 않습니다(위젯이 fragment 안에 있으면 초기화된다)"
    assert "st.selectbox" not in cards, "주기 selectbox가 fragment 안에 들어가 자동 갱신마다 초기화됩니다"

    # ② 시장 지도: 5분마다 다시 그림, 캐시는 그보다 짧게
    map_period = const("MM_REFRESH_SECONDS")
    map_cache = const("MM_CACHE_SECONDS")
    assert map_period == 300, f"시장 지도 갱신 주기 {map_period}초"
    assert 0 < map_cache < map_period, \
        f"지도 캐시 {map_cache}초가 갱신 주기 {map_period}초보다 길면 5분마다 같은 값을 다시 그린다"
    assert "@st.fragment(run_every=MM_REFRESH_SECONDS)\ndef _quad_map_chart(" in src, \
        "시장 지도 그림이 fragment(run_every)로 감싸이지 않았습니다"
    chart = src.split("def _quad_map_chart(", 1)[1].split("\ndef ", 1)[0]
    assert "st.session_state.get(QUAD_METRIC_KEY)" in chart and "_quad_market_code()" in chart, \
        "fragment가 시장·기준을 세션에서 읽지 않습니다"
    assert "st.selectbox" not in chart, "시장·기준 selectbox가 fragment 안에 들어가 자동 갱신마다 초기화됩니다"
    # 자동 갱신에는 spinner를 띄우지 않는다 — 지도 자리를 차지했다 사라지면 칸 높이가 출렁인다
    assert chart.index("first") < chart.index("st.spinner"), "첫 그림 판별 없이 spinner를 띄웁니다"
    assert "st.session_state[MM_DRAWN_KEY]" in chart

    # ③ 지도 제목(기준일 종가 · KST 시각)도 같은 주기로 새로 쓴다 — 옛 시각이 남지 않게
    assert "@st.fragment(run_every=MM_REFRESH_SECONDS)\ndef _quad_map_caption(" in src
    caption = src.split("def _quad_map_caption(", 1)[1].split("\n\ndef ", 1)[0]
    assert "종가 · {kst_hm()} KST" in caption, "지도 제목의 기준일·KST 시각 문구가 사라졌습니다"
    assert "load_market_map(" in caption, "제목이 지도와 같은 캐시를 쓰지 않아 시각과 자료가 어긋납니다"

    # ④ 4분할 칸은 fragment를 부르기만 한다(위젯은 fragment 바깥)
    view = src.split("def render_quad_view(", 1)[1].split("\ndef ", 1)[0]
    assert "_quad_trend_cards()" in view and "_quad_map_chart(map_assume_width)" in view \
        and "_quad_map_caption()" in view
    assert view.index("key=QUAD_TREND_TF_KEY") < view.index("_quad_trend_cards()"), \
        "주기 selectbox가 판정 fragment 뒤에 있습니다"
    assert view.index("key=QUAD_METRIC_KEY") < view.index("_quad_map_chart("), \
        "기준 selectbox가 지도 fragment 뒤에 있습니다"

    # ⑤ 갱신 주기는 실제 시세 조회량을 넘기지 않는다(4지수/분 · 45종목/5분)
    assert trend_period >= 60 and map_period >= 300, "야후 호출이 너무 잦아진 주기입니다"


def test_quad_view_renders() -> None:
    """🧩 ?view=quad — 탭 없이 네 칸, 칸 선택 기본값·전환, 차트 높이, 같은 차트 두 칸."""
    import json

    import streamlit

    saved = streamlit.query_params
    streamlit.query_params = {"view": "quad"}   # AppTest에는 query param API가 없다
    try:
        at = AppTest.from_file(APP, default_timeout=600)
        at.run()
        _no_exception(at)
        assert len(at.tabs) == 0, "4분할인데 탭을 그렸습니다"
        # 왼쪽 두 칸: 실시간 차트 9가지 중 고른다(기본 위 ES/NQ · 아래 S&P500 단독)
        assert (at.selectbox(key="quad_live_top").value,
                at.selectbox(key="quad_live_bottom").value) == (
            "S&P500 ↔ 나스닥100 (ES/NQ)", "S&P500 단독")
        assert list(at.selectbox(key="quad_live_top").options)[0] == "나스닥100 ↔ 다우 (MNQ)"
        assert len(at.selectbox(key="quad_live_top").options) == 9
        # 상단 막대: 좌우 비율 기본 6:4(5:5·6:4·7:3)
        assert at.selectbox(key="quad_split").value == "6:4"
        assert list(at.selectbox(key="quad_split").options) == ["좌우 5:5", "좌우 6:4", "좌우 7:3"]
        # 오른쪽 위: 주기 기본 일봉(종목 선택 없음 — 4대 지수를 함께 본다)
        assert at.selectbox(key="quad_trend_tf").value == "일봉"
        assert list(at.selectbox(key="quad_trend_tf").options) == ["주봉", "일봉", "15분봉"]
        assert "quad_trend_symbol" not in {e.key for e in at.get("selectbox")}, \
            "4대 지수 카드인데 종목 선택이 남아 있습니다"
        assert (at.selectbox(key="quad_map_market").value, at.selectbox(key="quad_map_metric").value) == \
            ("미국", "today")
        # 봉 주기: 위 15분봉 · 아래 3분봉이 기본이고 두 칸이 따로 고른다(2026-12-11)
        assert (at.selectbox(key="quad_live_top_tf").value,
                at.selectbox(key="quad_live_bottom_tf").value) == ("15분봉", "3분봉")
        assert list(at.selectbox(key="quad_live_top_tf").options) == [
            "1분봉", "3분봉", "5분봉", "15분봉", "1시간", "일봉"]
        docs0 = [e.proto.srcdoc or "" for e in _chart_iframes(at)]
        assert sum('"interval": "15"' in d for d in docs0) == 1, docs0
        assert sum('"interval": "3"' in d for d in docs0) == 1, docs0

        # 오른쪽 위는 판정 카드만(차트 없음) — 차트는 아래 지도 히트맵 하나
        heights = sorted(json.loads(c.proto.spec)["layout"]["height"] for c in at.get("plotly_chart"))
        assert heights == [322], f"4분할 차트 높이 {heights}"

        body = " ".join(str(m.value) for m in at.markdown)
        for token in ("4분할", "추세 판정", "시장 지도",
                      "코스피", "S&P500", "나스닥100", "다우", "q-tc-row", "fp-gap"):
            assert token in body, f"4분할 화면에 '{token}' 없음"
        # 칸 앞의 노란 위·아래 배지는 2026-12-05에 없앴다 — 한 줄을 통째로 먹던 자리
        assert "q-tag" not in body, "위·아래 배지(q-tag)가 다시 그려집니다"
        assert len(re.findall(r'<div class="q-tc ', body)) == 4, "4대 지수 카드가 4개가 아닙니다"

        # 왼쪽 위·아래 두 칸 모두 트레이딩뷰 iframe(실시간 차트)이 그려진다 — 같은 화면에 둘
        embeds = _chart_iframes(at)
        assert len(embeds) == 2, f"실시간 차트 iframe {len(embeds)}개"
        # 🏷️ 범례 버튼은 4분할에서 없앴다 — 버튼도 없고, 차트도 범례를 끄고 그려져야 한다
        assert not [b for b in at.get("button") if "quad_legend" in (b.key or "")], \
            "4분할 칸에 🏷️ 범례 버튼이 남아 있습니다"
        for e in embeds:
            assert '"hide_legend": true' in (e.proto.srcdoc or ""), \
                "4분할 차트에 범례 숨김(hide_legend)이 빠졌습니다"
        # 칸 높이를 따라 플롯리를 다시 그리는 크기 맞춤 iframe은 차트가 아니다
        assert len(at.get("iframe")) == 3, f"iframe {len(at.get('iframe'))}개 — 맞춤용 1개가 더 있어야 합니다"

        # 선택을 바꾸면 그 칸만 바뀐다(위지 아래가 바뀌어도 서로 영향 없음)
        at.selectbox(key="quad_live_bottom").set_value("다우 단독 (MYM)").run()
        _no_exception(at)
        assert at.selectbox(key="quad_live_bottom").value == "다우 단독 (MYM)"
        assert at.selectbox(key="quad_live_top").value == "S&P500 ↔ 나스닥100 (ES/NQ)"
        assert len(_chart_iframes(at)) == 2, "실시간 차트 두 칸이 그려지지 않았습니다"

        # 두 칸 같은 심볼을 골라도 키 충돌 없이 두 위젯이 남는다
        at.selectbox(key="quad_live_bottom").set_value("S&P500 ↔ 나스닥100 (ES/NQ)").run()
        _no_exception(at)
        assert len(_chart_iframes(at)) == 2, "같은 심볼 두 칸이 그려지지 않았습니다"

        # 봉 주기를 바꾸면 그 칸만 바뀐다 — 같은 종목의 큰 그림(15분)과 단기(3분)를 동시에
        at.selectbox(key="quad_live_bottom_tf").set_value("5분봉").run()
        _no_exception(at)
        assert at.selectbox(key="quad_live_bottom_tf").value == "5분봉"
        assert at.selectbox(key="quad_live_top_tf").value == "15분봉", "위 칸의 봉 주기까지 바뀌었습니다"
        docs = [e.proto.srcdoc or "" for e in _chart_iframes(at)]
        assert sum('"interval": "5"' in d for d in docs) == 1, docs
        assert sum('"interval": "15"' in d for d in docs) == 1, docs
        # 새로 그려져도 고른 봉 주기가 남는다(자동 갱신·위젯 재로드 때 풀리지 않게)
        at.run()
        _no_exception(at)
        assert (at.selectbox(key="quad_live_top_tf").value,
                at.selectbox(key="quad_live_bottom_tf").value) == ("15분봉", "5분봉")

        # 주기를 바꾸면 4대 지수 카드가 그 주기로 다시 판정된다
        at.selectbox(key="quad_trend_tf").set_value("주봉").run()
        _no_exception(at)
        body = " ".join(str(m.value) for m in at.markdown)
        assert at.selectbox(key="quad_trend_tf").value == "주봉", "바꾼 주기가 남지 않았습니다"
        assert len(re.findall(r'<div class="q-tc ', body)) == 4, "주기를 바꾼 뒤 카드가 4개가 아닙니다"
        assert len(at.get("plotly_chart")) == 1, len(at.get("plotly_chart"))

        # 좌우 비율을 바꾸면 그 값이 남고, 네 칸과 카드 네 장은 그대로다
        at.selectbox(key="quad_split").set_value("7:3").run()
        _no_exception(at)
        assert at.selectbox(key="quad_split").value == "7:3"
        body = " ".join(str(m.value) for m in at.markdown)
        assert len(re.findall(r'<div class="q-tc ', body)) == 4, "비율을 바꾼 뒤 카드가 4개가 아닙니다"
        assert len(_chart_iframes(at)) == 2, "비율을 바꾼 뒤 실시간 차트 두 칸이 사라졌습니다"
        assert "q-tc-row" in body, "비율을 바꾼 뒤 카드 한 줄이 아닙니다"
    finally:
        streamlit.query_params = saved


# --------------------------------------------------------------------------
# 🏢 6부서 회의 탭 — 기본은 '앱이 고른 오늘의 후보'
# --------------------------------------------------------------------------
def test_dept_meeting_tab() -> None:
    at = AppTest.from_file(APP, default_timeout=300)
    at.run()
    _no_exception(at)
    body = " ".join(str(m.value) for m in at.markdown)
    assert "dm-kpi" in body and "1차(관문2) 통과" in body, "발굴 요약(KPI)이 없습니다"
    assert "dm-gate-bar" in body and "관문 1 마켓 스위치" in body, "마켓 스위치 줄이 없습니다"
    assert "관문2 탈락" in body and "통과" in body, "관문별 탈락 수(funnel)가 없습니다"
    assert "국내 슬롯 1" in body, "슬롯 1 안내가 없습니다"
    assert "투자 조언이 아니라" in body, "면책 문구가 없습니다"
    assert "SOXL 무한매수" in body, "미국 2단계 안내가 없습니다"
    assert "4주" in body and "동결" in body, "운영 원칙(4주 동결)이 없습니다"

    labels = [e.label for e in at.expander]
    assert any(lab.startswith("더 보기") for lab in labels), f"더 보기 없음: {labels}"
    assert any("성적표" in lab for lab in labels), "성적표가 없습니다"
    assert any(lab.startswith("🔎 직접 검색") for lab in labels), "직접 검색이 없습니다"
    # 통과 종목이 있으면 표, 없으면 '통과 없음' 안내나 대기 후보가 있어야 한다
    assert ("dm-table" in body) or ("관문을 모두 통과한 종목이 없습니다" in body) \
        or ("방아쇠가 서지 않은" in body), "후보 표도 안내도 없습니다"
    assert len(at.dataframe) >= 1, "관문 결과·성적표 표가 없습니다"

    # 두 번째 경로: 티커 직접 입력 → 그 종목의 관문 결과
    at.text_input(key="dm_query").set_value("삼성전자")
    at.button(key="dm_go").click()
    at.run()
    _no_exception(at)
    body2 = " ".join(str(m.value) for m in at.markdown)
    assert "관문 2" in body2, "직접 검색 결과에 관문 2 판정이 없습니다"
    assert "삼성전자" in body2


def main() -> int:
    print("Streamlit AppTest 점검 시작")
    check("앱 첫 로드(여섯 탭·다른 탭 자동 실행 없음)", test_initial_load)
    check("종목 결론 카드 탭", test_card_tab)
    check("눌림목 반등 검색기 탭", test_screener_tab)
    check("검색기 → 상세 분석(1번 탭과 동일 UI)", test_card_from_screener)
    check("2번 탭 상세 분석 = 1번 탭과 동일 UI", test_screener_detail_same_as_card_tab)
    check("2번 탭 상세 분석 버튼(⭐·3/3·2/3 전부)", test_screener_detail_buttons_every_row)
    check("탭1·탭2 동시 렌더링 위젯 키 격리", test_detail_panel_key_isolation)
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
    check("🛠️ 왼쪽 그리기 도구 항상 숨김(4번 탭·4분할)", test_side_toolbar_always_hidden)
    check("⚖️ 페어 판정 문구(기준/상대 지수 이름)", test_pair_verdict_labels_unit)
    check("⚖️ 차트 위 괴리율·RSI 배지(단위·스냅샷 일치)", test_pair_badge_module)
    check("⚖️ 배지 표시·심볼 전환 강조·차트 바로 위", test_live_chart_gap_badge)
    check("⚖️ 배지 예외 처리(시세 실패에도 차트 유지)", test_gap_badge_failure_graceful)
    check("⚖️ 실시간 차트 옆 작은 🔄(배지·위젯 다시 로드)", test_chart_refresh_button)
    check("⚖️ 차트 새로고침 소스 가드", test_chart_refresh_source_guard)
    check("⚖️ 차트 위 배지 1분 자동 갱신(fragment·캐시·안내)", test_badge_auto_refresh_source_guard)
    check("⚖️ 배지 시세 신선도 창(단위)", test_pair_badge_fresh_fetch_window)
    check("⚖️ 본장 현물/장외 선물 자동 전환(단위·모의 시세)", test_pair_badge_source_switch_unit)
    check("⚖️ 현물 지수(^NDX·^GSPC·^DJI) 일봉·배지 계산", test_pair_badge_spot_series)
    check("⚖️ 배지 모드 안내(현물/선물) + 현물도 50초 창", test_badge_realtime_mode_note)
    check("마이크로 선물 별칭 해석", test_micro_aliases)
    check("마이크로 별칭으로 카드 생성", test_card_from_micro_alias)
    check("시장 지도 모듈(지수·섹터·히트맵·RS)", test_market_map_module)
    check("시장 지도 탭 렌더링·기준 전환", test_market_map_tab)
    check("시장 지도 사분면 분류", test_market_map_quadrants)
    check("📊 수급 모듈(30거래일·누적 차트)", test_supply_module)
    check("📑 실적 모듈(분기·연간·표·차트)", test_finance_module)
    check("📑 DART 공시 목록·원문 링크", test_disclosures_module)
    check("Open DART 키 실패 시 공개 검색 대체", test_dart_api_key_fallback)
    check("탭1 수급·공시·실적 섹션 렌더링", test_supply_dart_tab)
    check("탭1 미국 실적·지수 안내", test_supply_dart_us_tab)
    check("🏢 종목 종합 모듈(미국·한국 점수·밸류·목표가)", test_company_dashboard_module)
    check("🏢 국내 연간 실적 금액 단위(0억원 회귀 방지)", test_kr_annual_money_units)
    check("🏢 탭1 다섯 보기 전환", test_company_dashboard_tab)
    check("🏢 미국 종목·지수 처리", test_company_dashboard_us_tab)
    check("🧱 HTML 들여쓰기 가드(clean_html 단위)", test_html_indent_guard_unit)
    check("🧱 HTML 들여쓰기 가드(소스 전수: md() 단일 통로)", test_html_indent_guard_sources)
    check("🧱 HTML 들여쓰기 가드(종합 분석 HTML 조각 전수)", test_html_indent_guard_module_html)
    check("🧱 HTML 들여쓰기 가드(탭1 실제 렌더링)", test_html_indent_guard_card_tab)
    check("🕒 기준 시각 KST 표기(단위)", test_refresh_stamp_kst_unit)
    check("🕒 카드 시각 KST HH:MM + datetime.now 금지 가드", test_kst_hm_source_guard)
    check("🇰🇷 국내 지수 네이버 우선(단위)", test_index_fetch_naver_first_unit)
    check("🇰🇷 국내 지수 네이버 기준일·종가(실데이터)", test_index_fetch_naver_first_real)
    check("🧹 캐시 비우기(단위)", test_refresh_clear_caches_unit)
    check("🔄 새로고침 소스 가드", test_refresh_source_guard)
    check("🔄 새로고침 버튼 배치·기준 시각 배지", test_refresh_controls)
    check("🔄 새로고침이 검색·지도 결과를 새로 계산", test_refresh_reloads_snapshot_tabs)
    check("📈 추세 차트 지표(볼린저·이평·일목 전환/기준·MACD·주봉)", test_trend_indicators_unit)
    check("📈 RSI(14)·시그널·골든/데드 크로스", test_trend_rsi_unit)
    check("📈 심플 차트 그림(3칸: 가격·MACD·RSI, 상세 선)", test_trend_figure_unit)
    check("📈 15분봉 차트(96봉·카테고리 축·교차 화살표·선물 심볼)", test_trend_intraday_unit)
    check("📈 롱/숏 판정(4기준 점수·임계값·주봉/일봉 대조)", test_trend_judge_unit)
    check("📈 추세 강도(4/4 강한 롱 · 3/4 롱 · 2/4 중립 · 1/4 숏 · 0/4 강한 숏)",
          test_trend_strength_unit)
    check("📈 추세 차트 탭(지수 알약·종목 검색·주기·상세 선·새로고침)", test_trend_chart_tab)
    check("📈 롱/숏 스캔(주요 지수 6개·표)", test_trend_scan)
    check("🎨 한국식 등락색(빨강↑·파랑↓) 단일화·경고 주황·트레이딩뷰 안내", test_korean_updown_palette)
    check("📈 추세 차트 실데이터(코스피·삼성전자·나스닥100)", test_trend_chart_real)
    check("📈 추세 차트 15분봉 실데이터(코스피·S&P500 선물)", test_trend_intraday_real)
    check("📱 위젯 JSON 15분봉 판정(m15)·fallback·배지 3개", test_widget_json_m15_unit)
    check("📱 위젯 스크립트 실행(행·칸 폭·틴트 캡슐)", test_widget_script_runs)
    check("🧩 4분할 소스 가드(탭 재사용·칸 선택·query 게이트)", test_quad_mode_source_guard)
    check("🕯️ 봉 주기 인자(기본 15분 · 3분봉 등이 위젯에 실림)", test_tradingview_interval_unit)
    check("⏱️ 4분할 자동 갱신(판정 1분 · 지도 5분 · 위젯 바깥)", test_quad_auto_refresh_source_guard)
    check("🧩 4분할 화면 렌더(?view=quad · 네 칸 · 선택 전환)", test_quad_view_renders)
    check("🏢 6부서 회의 탭(발굴·더 보기·직접 검색)", test_dept_meeting_tab)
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
