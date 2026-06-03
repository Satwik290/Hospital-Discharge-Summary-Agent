from __future__ import annotations

from dataclasses import dataclass


@dataclass
class Escalation:
    reason: str
    severity: str = "review"


class ClinicianEscalationTool:
    def __init__(self) -> None:
        self.items: list[Escalation] = []

    def flag(self, reason: str, severity: str = "review") -> Escalation:
        # Prevent duplicate escalation messages
        for item in self.items:
            if item.reason == reason and item.severity == severity:
                return item
        escalation = Escalation(reason=reason, severity=severity)
        self.items.append(escalation)
        return escalation

