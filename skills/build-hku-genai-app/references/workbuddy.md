# Optional WorkBuddy or MCP integration

A native app that calls HKU directly needs only its own subscription key. Add a connector when the user wants to use their app's features from WorkBuddy or another model host. The [reference adapter source](https://github.com/spicinutella/hku-models/tree/v1.1.0/hku6) illustrates request translation and streaming.

**For chat models in WorkBuddy**, expose a loopback-only OpenAI-compatible chat completions endpoint. Generate a random local bearer token, separate from the upstream HKU key. Authenticate local requests and attach the HKU key only when making the HTTPS request to HKU. Return genuine streaming chunks and the final completion marker if the client requests streaming.

**For tools**, expose stdio MCP commands for the actions the app implements. Keep protocol traffic on stdout and diagnostics on stderr. WorkBuddy can register the installed executable and a dedicated argument such as `--mcp`. A tool-capable host can then call it independently of the local chat server. Use a separate tool for image generation if the user requests it.

**If both apps may be installed**, assign your app its own bundle ID, Keychain service, loopback port, MCP server name and local WorkBuddy model IDs. Map the app's local model IDs to the actual HKU deployment IDs at the request boundary. Set the display name, health-service identity and generated-image directory accordingly. Reusing the reference app's integration names can send requests to the wrong app or overwrite another user's settings.

**Verify setup** against a temporary WorkBuddy profile. Preserve other entries, detect name or URL conflicts before writing, and make rerunning setup safe. Confirm the registered command works after moving the app to its intended installation directory. Configure the real WorkBuddy profile only when the user asks. In the setup guide, explain how to select the custom chat model and where to enable the connector for tools.
