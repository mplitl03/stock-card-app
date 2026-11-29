"""st.markdown(unsafe_allow_html=True)에 넘기는 HTML 정리 도구.

Markdown 파서는 **줄 앞 공백이 4칸 이상인 줄**을 들여쓴 코드 블록으로 해석한다.
HTML 문자열을 f-string 안에서 들여써 만들면(예: 함수 안에서 4칸 들여쓴
`<div class="cd-range">`) 그 줄이 코드 블록이 되어 태그가 글자 그대로 화면에
찍힌다. 2026-11-29 사용자 화면에서 `cd-range` 블록이 이렇게 깨졌다.

렌더링 직전에 모든 줄의 앞 공백을 걷어 내면 태그가 항상 줄 맨 앞에서 시작해
코드 블록으로 오인될 수 없다. HTML은 줄 앞 공백을 의미로 쓰지 않으므로
(이 앱에는 <pre>·<textarea>가 없다) 화면은 그대로다.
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


def clean_html(text: str) -> str:
    """HTML의 줄 앞 들여쓰기를 정리해 Markdown 코드 블록 오인을 막는다.

    - 4칸 이상 들여쓴 줄: 앞 공백을 모두 제거한다.
    - 1~3칸 들여쓴 줄: 그대로 둔다(문서 가독성 유지, 코드 블록은 아님).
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
