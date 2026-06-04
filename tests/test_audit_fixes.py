import pytest
from discharge_agent.models import DocumentPage, DischargeSummaryDraft, FieldStatus
from discharge_agent.orchestrator import (
    DischargeAgent,
    _names_overlap,
    _find_conflicting_names,
)
from discharge_agent.config import Settings
from discharge_agent.llm.mock_provider import MockProvider

# ---------------------------------------------------------------------------
# Patient consistency check
# ---------------------------------------------------------------------------

def _agent():
    """Convenience factory for a fresh agent with MockProvider."""
    return DischargeAgent(Settings.from_env(), MockProvider())


def test_check_patient_consistency_no_mismatches():
    """Records where every page agrees on name/UHID/gender must not trigger any escalation."""
    agent = _agent()
    pages = [
        DocumentPage(patient_id="p1", document="doc.pdf", page=1, note_type="admission_note",
                     text="UHID: 12345\nPatient Name: John Doe\nGender: Male"),
        DocumentPage(patient_id="p1", document="doc.pdf", page=2, note_type="discharge_note",
                     text="UHID: 12345\nPatient Name: John Doe\nGender: Male"),
    ]
    agent.escalation_tool.items = []
    agent._check_patient_consistency(pages)
    assert len(agent.escalation_tool.items) == 0


def test_check_patient_consistency_mismatched_uhid():
    agent = _agent()
    pages = [
        DocumentPage(patient_id="p1", document="doc.pdf", page=1, note_type="admission_note",
                     text="UHID: 12345\nPatient Name: John Doe"),
        DocumentPage(patient_id="p1", document="doc.pdf", page=2, note_type="discharge_note",
                     text="UHID: 99999\nPatient Name: John Doe"),
    ]
    agent.escalation_tool.items = []
    agent._check_patient_consistency(pages)
    assert any("Mismatched UHIDs/MRNs" in item.reason for item in agent.escalation_tool.items)


def test_check_patient_consistency_mismatched_name():
    agent = _agent()
    pages = [
        DocumentPage(patient_id="p1", document="doc.pdf", page=1, note_type="admission_note",
                     text="UHID: 12345\nPatient Name: John Doe"),
        DocumentPage(patient_id="p1", document="doc.pdf", page=2, note_type="discharge_note",
                     text="UHID: 12345\nPatient Name: Jane Smith"),
    ]
    agent.escalation_tool.items = []
    agent._check_patient_consistency(pages)
    assert any("Mismatched patient names" in item.reason for item in agent.escalation_tool.items)


def test_check_patient_consistency_mismatched_gender():
    agent = _agent()
    pages = [
        DocumentPage(patient_id="p1", document="doc.pdf", page=1, note_type="admission_note",
                     text="UHID: 12345\nPatient Name: John Doe\nGender: Male"),
        DocumentPage(patient_id="p1", document="doc.pdf", page=2, note_type="discharge_note",
                     text="UHID: 12345\nPatient Name: John Doe\nGender: Female"),
    ]
    agent.escalation_tool.items = []
    agent._check_patient_consistency(pages)
    assert any("Mismatched patient genders" in item.reason for item in agent.escalation_tool.items)


def test_check_patient_consistency_blocklist_suppresses_false_positives():
    """Blocklist terms like FREQUENCY, DURATION, SIGNATURE must not be treated as names."""
    agent = _agent()
    pages = [
        DocumentPage(patient_id="p1", document="doc.pdf", page=1, note_type="admission_note",
                     text="Patient Name: Priya Sharma\nAge: 35\nGender: Female"),
        # Medication table header — should NOT register as a second patient name
        DocumentPage(patient_id="p1", document="doc.pdf", page=2, note_type="discharge_note",
                     text="Medication Name Frequency Duration\nPatient Name: Priya Sharma"),
    ]
    agent.escalation_tool.items = []
    agent._check_patient_consistency(pages)
    name_mismatches = [i for i in agent.escalation_tool.items if "Mismatched patient names" in i.reason]
    assert len(name_mismatches) == 0, f"Unexpected false-positive: {name_mismatches}"


# ---------------------------------------------------------------------------
# Helper function unit tests
# ---------------------------------------------------------------------------

def test_names_overlap_true():
    assert _names_overlap("PRIYA SHARMA", "PRIYA SHARMA DEVI") is True


def test_names_overlap_false():
    assert _names_overlap("JOHN DOE", "JANE SMITH") is False


def test_names_overlap_single_word_no_overlap():
    # Shares only 1 significant word — threshold is 2
    assert _names_overlap("JOHN SMITH", "JANE SMITH") is False


