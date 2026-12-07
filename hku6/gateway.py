"""Shared, allowlisted routes for the HKU Staff GenAI subscription."""
import base64
import binascii
import io
import os
import re
import tempfile
import time
from pathlib import Path
from typing import Literal, get_args
from uuid import uuid4

import httpx
from PIL import Image, UnidentifiedImageError

# The packaged engine carries the same port setting as the native launcher.
LOCAL_PORT = int(Path(__file__).with_name("port.txt").read_text().strip())
if not 1 <= LOCAL_PORT <= 65535:
    raise ValueError("The port in hku6/port.txt must be between 1 and 65535.")
LOCAL_URL = f"http://127.0.0.1:{LOCAL_PORT}"
TextModel = Literal["gpt-6.2-sol", "gpt-6.2-astra", "gemini-4-carbon", "gemini-4-hydrogen", "gemini-4-neon"]
ImageModel = Literal["gpt-image-2.5-sunburst", "gemini-nano-banana-2.1"]
ThinkingLevel = Literal["low", "medium", "high", "xhigh"]
TEXT_MODELS = get_args(TextModel)
IMAGE_MODELS = get_args(ImageModel)
BASE = "https://api.hku.hk"
SUNBURST = IMAGE_MODELS[0]


def default_level(model):
    # Use the HKU-tested HIGH setting for Neon, Carbon and Nano Banana.
    return "high" if model in ("gemini-4-carbon", "gemini-4-neon", "gemini-nano-banana-2.1") else "xhigh"


def resolve_level(model, requested):
    if requested is None:
        return default_level(model)
    if requested not in get_args(ThinkingLevel) or (model == "gemini-4-carbon" and requested == "xhigh"):
        raise Failure(400, f"Unsupported thinking level for {model}. Highest supported: {default_level(model)}.")
    return requested


class Failure(Exception):
    def __init__(self, status, message, retry_after=None):
        super().__init__(message)
        self.status = status
        self.retry_after = retry_after


def setting(name):
    # The native executable retrieves credentials from Keychain for this child.
    return os.environ.get(name, "")


def client():
    key = setting("HKU_API_KEY")
    if not key:
        raise Failure(503, "Open HKU Models and save your HKU subscription key.")
    # Never follow a redirect carrying the subscription key to a different host.
    return httpx.AsyncClient(base_url=BASE, headers={"api-key": key, "Accept-Encoding": "identity"},
                             timeout=httpx.Timeout(240, connect=15), follow_redirects=False, trust_env=False)


def check(response):
    if 200 <= response.status_code < 300:
        return
    try:
        data = response.json()
        error = data.get("error", data) if isinstance(data, dict) else {}
        message = error.get("message") if isinstance(error, dict) else str(error)
    except ValueError:
        message = None
    # Error details can echo submitted values. Strip credential-shaped strings.
    detail = re.sub(r"(?i)\b[0-9a-f]{32,}\b", "[redacted]", str(message or response.reason_phrase))[:600]
    status = response.status_code if response.status_code >= 400 else 502
    raise Failure(status, f"HKU HTTP {response.status_code}: {detail}", response.headers.get("retry-after"))


def chat_request(body):
    model = body.get("model")
    if model not in TEXT_MODELS:
        raise Failure(400, "Choose a supported HKU text model ID.")
    if not isinstance(body.get("messages"), list) or not body["messages"]:
        raise Failure(400, "Provide a non-empty messages array.")
    payload = dict(body)
    if model.startswith("gpt-"):
        # HKU's live staff gateway selects GPT from the deployment path.
        payload.pop("model")
        payload["reasoning_effort"] = resolve_level(model, payload.get("reasoning_effort"))
        if "max_tokens" in payload:
            payload.setdefault("max_completion_tokens", payload.pop("max_tokens"))
        # WorkBuddy's built-in connectivity check requests one token. Azure's
        # reasoning deployments require 16. Adapt just this fixed client probe.
        if payload.get("max_completion_tokens") == 1 and payload.get("stream") is True:
            probe = {"role": "user", "content": "Reply with OK."}
            block_probe = {"role": "user", "content": [{"type": "text", "text": "Reply with OK."}]}
            if payload["messages"] in ([probe], [block_probe]):
                payload["max_completion_tokens"] = 256
        return f"/openai/deployments/{model}/chat/completions?api-version=2025-04-01-preview", payload
    return "/vertexai-gemini/chat/completions", payload


