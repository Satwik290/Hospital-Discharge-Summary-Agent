from __future__ import annotations

from dataclasses import asdict, dataclass, field
from enum import Enum
from pathlib import Path
from typing import Any


class FieldStatus(str, Enum):
    SUPPORTED = "SUPPORTED"
    MISSING = "MISSING"
    PENDING = "PENDING"
    CONFLICT = "CONFLICT"
    FAILED_EXTRACTION = "FAILED_EXTRACTION"
    NEEDS_CLINICIAN_REVIEW = "NEEDS_CLINICIAN_REVIEW"


class ToolStatus(str, Enum):
    OK = "OK"
    RETRYABLE_ERROR = "RETRYABLE_ERROR"
    FAILED = "FAILED"


@dataclass
class EvidenceSpan:
    document: str
    page: int
    note_type: str
    quote: str
    confidence: float = 1.0


@dataclass
class ClinicalField:
    name: str
    value: str | list[str] | None = None
    status: FieldStatus = FieldStatus.MISSING
    evidence: list[EvidenceSpan] = field(default_factory=list)
    conflicts: list[str] = field(default_factory=list)
    review_notes: list[str] = field(default_factory=list)

    def add_evidence(self, span: EvidenceSpan) -> None:
        if span.quote and span not in self.evidence:
            self.evidence.append(span)


@dataclass
class Medication:
    name: str
    dose: str | None = None
    route: str | None = None
    frequency: str | None = None
    reason: str | None = None
    evidence: list[EvidenceSpan] = field(default_factory=list)

    @property
    def normalized_name(self) -> str:
        return " ".join(self.name.lower().replace("-", " ").split())

    def comparable_sig(self) -> tuple[str | None, str | None, str | None]:
        return (
            _norm_optional(self.dose),
            _norm_optional(self.route),
            _norm_optional(self.frequency),
        )


@dataclass
class MedicationChange:
    medication: str
    change_type: str
    before: Medication | None
    after: Medication | None
    documented_reason: str | None
    needs_review: bool
    review_note: str


@dataclass
class ToolResult:
    status: ToolStatus
    data: Any = None
    error: str | None = None


@dataclass
class AgentTraceStep:
    iteration: int
    decision: str
    action: str
    input_summary: str
    result_summary: str
    next_decision: str
    error: str | None = None


@dataclass
class DocumentPage:
    patient_id: str
    document: str
    page: int
    note_type: str
    text: str


@dataclass
class DischargeSummaryDraft:
    patient_id: str
    demographics: ClinicalField
    admission_date: ClinicalField
    discharge_date: ClinicalField
    principal_diagnosis: ClinicalField
    secondary_diagnoses: ClinicalField
    hospital_course: ClinicalField
    procedures: ClinicalField
    discharge_medications: ClinicalField
    allergies: ClinicalField
    follow_up_instructions: ClinicalField
    pending_results: ClinicalField
    discharge_condition: ClinicalField
    medication_changes: list[MedicationChange] = field(default_factory=list)
    escalations: list[str] = field(default_factory=list)

    @classmethod
    def empty(cls, patient_id: str) -> "DischargeSummaryDraft":
        return cls(
            patient_id=patient_id,
            demographics=ClinicalField("Patient demographics"),
            admission_date=ClinicalField("Admission date"),
            discharge_date=ClinicalField("Discharge date"),
            principal_diagnosis=ClinicalField("Principal diagnosis"),
            secondary_diagnoses=ClinicalField("Secondary diagnoses", value=[]),
            hospital_course=ClinicalField("Hospital course"),
            procedures=ClinicalField("Procedures", value=[]),
            discharge_medications=ClinicalField("Discharge medications", value=[]),
            allergies=ClinicalField("Allergies"),
            follow_up_instructions=ClinicalField("Follow-up instructions"),
            pending_results=ClinicalField("Pending results", value=[]),
            discharge_condition=ClinicalField("Discharge condition"),
        )

    def clinical_fields(self) -> list[ClinicalField]:
        return [
            self.demographics,
            self.admission_date,
            self.discharge_date,
            self.principal_diagnosis,
            self.secondary_diagnoses,
            self.hospital_course,
            self.procedures,
            self.discharge_medications,
            self.allergies,
            self.follow_up_instructions,
            self.pending_results,
            self.discharge_condition,
        ]


def to_jsonable(value: Any) -> Any:
    if isinstance(value, Enum):
        return value.value
    if isinstance(value, Path):
        return str(value)
    if hasattr(value, "__dataclass_fields__"):
        return {k: to_jsonable(v) for k, v in asdict(value).items()}
    if isinstance(value, list):
        return [to_jsonable(v) for v in value]
    if isinstance(value, dict):
        return {k: to_jsonable(v) for k, v in value.items()}
    return value


def _norm_optional(value: str | None) -> str | None:
    return " ".join(value.lower().split()) if value else None

