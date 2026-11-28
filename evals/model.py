"""Model interface and the CPU-only stub model (CHARTER.md section 7.2).

Every arm talks to a model only through ``Model``, so all arms share weights, decoding and
token accounting (R9). The real backend is ``evals.hf_model``.
"""

from __future__ import annotations

import hashlib
import re
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Literal, Protocol


@dataclass(frozen=True)
class Message:
    role: Literal["system", "user", "assistant"]
    content: str


@dataclass(frozen=True)
class Completion:
    text: str
    prompt_tokens: int
    completion_tokens: int


class Model(Protocol):
    @property
    def identifier(self) -> str: ...

    def seed(self, seed: int) -> None: ...

    def count_prompt_tokens(self, messages: Sequence[Message], prefill: str) -> int: ...

    def complete(
        self, messages: Sequence[Message], prefill: str, max_new_tokens: int, stop: tuple[str, ...]
    ) -> Completion: ...


Responder = Callable[[Sequence[Message]], str]
_WORD = re.compile(r"[a-z][a-z-]+")
_SLOT = re.compile(r"\{[^}]*\}")


def hashed_responder(messages: Sequence[Message]) -> str:
    """Deterministic command built from the templates and words found in the prompt.

    It fills a template chosen by a hash of the prompt with words of the last message. Most
    commands are plausible and many are invalid, which exercises every path of the harness.
    """
    digest = hashlib.sha256("\x1e".join(m.content for m in messages).encode("utf-8")).digest()
    listed = [line[2:].strip() for line in messages[0].content.splitlines() if line[:2] == "- "]
    templates = listed or ["look"]
    words = _WORD.findall(messages[-1].content.lower()) or ["thing"]
    template = templates[digest[0] % len(templates)]
    picks = iter(range(1, len(digest)))
    return _SLOT.sub(lambda _: words[digest[next(picks)] % len(words)], template)


class StubModel:
    """Deterministic model without weights. A token is a whitespace-separated word."""

    def __init__(self, responder: Responder = hashed_responder) -> None:
        self._responder = responder

    @property
    def identifier(self) -> str:
        return "stub"

    def seed(self, seed: int) -> None:
        return None

    def count_prompt_tokens(self, messages: Sequence[Message], prefill: str) -> int:
        return sum(len(m.content.split()) for m in messages) + len(prefill.split())

    def complete(
        self, messages: Sequence[Message], prefill: str, max_new_tokens: int, stop: tuple[str, ...]
    ) -> Completion:
        words = self._responder(messages).split()[:max_new_tokens]
        text = " ".join(words) + (stop[0] if stop else "")
        return Completion(text, self.count_prompt_tokens(messages, prefill), len(words))
