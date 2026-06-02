from __future__ import annotations

from pathlib import Path

from discharge_agent.models import AgentTraceStep, ClinicalField, DischargeSummaryDraft, FieldStatus


def render_summary_markdown(draft: DischargeSummaryDraft) -> str:
    lines = [
        "# Discharge Summary Draft",
        "",
        "**DRAFT - FOR CLINICIAN REVIEW. Not an auto-finalized clinical document.**",
        "",
        f"Patient ID: `{draft.patient_id}`",
        "",
    ]
    for title, field in [
        ("Patient Demographics", draft.demographics),
        ("Admission Date", draft.admission_date),
        ("Discharge Date", draft.discharge_date),
        ("Principal Diagnosis", draft.principal_diagnosis),
        ("Secondary Diagnoses", draft.secondary_diagnoses),
        ("Hospital Course", draft.hospital_course),
        ("Procedures", draft.procedures),
        ("Discharge Medications", draft.discharge_medications),
        ("Medication Reconciliation", None),
        ("Allergies", draft.allergies),
        ("Follow-up Instructions", draft.follow_up_instructions),
        ("Pending Results", draft.pending_results),
        ("Discharge Condition", draft.discharge_condition),
        ("Escalations / Clinician Review Flags", None),
    ]:
        lines.append(f"## {title}")
        if title == "Medication Reconciliation":
            lines.extend(render_med_changes(draft))
        elif title == "Escalations / Clinician Review Flags":
            lines.extend([f"- {item}" for item in draft.escalations] or ["- None recorded."])
        elif field is not None:
            lines.extend(render_field(field))
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def render_field(field: ClinicalField) -> list[str]:
    prefix = f"**Status:** `{field.status.value}`"
    lines = [prefix]
    if field.value:
        if isinstance(field.value, list):
            lines.extend([f"- {item}" for item in field.value] or ["- None documented."])
        else:
            lines.append(str(field.value))
    elif field.status == FieldStatus.MISSING:
        lines.append("MISSING - not found in source documents.")
    elif field.status == FieldStatus.FAILED_EXTRACTION:
        lines.append("FAILED_EXTRACTION - source document could not be read.")
    else:
        lines.append(field.status.value)
    if field.review_notes:
        lines.append("")
        lines.append("Review notes:")
        lines.extend([f"- {note}" for note in field.review_notes])
    if field.conflicts:
        lines.append("")
        lines.append("Conflicts:")
        lines.extend([f"- {conflict}" for conflict in field.conflicts])
    if field.evidence:
        lines.append("")
        lines.append("Evidence:")
        for span in field.evidence:
            lines.append(f"- `{span.document}` p.{span.page} ({span.note_type}): {span.quote}")
    return lines


def render_med_changes(draft: DischargeSummaryDraft) -> list[str]:
    if not draft.medication_changes:
        return ["- MISSING - medication reconciliation could not be completed."]
    lines: list[str] = []
    for change in draft.medication_changes:
        note = f" Review: {change.review_note}" if change.needs_review else ""
        reason = f" Reason: {change.documented_reason}" if change.documented_reason else ""
        lines.append(f"- **{change.change_type}** {change.medication}.{reason}{note}")
    return lines


def write_summary_markdown(draft: DischargeSummaryDraft, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(render_summary_markdown(draft), encoding="utf-8")


def render_trace_markdown(steps: list[AgentTraceStep]) -> str:
    lines = ["# Agent Trace", ""]
    for step in steps:
        lines.extend(
            [
                f"## Iteration {step.iteration}: {step.action}",
                f"- Decision: {step.decision}",
                f"- Input: {step.input_summary}",
                f"- Result: {step.result_summary}",
                f"- Next: {step.next_decision}",
            ]
        )
        if step.error:
            lines.append(f"- Error: {step.error}")
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def write_trace_markdown(steps: list[AgentTraceStep], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(render_trace_markdown(steps), encoding="utf-8")

