"""Streamlit AppTest 점검 — 두 탭이 예외 없이 동작하는지 확인한다.

실행:  python tests/check_app.py

확인 항목
  1) 앱 첫 로드: 예외 없음, 검색기는 안내 문구만 (자동 검색하지 않음)
  2) 종목 결론 카드 탭: 종목 입력 -> 카드 PNG + 다운로드 버튼 생성
  3) 눌림목 반등 검색기 탭: 풀 선택 -> 검색 -> 결과 목록(3/3·2/3) 렌더링
  4) 결과의 '카드 보기' 버튼 -> 해당 종목 카드 PNG + 다운로드 버튼 생성
  5) 세 풀(국내·미국·ETF) 실제 조회: 오류 0종목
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
    assert len(at.tabs) == 2 if hasattr(at, "tabs") else True
    assert "screen_state" not in at.session_state, "첫 로드에 검색이 자동 실행됐습니다"
    assert any("지금 조건 검색하기" in str(i.value) for i in at.info), "검색기 안내 문구 없음"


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
    check("앱 첫 로드(자동 검색 없음)", test_initial_load)
    check("종목 결론 카드 탭", test_card_tab)
    check("눌림목 반등 검색기 탭", test_screener_tab)
    check("검색기 → 카드 보기", test_card_from_screener)
    check("세 풀 실제 조회", test_all_pools_fetch)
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
