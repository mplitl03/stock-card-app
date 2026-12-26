"""st.markdown(unsafe_allow_html=True)에 넘기는 HTML 정리 도구.

Markdown 파서는 **줄 앞 공백이 4칸 이상인 줄**을 들여쓴 코드 블록으로 해석한다.
HTML 문자열을 함수 안에서 들여써 만들면 그 줄이 코드 블록이 되어 태그가 글자
그대로 화면에 찍힌다. 렌더링 직전에 4칸 이상 들여쓴 줄의 앞 공백을 걷어 내면
태그가 항상 줄 맨 앞에서 시작해 코드 블록으로 오인될 수 없다.
"""

from __future__ import annotations

import re

# 줄 앞 공백(스페이스·탭) 4칸 이상 — Markdown 코드 블록을 유발하는 패턴
_CODE_BLOCK_INDENT = re.compile(r"^[ \t]{4,}")
# 줄 앞 공백 전부
_LEADING_SPACE = re.compile(r"^[ \t]+")


def has_code_block_indent(text: str) -> bool:
    """줄 앞 4칸 이상 들여쓰기(= Markdown 코드 블록 유발) 줄이 있는지."""
    return any(_CODE_BLOCK_INDENT.match(line) for line in (text or "").split("\n"))


def indent_lines(text: str) -> list[str]:
    """코드 블록을 만드는(= 4칸 이상 들여쓴) 줄 목록. 테스트·디버깅용."""
    return [line for line in (text or "").split("\n") if _CODE_BLOCK_INDENT.match(line)]


def clean_html(text: str) -> str:
    """HTML의 줄 앞 들여쓰기를 정리해 Markdown 코드 블록 오인을 막는다.

    - 4칸 이상 들여쓴 줄: 앞 공백을 모두 제거한다.
    - 1~3칸 들여쓴 줄: 그대로 둔다(코드 블록이 아니므로 화면 그대로).
    - HTML 태그가 없는 문자열: 그대로 돌려준다(들여쓴 코드 예시 보호).
    """
    if not text or "<" not in text:
        return text
    lines = text.split("\n")
    if not any(_CODE_BLOCK_INDENT.match(line) for line in lines):
        return text
    return "\n".join(
        _LEADING_SPACE.sub("", line) if _CODE_BLOCK_INDENT.match(line) else line
        for line in lines
    )
