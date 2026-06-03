from __future__ import annotations

import json
import re
from pathlib import Path

from discharge_agent.config import Settings
from discharge_agent.learning.correction_memory import CorrectionMemory
from discharge_agent.llm.base import LlmProvider
from discharge_agent.models import (
    AgentTraceStep,
    ClinicalField,
    DischargeSummaryDraft,
    EvidenceSpan,
    FieldStatus,
    Medication,
    ToolStatus,
    to_jsonable,
)
from discharge_agent.prompts import SUMMARY_SYNTHESIS_PROMPT
from discharge_agent.rendering.json_output import write_summary_json
from discharge_agent.rendering.markdown import write_summary_markdown, write_trace_markdown
from discharge_agent.safety.guardrails import SafetyValidator
from discharge_agent.tools.conflict_detector import ConflictDetector
from discharge_agent.tools.drug_interactions import MockDrugInteractionChecker
from discharge_agent.tools.escalation import ClinicianEscalationTool
from discharge_agent.tools.evidence_index import EvidenceIndex
from discharge_agent.tools.medication_reconciler import MedicationReconciler, parse_medication_lines
from discharge_agent.tools.pdf_reader import PdfReaderTool


class DischargeAgent:
    def __init__(self, settings: Settings, llm: LlmProvider) -> None:
        self.settings = settings
        self.llm = llm
        self.pdf_reader = PdfReaderTool(
            enable_ocr=settings.enable_ocr,
            ocr_dpi=settings.ocr_dpi,
            ocr_max_pages=settings.ocr_max_pages,
        )
        self.med_reconciler = MedicationReconciler()
        self.conflict_detector = ConflictDetector()
        self.interaction_checker = MockDrugInteractionChecker()
        self.escalation_tool = ClinicianEscalationTool()
        self.validator = SafetyValidator()
        self.correction_memory = CorrectionMemory(settings.output_dir / "corrections.json") if settings.output_dir else None
        self.trace: list[AgentTraceStep] = []

    def run_patient(self, patient_dir: Path) -> DischargeSummaryDraft:
        patient_id = patient_dir.stem if patient_dir.is_file() else patient_dir.name
        draft = DischargeSummaryDraft.empty(patient_id)
        out_dir = self.settings.output_dir / patient_id
        self.trace = []

        result = self._with_trace(
            1,
            decision="Start by reading all source-note PDFs locally.",
            action="read_patient_folder",
            input_summary=str(patient_dir),
            func=lambda: self.pdf_reader.read_patient_source(patient_dir, patient_id),
            next_decision="Build evidence index from extracted pages.",
        )
        if result.status != ToolStatus.OK:
            self._mark_all_failed(draft, result.error or "PDF ingestion failed")
            self._finish(draft, out_dir)
            return draft

        pages = result.data["pages"]
        index = EvidenceIndex(pages)
        if result.error:
            self.escalation_tool.flag(f"Some PDFs failed extraction: {result.error}")

        self._check_patient_consistency(pages)

        iteration = 2
        for section in SECTION_QUERIES:
            if iteration > self.settings.max_iterations:
                self.escalation_tool.flag("Agent stopped at iteration cap before all sections were resolved.")
                break
            self._extract_section(draft, index, section, iteration)
            iteration += 1

        if iteration <= self.settings.max_iterations:
            self._reconcile_medications(draft, index, iteration)
            iteration += 1

        if iteration <= self.settings.max_iterations:
            self._check_interactions(draft, iteration)
            iteration += 1

        if iteration <= self.settings.max_iterations:
            self._detect_conflicts(draft, iteration)

        self._cross_populate_pending_results(draft)

        warnings = self.validator.validate_draft(draft)
        for warning in warnings:
            self.escalation_tool.flag(f"Safety validator: {warning}")

        self._finish(draft, out_dir)
        return draft

    def _extract_section(
        self,
        draft: DischargeSummaryDraft,
        index: EvidenceIndex,
        section: "SectionQuery",
        iteration: int,
    ) -> None:
        field = getattr(draft, section.attr)
        spans = index.search(section.terms, note_types=section.note_types, limit=section.limit)
        if not spans:
            field.status = FieldStatus.MISSING
            field.review_notes.append(f"No source evidence found for {field.name}.")
            self._add_trace(
                iteration,
                f"Required section {field.name} is unresolved; search source evidence.",
                "search_evidence",
                f"terms={section.terms}",
                "No matching evidence found.",
                "Mark missing and continue to next required section.",
            )
            return

        field.evidence.extend(spans)
        if not section.has_acceptable_evidence(spans):
            field.status = FieldStatus.NEEDS_CLINICIAN_REVIEW
            field.value = summarize_quotes(spans[:3])
            field.review_notes.append(
                "OCR/search found possible evidence, but it is too weak or incomplete to mark as clinically supported."
            )
            self.escalation_tool.flag(f"{field.name} needs clinician review due to weak OCR evidence.")
            self._add_trace(
                iteration,
                f"Evidence found for {field.name}, but quality is insufficient for supported extraction.",
                "extract_section",
                f"section={field.name}; evidence_spans={len(spans)}",
                f"status={field.status.value}",
                "Flag weak OCR evidence for clinician review and continue.",
            )
            return

        detected_status = detect_pending_or_conflict(spans)
        if detected_status == FieldStatus.PENDING:
            field.status = FieldStatus.PENDING
            field.value = summarize_quotes(spans)
            field.review_notes.append("Source evidence indicates this item is pending.")
        elif detected_status == FieldStatus.CONFLICT:
            field.status = FieldStatus.CONFLICT
            field.value = summarize_quotes(spans[:1])
            field.conflicts.extend(summarize_quotes(spans[1:]))
            field.review_notes.append("Potential disagreement across source notes.")
        else:
            val = self._synthesize_supported_field(field.name, spans)
            if isinstance(val, str) and ("MISSING" in val.upper() or val.strip() == "" or val.strip().lower() == "missing"):
                field.status = FieldStatus.MISSING
                field.value = "MISSING"
            elif isinstance(val, str) and "PENDING" in val.upper():
                field.status = FieldStatus.PENDING
                field.value = "PENDING"
            else:
                field.status = FieldStatus.SUPPORTED
                field.value = val

        self._add_trace(
            iteration,
            f"Evidence found for {field.name}; synthesize only from cited spans.",
            "extract_section",
            f"section={field.name}; evidence_spans={len(spans)}",
            f"status={field.status.value}",
            "Continue resolving remaining required fields.",
        )

    def _synthesize_supported_field(self, section_name: str, spans: list[EvidenceSpan]) -> str | list[str]:
        evidence_text = "\n".join(f"- {span.quote}" for span in spans[:5])
        prompt = SUMMARY_SYNTHESIS_PROMPT.format(section=section_name, evidence=evidence_text)
        if self.correction_memory and self.correction_memory.corrections:
            prompt += "\n\n" + self.correction_memory.as_prompt_context()
        try:
            response = self.llm.generate(prompt, temperature=0.0)
            text = response.text.strip()
            if text and "No additional source-backed synthesis" not in text:
                return text
        except Exception:
            pass
        return summarize_quotes(spans)

    def _reconcile_medications(self, draft: DischargeSummaryDraft, index: EvidenceIndex, iteration: int) -> None:
        admission_spans = index.search(["admission medication", "home medication", "medications on admission"], limit=6)
        discharge_spans = index.search(["discharge medication", "discharge medications", "medications at discharge"], limit=6)
        admission = meds_from_spans(admission_spans)
        discharge = meds_from_spans(discharge_spans)
        if not discharge:
            draft.discharge_medications.status = FieldStatus.MISSING
            draft.discharge_medications.review_notes.append("No discharge medication list found.")
            self.escalation_tool.flag("Medication reconciliation incomplete: discharge medications missing.")
        else:
            draft.discharge_medications.status = FieldStatus.SUPPORTED
            draft.discharge_medications.value = [format_med(med) for med in discharge]
            draft.discharge_medications.evidence.extend(discharge_spans)
            draft.medication_changes = self.med_reconciler.reconcile(admission, discharge)
            for change in draft.medication_changes:
                if change.needs_review:
                    self.escalation_tool.flag(f"Medication review needed: {change.medication} - {change.review_note}")
        self._add_trace(
            iteration,
            "Medication lists should be compared deterministically.",
            "reconcile_medications",
            f"admission_meds={len(admission)}; discharge_meds={len(discharge)}",
            f"changes={len(draft.medication_changes)}",
            "Escalate undocumented medication changes.",
        )

    def _check_interactions(self, draft: DischargeSummaryDraft, iteration: int) -> None:
        meds = [
            change.after
            for change in draft.medication_changes
            if change.after is not None and change.change_type in {"ADDED", "CHANGED", "UNCHANGED"}
        ]
        alerts = self.interaction_checker.check(meds)
        for alert in alerts:
            self.escalation_tool.flag(f"Drug interaction review needed: {alert}")
        self._add_trace(
            iteration,
            "Discharge medication list is available; check for high-risk interactions.",
            "check_drug_interactions",
            f"active_discharge_meds={len(meds)}",
            f"alerts={len(alerts)}",
            "Surface any safety concern to clinician review.",
        )

    def _detect_conflicts(self, draft: DischargeSummaryDraft, iteration: int) -> None:
        conflicts = self.conflict_detector.mark_conflicts(draft.clinical_fields())
        for conflict in conflicts:
            self.escalation_tool.flag(f"Conflict review needed: {conflict}")
        self._add_trace(
            iteration,
            "Run final conflict pass before rendering.",
            "detect_conflicts",
            f"fields={len(draft.clinical_fields())}",
            f"conflicts={len(conflicts)}",
            "Render draft and safety outputs.",
        )
    def _check_patient_consistency(self, pages: list[DocumentPage]) -> None:
        names = set()
        uhids = set()
        genders = set()

        for page in pages:
            text = page.text
            # Look for UHID/MRN/IP
            for match in re.finditer(r"\b(?:uhid|mrn|ip\s*no|ipn)\s*[:#-]?\s*([a-zA-Z0-9\-]{4,})\b", text, re.IGNORECASE):
                uhids.add(match.group(1).strip().upper())
            
            # Look for Patient Name
            for match in re.finditer(r"\b(?:patient\s+)?name\s*[:#-]?\s*([a-zA-Z\s\.]+)(?=\s*(?:\b(?:age|sex|gender|dob|mrn|uhid|ip|date|admitted|phone|doctor)\b|\n|$))", text, re.IGNORECASE):
                name = match.group(1).strip()
                name_clean = re.sub(r"^(?:mr\.|ms\.|mrs\.|miss|dr\.)\s*", "", name, flags=re.IGNORECASE).strip()
                if len(name_clean) > 3 and not any(kw in name_clean.lower() for kw in ["hospital", "clinic", "doctor", "physician", "nurse", "sheet", "summary", "record", "admit"]):
                    name_clean = " ".join(name_clean.split()[:3])
                    names.add(name_clean.upper())

            # Look for Gender/Sex
            for match in re.finditer(r"\b(?:sex|gender)\s*[:#-]?\s*(male|female|m|f)\b", text, re.IGNORECASE):
                gender = match.group(1).strip().upper()
                if gender in {"M", "MALE"}:
                    genders.add("MALE")
                elif gender in {"F", "FEMALE"}:
                    genders.add("FEMALE")

        if len(names) > 1:
            sorted_names = sorted(list(names), key=len)
            distinct_names = []
            for name in sorted_names:
                if not any(name in other and name != other for other in sorted_names):
                    distinct_names.append(name)
            if len(distinct_names) > 1:
                self.escalation_tool.flag(
                    f"Multi-patient contamination warning: Mismatched patient names found in record: {', '.join(distinct_names)}"
                )

        if len(uhids) > 1:
            self.escalation_tool.flag(
                f"Multi-patient contamination warning: Mismatched UHIDs/MRNs found in record: {', '.join(uhids)}"
            )

        if len(genders) > 1:
            self.escalation_tool.flag(
                f"Multi-patient contamination warning: Mismatched patient genders found in record: {', '.join(genders)}"
            )

    def _cross_populate_pending_results(self, draft: DischargeSummaryDraft) -> None:
        pending_field = draft.pending_results
        pending_keywords = ["pending", "awaited", "report awaited", "sent to lab", "c/s sent", "not resulted"]
        found_pending_mentions = []

        for field in draft.clinical_fields():
            if field.name == "pending_results":
                continue
            values = []
            if isinstance(field.value, list):
                values = field.value
            elif isinstance(field.value, str):
                values = [field.value]

            for val in values:
                sentences = re.split(r"(?<=[.!?])\s+|\n+", val)
                for sentence in sentences:
                    if any(kw in sentence.lower() for kw in pending_keywords):
                        clean_sentence = sentence.strip()
                        if clean_sentence and clean_sentence not in found_pending_mentions:
                            found_pending_mentions.append(clean_sentence)

        if found_pending_mentions:
            if pending_field.status in {FieldStatus.MISSING, FieldStatus.FAILED_EXTRACTION} or not pending_field.value or pending_field.value == "MISSING":
                pending_field.status = FieldStatus.PENDING
                pending_field.value = found_pending_mentions
                pending_field.review_notes.append("Cross-populated from pending mentions in other sections.")
    def _with_trace(self, iteration: int, decision: str, action: str, input_summary: str, func, next_decision: str):
        last_result = None
        for attempt in range(1, self.settings.retry_attempts + 2):
            try:
                last_result = func()
                if last_result.status == ToolStatus.OK:
                    self._add_trace(iteration, decision, action, input_summary, "OK", next_decision)
                    return last_result
            except Exception as exc:
                last_result = None
                error = str(exc)
            else:
                error = last_result.error or last_result.status.value
            if attempt <= self.settings.retry_attempts:
                continue
            self._add_trace(iteration, decision, action, input_summary, "FAILED", "Stop safely and report failure.", error)
            return last_result

    def _mark_all_failed(self, draft: DischargeSummaryDraft, reason: str) -> None:
        for field in draft.clinical_fields():
            field.status = FieldStatus.FAILED_EXTRACTION
            field.review_notes.append(reason)
        self.escalation_tool.flag(reason)

    def _finish(self, draft: DischargeSummaryDraft, out_dir: Path) -> None:
        draft.escalations = [item.reason for item in self.escalation_tool.items]
        out_dir.mkdir(parents=True, exist_ok=True)
        write_summary_markdown(draft, out_dir / "summary.md")
        write_summary_json(draft, out_dir / "summary.json")
        write_trace_markdown(self.trace, out_dir / "trace.md")
        with (out_dir / "trace.jsonl").open("w", encoding="utf-8") as handle:
            for step in self.trace:
                handle.write(json.dumps(to_jsonable(step)) + "\n")
        safety = ["# Safety Report", ""]
        safety.extend([f"- {item}" for item in draft.escalations] or ["- No escalations recorded."])
        (out_dir / "safety_report.md").write_text("\n".join(safety) + "\n", encoding="utf-8")

    def _add_trace(
        self,
        iteration: int,
        decision: str,
        action: str,
        input_summary: str,
        result_summary: str,
        next_decision: str,
        error: str | None = None,
    ) -> None:
        self.trace.append(
            AgentTraceStep(
                iteration=iteration,
                decision=decision,
                action=action,
                input_summary=input_summary,
                result_summary=result_summary,
                next_decision=next_decision,
                error=error,
            )
        )


