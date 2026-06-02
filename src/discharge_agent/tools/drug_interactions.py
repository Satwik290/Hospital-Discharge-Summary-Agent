from __future__ import annotations

from discharge_agent.models import Medication


class MockDrugInteractionChecker:
    HIGH_RISK_PAIRS = {
        frozenset({"warfarin", "aspirin"}): "Increased bleeding risk",
        frozenset({"lisinopril", "spironolactone"}): "Hyperkalemia risk",
        frozenset({"clarithromycin", "simvastatin"}): "Rhabdomyolysis risk",
    }

    def check(self, medications: list[Medication]) -> list[str]:
        names = [med.normalized_name for med in medications]
        alerts: list[str] = []
        for pair, message in self.HIGH_RISK_PAIRS.items():
            matched_pair = []
            for drug in pair:
                if any(drug in name for name in names):
                    matched_pair.append(drug)
            if len(matched_pair) == len(pair):
                alerts.append(f"{' + '.join(sorted(pair))}: {message}")
        return alerts

