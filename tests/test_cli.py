from pathlib import Path

from discharge_agent.cli import resolve_patient_dirs


def test_resolve_patient_dirs_single_patient(tmp_path: Path):
    (tmp_path / "note.pdf").write_bytes(b"%PDF")

    assert resolve_patient_dirs(tmp_path) == [tmp_path]


def test_resolve_patient_dirs_single_pdf(tmp_path: Path):
    pdf = tmp_path / "patient.pdf"
    pdf.write_bytes(b"%PDF")

    assert resolve_patient_dirs(pdf) == [pdf]


def test_resolve_patient_dirs_parent_folder(tmp_path: Path):
    patient = tmp_path / "patient_001"
    patient.mkdir()
    (patient / "note.pdf").write_bytes(b"%PDF")

    assert resolve_patient_dirs(tmp_path) == [patient]