class SectionQuery:
    def __init__(self, attr: str, terms: list[str], note_types: list[str] | None = None, limit: int = 6) -> None:
        self.attr = attr
        self.terms = terms
        self.note_types = note_types
        self.limit = limit

    def has_acceptable_evidence(self, spans: list[EvidenceSpan]) -> bool:
        return any(is_useful_clinical_quote(span.quote, self.attr) for span in spans)


SECTION_QUERIES = [
    SectionQuery("demographics", ["name", "dob", "date of birth", "age", "sex", "gender", "uhid", "mrn", "ip no", "patient name", "weight"]),
    SectionQuery("admission_date", ["admission date", "admitted", "date of admission", "doa", "admitted on"]),
    SectionQuery("discharge_date", ["discharge date", "discharged", "date of discharge", "dod", "discharged on", "dd"]),
    SectionQuery("principal_diagnosis", ["principal diagnosis", "primary diagnosis", "diagnosis"]),
    SectionQuery("secondary_diagnoses", ["secondary diagnosis", "comorbid", "history of", "past medical history", "k/c/o", "kcо", "known case", "co-morbidity", "h/o"]),
    SectionQuery("hospital_course", ["hospital course", "course", "progress", "improved", "treated"]),
    SectionQuery("procedures", ["procedure", "operation", "surgery", "performed", "cannulation", "catheterisation", "foley", "ct kub"]),
    SectionQuery("allergies", ["allergy", "allergies", "nkda", "nka", "not known", "nil known"]),
    SectionQuery("follow_up_instructions", ["follow up", "follow-up", "appointment", "return precautions"]),
    SectionQuery("pending_results", ["pending", "awaiting", "not resulted", "report awaited", "sent to lab", "c/s sent"]),
    SectionQuery("discharge_condition", ["discharge condition", "condition on discharge", "stable"]),
]


