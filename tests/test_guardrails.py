import pytest

from discharge_agent.models import ClinicalField, FieldStatus
from discharge_agent.safety.guardrails import GuardrailViolation, SafetyValidator


def test_supported_field_without_evidence_is_rejected():
    validator = SafetyValidator()
    field = ClinicalField("Principal diagnosis", value="Pneumonia", status=FieldStatus.SUPPORTED)

    with pytest.raises(GuardrailViolation):
        validator.validate_field(field)


def test_missing_field_without_value_is_allowed():
    validator = SafetyValidator()
    field = ClinicalField("Pending results", status=FieldStatus.MISSING)

    validator.validate_field(field)

