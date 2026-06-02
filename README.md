# Discharge Summary Agent

Agentic AI system for generating clinically conservative discharge-summary drafts from synthetic patient source-note PDFs.

The design goal is safety over fluency: every supported clinical fact must be backed by source evidence, and missing, pending, failed, or conflicting information is explicitly flagged for clinician review.

## Setup

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -e .[dev]
```

For scanned/image PDFs, install the OCR extras too:

```powershell
pip install -e ".[dev,ocr]"
```

OCR also requires the Tesseract executable. On Windows, install it with one of:

```powershell
winget install UB-Mannheim.TesseractOCR
```

or download the UB Mannheim Windows installer for Tesseract, then reopen PowerShell so `tesseract.exe` is on PATH.

Create `.env` or set environment variables:

```powershell
$env:GEMINI_API_KEY="your_key"
$env:GEMINI_MODEL="gemini-1.5-flash"
$env:ENABLE_OCR="1"
```

## Data Layout

Place the synthetic patient folders under `data/patients/`:

```text
data/patients/
|-- patient_001/
|   |-- admission.pdf
|   |-- progress.pdf
|   |-- labs.pdf
|   `-- medications.pdf
`-- patient_002/
    `-- ...
```

## Run

Run with Gemini:

```powershell
discharge-agent data/patients
```

Run a single PDF directly:

```powershell
discharge-agent "C:\Users\satwi\Downloads\patient 2 (1).pdf"
```

For a fast OCR smoke test on only the first 3 pages:

```powershell
discharge-agent "C:\Users\satwi\Downloads\patient 2 (1).pdf" --mock-llm --ocr-max-pages 3
```

Run offline with the deterministic mock provider:

```powershell
discharge-agent data/patients --mock-llm
```

Generated files:

```text
outputs/{patient_id}/summary.md
outputs/{patient_id}/summary.json
outputs/{patient_id}/trace.md
outputs/{patient_id}/trace.jsonl
outputs/{patient_id}/safety_report.md
```

## Agent Loop

The system uses a framework-free bounded loop:

1. Read all source-note PDFs locally.
2. Build an evidence index with document and page metadata.
3. Resolve required discharge-summary sections one by one.
4. Reconcile medications deterministically.
5. Check mock high-risk drug interactions.
6. Detect conflicts and escalate unresolved issues.
7. Run safety validation.
8. Render draft, structured JSON, trace, and safety report.

Each step writes an operational trace entry: decision, action, input summary, result summary, and next decision. The loop has a hard `MAX_ITERATIONS` cap.

## No-Fabrication Guardrail

Supported clinical fields require evidence spans. If evidence is absent, the field remains `MISSING`. If text indicates pending results, the field becomes `PENDING`. If a conflict is detected, the field becomes `CONFLICT` and the draft preserves the issue for clinician review.

The final output is always labeled:

```text
DRAFT - FOR CLINICIAN REVIEW
```

## Failure Handling

- Missing PDFs: stop safely and mark all required fields failed.
- PDF extraction failure: retry at the tool boundary, then flag failed extraction.
- Empty PDF text: OCR fallback renders pages locally and runs Tesseract when OCR extras are installed.
- Gemini errors: fallback to evidence quotes instead of inventing a summary.
- Iteration cap reached: render a partial draft with unresolved items flagged.

## Medication Reconciliation

Medication comparison is deterministic:

- Added
- Stopped
- Changed
- Unchanged

Added/stopped/changed medications without a documented reason are escalated for clinician review. A mock drug-interaction checker flags known high-risk pairs.

## Part 2 Stretch Plan

The safest stretch path is correction memory:

1. Generate baseline drafts.
2. Run a simulated doctor reviewer with a hidden edit policy.
3. Score normalized edit distance and section match rate.
4. Store correction patterns that improve formatting and section placement.
5. Re-evaluate on held-out patients.

Learning is not allowed to alter the evidence requirement or create unsupported clinical facts.

## Tests

```powershell
pytest
```

The test suite covers medication reconciliation, safety validation, evidence search, and patient directory resolution.

## Limitations

- OCR quality depends on scan quality and Tesseract installation.
- Section extraction is conservative and evidence-driven, so it may over-flag missing data.
- The drug-interaction checker is intentionally mocked for the assignment.
- The clinical output is a draft and must be reviewed by a clinician.