def detect_pending_or_conflict(spans: list[EvidenceSpan]) -> FieldStatus:
    text = " ".join(span.quote.lower() for span in spans)
    if any(token in text for token in ["pending", "awaiting", "not resulted", "report awaited", "sent to lab", "c/s sent"]):
        return FieldStatus.PENDING
    if any(token in text for token in ["conflict", "discrepancy", "inconsistent", "contradict"]):
        return FieldStatus.CONFLICT
    return FieldStatus.SUPPORTED


def is_useful_clinical_quote(quote: str, section_attr: str) -> bool:
    text = " ".join(quote.strip().split())
    lowered = text.lower()
    if len(text) < 12:
        return False
    if text.endswith(":") and len(text.split()) <= 4:
        return False
    if noisy_ocr_ratio(text) > 0.22:
        return False

    checks = {
        "demographics": lambda: bool(re.search(r"\b(name|age|sex|gender|dob|date of birth|mrn|uhid|ip\s*no|ipn|patient name|weight|year-old|yo\b|male|female)\b", lowered))
        and bool(re.search(r"\d|male|female|year|yrs|yr|kg|lbs", lowered)),
        "admission_date": lambda: bool(re.search(r"\b(admission|admitted|admit|doa)\b", lowered))
        and has_date_like_text(lowered),
        "discharge_date": lambda: bool(re.search(r"\b(discharge|discharged|discharging|dod|dd)\b", lowered))
        and has_date_like_text(lowered),
        "principal_diagnosis": lambda: any(t in lowered for t in ["diagnosis", "diagnoses", "dx"])
        and len(text.split()) > 2
        and not any(term in lowered for term in ["time of arrival", "triage", "category"]),
        "secondary_diagnoses": lambda: any(term in lowered for term in ["secondary", "history", "comorbid", "known case", "other diagnosis", "other diagnoses", "k/c/o", "kcо", "co-morbidity", "h/o"]),
        "hospital_course": lambda: len(text.split()) >= 5
        and any(term in lowered for term in ["treated", "course", "improved", "admitted", "managed"]),
        "procedures": lambda: any(term in lowered for term in ["procedure", "surgery", "operation", "performed", "underwent", "resection", "excision", "biopsy", "placed", "intubation", "cannulation", "catheterisation", "foley", "ct kub"])
        and len(text.split()) > 2,
        "allergies": lambda: any(term in lowered for term in ["allergy", "allergies", "nkda", "no known", "nka", "not known", "nil known"]),
        "follow_up_instructions": lambda: any(term in lowered for term in ["follow", "appointment", "review after", "return"])
        and len(text.split()) > 3,
        "pending_results": lambda: any(term in lowered for term in ["pending", "awaiting", "not resulted", "report awaited", "sent to lab", "c/s sent"]),
        "discharge_condition": lambda: any(term in lowered for term in ["stable", "condition", "discharge"])
        and len(text.split()) >= 2,
    }
    checker = checks.get(section_attr)
    return checker() if checker else len(text.split()) >= 4


