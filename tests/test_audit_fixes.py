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

