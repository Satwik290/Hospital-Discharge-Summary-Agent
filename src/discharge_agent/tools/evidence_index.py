from __future__ import annotations

import re
from collections import defaultdict

from discharge_agent.models import DocumentPage, EvidenceSpan


class EvidenceIndex:
    def __init__(self, pages: list[DocumentPage]) -> None:
        self.pages = pages
        self.by_note_type: dict[str, list[DocumentPage]] = defaultdict(list)
        for page in pages:
            self.by_note_type[page.note_type].append(page)

    def search(self, terms: list[str], note_types: list[str] | None = None, limit: int = 8) -> list[EvidenceSpan]:
        candidates = self.pages
        if note_types:
            wanted = set(note_types)
            candidates = [page for page in candidates if page.note_type in wanted]
        scored: list[tuple[int, EvidenceSpan]] = []
        for page in candidates:
            text_lower = page.text.lower()
            # Use regex word boundaries for search scoring to avoid substring false matches
            score = 0
            for term in terms:
                # Compile regex for word boundary
                pattern = re.compile(rf"\b{re.escape(term.lower())}\b")
                score += len(pattern.findall(text_lower))

            if score <= 0:
                continue
            quote = best_quote(page.text, terms)
            scored.append(
                (
                    score,
                    EvidenceSpan(
                        document=page.document,
                        page=page.page,
                        note_type=page.note_type,
                        quote=quote,
                        confidence=min(1.0, 0.55 + score * 0.1),
                    ),
                )
            )
        scored.sort(key=lambda item: item[0], reverse=True)
        return [span for _, span in scored[:limit]]

    def all_text(self) -> str:
        return "\n\n".join(f"[{p.document} p.{p.page} {p.note_type}]\n{p.text}" for p in self.pages)


def best_quote(text: str, terms: list[str], max_chars: int = 1500) -> str:
    lines = text.splitlines()
    lowered_terms = [term.lower() for term in terms]
    
    match_idx = None
    for idx, line in enumerate(lines):
        if any(term in line.lower() for term in lowered_terms):
            match_idx = idx
            break
            
    if match_idx is None:
        return text.strip()[:max_chars]
        
    start = max(0, match_idx - 1)
    end = min(len(lines), match_idx + 10)
    
    quote = "\n".join(lines[start:end])
    return quote.strip()[:max_chars]