def test_find_conflicting_names_no_conflict():
    # "JOHN" is a substring of "JOHN DOE", so only one distinct name → no conflict
    assert _find_conflicting_names({"JOHN", "JOHN DOE"}) == set()


def test_find_conflicting_names_with_conflict():
    result = _find_conflicting_names({"JOHN DOE", "JANE SMITH"})
    assert result == {"JOHN DOE", "JANE SMITH"}


# ---------------------------------------------------------------------------
# Cross-populate pending results (unchanged behaviour)
# ---------------------------------------------------------------------------

def test_cross_populate_pending_results():
    agent = _agent()
    draft = DischargeSummaryDraft.empty("p1")
    draft.pending_results.status = FieldStatus.MISSING
    draft.pending_results.value = "MISSING"
    draft.follow_up_instructions.value = "Follow up in 2 weeks. Urine culture and sensitivity report awaited."
    agent._cross_populate_pending_results(draft)
    assert draft.pending_results.status == FieldStatus.PENDING
    assert isinstance(draft.pending_results.value, list)
    assert any("report awaited" in val.lower() for val in draft.pending_results.value)


# ---------------------------------------------------------------------------
# Additional final audit fixes unit tests
# ---------------------------------------------------------------------------

from discharge_agent.models import EvidenceSpan, ClinicalField
from discharge_agent.safety.guardrails import SafetyValidator, GuardrailViolation
from discharge_agent.tools.medication_reconciler import parse_medication_lines
from discharge_agent.orchestrator import detect_pending_or_conflict, SectionQuery

def test_hospital_course_synthesis_fallback():
    agent = _agent()
    draft = DischargeSummaryDraft.empty("p1")
    section = SectionQuery("hospital_course", ["hospital course"])
    spans = [EvidenceSpan(document="doc.pdf", page=1, quote="Patient was treated with IV antibiotics.", note_type="discharge_note")]
    
    # Mock LLM returning a string containing "MISSING"
    class MockMissingLLM:
        def generate(self, prompt, *, temperature=0.0):
            from discharge_agent.llm.base import LlmResponse
            return LlmResponse(text="MISSING - Insufficient info")
            
    class MockIndex:
        def search(self, terms, note_types=None, limit=6):
            return spans

    agent.llm = MockMissingLLM()
    agent._extract_section(draft, MockIndex(), section, 2)
    
    # Should fall back to evidence quotes and status SUPPORTED
    assert draft.hospital_course.status == FieldStatus.SUPPORTED
    assert draft.hospital_course.value == ["Patient was treated with IV antibiotics."]


def test_safety_validator_ignores_placeholder_missing_on_missing_status():
    validator = SafetyValidator()
    # Missing status with placeholder "MISSING" or "PENDING" value should be fine
    field1 = ClinicalField("demographics", value="MISSING", status=FieldStatus.MISSING)
    field2 = ClinicalField("pending_results", value="PENDING", status=FieldStatus.PENDING)
    
    validator.validate_field(field1)
    validator.validate_field(field2)
    
    # However, a real clinical value with MISSING status should fail
    field3 = ClinicalField("demographics", value="Priya Sharma", status=FieldStatus.MISSING)
    with pytest.raises(GuardrailViolation):
        validator.validate_field(field3)


def test_check_patient_consistency_filters_blocklist_always():
    agent = _agent()
    # Pages containing form headers in patient name pattern
    pages = [
        DocumentPage(patient_id="p1", document="doc.pdf", page=1, note_type="admission_note",
                     text="Patient Name: FREQUENCY DURATION\nPatient Name: CROSS CHECKED INCHARGE"),
    ]
    agent.escalation_tool.items = []
    agent._check_patient_consistency(pages)
    
    # Since all names are blocklisted, no name conflicts should be flagged
    assert len(agent.escalation_tool.items) == 0


def test_medication_parser_rejects_ocr_garbage():
    # A line of pure OCR noise with space-separated letters should be ignored
    raw_text = "i o m e a e n s o n r o m s | y y\nParacetamol 500mg"
    meds = parse_medication_lines(raw_text)
    
    assert len(meds) == 1
    assert meds[0].name == "Paracetamol"
    assert meds[0].dose == "500mg"


def test_follow_up_instructions_not_marked_pending():
    spans = [EvidenceSpan(document="doc.pdf", page=1, quote="Follow up. Lab report awaited.", note_type="discharge_note")]
    
    # follow_up_instructions section should remain SUPPORTED
    status = detect_pending_or_conflict(spans, "follow_up_instructions")
    assert status == FieldStatus.SUPPORTED
    
    # Other sections with same span should be PENDING
    status_other = detect_pending_or_conflict(spans, "demographics")
    assert status_other == FieldStatus.PENDING
