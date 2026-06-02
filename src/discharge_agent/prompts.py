SUMMARY_SYNTHESIS_PROMPT = """\
You are drafting a discharge summary for clinician review.

Rules:
- Use only the evidence provided below.
- Do not invent facts.
- If evidence is missing, say MISSING.
- If evidence is pending, say PENDING.
- If evidence conflicts, preserve the conflict.
- Keep language concise and clinical.
- This is always a draft for clinician review.

Section: {section}
Evidence:
{evidence}

Return a concise draft paragraph or bullet list for this section only.
"""

