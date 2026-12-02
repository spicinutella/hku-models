# HKU Models for Mac

Use your HKU Staff GenAI subscription in WorkBuddy. The Mac app connects four custom chat models and provides two connector tools for text and image generation. It includes its own runtime.

**[Download the Mac app and follow the illustrated setup guide](https://spicinutella.github.io/hku-models/)** · [GitHub release and checksum](https://github.com/spicinutella/hku-models/releases/tag/v1.1.0)

## Install and connect

1. On an Apple silicon Mac running macOS 14 or later, download the release ZIP, unzip it, and move **HKU Models.app** to **Applications**. Use this final location before configuring WorkBuddy. The release uses an ad-hoc signature and is not Apple-notarized. If macOS blocks the first launch, verify the ZIP against the release checksum and follow [Apple’s instructions](https://support.apple.com/en-hk/102445) if you trust the download.
2. Open HKU Models. Paste your own **primary or secondary subscription key** in the masked field and choose **Save Key**. You can obtain a key for an active Staff GenAI Services subscription from the [HKU developer portal](https://developer.hku.hk/). To replace your key later, choose **Subscription Key…** in the app.
3. Quit WorkBuddy. Once HKU Models shows **Adapter is ready**, choose **Configure WorkBuddy**. Reopen WorkBuddy, start a chat and select an **HKU** entry under **Custom models**. Send a short message to verify access. The ready indicator confirms the local adapter is listening. HKU checks the key and available credits on model requests.
4. For image generation, open **Experts · Skills · Connectors → Connectors → Custom connectors → hku-staff** in WorkBuddy and enable or trust the connector when prompted. Start a conversation with a host that supports tools and ask, for example, “Use hku-staff to generate an image of a lighthouse with gemini-nano-banana-2.1.” Images are saved in **Pictures/HKU Models**.

Closing the app window keeps the local chat server running. The Dock icon reopens its controls. Quit HKU Models to stop its server. If you move the app, open it from its new location and choose **Configure WorkBuddy** again.

## Models

| Model ID | Used for | Default reasoning |
| --- | --- | --- |
| `gpt-6.2-sol` | Chat | xhigh |
| `gpt-6.2-astra` | Chat | xhigh |
| `gemini-4-carbon` | Chat | high |
| `gemini-4-hydrogen` | Chat | xhigh |
| `gpt-image-2.5-sunburst` | Image generation | Image quality and size controls |
| `gemini-nano-banana-2.1` | Image generation | high |

Chat entries and connector tools accept text prompts. Availability and quota depend on your HKU subscription. Keep the local chat server running while using the four WorkBuddy custom models.

## Local settings and privacy

- The native app stores your HKU key in the macOS login keychain with synchronization disabled. Only the engine processing an HKU request needs that key. The app sends it to `https://api.hku.hk` in the request header.
- WorkBuddy authenticates to `http://127.0.0.1:18765/workbuddy/v1/chat/completions` with a separate random token. **Configure WorkBuddy** writes the four entries in `~/.workbuddy-ai/models.json` and the `hku-staff` entry in `~/.workbuddy-ai/mcp.json`. The connector uses the installed app path. Existing entries for other services are preserved.
- The download site is static and has no key form. Model requests go from the local adapter to HKU. Text and image prompts you send are processed by the university’s service under your subscription.
- To remove saved credentials, open **Keychain Access**, search for **HKU Models**, and delete the app’s subscription key and local WorkBuddy token. To remove the integration, remove the four HKU custom models and the `hku-staff` connector in WorkBuddy.
- If an older adapter already occupies port 18765, quit that copy and choose **Start Adapter**. If HKU reports an invalid key, check your subscription and use **Subscription Key…** to replace it.

## Connect another MCP client

Register **HKU Models** as a local stdio server with this command and argument. Adjust the path if you installed the app in your personal Applications folder.

```json
{
  "mcpServers": {
    "hku-staff": {
      "command": "/Applications/HKU Models.app/Contents/MacOS/HKUModels",
      "args": ["--mcp"]
    }
  }
}
```

Once the key is saved in the app, the client can launch this connector independently. `ask_hku(model, prompt, thinking_level?)` accepts a text prompt. `generate_hku_image(model, prompt)` returns a local image path. For Codex CLI, use:

```sh
codex mcp add hku-staff -- "/Applications/HKU Models.app/Contents/MacOS/HKUModels" --mcp
```

An independent community project. Service access and subscriptions are provided by HKU.

## Build from source

On an Apple silicon Mac with Xcode Command Line Tools installed, run the following from the repository root. The script downloads the pinned Python runtime and wheels, builds the engine in isolation, embeds dependency notices and verifies the signed app before placing it in the selected output folder.

```sh
./macos/build-app.sh ./dist
```
