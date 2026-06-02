from __future__ import annotations

import argparse
from pathlib import Path

from discharge_agent.config import Settings
from discharge_agent.llm.gemini_provider import GeminiProvider
from discharge_agent.llm.mock_provider import MockProvider
from discharge_agent.orchestrator import DischargeAgent


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Generate evidence-backed discharge summary drafts.")
    parser.add_argument("patient_path", type=Path, help="Patient folder or parent folder containing patient subfolders.")
    parser.add_argument("--output-dir", type=Path, default=None, help="Directory for generated outputs.")
    parser.add_argument("--mock-llm", action="store_true", help="Run without Gemini API calls.")
    parser.add_argument("--max-iterations", type=int, default=None, help="Hard agent step cap.")
    parser.add_argument("--no-ocr", action="store_true", help="Disable OCR fallback for scanned/image PDFs.")
    parser.add_argument("--ocr-dpi", type=int, default=None, help="OCR render DPI. Higher is slower but may improve accuracy.")
    parser.add_argument("--ocr-max-pages", type=int, default=None, help="Limit OCR pages for quick testing. 0 means all pages.")
    return parser


def main() -> None:
    args = build_parser().parse_args()
    settings = Settings.from_env()
    if args.output_dir:
        settings = Settings(
            gemini_api_key=settings.gemini_api_key,
            gemini_model=settings.gemini_model,
            max_iterations=settings.max_iterations,
            retry_attempts=settings.retry_attempts,
            output_dir=args.output_dir,
            enable_ocr=settings.enable_ocr,
            ocr_dpi=settings.ocr_dpi,
            ocr_max_pages=settings.ocr_max_pages,
        )
    if args.max_iterations:
        settings = Settings(
            gemini_api_key=settings.gemini_api_key,
            gemini_model=settings.gemini_model,
            max_iterations=args.max_iterations,
            retry_attempts=settings.retry_attempts,
            output_dir=settings.output_dir,
            enable_ocr=settings.enable_ocr,
            ocr_dpi=settings.ocr_dpi,
            ocr_max_pages=settings.ocr_max_pages,
        )
    if args.no_ocr or args.ocr_dpi or args.ocr_max_pages is not None:
        settings = Settings(
            gemini_api_key=settings.gemini_api_key,
            gemini_model=settings.gemini_model,
            max_iterations=settings.max_iterations,
            retry_attempts=settings.retry_attempts,
            output_dir=settings.output_dir,
            enable_ocr=False if args.no_ocr else settings.enable_ocr,
            ocr_dpi=args.ocr_dpi or settings.ocr_dpi,
            ocr_max_pages=settings.ocr_max_pages if args.ocr_max_pages is None else args.ocr_max_pages,
        )

    llm = MockProvider() if args.mock_llm else GeminiProvider(settings.gemini_api_key or "", settings.gemini_model)
    agent = DischargeAgent(settings, llm)
    patient_dirs = resolve_patient_dirs(args.patient_path)
    if not patient_dirs:
        raise SystemExit(f"No patient folders found at {args.patient_path}")
    for patient_dir in patient_dirs:
        draft = agent.run_patient(patient_dir)
        print(f"Generated draft for {draft.patient_id}: {settings.output_dir / draft.patient_id / 'summary.md'}")


def resolve_patient_dirs(path: Path) -> list[Path]:
    if not path.exists():
        raise SystemExit(f"Path not found: {path}")
    if path.is_file() and path.suffix.lower() == ".pdf":
        return [path]
    if any(path.glob("*.pdf")):
        return [path]
    return sorted(child for child in path.iterdir() if child.is_dir() and any(child.glob("*.pdf")))


if __name__ == "__main__":
    main()
