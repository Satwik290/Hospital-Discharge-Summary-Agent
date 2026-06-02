# Decisions Log

Append-only log of product and architecture decisions for the discharge summary agent.

## 2026-06-02 - Product Scope

[PRODUCT_MANAGER: Scope]

DECISION: Prioritize Part 1 as the submission bar; design Part 2 as an isolated stretch module.

RATIONALE: The assignment evaluates clinical safety and agentic control above polish. A robust Part 1 is explicitly a complete submission.

IMPLICATIONS: The core package must not depend on the learning module. Learning can improve draft style and routing but cannot weaken evidence requirements.

DEPENDENCIES: All implementation milestones depend on the evidence model and guardrail validator.

RISKS: Spending too much time on Part 2 could reduce Part 1 quality.

MITIGATION: Build Part 2 only after summaries, traces, and safety reports run on all patients.

SIGN-OFF: Product Manager.

---

## 2026-06-02 - Agent Architecture

[PRINCIPAL_ARCHITECT: Agent Loop]

DECISION: Use a from-scratch bounded plan-act-observe-replan loop instead of a large agent framework.

RATIONALE: The assignment prefers clear from-scratch control when possible, and the system must be easy to explain line by line.

IMPLICATIONS: The orchestrator owns iteration caps, retry policy, tool selection, trace emission, and final validation.

DEPENDENCIES: Tool interfaces must be deterministic and return structured results.

RISKS: A custom loop can become messy if tool contracts are informal.

MITIGATION: Define typed models for every tool input/output and keep orchestration state explicit.

SIGN-OFF: Architect.

---

## 2026-06-02 - No-Fabrication Guardrail

[PRINCIPAL_ARCHITECT: Clinical Safety]

DECISION: Require every supported clinical field to carry evidence spans; unsupported fields must carry an explicit status.

RATIONALE: Clinical safety is the top evaluation criterion. Source-backed structured fields are easier to validate than free-form text.

IMPLICATIONS: Rendering fails closed: unsupported clinical values cannot appear as ordinary facts.

DEPENDENCIES: PDF extraction must preserve document names and page numbers.

RISKS: Evidence extraction may miss real facts, leading to more review flags.

MITIGATION: Prefer conservative missing/conflict flags over unsupported inference; make limitations explicit in the README.

SIGN-OFF: Architect approved; PM approved due to safety priority.

---

## 2026-06-02 - PDF Ingestion

[BACKEND_DEVELOPER: PDF Tooling]

DECISION: Use local PDF extraction with `pypdf` as the baseline, with an OCR fallback documented as future work unless scanned PDFs are present.

RATIONALE: The assignment prohibits uploading patient data to retaining third-party services. Local extraction is simple and reproducible.

IMPLICATIONS: Scanned or image-only PDFs may produce empty text and must be flagged.

DEPENDENCIES: PDF reader must return extraction status per document and page.

RISKS: Synthetic PDFs may contain unusual formatting.

MITIGATION: Detect low/empty extraction and surface `FAILED_EXTRACTION` or `NEEDS_OCR_REVIEW` rather than pretending extraction succeeded.

SIGN-OFF: Backend Developer.

---

## 2026-06-02 - Medication Reconciliation

[BACKEND_DEVELOPER: Medication Safety]

DECISION: Implement medication reconciliation as a dedicated deterministic tool, not only an LLM prompt.

RATIONALE: Added, stopped, and changed medications are structured comparison problems and should be auditable.

IMPLICATIONS: The LLM can help extract medication lists, but comparison and review flags are computed.

DEPENDENCIES: Medication models need normalized name, dose, route, frequency, source, and documented reason.

RISKS: Medication names and doses can be formatted inconsistently.

MITIGATION: Normalize strings, preserve raw values, and flag ambiguous matches for clinician review.

SIGN-OFF: Backend Developer; QA approved.

---

## 2026-06-02 - Observability

[DEVOPS_ENGINEER: Traceability]

DECISION: Emit both JSONL and markdown traces for every patient run.

RATIONALE: JSONL supports automated analysis; markdown is ideal for the required video demo and human review.

IMPLICATIONS: Every tool call and failure path must create a trace event.

DEPENDENCIES: Orchestrator state transitions must be logged consistently.

RISKS: Trace could expose overly verbose hidden reasoning.

MITIGATION: Log operational reasoning summaries only: decision, action, input summary, result summary, and next decision.

SIGN-OFF: DevOps Engineer.

---

## 2026-06-02 - Learning Loop

[QA_ENGINEER: Stretch Evaluation]

DECISION: Prefer correction memory with measurable edit-distance and section-match metrics for Part 2.

RATIONALE: It is explainable, lightweight, and less risky than trying to fine-tune or train a reward model in a one-day take-home.

IMPLICATIONS: Learning improves formatting, section placement, and extraction checklist priority, but cannot create or alter source facts.

DEPENDENCIES: Simulated reviewer, metric functions, and held-out evaluation split.

RISKS: Optimizing for lower edit distance can reward vagueness.

MITIGATION: Add safety penalties and section completeness metrics; reject learned changes that remove required facts or citations.

SIGN-OFF: QA Engineer; Architect approved.

