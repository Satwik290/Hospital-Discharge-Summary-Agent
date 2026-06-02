from discharge_agent.models import DocumentPage
from discharge_agent.tools.evidence_index import EvidenceIndex


def test_search_returns_cited_spans():
    index = EvidenceIndex(
        [
            DocumentPage(
                patient_id="p1",
                document="admission.pdf",
                page=1,
                note_type="admission_note",
                text="Admission date: 2026-01-01. Principal diagnosis: pneumonia.",
            )
        ]
    )

    spans = index.search(["principal diagnosis"])

    assert len(spans) == 1
    assert spans[0].document == "admission.pdf"
    assert spans[0].page == 1
    assert "Principal diagnosis" in spans[0].quote

