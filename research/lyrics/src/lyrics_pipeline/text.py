"""Script detection, normalization, and comparison units for multilingual lyrics.

Comparison units are what transcripts are diffed and scored on:
  - one unit per CJK ideograph, kana, or Hangul syllable
  - one unit per run of Latin letters/digits (an English "word")
Punctuation and whitespace are not units. Display text is never rewritten here;
normalization is only used to decide whether two units match.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass

_KANA = re.compile(r"[぀-ゟ゠-ヿㇰ-ㇿｦ-ﾟ]")
_HANGUL = re.compile(r"[가-힯ᄀ-ᇿ㄰-㆏]")
_HAN = re.compile(r"[㐀-䶿一-鿿豈-﫿\U00020000-\U0002ebef]")
_LATIN = re.compile(r"[A-Za-zÀ-ɏ]")

# One comparison unit: a single CJK/kana/Hangul character, or a word of letters/digits/apostrophes.
_UNIT = re.compile(
    r"[㐀-䶿一-鿿豈-﫿\U00020000-\U0002ebef]"
    r"|[぀-ゟ゠-ヿㇰ-ㇿｦ-ﾟ]"
    r"|[가-힯]"
    r"|[0-9A-Za-zÀ-ɏ']+"
)

CJK_LANGUAGES = ("Japanese", "Chinese", "Cantonese", "Korean")
SENTENCE_BREAK = re.compile(r"[。．.！!？?\n]")


def nfkc(text: str) -> str:
    return unicodedata.normalize("NFKC", text)


def is_cjk_unit(unit: str) -> bool:
    return bool(_HAN.match(unit) or _KANA.match(unit) or _HANGUL.match(unit))


@dataclass(frozen=True)
class Span:
    text: str
    start: int
    end: int


def unit_spans(text: str) -> list[Span]:
    """Comparison units with character offsets into the NFKC-normalized text."""
    norm = nfkc(text)
    return [Span(m.group(0), m.start(), m.end()) for m in _UNIT.finditer(norm)]


def units(text: str) -> list[str]:
    return [s.text for s in unit_spans(text)]


def match_key(unit: str) -> str:
    """Key used to decide whether two units are 'the same' (case/width-insensitive, kana-insensitive)."""
    u = nfkc(unit).lower().strip("'")
    # Treat katakana and hiragana as equal for matching: lyrics freely alternate between them.
    return "".join(chr(ord(c) - 0x60) if "ァ" <= c <= "ヶ" else c for c in u)


def detect_script(text: str) -> str:
    """Dominant script of a line: 'ja' if any kana, 'ko' if Hangul, 'zh' if Han, else 'latin'."""
    if _KANA.search(text):
        return "ja"
    if _HANGUL.search(text):
        return "ko"
    if _HAN.search(text):
        return "zh"
    return "latin"


@dataclass
class Token:
    """One comparison unit placed in a transcript.

    `space_before`/`break_before` preserve the display layout of the source text;
    `start`/`end` are seconds once aligned. `flags` records provenance and uncertainty.
    """

    text: str
    start: float | None = None
    end: float | None = None
    space_before: bool = False
    break_before: bool = False
    flags: tuple[str, ...] = ()

    def to_dict(self) -> dict:
        d = {"text": self.text, "start": self.start, "end": self.end}
        if self.flags:
            d["flags"] = list(self.flags)
        return d


def tokenize(text: str) -> list[Token]:
    """Split display text into Tokens, recording spaces and sentence/line breaks between units."""
    norm = nfkc(text)
    out: list[Token] = []
    prev_end = 0
    for sp in unit_spans(norm):
        gap = norm[prev_end : sp.start]
        out.append(
            Token(
                sp.text,
                space_before=bool(out) and any(c.isspace() for c in gap),
                break_before=bool(out) and bool(SENTENCE_BREAK.search(gap)),
            )
        )
        prev_end = sp.end
    return out


def render(tokens: list[Token]) -> str:
    """Display text for tokens on one line."""
    out: list[str] = []
    for i, t in enumerate(tokens):
        if i and (t.space_before or (not is_cjk_unit(t.text) and not is_cjk_unit(tokens[i - 1].text))):
            out.append(" ")
        out.append(t.text)
    return "".join(out)
