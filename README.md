# HKU Models for Mac

**This is not an official HKU app, and the University does not endorse its use. Please use it at your own discretion. The creator of this software or skill should not be held responsible for any malicious or abusive use of the University’s resources.**

Use your HKU Staff GenAI subscription in **WorkBuddy** or **Codex**. The Mac app includes its own runtime. WorkBuddy can use HKU custom chat models directly. Codex connects to HKU Models as a local MCP (Model Context Protocol) server and can call `ask_hku` for text and `generate_hku_image` for images.

**[Set up WorkBuddy](#install-and-connect-workbuddy)** · **[Connect Codex via MCP](#connect-codex-via-mcp)**

**[Download the Mac app and follow the illustrated setup guide](https://spicinutella.github.io/hku-models/)** · [GitHub release and checksum](https://github.com/spicinutella/hku-models/releases/tag/v1.1.0)

## Apply for your own HKU API key

1. Sign in with your HKU Portal account and open the product for your role. The staff link opens **Staff GenAI Services**. HKU also offers **Student GenAI Services**. [Staff application](https://developer.hku.hk/product#product=azure-openai-service-api) · [Student application](https://developer.hku.hk/product#product=student-genai-services)
2. Enter a subscription name using the format below. Replace the example department, UID and project with your own. Use your HKU UID of up to eight characters. Use dots only between fields.

   | Account | Subscription name format | Example |
   | --- | --- | --- |
   | Staff | `<department>.staff-genai-services.<UID>.<project-name>` | `its.staff-genai-services.tmchan.campus-notes` |
   | Student | `student-genai-services.<UID>.<project-name>` | `student-genai-services.u1234567.study-planner` |

3. Read the **Terms of Use**. If you agree, select **I agree to the Terms of Use** and choose **Subscribe**. Check **Your subscriptions** for the request. Once its status is **Active**, open your [developer portal profile](https://developer.hku.hk/profile).
4. Find the subscription by the name you chose. Select **Show** next to **Primary key** or **Secondary key** and copy one key into your app’s masked key field. Keep the key out of coding chats and GitHub. Each person who uses the app can enter their own key.

HKU shares AI credits between its web app and API portal. Check the API catalogue for the models included with your subscription. The model table below describes the staff integration. [HKU service and quota information](https://its.hku.hk/services/ai-as-a-service/hku-genai/) · [API catalogue](https://developer.hku.hk/apis)

## Build your own app with Codex

The **Build an HKU GenAI App** skill creates editable SwiftUI source and a double-clickable Mac app with your chosen name, bundle identifier and Keychain entry. The starter sends text prompts directly to GPT-6.2 Sol through HKU. It can be built before you have a key, and it runs independently of HKU Models and WorkBuddy. Building requires macOS 14 or later, Python 3 and Xcode Command Line Tools. [Browse the skill and starter source](skills/build-hku-genai-app/)

1. Ask Codex to install the skill using this prompt.

   ```text
   $skill-installer install https://github.com/spicinutella/hku-models/tree/main/skills/build-hku-genai-app
   ```

2. Open your project in Codex and describe the app you want. Here is a sample request.

   ```text
   Use $build-hku-genai-app to build Campus Notes. Let me paste meeting notes and turn them into action items. Give it its own app identity and store my HKU key in macOS Keychain.
   ```

3. Open the generated app, save your key in its subscription field, and try a short prompt. For additional models, images or an optional WorkBuddy connector, ask Codex to extend your project using the skill’s HKU integration references.

## Install and connect WorkBuddy

1. On an Apple silicon Mac running macOS 14 or later, download the release ZIP, unzip it, and move **HKU Models.app** to **Applications**. Use this final location before configuring WorkBuddy. The release uses an ad-hoc signature and is not Apple-notarized. If macOS blocks the first launch, verify the ZIP against the release checksum and follow [Apple’s instructions](https://support.apple.com/en-hk/102445) if you trust the download.
2. Open HKU Models. Paste your own **primary or secondary subscription key** in the masked field and choose **Save Key**. To replace it later, choose **Subscription Key…** in the app.
3. Quit WorkBuddy. Once HKU Models shows **Adapter is ready**, choose **Configure WorkBuddy**. Reopen WorkBuddy, start a chat and select an **HKU** entry under **Custom models**. Send a short message to verify access. The ready indicator confirms the local adapter is listening. HKU checks the key and available credits on model requests.
4. For image generation, open **Experts · Skills · Connectors → Connectors → Custom connectors → hku-staff** in WorkBuddy and enable or trust the connector when prompted. Start a conversation with a host that supports tools and ask, for example, “Use hku-staff to generate an image of a lighthouse with gemini-nano-banana-2.1.” Images are saved in **Pictures/HKU Models**.

Closing the app window keeps the local chat server running. The Dock icon reopens its controls. Quit HKU Models to stop its server. If you move the app, open it from its new location and choose **Configure WorkBuddy** again.

## Models

Gemini 4 Neon is available in builds from the current source. The v1.1.0 Mac download includes the other four chat models.

| Model ID | Used for | Default reasoning |
| --- | --- | --- |
| `gpt-6.2-sol` | Chat | xhigh |
| `gpt-6.2-astra` | Chat | xhigh |
| `gemini-4-carbon` | Chat | high |
| `gemini-4-hydrogen` | Chat | xhigh |
| `gemini-4-neon` | Chat | high |
| `gpt-image-2.5-sunburst` | Image generation | Image quality and size controls |
| `gemini-nano-banana-2.1` | Image generation | high |

Chat entries and connector tools accept text prompts. Availability and quota depend on your HKU subscription. Keep the local chat server running while using the WorkBuddy custom models.

## Local settings and privacy

- The native app stores your HKU key in the macOS login keychain with synchronization disabled. Only the engine processing an HKU request needs that key. The app sends it to `https://api.hku.hk` in the request header.
- WorkBuddy authenticates to `http://127.0.0.1:18765/workbuddy/v1/chat/completions` with a separate random token. **Configure WorkBuddy** writes the model entries in `~/.workbuddy-ai/models.json` and the `hku-staff` entry in `~/.workbuddy-ai/mcp.json`. The connector uses the installed app path. Existing entries for other services are preserved.
- The download site is static and has no key form. Model requests go from the local adapter to HKU. Text and image prompts you send are processed by the university’s service under your subscription.
- To remove saved credentials, open **Keychain Access**, search for **HKU Models**, and delete the app’s subscription key and local WorkBuddy token. To remove the integration, remove the HKU custom models and the `hku-staff` connector in WorkBuddy.
- If an older adapter already occupies port 18765, quit that copy and choose **Start Adapter**. If HKU reports an invalid key, check your subscription and use **Subscription Key…** to replace it.

## Connect Codex via MCP

Install **HKU Models.app** in **Applications**, open it, and save your HKU subscription key. You do not need to install or configure WorkBuddy to use the MCP server. In your terminal, run:

```sh
codex mcp add hku-staff -- "/Applications/HKU Models.app/Contents/MacOS/HKUModels" --mcp
```

Adjust the path if you installed the app elsewhere. Start a new Codex session and ask it to use `ask_hku` for a text prompt or `generate_hku_image` for an image. Codex launches the server when it needs it. The HKU models are available as MCP tools, not as entries in Codex’s model picker.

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

Once the key is saved in the app, the client can launch this connector independently. `ask_hku(model, prompt, thinking_level?)` accepts a text prompt. `generate_hku_image(model, prompt)` returns a local image path.

An independent community project. Service access and subscriptions are provided by HKU.

## Build from source

On an Apple silicon Mac with Xcode Command Line Tools installed, run the following from the repository root. The script downloads the pinned Python runtime and wheels, builds the engine in isolation, embeds dependency notices and verifies the signed app before placing it in the selected output folder.

```sh
./macos/build-app.sh ./dist
```
