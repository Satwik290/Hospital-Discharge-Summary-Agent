import pytest
from discharge_agent.models import DocumentPage, DischargeSummaryDraft, FieldStatus
from discharge_agent.orchestrator import DischargeAgent
from discharge_agent.config import Settings
from discharge_agent.llm.mock_provider import MockProvider

def test_check_patient_consistency_flags_mismatches():
    settings = Settings.from_env()
    agent = DischargeAgent(settings, MockProvider())
    
    # 1. Test case: No mismatches
    pages_ok = [
        DocumentPage(patient_id="p1", document="doc1.pdf", page=1, note_type="admission_note", text="UHID: 12345\nPatient Name: John Doe\nGender: Male"),
        DocumentPage(patient_id="p1", document="doc1.pdf", page=2, note_type="discharge_note", text="UHID: 12345\nPatient Name: John Doe\nGender: Male")
    ]
    agent.escalation_tool.items = []
    agent._check_patient_consistency(pages_ok)
    assert len(agent.escalation_tool.items) == 0

    # 2. Test case: Mismatched UHIDs/MRNs
    pages_bad_uhid = [
        DocumentPage(patient_id="p1", document="doc1.pdf", page=1, note_type="admission_note", text="UHID: 12345\nPatient Name: John Doe"),
        DocumentPage(patient_id="p1", document="doc1.pdf", page=2, note_type="discharge_note", text="UHID: 99999\nPatient Name: John Doe")
    ]
    agent.escalation_tool.items = []
    agent._check_patient_consistency(pages_bad_uhid)
    assert len(agent.escalation_tool.items) == 1
    assert "Mismatched UHIDs/MRNs found in record" in agent.escalation_tool.items[0].reason

    # 3. Test case: Mismatched patient names
    pages_bad_name = [
        DocumentPage(patient_id="p1", document="doc1.pdf", page=1, note_type="admission_note", text="UHID: 12345\nPatient Name: John Doe"),
        DocumentPage(patient_id="p1", document="doc1.pdf", page=2, note_type="discharge_note", text="UHID: 12345\nPatient Name: Jane Smith")
    ]
    agent.escalation_tool.items = []
    agent._check_patient_consistency(pages_bad_name)
    assert len(agent.escalation_tool.items) == 1
    assert "Mismatched patient names found in record" in agent.escalation_tool.items[0].reason

    # 4. Test case: Mismatched patient genders
    pages_bad_gender = [
        DocumentPage(patient_id="p1", document="doc1.pdf", page=1, note_type="admission_note", text="UHID: 12345\nPatient Name: John Doe\nGender: Male"),
        DocumentPage(patient_id="p1", document="doc1.pdf", page=2, note_type="discharge_note", text="UHID: 12345\nPatient Name: John Doe\nGender: Female")
    ]
    agent.escalation_tool.items = []
    agent._check_patient_consistency(pages_bad_gender)
    assert len(agent.escalation_tool.items) == 1
    assert "Mismatched patient genders found in record" in agent.escalation_tool.items[0].reason

def test_cross_populate_pending_results():
    settings = Settings.from_env()
    agent = DischargeAgent(settings, MockProvider())
    
    draft = DischargeSummaryDraft.empty("p1")
    draft.pending_results.status = FieldStatus.MISSING
    draft.pending_results.value = "MISSING"
    
    draft.follow_up_instructions.value = "Follow up in 2 weeks. Urine culture and sensitivity report awaited."
    
    agent._cross_populate_pending_results(draft)
    
    assert draft.pending_results.status == FieldStatus.PENDING
    assert isinstance(draft.pending_results.value, list)
    assert any("report awaited" in val.lower() for val in draft.pending_results.value)
