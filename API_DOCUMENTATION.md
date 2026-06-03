# Discharge Summary Agent - API Documentation

This document outlines the core Python API, data models, and Command Line Interface (CLI) for the Discharge Summary Agent. It is intended for AI Engineers, Clinicians, and Integrators looking to embed or extend the agent's capabilities.

## 1. Core Agent Interface

### `DischargeAgent`
The primary orchestrator class responsible for managing the end-to-end extraction, synthesis, and safety validation pipeline.

**Location:** `src/discharge_agent/orchestrator.py`

#### `__init__(self, settings: Settings, llm: LlmProvider) -> None`
Initializes the agent with configuration settings and a language model provider.
- **`settings`**: Configuration object (see `Settings`).
- **`llm`**: An implementation of `LlmProvider` (e.g., `GeminiProvider` or `MockProvider`).

#### `run_patient(self, patient_dir: Path) -> DischargeSummaryDraft`
Executes the agentic workflow on a patient's source documents.
- **`patient_dir`**: A `pathlib.Path` pointing to either a single PDF file or a directory containing multiple PDFs for a single patient.
- **Returns**: A populated `DischargeSummaryDraft` object containing the synthesized clinical fields and safety escalations.

---

## 2. Configuration

### `Settings`
Data class managing application configuration, loaded via environment variables.

**Location:** `src/discharge_agent/config.py`

| Property | Type | Default | Description |
| :--- | :--- | :--- | :--- |
| `gemini_api_key` | `str` | `""` | API key for Google Gemini. |
| `gemini_model` | `str` | `"gemini-2.5-flash"` | The specific Gemini model version to use. |
| `output_dir` | `Path` | `./outputs` | Directory where generated drafts and traces are saved. |
| `max_iterations` | `int` | `25` | Hard cap on the number of agent steps to prevent infinite loops. |
| `enable_ocr` | `bool` | `True` | Toggles Tesseract OCR fallback for scanned PDFs. |
| `ocr_dpi` | `int` | `200` | Resolution for PDF-to-Image conversion before OCR. |
| `ocr_max_pages` | `int` | `0` | Limits OCR processing to N pages (0 = process all). |

---

## 3. Key Tools & Guardrails

The agent relies on specialized tools rather than a single LLM call. These ensure clinical safety and accuracy.

### `PdfReaderTool`
Handles PDF parsing. If digital text extraction fails (e.g., scanned images), it dynamically falls back to page-by-page OCR using PyTesseract.
- **Method:** `read_patient_source(patient_source: Path, patient_id: str) -> ToolResult`

### `ClinicianEscalationTool`
A dedicated safety tool used to flag anomalies, missing data, or dangerous contradictions (e.g., multi-patient record contamination).
- **Method:** `flag(reason: str) -> None`

### `MedicationReconciler`
Deterministically compares admission and discharge medications to flag undocumented additions or removals.

---

## 4. Data Models

**Location:** `src/discharge_agent/models.py`

### `DischargeSummaryDraft`
The root output structure representing the finalized draft.
- `patient_id`: `str`
- `demographics`: `ClinicalField`
- `admission_date`: `ClinicalField`
- `discharge_date`: `ClinicalField`
- `principal_diagnosis`: `ClinicalField`
- `secondary_diagnoses`: `ClinicalField`
- `hospital_course`: `ClinicalField`
- `procedures`: `ClinicalField`
- `discharge_medications`: `ClinicalField`
- `allergies`: `ClinicalField`
- `follow_up_instructions`: `ClinicalField`
- `pending_results`: `ClinicalField`
- `discharge_condition`: `ClinicalField`
- `medication_changes`: `list[dict]`
- `escalations`: `list[str]`

### `ClinicalField`
Represents a specific section of the discharge summary, including its safety status and the source evidence used to generate it.
- `name`: `str` (e.g., "Principal diagnosis")
- `value`: `Any` (The synthesized string or list of strings)
- `status`: `FieldStatus` (Enum: `SUPPORTED`, `MISSING`, `PENDING`, `CONFLICT`, `NEEDS_CLINICIAN_REVIEW`)
- `evidence`: `list[EvidenceSpan]` (Direct quotes and page numbers from source docs)
- `review_notes`: `list[str]` (Warnings or reasoning from the agent)

---

## 5. Command Line Interface (CLI)

The agent provides a CLI for batch processing or single-patient runs.

**Usage:**
```bash
python -m discharge_agent.cli /path/to/patient_record.pdf [OPTIONS]
```

**Options:**
- `--output-dir <path>`: Override the default output directory.
- `--mock-llm`: Run offline using the `MockProvider` (useful for testing safety logic without API costs).
- `--no-ocr`: Disable the OCR fallback mechanism.
- `--ocr-dpi <int>`: Adjust the DPI for OCR (higher = more accurate but slower).
- `--ocr-max-pages <int>`: Limit the number of pages processed via OCR (useful for quick testing on large files).
