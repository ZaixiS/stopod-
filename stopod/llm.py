"""LLM client abstraction – supports Anthropic Claude and OpenAI."""

import json
import os
import re
import logging

from stopod.config import LLM_PROVIDER, ANTHROPIC_MODEL, OPENAI_MODEL

log = logging.getLogger(__name__)


def has_api_key() -> bool:
    """Check if any LLM API key is available."""
    return bool(
        os.environ.get("ANTHROPIC_API_KEY")
        or os.environ.get("OPENAI_API_KEY")
    )


class LLMClient:
    def __init__(self):
        self.provider = self._detect_provider()
        if self.provider == "anthropic":
            import anthropic
            self.client = anthropic.Anthropic()
            self.model = ANTHROPIC_MODEL
        elif self.provider == "openai":
            import openai
            self.client = openai.OpenAI()
            self.model = OPENAI_MODEL
        else:
            raise ValueError(
                "No LLM API key found. Set ANTHROPIC_API_KEY or OPENAI_API_KEY.\n"
                "  Example: ANTHROPIC_API_KEY=sk-ant-xxx python run.py\n"
                "  Or use --dry-run to test data collection without LLM."
            )
        log.info(f"LLM: {self.provider} / {self.model}")

    @staticmethod
    def _detect_provider() -> str:
        if os.environ.get("ANTHROPIC_API_KEY"):
            return "anthropic"
        if os.environ.get("OPENAI_API_KEY"):
            return "openai"
        return ""

    def complete(self, system: str, user: str, temperature: float = 0.3,
                 max_tokens: int = 4096) -> str:
        """Return plain-text completion."""
        if self.provider == "anthropic":
            resp = self.client.messages.create(
                model=self.model,
                max_tokens=max_tokens,
                system=system,
                messages=[{"role": "user", "content": user}],
                temperature=temperature,
            )
            return resp.content[0].text
        else:  # openai
            resp = self.client.chat.completions.create(
                model=self.model,
                messages=[
                    {"role": "system", "content": system},
                    {"role": "user", "content": user},
                ],
                temperature=temperature,
                max_tokens=max_tokens,
            )
            return resp.choices[0].message.content

    def complete_json(self, system: str, user: str, temperature: float = 0.2,
                      max_tokens: int = 4096) -> dict:
        """Return parsed JSON from LLM response."""
        text = self.complete(
            system,
            user + "\n\n请只返回合法的 JSON，不要附加任何解释文字。",
            temperature=temperature,
            max_tokens=max_tokens,
        )
        return _extract_json(text)


def _extract_json(text: str) -> dict:
    """Best-effort JSON extraction from LLM output."""
    # Try ```json ... ``` blocks
    m = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", text, re.DOTALL)
    if m:
        return json.loads(m.group(1))
    m = re.search(r"```(?:json)?\s*(\[.*?\])\s*```", text, re.DOTALL)
    if m:
        return json.loads(m.group(1))
    # Try raw JSON
    text = text.strip()
    if text.startswith("{") or text.startswith("["):
        return json.loads(text)
    # Last resort: find first { ... } or [ ... ]
    for start_char, end_char in [("{", "}"), ("[", "]")]:
        start = text.find(start_char)
        end = text.rfind(end_char)
        if start != -1 and end > start:
            return json.loads(text[start:end + 1])
    raise ValueError(f"Could not extract JSON from LLM response:\n{text[:500]}")
