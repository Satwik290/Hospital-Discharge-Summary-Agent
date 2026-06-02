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
        escalation = Escalation(reason=reason, severity=severity)
        self.items.append(escalation)
        return escalation

