"""🔒 Open DART 인증키 노출 차단 점검 — 경고문·예외 메시지에 crtfc_key 가 새지 않는지.

실행:  python -m pytest tests/test_dart_key_masking.py -q

배경
  `fetch_opendart_disclosures()` 가 부르는 requests 는 실패할 때 HTTPError 메시지에
  요청 URL 을 그대로 담는다 — `...?crtfc_key=SECRET123&corp_code=...` 가 통째로 들어온다.
  `_fill_dart()` 가 그 원문(`{exc}`)을 warnings 로 옮기면 화면 경고문에 키가 찍혔다.
  이제는 예외 클래스명만 남기고(`_safe_exc_label`), 혹시 섞여 들어온 키는
  `_mask_secrets()` 가 `***` 로 가린다.

점검
 1) HTTPError(URL 에 crtfc_key=SECRET123) -> collect_dart() warnings 에 키·파라미터 없음
 2) requests 가 아닌 예외라도 원문에 URL 이 있으면 warnings 로 새지 않음
 3) Open DART 응답 메시지에 키가 섞여 와도 DataError 메시지가 가려짐
 4) _mask_secrets 단위 — 파라미터 표기·키 원문 모두 가리고 나머지 글자는 보존
"""

from __future__ import annotations

import sys
from pathlib import Path
from unittest.mock import patch

import requests

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import supply_dart as sd  # noqa: E402

SECRET = "SECRET123"
KEY_URL = (
    "https://opendart.fss.or.kr/api/list.json"
    f"?crtfc_key={SECRET}&corp_code=00126380&bld=1&page_no=1"
)


def _joined(warnings: list[str]) -> str:
    return " | ".join(warnings)


def test_dart_httperror_does_not_leak_key() -> None:
    """HTTPError 원문에 실린 crtfc_key 가 collect_dart() 경고문에 남지 않는다."""
    err = requests.HTTPError(f"401 Client Error: Unauthorized for url: {KEY_URL}")

    def boom(*args, **kwargs):
        raise err

    with patch.object(sd, "opendart_corp_code", lambda name, timeout=10.0: "00126380"), \
         patch.object(sd, "_get", boom):
        snap = sd.collect_dart("005930", "삼성전자", SECRET)

    text = _joined(snap.warnings)
    assert snap.warnings, "DART 실패가 경고로 남아야 한다"
    assert SECRET not in text, f"키 원문이 경고문에 노출됨: {text}"
    assert "crtfc_key" not in text, f"crtfc_key 파라미터가 노출됨: {text}"
    assert "HTTPError" in text, f"예외 클래스명은 남아야 한다: {text}"
    assert "for url" not in text and "opendart.fss.or.kr" not in text
    assert snap.official is False


def test_plain_exception_message_not_copied_to_warnings() -> None:
    """requests 가 아닌 예외여도 원문 메시지는 경고문으로 복사되지 않는다."""
    def boom(*args, **kwargs):
        raise RuntimeError(f"DART 호출 실패 {KEY_URL}")

    with patch.object(sd, "opendart_corp_code", lambda name, timeout=10.0: "00126380"), \
         patch.object(sd, "_get", boom):
        snap = sd.collect_dart("005930", "삼성전자", SECRET)

    text = _joined(snap.warnings)
    assert SECRET not in text and "crtfc_key" not in text, text
    assert "RuntimeError" in text, text
    assert "DART 호출 실패" not in text


class _FakeResponse:
    def __init__(self, payload: dict) -> None:
        self._payload = payload

    def json(self) -> dict:
        return self._payload


def test_dart_api_message_is_masked() -> None:
    """Open DART 가 돌려준 메시지에 키가 섞여 있어도 가려서 올린다."""
    payload = {"status": "020", "message": f"등록되지 않은 키입니다 ({KEY_URL})"}
    with patch.object(sd, "_get", lambda *a, **k: _FakeResponse(payload)):
        try:
            sd.fetch_opendart_disclosures(SECRET, "00126380")
        except sd.DataError as exc:  # noqa: PERF203
            message = str(exc)
        else:  # pragma: no cover - 응답이 020 이므로 오지 않는다
            raise AssertionError("status 020 은 DataError 여야 한다")
    assert SECRET not in message and "crtfc_key" not in message, message
    assert "등록되지 않은 키입니다" in message


def test_mask_secrets_unit() -> None:
    """파라미터 표기·키 원문을 모두 가리고 나머지 글자는 그대로 둔다."""
    raw = f"DART 실패 crtfc_key={SECRET}&corp_code=00126380 / key={SECRET} / 일반문장"
    masked = sd._mask_secrets(raw, SECRET)
    assert SECRET not in masked
    assert "crtfc_key" not in masked
    assert "corp_code=00126380" in masked
    assert "일반문장" in masked
    assert sd._safe_exc_label(requests.HTTPError(KEY_URL), SECRET) == "HTTPError"