def has_date_like_text(text: str) -> bool:
    return bool(
        re.search(r"\b\d{1,2}[-/.]\d{1,2}[-/.]\d{2,4}\b", text)
        or re.search(r"\b\d{1,2}\s+(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)", text)
    )


def noisy_ocr_ratio(text: str) -> float:
    if not text:
        return 1.0
    allowed = ".,:/()-"
    noisy = sum(1 for char in text if not (char.isalnum() or char.isspace() or char in allowed))
    return noisy / len(text)


def summarize_quotes(spans: list[EvidenceSpan]) -> list[str]:
    seen: set[str] = set()
    values: list[str] = []
    for span in spans:
        cleaned = span.quote.strip()
        if cleaned and cleaned.lower() not in seen:
            seen.add(cleaned.lower())
            values.append(cleaned)
    return values


def meds_from_spans(spans: list[EvidenceSpan]) -> list[Medication]:
    meds: list[Medication] = []
    for span in spans:
        parsed = parse_medication_lines(span.quote)
        for med in parsed:
            med.evidence.append(span)
        meds.extend(parsed)
    return dedupe_meds(meds)


def dedupe_meds(meds: list[Medication]) -> list[Medication]:
    by_name: dict[str, Medication] = {}
    for med in meds:
        if not med.normalized_name or len(med.normalized_name) < 2:
            continue
        by_name[med.normalized_name] = med
    return list(by_name.values())


def format_med(med: Medication) -> str:
    pieces = [med.name, med.dose, med.route, med.frequency]
    return " ".join(piece for piece in pieces if piece)
