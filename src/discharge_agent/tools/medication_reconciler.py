from __future__ import annotations

from discharge_agent.models import Medication, MedicationChange


class MedicationReconciler:
    def reconcile(self, admission: list[Medication], discharge: list[Medication]) -> list[MedicationChange]:
        admission_by_name = {med.normalized_name: med for med in admission}
        discharge_by_name = {med.normalized_name: med for med in discharge}
        changes: list[MedicationChange] = []

        for name, after in discharge_by_name.items():
            before = admission_by_name.get(name)
            if before is None:
                changes.append(
                    MedicationChange(
                        medication=after.name,
                        change_type="ADDED",
                        before=None,
                        after=after,
                        documented_reason=after.reason,
                        needs_review=after.reason is None,
                        review_note="Added at discharge without documented reason" if after.reason is None else "",
                    )
                )
            elif before.comparable_sig() != after.comparable_sig():
                changes.append(
                    MedicationChange(
                        medication=after.name,
                        change_type="CHANGED",
                        before=before,
                        after=after,
                        documented_reason=after.reason,
                        needs_review=after.reason is None,
                        review_note="Dose, route, or frequency changed without documented reason" if after.reason is None else "",
                    )
                )
            else:
                changes.append(
                    MedicationChange(
                        medication=after.name,
                        change_type="UNCHANGED",
                        before=before,
                        after=after,
                        documented_reason=after.reason or before.reason,
                        needs_review=False,
                        review_note="",
                    )
                )

        for name, before in admission_by_name.items():
            if name not in discharge_by_name:
                changes.append(
                    MedicationChange(
                        medication=before.name,
                        change_type="STOPPED",
                        before=before,
                        after=None,
                        documented_reason=before.reason,
                        needs_review=before.reason is None,
                        review_note="Stopped at discharge without documented reason" if before.reason is None else "",
                    )
                )
        return sorted(changes, key=lambda item: (item.medication.lower(), item.change_type))


def parse_medication_lines(text: str) -> list[Medication]:
    meds: list[Medication] = []
    for raw in text.splitlines():
        line = raw.strip(" -\t")
        if not line:
            continue
        lowered = line.lower()
        if any(token in lowered for token in ["medication", "medications", "discharge meds", "admission meds"]):
            continue
        if not any(char.isdigit() for char in line) and len(line.split()) > 8:
            continue
        parts = [part.strip() for part in line.replace(";", ",").split(",")]
        name_dose = parts[0]
        name, dose = split_name_dose(name_dose)
        if not name:
            continue
        # Reject OCR garbage: name must have at least one alphabetic token of length >= 3
        if not any(len(tok) >= 3 and tok.isalpha() for tok in name.split()):
            continue
        meds.append(
            Medication(
                name=name,
                dose=dose,
                route=parts[1] if len(parts) > 1 else None,
                frequency=parts[2] if len(parts) > 2 else None,
                reason=extract_reason(line),
            )
        )
    return meds


def split_name_dose(value: str) -> tuple[str, str | None]:
    tokens = value.split()
    dose_start = next((i for i, token in enumerate(tokens) if any(ch.isdigit() for ch in token)), None)
    if dose_start is None:
        return value.strip(), None
    return " ".join(tokens[:dose_start]).strip(), " ".join(tokens[dose_start:]).strip()


def extract_reason(line: str) -> str | None:
    lowered = line.lower()
    for marker in ["because", "due to", "for "]:
        idx = lowered.find(marker)
        if idx >= 0:
            reason = line[idx:].strip()
            after_marker = lowered[idx + len(marker):].strip()
            import re
            if marker == "for " and re.match(r"^\d+\s*(day|week|month|year|hr|hour|dose|tab|cap|pills|days|weeks|months|years|hours|d|w|m|y)\b", after_marker):
                continue
            return reason
    return None

