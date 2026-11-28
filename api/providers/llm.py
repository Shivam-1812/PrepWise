"""LLMClient implementations (OpenAI-compatible / Gemini / Anthropic / Mock)."""

import json
import re
from typing import Any, Dict, Optional

import httpx

from providers.base import LLMClient


def _extract_json_block(text: str) -> Dict[str, Any]:
    """Parse JSON directly or from a fenced code block."""
    cleaned = text.strip()
    fenced = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", cleaned, re.DOTALL)
    if fenced:
        cleaned = fenced.group(1)
    try:
        parsed = json.loads(cleaned)
        return parsed if isinstance(parsed, dict) else {"data": parsed}
    except json.JSONDecodeError:
        return {"raw_text": text}


class MockLLMClient(LLMClient):
    """Deterministic local fallback when no external LLM API key is configured."""

    provider_name = "mock"

    def __init__(self, model: str = "mock-prepwise-v1") -> None:
        self.model = model

    async def generate(
        self,
        prompt: str,
        *,
        system_prompt: Optional[str] = None,
        temperature: float = 0.3,
        max_tokens: int = 1024,
    ) -> Dict[str, Any]:
        del system_prompt, temperature, max_tokens
        return {
            "provider": self.provider_name,
            "model": self.model,
            "used_fallback": True,
            "text": (
                "PrepWise LLM ready (mock fallback active). "
                "Add OPENAI_API_KEY, GEMINI_API_KEY, or ANTHROPIC_API_KEY in api/.env for live AI calls. "
                f"Prompt received: {prompt[:80]}"
            ),
        }

    async def generate_json(
        self,
        prompt: str,
        *,
        system_prompt: Optional[str] = None,
        temperature: float = 0.2,
    ) -> Dict[str, Any]:
        del system_prompt, temperature
        return {
            "provider": self.provider_name,
            "model": self.model,
            "used_fallback": True,
            "data": {"status": "ok", "note": "Mock JSON response", "prompt_preview": prompt[:60]},
        }


class OpenAILLMClient(LLMClient):
    """OpenAI Chat Completions client with graceful fallback."""

    provider_name = "openai"

    def __init__(self, api_key: str, model: str = "gpt-4o-mini") -> None:
        self.api_key = api_key
        self.model = model
        self._fallback = MockLLMClient(model=f"{model}-mock-fallback")

    async def generate(
        self,
        prompt: str,
        *,
        system_prompt: Optional[str] = None,
        temperature: float = 0.3,
        max_tokens: int = 1024,
    ) -> Dict[str, Any]:
        if not self.api_key:
            return await self._fallback.generate(
                prompt, system_prompt=system_prompt, temperature=temperature, max_tokens=max_tokens
            )

        messages = []
        if system_prompt:
            messages.append({"role": "system", "content": system_prompt})
        messages.append({"role": "user", "content": prompt})

        async with httpx.AsyncClient(timeout=20.0) as client:
            response = await client.post(
                "https://api.openai.com/v1/chat/completions",
                headers={"Authorization": f"Bearer {self.api_key}"},
                json={
                    "model": self.model,
                    "messages": messages,
                    "temperature": temperature,
                    "max_tokens": max_tokens,
                },
            )
            response.raise_for_status()
            payload = response.json()
            text = payload["choices"][0]["message"]["content"]
            return {
                "provider": self.provider_name,
                "model": self.model,
                "used_fallback": False,
                "text": text,
            }

    async def generate_json(
        self,
        prompt: str,
        *,
        system_prompt: Optional[str] = None,
        temperature: float = 0.2,
    ) -> Dict[str, Any]:
        res = await self.generate(
            f"{prompt}\n\nRespond with valid JSON only.",
            system_prompt=system_prompt,
            temperature=temperature,
        )
        if res["used_fallback"]:
            return await self._fallback.generate_json(prompt, system_prompt=system_prompt, temperature=temperature)
        return {
            "provider": res["provider"],
            "model": res["model"],
            "used_fallback": False,
            "data": _extract_json_block(res["text"]),
        }


