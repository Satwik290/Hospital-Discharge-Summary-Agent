from __future__ import annotations

from discharge_agent.models import ClinicalField, FieldStatus


class ConflictDetector:
    def mark_conflicts(self, fields: list[ClinicalField]) -> list[str]:
        conflicts: list[str] = []
        for field in fields:
            values = set()
            if isinstance(field.value, list):
                values.update(str(v).strip().lower() for v in field.value if str(v).strip())
            elif field.value:
                values.add(str(field.value).strip().lower())
            for conflict in field.conflicts:
                if conflict.strip().lower() not in values:
                    field.status = FieldStatus.CONFLICT
                    conflicts.append(f"{field.name}: {conflict}")
        return conflicts

