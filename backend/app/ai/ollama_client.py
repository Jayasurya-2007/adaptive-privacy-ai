import time
from typing import Dict, Tuple
import httpx
from app.config import get_settings


class OllamaUnavailableError(Exception):
    """Raised when the local Ollama service or requested Llama 3.2 model is unavailable."""


def check_ollama_status() -> Dict:
    settings = get_settings()
    url = f"{settings.ollama_base_url.rstrip('/')}/api/tags"
    try:
        with httpx.Client(timeout=2.5) as client:
            resp = client.get(url)
            resp.raise_for_status()
            data = resp.json()
            models = [m.get("name", "") for m in data.get("models", [])]
            target = settings.ollama_model
            model_ready = any(
                m == target or m.startswith(f"{target}:") or target.split(":")[0] in m
                for m in models
            )
            return {
                "connected": True,
                "base_url": settings.ollama_base_url,
                "configured_model": target,
                "model_available": model_ready,
                "installed_models": models,
                "local_only": True,
                "message": (
                    f"Connected to local Ollama ({target})."
                    if model_ready
                    else f"Ollama reachable, but model '{target}' is not pulled yet."
                ),
            }
    except Exception as exc:
        return {
            "connected": False,
            "base_url": settings.ollama_base_url,
            "configured_model": settings.ollama_model,
            "model_available": False,
            "installed_models": [],
            "local_only": True,
            "message": f"Local Ollama daemon unreachable at {settings.ollama_base_url} ({type(exc).__name__}).",
        }


def generate_with_ollama(system_prompt: str, user_prompt: str) -> Tuple[str, float]:
    """
    Sends protected context and user question to the local Ollama instance.
    Never calls external APIs and never simulates AI output on failure.
    Returns (answer_text, latency_ms).
    """
    settings = get_settings()
    url = f"{settings.ollama_base_url.rstrip('/')}/api/chat"
    payload = {
        "model": settings.ollama_model,
        "stream": False,
        "options": {
            "temperature": 0.1,
        },
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
    }

    start = time.perf_counter()
    try:
        with httpx.Client(timeout=60.0) as client:
            resp = client.post(url, json=payload)
            if resp.status_code == 404:
                raise OllamaUnavailableError(
                    f"Local model '{settings.ollama_model}' was not found in Ollama. "
                    f"Run `ollama pull {settings.ollama_model}` locally and retry."
                )
            resp.raise_for_status()
            data = resp.json()
            message = (data.get("message") or {}).get("content", "").strip()
            if not message:
                raise OllamaUnavailableError("Ollama returned an empty response payload.")
            latency_ms = round((time.perf_counter() - start) * 1000.0, 2)
            return message, latency_ms
    except OllamaUnavailableError:
        raise
    except httpx.ConnectError as exc:
        raise OllamaUnavailableError(
            f"Local Ollama service is unavailable at {settings.ollama_base_url}. "
            f"Start Ollama locally (`ollama serve`) with `{settings.ollama_model}` to enable AI generation."
        ) from exc
    except Exception as exc:
        raise OllamaUnavailableError(
            f"Local Ollama inference failed: {exc}"
        ) from exc
