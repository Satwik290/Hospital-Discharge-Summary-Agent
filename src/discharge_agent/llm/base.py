from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol


@dataclass
class LlmResponse:
    text: str
    raw: object | None = None


class LlmProvider(Protocol):
    def generate(self, prompt: str, *, temperature: float = 0.0) -> LlmResponse:
        ...

