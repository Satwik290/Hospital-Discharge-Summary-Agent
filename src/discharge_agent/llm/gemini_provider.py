from __future__ import annotations

from discharge_agent.llm.base import LlmResponse


class GeminiProvider:
    def __init__(self, api_key: str, model: str) -> None:
        if not api_key:
            raise ValueError("GEMINI_API_KEY is required for GeminiProvider")
        try:
            from google import genai
        except ModuleNotFoundError as exc:
            raise RuntimeError("Missing dependency google-genai. Install with: pip install -e .") from exc
        self._client = genai.Client(api_key=api_key)
        self._model = model

    def generate(self, prompt: str, *, temperature: float = 0.0) -> LlmResponse:
        response = self._client.models.generate_content(
            model=self._model,
            contents=prompt,
            config={"temperature": temperature},
        )
        return LlmResponse(text=response.text or "", raw=response)

