"""Optional LLM resolver for transcript conflicts (Ollama).

The LLM only chooses between the two existing hypotheses (A/B) or answers "unsure"; free-form
corrections are not accepted, so it cannot introduce text that neither ASR pass heard. It sees
the whole draft so it can use repetition (choruses) and grammar as evidence, but it never hears
the audio, so its choices are treated as weak evidence by the combined policy.

VRAM: on a single 8 GB card, a local 9B Q4 model (~6.6 GB) cannot share the GPU with the ASR
models. Run the LLM after the ASR stage has released its models and pass keep_alive=0 so Ollama
frees its memory right after answering.
"""

from __future__ import annotations

import re

import httpx

from .resolve import Conflict, Diff
from .text import Token, render

# Ollama does not enforce `format` schemas for qwen3.5 with thinking disabled (observed: plain
# numbered lines came back), so the answer format is a strict one-line-per-id text protocol.
_LINE = re.compile(r"^\s*(?:id\s*)?(\d+)\s*[:.)\-]\s*\(?\s*(A|B|unsure)\b\)?\s*[-:–—]?\s*(.*)$", re.IGNORECASE)

_SYSTEM = (
    "You review song-lyric transcriptions. Two speech recognizers transcribed the same song; where they "
    "disagree the draft shows ⟦n: A=… | B=…⟧. For each n choose the option more likely to be the real sung lyric, "
    "using grammar, meaning, the language, and repeated lines elsewhere in the song (choruses usually repeat exactly). "
    "Empty options (A=∅ or B=∅) mean that recognizer heard nothing there; choose ∅ only if the other text looks like a "
    'hallucination or a duplicate. Answer "unsure" when neither option is clearly better. Do not invent new text. '
    "Reply with exactly one line per requested id and nothing else, formatted as: <id>: <A|B|unsure> - <reason, max 15 words>"
)


class OllamaResolver:
    def __init__(self, url: str, model: str, keep_alive: str | int = "5m", timeout: float = 300.0):
        self.url = url.rstrip("/")
        self.model = model
        self.keep_alive = keep_alive
        self.timeout = timeout
        self.raw_responses: list[str] = []
        self.seconds = 0.0

    def draft(self, d: Diff) -> str:
        parts: list[str] = []
        line: list[Token] = []

        def flush():
            if line:
                parts.append(render(line))
                line.clear()

        for x in d.items:
            if isinstance(x, Token):
                if x.break_before:
                    flush()
                    parts.append("\n")
                line.append(x)
            else:
                flush()
                parts.append(_marker(x))
        flush()
        return "".join(p if p == "\n" else p + " " for p in parts).replace(" \n", "\n").strip()

    def choose(self, d: Diff, language: str | None, batch: int = 12) -> dict[int, dict]:
        """Decide all conflicts, `batch` ids per request (the whole draft is always shown)."""
        self.raw_responses = []
        self.seconds = 0.0
        if not d.conflicts:
            return {}
        draft = self.draft(d)
        ids = [c.id for c in d.conflicts]
        out: dict[int, dict] = {}
        for k in range(0, len(ids), batch):
            out.update(self._ask(draft, language, ids[k : k + batch]))
        return out

    def _ask(self, draft: str, language: str | None, ids: list[int]) -> dict[int, dict]:
        user = f"Song language: {language or 'unknown'}.\n\nDraft:\n{draft}\n\nDecide only these conflict ids: {', '.join(map(str, ids))}."
        body = {
            "model": self.model,
            "messages": [{"role": "system", "content": _SYSTEM}, {"role": "user", "content": user}],
            "stream": False,
            "think": False,
            "keep_alive": self.keep_alive,
            # Bounded output: structured generation can otherwise run away on long reasons.
            "options": {"temperature": 0, "num_ctx": 16384, "num_predict": 60 * len(ids) + 64},
        }
        try:
            r = httpx.post(f"{self.url}/api/chat", json=body, timeout=self.timeout)
            r.raise_for_status()
            data = r.json()
        except httpx.HTTPError as e:
            self.raw_responses.append(f"error: {e!r}")
            return {}
        raw = data["message"]["content"]
        self.raw_responses.append(raw)
        self.seconds += data.get("total_duration", 0) / 1e9
        return parse_decisions(raw, ids)


def parse_decisions(raw: str, ids: list[int]) -> dict[int, dict]:
    """Parse `<id>: A|B|unsure - reason` lines; ids not requested or not parseable are ignored."""
    out: dict[int, dict] = {}
    for line in raw.splitlines():
        m = _LINE.match(line)
        if not m or int(m.group(1)) not in ids or int(m.group(1)) in out:
            continue
        choice = {"a": "a", "b": "b"}.get(m.group(2).lower(), "unsure")
        out[int(m.group(1))] = {"choice": choice, "reason": m.group(3).strip()[:300]}
    return out


def _marker(c: Conflict) -> str:
    a = render(c.a) or "∅"
    b = render(c.b) or "∅"
    return f"⟦{c.id}: A={a} | B={b}⟧"
