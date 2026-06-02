from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from pathlib import Path


@dataclass
class Correction:
    pattern: str
    replacement: str
    section: str = "global"
    safety_note: str = "Style/formatting only; does not add clinical facts."


class CorrectionMemory:
    def __init__(self, path: Path) -> None:
        self.path = path
        self.corrections: list[Correction] = []
        if path.exists():
            self.load()

    def add(self, correction: Correction) -> None:
        if correction not in self.corrections:
            self.corrections.append(correction)

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps([asdict(c) for c in self.corrections], indent=2), encoding="utf-8")

    def load(self) -> None:
        self.corrections = [Correction(**item) for item in json.loads(self.path.read_text(encoding="utf-8"))]

    def as_prompt_context(self) -> str:
        if not self.corrections:
            return "No learned style corrections yet."
        lines = ["Learned safe style corrections. Do not use them to add facts:"]
        for item in self.corrections:
            lines.append(f"- In {item.section}, replace pattern `{item.pattern}` with `{item.replacement}`.")
        return "\n".join(lines)

