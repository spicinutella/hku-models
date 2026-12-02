"""Translate WorkBuddy chat to Gemini's native operation to preserve thinking levels."""
import json
import time
from uuid import uuid4

import gateway


def request(body):
    model = body["model"]
    if body.get("tools") or any(m.get("tool_calls") or m.get("role") == "tool" for m in body["messages"] if isinstance(m, dict)):
        raise gateway.Failure(400, "HKU Gemini does not accept custom function tools on this subscription.")
    # WorkBuddy can send the same messages as plain strings or OpenAI text blocks.
    contents, instructions = [], []
    for message in body["messages"]:
        if not isinstance(message, dict):
            raise gateway.Failure(400, "Expected a message object.")
        role, content = message.get("role"), message.get("content")
        if isinstance(content, str):
            parts = [{"text": content}]
        elif isinstance(content, list) and all(isinstance(p, dict) and p.get("type") == "text"
                                                and isinstance(p.get("text"), str) for p in content):
            parts = [{"text": p["text"]} for p in content]
        else:
            raise gateway.Failure(400, "The WorkBuddy Gemini route accepts text messages.")
        if role in ("system", "developer"):
            instructions.extend(parts)
        elif role in ("assistant", "user"):
            contents.append({"role": "model" if role == "assistant" else "user", "parts": parts})
        else:
            raise gateway.Failure(400, "Unsupported Gemini message role.")
    if not contents:
        raise gateway.Failure(400, "Provide a user message.")
    level = gateway.resolve_level(model, body.get("reasoning_effort"))
    config = {"thinkingConfig": {"thinkingLevel": level.upper()}}
    for source, target in (("temperature", "temperature"), ("top_p", "topP"),
                           ("max_tokens", "maxOutputTokens"), ("max_completion_tokens", "maxOutputTokens")):
        if body.get(source) is not None:
            config[target] = body[source]
    if body.get("stop"):
        config["stopSequences"] = [body["stop"]] if isinstance(body["stop"], str) else body["stop"]
    # WorkBuddy's settings probe asks for one token, including the model's thinking tokens.
    if (config.get("maxOutputTokens") == 1 and body.get("stream") and
            contents == [{"role": "user", "parts": [{"text": "Reply with OK."}]}]):
        config["maxOutputTokens"] = 256
    fmt = body.get("response_format") or {}
    if fmt.get("type") in ("json_object", "json_schema"):
        config["responseMimeType"] = "application/json"
        if fmt.get("type") == "json_schema":
            config["responseJsonSchema"] = fmt["json_schema"]["schema"]
    payload = {"contents": contents, "generationConfig": config}
    if instructions:
        payload["systemInstruction"] = {"parts": instructions}
    operation = "streamGenerateContent?alt=sse" if body.get("stream") else "generateContent"
    return f"/vertexai-gemini/{model}:{operation}", payload


def unpack(data):
    # Never expose internal thought summaries or thought signatures as assistant text.
    candidates = data.get("candidates") or [{}]
    candidate = candidates[0]
    parts = (candidate.get("content") or {}).get("parts") or []
    text = "".join(part.get("text", "") for part in parts if not part.get("thought"))
    finish = candidate.get("finishReason")
    if finish:
        finish = {"STOP": "stop", "MAX_TOKENS": "length"}.get(finish, "content_filter")
    elif (data.get("promptFeedback") or {}).get("blockReason"):
        finish = "content_filter"
    meta = data.get("usageMetadata") or {}
    thinking = meta.get("thoughtsTokenCount", 0)
    completion = meta.get("candidatesTokenCount", 0) + thinking
    usage = {"prompt_tokens": meta.get("promptTokenCount", 0), "completion_tokens": completion,
             "total_tokens": meta.get("totalTokenCount", meta.get("promptTokenCount", 0) + completion),
             "completion_tokens_details": {"reasoning_tokens": thinking}}
    return text, finish, usage


def completion(data, model):
    text, finish, usage = unpack(data)
    if not text and not finish:
        raise gateway.Failure(502, "HKU Gemini returned an incomplete response.")
    return {"id": "chatcmpl-" + str(data.get("responseId") or uuid4().hex), "created": int(time.time()),
            "object": "chat.completion", "model": model, "choices": [{"index": 0, "finish_reason": finish,
                "message": {"role": "assistant", "content": text}}], "usage": usage}


async def events(response, model, include_usage):
    # Emit native text fragments immediately using OpenAI's SSE envelope and terminator.
    common = {"id": "chatcmpl-" + uuid4().hex, "object": "chat.completion.chunk",
              "created": int(time.time()), "model": model}
    finished, first = False, True
    usage = {}
    async for line in response.aiter_lines():
        if not line.startswith("data:"):
            continue
        data = json.loads(line[5:].strip())
        if "error" in data:
            yield 'data: {"error":{"message":"HKU Gemini reported a stream error."}}\n\n'
            return
        text, finish, usage = unpack(data)
        if text or finish or first:
            delta = {"role": "assistant"} if first else {}
            first = False
            if text:
                delta["content"] = text
            choices = [{"index": 0, "delta": delta, "finish_reason": finish}]
            yield "data: " + json.dumps({**common, "choices": choices}) + "\n\n"
        finished = finished or bool(finish)
    if not finished:
        yield 'data: {"error":{"message":"HKU Gemini stream ended before a finish reason."}}\n\n'
        return
    if include_usage:
        yield "data: " + json.dumps({**common, "choices": [], "usage": usage}) + "\n\n"
    yield "data: [DONE]\n\n"
