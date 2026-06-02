from __future__ import annotations

from discharge_agent.models import ClinicalField, DischargeSummaryDraft, FieldStatus


class GuardrailViolation(ValueError):
    pass


class SafetyValidator:
    def validate_field(self, field: ClinicalField) -> None:
        if field.status == FieldStatus.SUPPORTED and not field.evidence:
            raise GuardrailViolation(f"{field.name} is SUPPORTED but has no evidence")
        if field.value and field.status not in {
            FieldStatus.SUPPORTED,
            FieldStatus.PENDING,
            FieldStatus.CONFLICT,
            FieldStatus.NEEDS_CLINICIAN_REVIEW,
        }:
            raise GuardrailViolation(f"{field.name} has value with unsafe status {field.status.value}")

    def validate_draft(self, draft: DischargeSummaryDraft) -> list[str]:
        warnings: list[str] = []
        for field in draft.clinical_fields():
            try:
                self.validate_field(field)
            except GuardrailViolation as exc:
                warnings.append(str(exc))
        return warnings

