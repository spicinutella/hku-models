"""OpenAI-compatible loopback server for WorkBuddy custom models."""
import base64
import os
import secrets
import time

import httpx
import uvicorn
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, StreamingResponse
from starlette.background import BackgroundTask

import gateway
import gemini_chat

app = FastAPI(title="HKU staff model adapter", docs_url=None, redoc_url=None)


@app.exception_handler(gateway.Failure)
async def failure(request, exc):
    headers = {"Retry-After": exc.retry_after} if exc.retry_after else {}
    return JSONResponse({"error": {"message": str(exc), "type": "hku_adapter_error"}},
                        status_code=exc.status, headers=headers)


def authorize(request):
    # WorkBuddy gets a separate local credential. Only the adapter sees the HKU key.
    key = gateway.setting("PROXY_API_KEY")
    supplied = request.headers.get("authorization", "")
    if not key or not secrets.compare_digest(supplied.encode(), f"Bearer {key}".encode()):
        raise gateway.Failure(401, "Invalid local adapter key.")


async def body(request):
    authorize(request)
    try:
        value = await request.json()
    except ValueError as exc:
        raise gateway.Failure(400, "Invalid JSON.") from exc
    if not isinstance(value, dict):
        raise gateway.Failure(400, "Expected a JSON object.")
    return value


@app.get("/healthz")
async def health():
    result = {"service": "hku-staff-adapter", "status": "ok"}
    # A launcher can identify its own process after a simultaneous start on the same port.
    if instance := os.getenv("HKU_ADAPTER_INSTANCE"):
        result["instance"] = instance
    return result


@app.get("/v1/models")
async def models(request: Request):
    authorize(request)
    return {"object": "list", "data": [{"id": model, "object": "model", "created": 0, "owned_by": "hku"}
                                       for model in gateway.TEXT_MODELS + gateway.IMAGE_MODELS]}


@app.post("/workbuddy/v1/chat/completions")
@app.post("/v1/chat/completions")
async def chat(request: Request):
    data = await body(request)
    if request.url.path.startswith("/workbuddy/"):
        # WorkBuddy attaches its tool catalogue even for a chat-only custom model.
        # Omit optional advertisements on this client route. Requests that need a
        # tool result must fail explicitly so the user can select a tool-capable host.
        if data.get("tool_choice") not in (None, "auto", "none") or any(
                isinstance(m, dict) and (m.get("role") == "tool" or m.get("tool_calls"))
                for m in (data.get("messages") or [])):
            raise gateway.Failure(400, "This WorkBuddy entry is chat-only. Use the HKU MCP connector from a tool-capable host for tool workflows.")
        data.pop("tools", None)
        data.pop("tool_choice", None)
        data.pop("parallel_tool_calls", None)
        # Background title generation explicitly sends "none", even with reasoning locked on.
        if data.get("reasoning_effort") in ("none", "off"):
            data.pop("reasoning_effort")
    path, payload = gateway.chat_request(data)
    gemini = data["model"].startswith("gemini-")
    if gemini:
        path, payload = gemini_chat.request(data)
    if data.get("stream") is not True:
        result = await gateway.post(path, payload)
        return gemini_chat.completion(result, data["model"]) if gemini else result

    # Forward SSE as it arrives. Keep ownership of the upstream socket until delivery ends.
    http = gateway.client()
    try:
        response = await http.send(http.build_request("POST", path, json=payload), stream=True)
        if not response.is_success:
            await response.aread()
            gateway.check(response)
        if "text/event-stream" not in response.headers.get("content-type", ""):
            raise gateway.Failure(502, "HKU returned a non-stream response for a streaming request.")
    except BaseException as exc:
        await http.aclose()
        if isinstance(exc, httpx.HTTPError):
            raise gateway.Failure(504 if isinstance(exc, httpx.TimeoutException) else 502,
                                  f"HKU connection failed ({type(exc).__name__}).") from exc
        raise
    async def events():
        try:
            chunks = (gemini_chat.events(response, data["model"], (data.get("stream_options") or {}).get("include_usage"))
                      if gemini else response.aiter_bytes())
            async for chunk in chunks:
                yield chunk
        finally:
            await response.aclose()
            await http.aclose()
    return StreamingResponse(events(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache"}, background=BackgroundTask(http.aclose))


@app.post("/v1/images/generations")
async def images(request: Request):
    data = await body(request)
    # Refuse unsupported options instead of silently ignoring size or image count.
    if set(data) - {"model", "prompt", "n", "response_format"} or data.get("n", 1) != 1 or data.get("response_format", "b64_json") != "b64_json":
        raise gateway.Failure(400, "Use model, prompt, n=1 and response_format=b64_json.")
    raw, _ = await gateway.generate(data.get("model"), data.get("prompt"))
    return {"created": int(time.time()), "data": [{"b64_json": base64.b64encode(raw).decode()}]}


if __name__ == "__main__":
    # Bind exclusively to the Mac loopback. Keep keys and payloads out of access logs.
    uvicorn.run(app, host="127.0.0.1", port=gateway.LOCAL_PORT, access_log=False)