async def post(path, payload):
    try:
        async with client() as http:
            response = await http.post(path, json=payload)
            check(response)
            data = response.json()
            if not isinstance(data, dict):
                raise Failure(502, "HKU returned an unexpected response.")
            return data
    except httpx.TimeoutException as exc:
        raise Failure(504, "HKU timed out.") from exc
    except httpx.HTTPError as exc:
        raise Failure(502, f"HKU connection failed ({type(exc).__name__}).") from exc
    except ValueError as exc:
        raise Failure(502, "HKU returned invalid JSON.") from exc


async def ask(model, prompt, thinking_level=None):
    if not prompt.strip():
        raise Failure(400, "Enter a prompt.")
    thinking_level = resolve_level(model, thinking_level)
    if model in TEXT_MODELS and model.startswith("gemini"):
        # HKU's Gemini Chat Completions silently ignores reasoning_effort. Native
        # Generate Content validates thinkingLevel and reports thinking token usage.
        data = await post(f"/vertexai-gemini/{model}:generateContent", {
            "contents": [{"role": "user", "parts": [{"text": prompt}]}],
            "generationConfig": {"thinkingConfig": {"thinkingLevel": thinking_level.upper()}}
        })
        for candidate in data.get("candidates", []):
            answer = "".join(part.get("text", "") for part in candidate.get("content", {}).get("parts", [])
                             if not part.get("thought"))
            if answer.strip():
                return answer
        raise Failure(502, "HKU returned no text answer.")
    request = {"model": model, "messages": [{"role": "user", "content": prompt}]}
    if thinking_level:
        request["reasoning_effort"] = thinking_level
    data = await post(*chat_request(request))
    try:
        answer = data["choices"][0]["message"]["content"]
        if isinstance(answer, str) and answer.strip():
            return answer
    except (IndexError, KeyError, TypeError):
        pass
    raise Failure(502, "HKU returned no text answer.")


async def generate(model, prompt):
    if not isinstance(prompt, str) or not prompt.strip() or model not in IMAGE_MODELS:
        raise Failure(400, "Choose an HKU image model and enter a prompt.")
    if model == SUNBURST:
        path = f"/openai/{model}/images/generations?api-version=2025-04-01-preview"
        data = await post(path, {"prompt": prompt, "size": "1024x1024", "quality": "low"})
        entries = data.get("data") or []
        encoded = entries[0].get("b64_json") if entries and isinstance(entries[0], dict) else None
    else:
        # Gemini returns image bytes alongside possible text parts, including metadata.
        payload = {"contents": [{"role": "user", "parts": [{"text": prompt}]}],
                   "generationConfig": {"responseModalities": ["TEXT", "IMAGE"],
                                        "thinkingConfig": {"thinkingLevel": "HIGH"}}}
        data = await post(f"/vertexai-gemini/{model}:generateContent", payload)
        encoded = next((part["inlineData"]["data"] for candidate in data.get("candidates", [])
                        for part in candidate.get("content", {}).get("parts", [])
                        if not part.get("thought") and (part.get("inlineData") or {}).get("data")), None)
    if not encoded:
        raise Failure(502, "HKU returned no generated image.")
    try:
        raw = base64.b64decode(encoded, validate=True)
        with Image.open(io.BytesIO(raw)) as image:
            image.load()
            fmt = {"PNG": "png", "JPEG": "jpg", "WEBP": "webp"}[image.format]
    except (ValueError, binascii.Error, OSError, KeyError, TypeError, UnidentifiedImageError) as exc:
        raise Failure(502, "HKU returned an invalid or unsupported image.") from exc
    return raw, fmt


def save_image(model, raw, fmt):
    # Publish a completed image atomically, with a unique name even for simultaneous calls.
    directory = Path.home() / "Pictures" / "HKU Models"
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    target = directory / f"{model}-{time.strftime('%Y%m%d-%H%M%S')}-{uuid4().hex[:12]}.{fmt}"
    with tempfile.NamedTemporaryFile(dir=directory, delete=False) as tmp:
        staging = Path(tmp.name)
    try:
        staging.write_bytes(raw)
        staging.replace(target)
    finally:
        staging.unlink(missing_ok=True)
    return str(target)
