from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Settings:
    gemini_api_key: str | None
    gemini_model: str
    max_iterations: int
    retry_attempts: int
    output_dir: Path
    enable_ocr: bool
    ocr_dpi: int
    ocr_max_pages: int

    @classmethod
    def from_env(cls) -> "Settings":
        load_dotenv(Path(".env"))
        return cls(
            gemini_api_key=os.getenv("GEMINI_API_KEY"),
            gemini_model=os.getenv("GEMINI_MODEL", "gemini-1.5-flash"),
            max_iterations=int(os.getenv("MAX_ITERATIONS", "20")),
            retry_attempts=int(os.getenv("RETRY_ATTEMPTS", "2")),
            output_dir=Path(os.getenv("OUTPUT_DIR", "outputs")),
            enable_ocr=os.getenv("ENABLE_OCR", "1").lower() not in {"0", "false", "no"},
            ocr_dpi=int(os.getenv("OCR_DPI", "200")),
            ocr_max_pages=int(os.getenv("OCR_MAX_PAGES", "0")),
        )


def load_dotenv(path: Path) -> None:
    if not path.exists():
        return
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        os.environ.setdefault(key, value)
