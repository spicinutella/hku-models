"""HKU tools for the current Codex session and WorkBuddy, using the official MCP SDK."""
from mcp.server.fastmcp import FastMCP

import gateway

mcp = FastMCP("HKU Staff GenAI")


@mcp.tool()
async def ask_hku(model: gateway.TextModel, prompt: str, thinking_level: gateway.ThinkingLevel | None = None) -> str:
    """Ask an HKU text model. Defaults to xhigh on GPT and Hydrogen, high on Carbon and Neon. Optional override."""
    # Each request is independent of the calling client's conversation.
    return await gateway.ask(model, prompt, thinking_level)


@mcp.tool()
async def generate_hku_image(model: gateway.ImageModel, prompt: str) -> str:
    """Generate an HKU image and return its local path. Nano Banana uses high thinking."""
    raw, fmt = await gateway.generate(model, prompt)
    return gateway.save_image(model, raw, fmt)


if __name__ == "__main__":
    # The client owns the stdio process. This works even when the HTTP launcher is closed.
    mcp.run(transport="stdio")
