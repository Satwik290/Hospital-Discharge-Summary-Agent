# Discharge Summary Agent - Production Plan

## 1. Product Goal

Build an agentic AI system that ingests a folder of synthetic patient source-note PDFs and produces a structured discharge-summary draft for clinician review. The system must be clinically conservative: every clinical fact in the draft must be traceable to source text, and missing, pending, failed, or conflicting information must be surfaced instead of guessed.

## 2. MVP Scope

### Required Part 1

- Ingest patient folders containing PDFs such as admission notes, progress notes, labs, and medication records.
- Extract text from PDFs locally.
- Run a real agent loop with planning, tool choice, replanning, retry/fallback behavior, and a hard iteration cap.
- Produce the required discharge-summary sections:
  - Patient demographics
  - Admission and discharge dates
  - Principal and secondary diagnoses
  - Hospital course
  - Procedures
  - Discharge medications with admission-to-discharge changes
  - Allergies
  - Follow-up instructions
  - Pending results
  - Discharge condition
- Enforce no fabrication:
  - Every populated field carries source citations.
  - Unsourced required fields are marked `MISSING`, `PENDING`, `CONFLICT`, or `NEEDS_CLINICIAN_REVIEW`.
- Reconcile admission and discharge medications.
- Detect and flag conflicts across notes.
- Mock external tools where appropriate:
  - Drug-interaction checker.
  - Clinician escalation queue.
- Emit readable traces for every step:
  - Reasoning summary
  - Tool/action chosen
  - Inputs
  - Result
  - Next decision
- Generate artifacts for each patient:
  - Draft summary
  - JSON structured output
  - Trace log
  - Safety review report

### Stretch Part 2

- Simulate doctor edits with a hidden reviewer policy.
- Define edit-burden reward, such as normalized edit distance plus section-level accuracy.
- Implement a conservative learning mechanism using correction memory or prompt/template bandits.
- Report before/after metrics and an improvement curve on held-out patients.
- Preserve Part 1 guardrails: learning may improve wording and extraction priorities, but never permit unsupported clinical facts.

## 3. Recommended Tech Stack

| Layer | Choice | Rationale |
| --- | --- | --- |
| Language | Python 3.11+ | Strong PDF, testing, CLI, and AI ecosystem. |
| Agent loop | From-scratch orchestrator | Clear, explainable, preferred by assignment. |
| LLM integration | Provider adapter interface | Allows OpenAI/Anthropic/local fallback without core changes. |
| PDF extraction | `pypdf` first, optional OCR fallback | Local, simple, no data retention risk. |
| Validation | Pydantic models | Typed outputs, explicit statuses, safer serialization. |
| CLI | Typer or argparse | Simple live demo and reproducible runs. |
| Testing | pytest | Unit, integration, and regression tests. |
| Observability | Structured JSONL traces plus markdown render | Machine-readable and demo-friendly. |

## 4. Proposed Codebase Structure

```text
.
|-- README.md
|-- PROJECT_PLAN.md
|-- DECISIONS_LOG.md
|-- pyproject.toml
|-- .env.example
|-- src/
|   `-- discharge_agent/
|       |-- __init__.py
|       |-- cli.py
|       |-- config.py
|       |-- orchestrator.py
|       |-- models.py
|       |-- prompts.py
|       |-- llm/
|       |   |-- base.py
|       |   |-- openai_provider.py
|       |   `-- mock_provider.py
|       |-- tools/
|       |   |-- pdf_reader.py
|       |   |-- evidence_index.py
|       |   |-- medication_reconciler.py
|       |   |-- conflict_detector.py
|       |   |-- drug_interactions.py
|       |   `-- escalation.py
|       |-- safety/
|       |   |-- guardrails.py
|       |   `-- validators.py
|       |-- rendering/
|       |   |-- markdown.py
|       |   `-- json_output.py
|       `-- learning/
|           |-- simulated_reviewer.py
|           |-- metrics.py
|           `-- correction_memory.py
|-- tests/
|   |-- unit/
|   |-- integration/
|   `-- fixtures/
|-- data/
|   `-- .gitkeep
`-- outputs/
    `-- .gitkeep
