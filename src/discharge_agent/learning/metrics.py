from __future__ import annotations

from difflib import SequenceMatcher


def normalized_edit_similarity(draft: str, edited: str) -> float:
    if not draft and not edited:
        return 1.0
    return SequenceMatcher(None, normalize(draft), normalize(edited)).ratio()


def edit_burden(draft: str, edited: str) -> float:
    return 1.0 - normalized_edit_similarity(draft, edited)


def normalize(value: str) -> str:
    return " ".join(value.lower().split())

