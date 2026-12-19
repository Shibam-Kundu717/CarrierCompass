"""Internal model discovery and size-aware Ollama routing."""

import os
import re


DEFAULT_MODEL_PREFERENCE = (
    "qwen3:8b",
    "gemma4:e4b",
    "qwen2.5vl:7b",
    "qwen2.5:7b",
    "deepseek-coder:6.7b",
    "phi3:mini",
    "llama3.2:3b",
    "qwen2.5:3b",
    "gemma2:2b",
)
MAX_MODEL_PARAMETERS_B = 8.0


def _parameter_count(model: dict) -> float | None:
    details = model.get("details") or {}
    name = str(model.get("name") or model.get("model") or "")
    # Tags use rounded family sizes (for example, an 8B release may report
    # 8.19B in metadata); honor the published size tier for the user's cap.
    match = re.search(r"(?<![a-z])(\d+(?:\.\d+)?)\s*b(?:[-:]|$)", name, re.IGNORECASE)
    if match:
        return float(match.group(1))
    label = str(details.get("parameter_size") or name)
    match = re.search(r"(?<![a-z])(\d+(?:\.\d+)?)\s*b\b", label, re.IGNORECASE)
    if match:
        return float(match.group(1))

    # Some Ollama tags use expert-count labels (for example, e4b).
    match = re.search(r":e(\d+(?:\.\d+)?)b(?:[-:]|$)", name, re.IGNORECASE)
    return float(match.group(1)) if match else None


async def ranked_ollama_models(client, base_url: str, requested: str | None = None) -> list[str]:
    """Return installed models up to 8B, with configured preferences first."""
    try:
        response = await client.get(f"{base_url.rstrip('/')}/api/tags")
        response.raise_for_status()
        installed = response.json().get("models", [])
    except Exception:
        installed = []

    eligible = {}
    for model in installed:
        name = str(model.get("name") or model.get("model") or "").strip()
        parameter_count = _parameter_count(model)
        if name and parameter_count is not None and parameter_count <= MAX_MODEL_PARAMETERS_B:
            eligible[name] = model

    configured = [name.strip() for name in os.getenv("OLLAMA_MODEL_PREFERENCE", "").split(",") if name.strip()]
    preference = configured or list(DEFAULT_MODEL_PREFERENCE)
    ordered = []
    for name in ([requested] if requested else []) + preference:
        if name in eligible and name not in ordered:
            ordered.append(name)

    remaining = sorted(
        (name for name in eligible if name not in ordered),
        key=lambda name: eligible[name].get("size", 0),
        reverse=True,
    )
    return ordered + remaining
