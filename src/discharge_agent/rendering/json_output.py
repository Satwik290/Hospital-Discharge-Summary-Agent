from __future__ import annotations

import json
from pathlib import Path

from discharge_agent.models import DischargeSummaryDraft, to_jsonable


def write_summary_json(draft: DischargeSummaryDraft, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(to_jsonable(draft), indent=2), encoding="utf-8")

