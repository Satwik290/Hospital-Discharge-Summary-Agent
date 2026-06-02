from __future__ import annotations

import re


class SimulatedDoctorReviewer:
    """Hidden-policy reviewer for synthetic feedback-loop experiments."""

    REWRITES = {
        r"\bHTN\b": "hypertension",
        r"\bDM2\b": "type 2 diabetes mellitus",
        r"\bSOB\b": "shortness of breath",
        r"\bPt\b": "Patient",
    }

    def edit(self, draft_markdown: str) -> str:
        edited = draft_markdown
        for pattern, replacement in self.REWRITES.items():
            edited = re.sub(pattern, replacement, edited)
        edited = self._standardize_review_flags(edited)
        return edited

    def _standardize_review_flags(self, value: str) -> str:
        return value.replace("Review:", "Clinician review required:")

