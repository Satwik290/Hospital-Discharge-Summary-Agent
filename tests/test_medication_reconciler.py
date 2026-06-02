from discharge_agent.models import Medication
from discharge_agent.tools.medication_reconciler import MedicationReconciler


def test_reconcile_added_stopped_changed_and_unchanged():
    reconciler = MedicationReconciler()
    admission = [
        Medication("Aspirin", "81 mg", "PO", "daily"),
        Medication("Metformin", "500 mg", "PO", "BID"),
        Medication("Atorvastatin", "20 mg", "PO", "nightly"),
    ]
    discharge = [
        Medication("Aspirin", "81 mg", "PO", "daily"),
        Medication("Metformin", "1000 mg", "PO", "BID"),
        Medication("Lisinopril", "10 mg", "PO", "daily"),
    ]

    changes = reconciler.reconcile(admission, discharge)
    by_med = {change.medication.lower(): change for change in changes}

    assert by_med["aspirin"].change_type == "UNCHANGED"
    assert by_med["metformin"].change_type == "CHANGED"
    assert by_med["lisinopril"].change_type == "ADDED"
    assert by_med["atorvastatin"].change_type == "STOPPED"
    assert by_med["metformin"].needs_review is True

