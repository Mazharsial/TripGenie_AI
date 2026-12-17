"""
Minimal async Google Gemini client (REST).

Uses httpx directly against the Generative Language API to avoid SDK churn.
`is_configured()` reports whether a key is set; the chat service falls back to a
grounded response when it is not (or on any API error).
"""
from __future__ import annotations

import asyncio
import base64
from io import BytesIO

import httpx
from PIL import Image

from app.core.config import get_settings
from app.core.logging import get_logger

logger = get_logger("gemini")
_BASE = "https://generativelanguage.googleapis.com/v1beta"


def _prepare_document_image(file_bytes: bytes, mime: str) -> tuple[bytes, str]:
    """Downscale oversized scans before upload; keep coordinates aspect-ratio stable."""
    if not mime.startswith("image/"):
        return file_bytes, mime
    try:
        with Image.open(BytesIO(file_bytes)) as image:
            if max(image.size) <= 2000 and len(file_bytes) <= 1_500_000:
                return file_bytes, mime
            image.thumbnail((2000, 2000), Image.Resampling.LANCZOS)
            if image.mode != "RGB":
                image = image.convert("RGB")
            output = BytesIO()
            image.save(output, format="JPEG", quality=90, optimize=True)
            return output.getvalue(), "image/jpeg"
    except (OSError, ValueError):
        # Keep the original for formats Pillow cannot decode.
        return file_bytes, mime


def is_configured() -> bool:
    return bool(get_settings().gemini_api_key)


class GeminiError(Exception):
    pass


async def _post_json(url: str, api_key: str, body: dict, *, timeout: int,
                     max_attempts: int = 3) -> dict:
    """Post to Gemini and retry brief rate-limit/service-unavailable responses."""
    retryable = {429, 500, 502, 503, 504}
    async with httpx.AsyncClient(timeout=timeout) as client:
        for attempt in range(max_attempts):
            resp = await client.post(url, headers={"x-goog-api-key": api_key}, json=body)
            if resp.status_code in retryable and attempt + 1 < max_attempts:
                try:
                    delay = float(resp.headers.get("Retry-After", ""))
                except ValueError:
                    delay = 0
                await asyncio.sleep(min(delay, 5) if delay > 0 else 0.75 * (attempt + 1))
                continue
            resp.raise_for_status()
            return resp.json()
    raise GeminiError("Gemini request failed after retries")


async def generate(
    *, system_instruction: str, history: list[dict], user_message: str,
    temperature: float = 0.3, max_output_tokens: int = 700,
) -> str:
    """
    history: list of {"role": "user"|"assistant", "content": str}.
    Returns the model's text. Raises GeminiError on failure.
    """
    settings = get_settings()
    if not settings.gemini_api_key:
        raise GeminiError("Gemini API key not configured")

    contents = []
    for m in history:
        role = "user" if m["role"] == "user" else "model"
        contents.append({"role": role, "parts": [{"text": m["content"]}]})
    contents.append({"role": "user", "parts": [{"text": user_message}]})

    generation_config = {"maxOutputTokens": max_output_tokens}
    if settings.gemini_model.startswith("gemini-3.8-"):
        generation_config["thinkingConfig"] = {"thinkingLevel": "MEDIUM"}
    else:
        generation_config["temperature"] = temperature
    body = {
        "systemInstruction": {"parts": [{"text": system_instruction}]},
        "contents": contents,
        "generationConfig": generation_config,
    }
    url = f"{_BASE}/models/{settings.gemini_model}:generateContent"

    try:
        data = await _post_json(url, settings.gemini_api_key, body, timeout=90)
    except httpx.HTTPError as exc:
        raise GeminiError(f"Gemini request failed: {exc}") from exc

    try:
        candidate = data["candidates"][0]
        parts = candidate["content"]["parts"]
        text = "".join(p.get("text", "") for p in parts).strip()
    except (KeyError, IndexError) as exc:
        raise GeminiError(f"Unexpected Gemini response shape: {exc}") from exc

    if not text:
        raise GeminiError("Empty response from Gemini")
    return text


async def generate_vision(*, prompt: str, file_bytes: bytes, mime: str,
                          temperature: float = 0.1, max_output_tokens: int = 800,
                          response_schema: dict | None = None,
                          additional_images: list[tuple[bytes, str]] | None = None) -> str:
    """Send an image/PDF + prompt to Gemini (multimodal). Returns the text reply."""
    settings = get_settings()
    if not settings.gemini_api_key:
        raise GeminiError("Gemini API key not configured")

    file_bytes, mime = _prepare_document_image(file_bytes, mime)

    generation_config = {"maxOutputTokens": max_output_tokens}
    if settings.gemini_model.startswith("gemini-3.8-"):
        generation_config["thinkingConfig"] = {"thinkingLevel": "LOW"}
    else:
        generation_config["temperature"] = temperature
    if response_schema:
        generation_config["responseMimeType"] = "application/json"
        generation_config["responseSchema"] = response_schema
    image_parts = [
        {"inlineData": {"mimeType": mime, "data": base64.b64encode(file_bytes).decode()}}
    ]
    for extra_bytes, extra_mime in additional_images or []:
        extra_bytes, extra_mime = _prepare_document_image(extra_bytes, extra_mime)
        image_parts.append({
            "inlineData": {"mimeType": extra_mime, "data": base64.b64encode(extra_bytes).decode()}
        })
    body = {
        "contents": [{
            "role": "user",
            "parts": [{"text": prompt}, *image_parts],
        }],
        "generationConfig": generation_config,
    }
    url = f"{_BASE}/models/{settings.gemini_model}:generateContent"
    try:
        # Keep interactive uploads responsive: retry a transient vision failure
        # once, then return the existing explicit "unavailable" state to OCR.
        data = await _post_json(url, settings.gemini_api_key, body, timeout=60, max_attempts=2)
    except httpx.HTTPError as exc:
        raise GeminiError(f"Gemini vision request failed: {exc}") from exc
    try:
        parts = data["candidates"][0]["content"]["parts"]
        return "".join(p.get("text", "") for p in parts).strip()
    except (KeyError, IndexError) as exc:
        raise GeminiError(f"Unexpected Gemini vision response: {exc}") from exc
