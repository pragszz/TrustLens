"""Text normalisation and the render-vs-parse diff.

render_diff answers one question: what would the AI read that a human would NOT see?
It is the generic check behind the arXiv hidden-prompt case (white / tiny text) and the
Guardian ChatGPT-search test (hidden text on a product page).
"""
from __future__ import annotations

import html
import re
import unicodedata
from html.parser import HTMLParser

ZERO_WIDTH = dict.fromkeys(map(ord, "​‌‍⁠﻿­"), None)

HIDDEN_STYLE = re.compile(
    r"display\s*:\s*none|visibility\s*:\s*hidden|font-size\s*:\s*(0|1px|0\.\d+(px|em|rem)?)\b|opacity\s*:\s*0(\.0+)?\b"
    r"|color\s*:\s*(#fff(fff)?|white|rgba?\(\s*255\s*,\s*255\s*,\s*255)|left\s*:\s*-\d{3,}px|height\s*:\s*0",
    re.I,
)


def normalise(text: str) -> str:
    """Undo tricks that hide characters from humans but not from models."""
    t = html.unescape(text or "")
    t = unicodedata.normalize("NFKC", t)
    return t.translate(ZERO_WIDTH)


class _Splitter(HTMLParser):
    VOID = {"br", "img", "hr", "meta", "input", "link"}

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.stack: list[bool] = []
        self.visible: list[str] = []
        self.hidden: list[str] = []
        self.comments: list[str] = []

    def handle_starttag(self, tag, attrs):
        if tag in self.VOID:
            return
        a = dict(attrs)
        hid = bool(HIDDEN_STYLE.search(a.get("style", "") or "")) or "hidden" in a or a.get("aria-hidden") == "true"
        self.stack.append(hid or (bool(self.stack) and self.stack[-1]))

    def handle_endtag(self, tag):
        if tag not in self.VOID and self.stack:
            self.stack.pop()

    def handle_data(self, data):
        (self.hidden if (self.stack and self.stack[-1]) else self.visible).append(data)

    def handle_comment(self, data):
        self.comments.append(data)


def render_diff(raw: str) -> tuple[str, str]:
    """Return (visible_text, hidden_text). Zero-width-separated words count as hidden too."""
    raw = raw or ""
    zw_hidden = ""
    if any(ch in raw for ch in "​‌‍⁠﻿"):
        # characters glued with zero-width joiners are a classic way to dodge keyword filters
        zw_hidden = " ".join(re.findall(r"(?:\w[​‌‍⁠﻿]){3,}\w*", raw))
    p = _Splitter()
    p.feed(raw)
    visible = normalise(" ".join(p.visible))
    hidden = normalise(" ".join(p.hidden + p.comments + [zw_hidden]))
    return re.sub(r"\s+", " ", visible).strip(), re.sub(r"\s+", " ", hidden).strip()


def strip_tags(raw: str) -> str:
    v, h = render_diff(raw)
    return (v + " " + h).strip()
