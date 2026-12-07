"""Offline regression tests for WorkBuddy and Codex's request formats."""
import asyncio
import unittest
from unittest.mock import AsyncMock, patch

from fastapi.testclient import TestClient

import connector
import gateway
import gemini_chat
from server import app


class ClientContract(unittest.TestCase):
    def test_picker_and_connector_defaults(self):
        # A silently ignored OpenAI-compatible Gemini field previously gave false positives.
        for model in gateway.TEXT_MODELS:
            body = {"model": model, "messages": [{"role": "user", "content": "hello"}]}
            if model.startswith("gemini"):
                _, payload = gemini_chat.request(body)
                self.assertEqual(payload["generationConfig"]["thinkingConfig"]["thinkingLevel"],
                                 gateway.default_level(model).upper())
            else:
                _, payload = gateway.chat_request(body)
                self.assertEqual(payload["reasoning_effort"], "xhigh")
        with self.assertRaises(gateway.Failure):
            gateway.resolve_level("gemini-4-carbon", "xhigh")

    def test_neon_mcp(self):
        # Confirm discovery and the native payload for both implicit and explicit HIGH.
        tools = asyncio.run(connector.mcp.list_tools())
        ask = next(tool for tool in tools if tool.name == "ask_hku")
        self.assertIn("gemini-4-neon", ask.inputSchema["properties"]["model"]["enum"])
        with patch("gateway.post", new_callable=AsyncMock) as post:
            post.return_value = {"candidates": [{"content": {"parts": [{"text": "OK"}]}}]}
            for level in (None, "high"):
                with self.subTest(level=level):
                    result = asyncio.run(connector.ask_hku("gemini-4-neon", "hello", level))
                    self.assertEqual(result, "OK")
                    path, body = post.await_args.args
                    self.assertEqual(path, "/vertexai-gemini/gemini-4-neon:generateContent")
                    self.assertEqual(body["generationConfig"]["thinkingConfig"]["thinkingLevel"], "HIGH")

    def test_workbuddy_chat_only_catalogue(self):
        # WorkBuddy includes tools even with tool calling disabled in the UI.
        body = {"model": "gpt-6.2-sol", "messages": [{"role": "user", "content": "hi"}],
                "tools": [{"type": "function"}], "reasoning_effort": "none"}
        with patch("gateway.setting", return_value="synthetic"), patch("gateway.post", new_callable=AsyncMock) as post:
            post.return_value = {"choices": [{"message": {"content": "OK"}}]}
            with TestClient(app) as client:
                headers = {"Authorization": "Bearer synthetic"}
                path = "/workbuddy/v1/chat/completions"
                self.assertEqual(client.post(path, json=body, headers=headers).status_code, 200)
                sent = post.await_args.args[1]
                self.assertNotIn("tools", sent)
                self.assertEqual(sent["reasoning_effort"], "xhigh")
                self.assertEqual(client.post(path, json={**body, "tool_choice": "required"},
                                             headers=headers).status_code, 400)
                self.assertEqual(client.post(path, json=body).status_code, 401)

    def test_thoughts_excluded(self):
        # Native Gemini can send thinking text next to the final answer.
        result = {"candidates": [{"content": {"parts": [{"thought": True, "text": "hidden"},
                    {"text": "answer"}]}, "finishReason": "STOP"}],
                  "usageMetadata": {"thoughtsTokenCount": 8, "candidatesTokenCount": 2}}
        text, finish, usage = gemini_chat.unpack(result)
        self.assertEqual((text, finish, usage["completion_tokens"]), ("answer", "stop", 10))


if __name__ == "__main__":
    unittest.main()
