"""One small client for every supported LLM, so the AI layer is not tied to a paid vendor.

  AI_PROVIDER=groq        free key at console.groq.com           (OpenAI-compatible)
  AI_PROVIDER=gemini      free key at aistudio.google.com        (OpenAI-compatible endpoint)
  AI_PROVIDER=openrouter  free ":free" models at openrouter.ai   (OpenAI-compatible)
  AI_PROVIDER=anthropic   paid Claude API (ANTHROPIC_API_KEY or AI_API_KEY)
  AI_PROVIDER=openai_compat + AI_BASE_URL  any other compatible server (e.g. local Ollama)
Model defaults are overridable with AI_MODEL because free model names change over time.
"""
from __future__ import annotations

from ..config import settings as env

PRESETS = {
    "groq": ("https://api.groq.com/openai/v1", "llama-3.3-70b-versatile"),
    "gemini": ("https://generativelanguage.googleapis.com/v1beta/openai", "gemini-2.5-flash"),
    "openrouter": ("https://openrouter.ai/api/v1", "meta-llama/llama-3.3-70b-instruct:free"),
    "openai_compat": ("http://localhost:11434/v1", "qwen2.5:14b"),
}


def provider() -> str:
    if env.ai_provider:
        return env.ai_provider
    if env.anthropic_api_key:
        return "anthropic"
    return ""


def configured() -> bool:
    p = provider()
    if p == "anthropic":
        return bool(env.ai_api_key or env.anthropic_api_key)
    if p == "openai_compat":
        return bool(env.ai_base_url)
    return p in PRESETS and bool(env.ai_api_key)


def describe() -> str:
    p = provider()
    if not configured():
        return ""
    return f"{p}:{model()}"


def model() -> str:
    p = provider()
    if env.ai_model:
        return env.ai_model
    if p == "anthropic":
        return env.anthropic_model
    return PRESETS.get(p, ("", ""))[1]


async def complete(system: str, prompt: str, max_tokens: int = 1500, timeout: float = 90) -> tuple[str, str]:
    """Returns (text, model_used). Raises on HTTP / config errors."""
    import httpx
    p = provider()
    if not configured():
        raise RuntimeError("AI provider not configured")
    async with httpx.AsyncClient(timeout=timeout) as c:
        if p == "anthropic":
            r = await c.post("https://api.anthropic.com/v1/messages", headers={
                "x-api-key": env.ai_api_key or env.anthropic_api_key, "anthropic-version": "2023-06-01",
                "content-type": "application/json"}, json={
                "model": model(), "max_tokens": max_tokens, "system": system,
                "messages": [{"role": "user", "content": prompt}]})
            if r.status_code >= 400:
                raise RuntimeError(f"Claude API HTTP {r.status_code}: {r.text[:200]}")
            d = r.json()
            return "".join(b.get("text", "") for b in d.get("content", []) if b.get("type") == "text"), d.get("model", model())
        base = (env.ai_base_url or PRESETS[p][0]).rstrip("/")
        headers = {"content-type": "application/json"}
        if env.ai_api_key:
            headers["authorization"] = f"Bearer {env.ai_api_key}"
        r = await c.post(f"{base}/chat/completions", headers=headers, json={
            "model": model(), "max_tokens": max_tokens, "temperature": 0.2,
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": prompt}]})
        if r.status_code >= 400:
            raise RuntimeError(f"{p} HTTP {r.status_code}: {r.text[:200]}")
        d = r.json()
        return (d["choices"][0]["message"].get("content") or ""), d.get("model", model())
