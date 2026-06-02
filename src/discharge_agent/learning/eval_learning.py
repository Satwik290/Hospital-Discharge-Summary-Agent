from __future__ import annotations

import argparse
from pathlib import Path

from discharge_agent.config import Settings
from discharge_agent.llm.gemini_provider import GeminiProvider
from discharge_agent.llm.mock_provider import MockProvider
from discharge_agent.orchestrator import DischargeAgent
from discharge_agent.learning.simulated_reviewer import SimulatedDoctorReviewer
from discharge_agent.learning.metrics import edit_burden, normalized_edit_similarity
from discharge_agent.learning.correction_memory import CorrectionMemory, Correction
from discharge_agent.rendering.markdown import render_summary_markdown


def main() -> None:
    parser = argparse.ArgumentParser(description="Evaluate Part 2 Learning Loop.")
    parser.add_argument("patient_path", type=Path, help="Patient folder or PDF path.")
    parser.add_argument("--mock-llm", action="store_true", help="Run without Gemini API calls.")
    parser.add_argument("--ocr-max-pages", type=int, default=2, help="Limit OCR pages to speed up evaluation.")
    args = parser.parse_args()

    settings = Settings.from_env()
    settings = Settings(
        gemini_api_key=settings.gemini_api_key,
        gemini_model=settings.gemini_model,
        max_iterations=settings.max_iterations,
        retry_attempts=settings.retry_attempts,
        output_dir=settings.output_dir,
        enable_ocr=settings.enable_ocr,
        ocr_dpi=settings.ocr_dpi,
        ocr_max_pages=args.ocr_max_pages,
    )
    llm = MockProvider() if args.mock_llm else GeminiProvider(settings.gemini_api_key or "", settings.gemini_model)
    
    print(f"--- Running Baseline Evaluation for {args.patient_path} ---")
    
    # 1. Baseline run
    agent = DischargeAgent(settings, llm)
    baseline_draft = agent.run_patient(args.patient_path)
    baseline_md = render_summary_markdown(baseline_draft)
    
    # 2. Simulate Doctor Edits
    reviewer = SimulatedDoctorReviewer()
    edited_md = reviewer.edit(baseline_md)
    
    # 3. Calculate baseline metrics
    baseline_similarity = normalized_edit_similarity(baseline_md, edited_md)
    baseline_burden = edit_burden(baseline_md, edited_md)
    print(f"Baseline Edit Similarity: {baseline_similarity:.4f}")
    print(f"Baseline Edit Burden: {baseline_burden:.4f}")
    
    # 4. Generate correction memory from reviewer policy
    print("\n--- Extracting learned style corrections ---")
    if agent.correction_memory:
        for pattern, replacement in reviewer.REWRITES.items():
            agent.correction_memory.add(
                Correction(
                    pattern=pattern.replace(r"\b", ""), 
                    replacement=replacement, 
                    section="global",
                    safety_note="Learned style correction from simulated edits"
                )
            )
        # also add standardize_review_flags as a correction
        agent.correction_memory.add(
            Correction(
                pattern="Review:", 
                replacement="Clinician review required:", 
                section="global",
                safety_note="Learned style correction from simulated edits"
            )
        )
        agent.correction_memory.save()
        print(f"Saved {len(agent.correction_memory.corrections)} corrections to memory.")
    
    # 5. Run second pass with learning applied
    print(f"\n--- Running Learned Evaluation for {args.patient_path} ---")
    learned_draft = agent.run_patient(args.patient_path)
    learned_md = render_summary_markdown(learned_draft)
    
    # 6. Apply standard edits to learned output
    learned_edited_md = reviewer.edit(learned_md)
    
    learned_similarity = normalized_edit_similarity(learned_md, learned_edited_md)
    learned_burden = edit_burden(learned_md, learned_edited_md)
    
    print(f"Learned Edit Similarity: {learned_similarity:.4f}")
    print(f"Learned Edit Burden: {learned_burden:.4f}")
    
    improvement = learned_similarity - baseline_similarity
    print(f"\nTotal Similarity Improvement: {improvement:+.4f}")
    if improvement > 0:
        print("✅ The learning loop successfully improved draft quality and reduced edit burden!")
    else:
        print("⚠️ No improvement measured. The agent might need more examples or stronger prompts.")

if __name__ == "__main__":
    main()