```

## 5. Core Data Model

All fields should be structured, evidence-backed, and status-aware.

```python
FieldStatus = Literal[
    "SUPPORTED",
    "MISSING",
    "PENDING",
    "CONFLICT",
    "FAILED_EXTRACTION",
    "NEEDS_CLINICIAN_REVIEW",
]
```

Recommended models:

- `EvidenceSpan`: source PDF, page number, note type, quoted text, extraction confidence.
- `ClinicalField`: value, status, evidence spans, conflicts, review notes.
- `Medication`: name, dose, route, frequency, status, evidence.
- `MedicationChange`: medication, change type, before, after, documented reason, review flag.
- `DischargeSummaryDraft`: one model containing all required sections.
- `AgentTraceStep`: iteration, thought summary, action, input, output summary, errors, next decision.

The renderer should refuse to print a bare clinical value unless it has either evidence or an explicit non-supported status.

## 6. Agent Loop Design

Use a bounded plan-act-observe-replan loop:

1. Initialize patient case.
2. Discover PDFs and classify documents.
3. Build an evidence index from extracted PDF text.
4. Ask the planner which required fields are unresolved.
5. Select the next tool:
   - `read_pdf`
   - `search_evidence`
   - `extract_section`
   - `reconcile_medications`
   - `detect_conflicts`
   - `check_drug_interactions`
   - `escalate_for_review`
   - `render_draft`
6. Validate each tool result.
7. Replan based on missing, conflicting, failed, or pending data.
8. Stop when all fields are supported or explicitly flagged, or when the iteration cap is reached.
9. Run final safety validation.
10. Write outputs.

Hard controls:

- `max_iterations`, default `20`.
- Per-tool timeout.
- Retry budget, default `2`.
- No silent failure: failed reads and empty extraction results become trace entries and clinical review flags.
- Final draft must include `DRAFT - FOR CLINICIAN REVIEW`.

## 7. Safety Guardrails

### No Fabrication

- Every clinical value must be sourced from extracted text.
- The LLM may summarize only from evidence spans already retrieved.
- If evidence is absent, output the field with a non-supported status.
- If evidence conflicts, output all conflicting values with citations.
- If extraction fails, mark affected fields `FAILED_EXTRACTION`.

### Medication Safety

- Compare admission and discharge lists by normalized medication name.
- Detect:
  - Added medications.
  - Stopped medications.
  - Dose/frequency/route changes.
  - Duplicates or near-duplicates.
  - Missing documented reason for a change.
- Call the drug-interaction tool when discharge medications contain two or more active meds.
- Escalate high-risk interactions and undocumented medication changes.

### Conflict Handling

- Conflict detector should compare evidence for:
  - Diagnoses.
  - Dates.
  - Allergies.
  - Discharge condition.
  - Procedures.
  - Medication lists.
- The system must not resolve conflicts by majority vote unless a source-priority rule is explicitly documented and still shown to the clinician.

## 8. Error Handling Strategy

| Failure | Behavior |
| --- | --- |
| PDF read error | Retry, try alternate extraction mode, then mark affected document failed. |
| Empty PDF text | Retry, warn that OCR may be required, flag fields dependent on the document. |
| LLM malformed JSON | Retry with repair prompt, then fallback to conservative missing statuses. |
| Tool timeout | Retry within budget, record timeout, continue with explicit review flag. |
| Missing note type | Continue; mark unavailable sections as missing. |
| Conflicting notes | Preserve both values with citations and escalate. |
| Iteration cap reached | Stop safely, render partial draft with unresolved items listed. |

## 9. Observability

Each run should write:

- `outputs/{patient_id}/trace.jsonl`
- `outputs/{patient_id}/trace.md`
- `outputs/{patient_id}/summary.json`
- `outputs/{patient_id}/summary.md`
- `outputs/{patient_id}/safety_report.md`

Trace entries should avoid hidden chain-of-thought. Use short operational reasoning:

```json
{
  "iteration": 4,
  "decision": "Medication lists are available; reconcile admission vs discharge medications.",
  "action": "reconcile_medications",
  "input_summary": "Admission list: 5 meds; discharge list: 6 meds",
  "result_summary": "1 added, 1 stopped, 2 changed; 2 missing reasons",
  "next_decision": "Escalate undocumented medication changes"
}
```

## 10. Quality Plan

### Unit Tests

- PDF reader returns text and page metadata.
- Evidence search preserves source citations.
- Medication normalization handles capitalization, dose formatting, and common suffixes.
- Medication reconciliation detects added, stopped, changed, unchanged.
- Conflict detector flags disagreement and does not pick a winner.
- Guardrail validator rejects unsupported clinical values.
- Renderer includes missing/pending/conflict statuses.

### Integration Tests

- Happy-path patient with complete notes.
- Patient with missing discharge medication record.
- Patient with pending labs.
- Patient with conflicting diagnoses.
- Patient with PDF extraction failure simulated.
- Agent stops safely at iteration cap.

### Evaluation Checks

- Zero unsupported clinical facts in generated draft.
- All required sections present.
- Every supported section has evidence citations.
- All known conflicts and pending values are visible in the safety report.

## 11. Part 2 Learning Plan

Use a conservative correction-memory approach first, because it is explainable and safe for a one-day assignment.

1. Generate baseline drafts for training patients.
2. Simulated doctor applies hidden rules, for example:
   - Always expand abbreviations in diagnoses.
   - Move pending labs into pending results.
   - Rewrite medication changes into a standardized format.
   - Add explicit review flags for undocumented medication changes.
3. Compute reward:
   - `1 - normalized_edit_distance`.
   - Section-level match score.
   - Safety penalty if any unsupported fact appears.
4. Store learned corrections as structured memory:
   - Section
   - Pattern
   - Preferred rewrite
   - Preconditions
   - Safety constraints
5. Inject correction memory into future formatting/review prompts only after source-backed extraction.
6. Evaluate on held-out patients and plot improvement over iterations.

Do not let learning change the evidence model. It may alter style, section routing, and checklist priority, but never create facts.

## 12. Implementation Roadmap

### Milestone 1 - Core Scaffolding

- Create Python package, config, CLI, logging, and output directories.
- Define Pydantic models for evidence, fields, summary, medication changes, and trace steps.
- Add mock LLM provider and provider interface.

### Milestone 2 - Ingestion and Evidence

- Implement local PDF reader.
- Build document classifier and evidence index.
- Add searchable citations by patient, document, page, and note type.

### Milestone 3 - Agent Loop

- Implement orchestrator with step cap, retries, timeouts, trace writes, and replanning.
- Add extraction prompts/tools that produce structured fields with evidence.
- Add final guardrail validation.

### Milestone 4 - Clinical Safety Tools

- Medication reconciliation.
- Conflict detection.
- Mock drug-interaction checker.
- Mock clinician escalation.
- Safety report.

### Milestone 5 - Demo Outputs

- Run all provided patients.
- Save markdown summaries and traces.
- Prepare README with architecture, guardrails, limitations, and run commands.

### Milestone 6 - Stretch Learning

- Simulated reviewer.
- Metrics.
- Correction memory.
- Before/after report and curve.

## 13. README Content Checklist

- What the agent does.
- How to install and run.
- Where to put patient PDFs.
- Example commands.
- Agent loop design.
- No-fabrication guardrail.
- Failure handling.
- Conflict and medication reconciliation strategy.
- Tool list and when the agent calls each tool.
- Output files.
- Known limitations.
- Part 2 design and results, if implemented.

## 14. Demo Script

1. Run the CLI on patient A.
2. Open `summary.md` and show all required sections.
3. Open `trace.md` and show planning, tool choice, and replanning.
4. Run patient B with missing, pending, or conflicting data.
5. Point out that the agent flags the issue instead of guessing.
6. If Part 2 is implemented, run learning evaluation and show the metric curve.