class GeminiLLMClient(LLMClient):
    """Google Gemini REST API client with graceful fallback."""

    provider_name = "gemini"

    def __init__(self, api_key: str, model: str = "gemini-2.0-flash") -> None:
        self.api_key = api_key
        self.model = model
        self._fallback = MockLLMClient(model=f"{model}-mock-fallback")

    async def generate(
        self,
        prompt: str,
        *,
        system_prompt: Optional[str] = None,
        temperature: float = 0.3,
        max_tokens: int = 1024,
    ) -> Dict[str, Any]:
        if not self.api_key:
            return await self._fallback.generate(
                prompt, system_prompt=system_prompt, temperature=temperature, max_tokens=max_tokens
            )

        body: Dict[str, Any] = {
            "contents": [{"parts": [{"text": prompt}]}],
            "generationConfig": {"temperature": temperature, "maxOutputTokens": max_tokens},
        }
        if system_prompt:
            body["systemInstruction"] = {"parts": [{"text": system_prompt}]}

        url = f"https://generativelanguage.googleapis.com/v1beta/models/{self.model}:generateContent"
        async with httpx.AsyncClient(timeout=20.0) as client:
            response = await client.post(url, params={"key": self.api_key}, json=body)
            response.raise_for_status()
            payload = response.json()
            text = payload["candidates"][0]["content"]["parts"][0]["text"]
            return {
                "provider": self.provider_name,
                "model": self.model,
                "used_fallback": False,
                "text": text,
            }

    async def generate_json(
        self,
        prompt: str,
        *,
        system_prompt: Optional[str] = None,
        temperature: float = 0.2,
    ) -> Dict[str, Any]:
        res = await self.generate(
            f"{prompt}\n\nRespond with valid JSON only.",
            system_prompt=system_prompt,
            temperature=temperature,
        )
        if res["used_fallback"]:
            return await self._fallback.generate_json(prompt, system_prompt=system_prompt, temperature=temperature)
        return {
            "provider": res["provider"],
            "model": res["model"],
            "used_fallback": False,
            "data": _extract_json_block(res["text"]),
        }


class AnthropicLLMClient(LLMClient):
    """Anthropic Messages API client with graceful fallback."""

    provider_name = "anthropic"

    def __init__(self, api_key: str, model: str = "claude-3-5-haiku-latest") -> None:
        self.api_key = api_key
        self.model = model
        self._fallback = MockLLMClient(model=f"{model}-mock-fallback")

    async def generate(
        self,
        prompt: str,
        *,
        system_prompt: Optional[str] = None,
        temperature: float = 0.3,
        max_tokens: int = 1024,
    ) -> Dict[str, Any]:
        if not self.api_key:
            return await self._fallback.generate(
                prompt, system_prompt=system_prompt, temperature=temperature, max_tokens=max_tokens
            )

        body: Dict[str, Any] = {
            "model": self.model,
            "max_tokens": max_tokens,
            "temperature": temperature,
            "messages": [{"role": "user", "content": prompt}],
        }
        if system_prompt:
            body["system"] = system_prompt

        async with httpx.AsyncClient(timeout=20.0) as client:
            response = await client.post(
                "https://api.anthropic.com/v1/messages",
                headers={
                    "x-api-key": self.api_key,
                    "anthropic-version": "2023-06-01",
                },
                json=body,
            )
            response.raise_for_status()
            payload = response.json()
            text = payload["content"][0]["text"]
            return {
                "provider": self.provider_name,
                "model": self.model,
                "used_fallback": False,
                "text": text,
            }

    async def generate_json(
        self,
        prompt: str,
        *,
        system_prompt: Optional[str] = None,
        temperature: float = 0.2,
    ) -> Dict[str, Any]:
        res = await self.generate(
            f"{prompt}\n\nRespond with valid JSON only.",
            system_prompt=system_prompt,
            temperature=temperature,
        )
        if res["used_fallback"]:
            return await self._fallback.generate_json(prompt, system_prompt=system_prompt, temperature=temperature)
        return {
            "provider": res["provider"],
            "model": res["model"],
            "used_fallback": False,
            "data": _extract_json_block(res["text"]),
        }
