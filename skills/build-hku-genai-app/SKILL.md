---
name: build-hku-genai-app
description: Build an independent app that calls HKU GenAI with each user’s own subscription key. Includes an offline SwiftUI Mac starter and HKU-specific guidance for GPT, Gemini, images, and optional WorkBuddy integration.
---

# Build an app with HKU GenAI

Deliver the user's own source project, runnable build, and a short first-run guide. Match their use case, platform, and existing code. The included starter is a standalone native Mac client. Its requests go directly to HKU, so the recipient can use it without HKU Models or WorkBuddy.

## Start a native Mac project

Use the app name and bundle identifier supplied by the user. For a local prototype with no identifier supplied, choose a unique development identifier and disclose it. Use an identifier the developer controls for distribution. Generate into a new folder. Run this from the installed skill directory, substituting the intended destination:

```sh
python3 scripts/create_app.py --name "Campus Notes" --bundle-id org.example.campusnotes --output "/path/to/Campus Notes"
cd "/path/to/Campus Notes"
./build.sh
```

Open `build/Campus Notes.app` in Finder. Python 3 generates the sources. The build uses the Swift compiler from Xcode Command Line Tools. The recipient runs the built app without Python. The example implements one GPT text request and local Keychain storage. Adapt the screen, instructions, input and output to the user's actual workflow before delivering it. Keep the endpoint logic separate from app-specific prompts.

For an existing app or a different platform, implement the HKU request in that project. Use the operating system's credential store for a native client. For a shared web app, keep provider credentials in the backend and isolate each user's session. Never ask a user to paste a subscription key into a coding chat, issue, build command, or public website.

## Connect the right operation

Read [HKU access and request formats](references/hku-api.md) when guiding a user through obtaining a key or implementing a model route. The starter targets GPT text. Gemini reasoning, image inputs and image generation use different request shapes. Add the modalities the user actually requests and verify their subscription exposes those operations.

For a tool-capable host or an OpenAI-compatible client, read [WorkBuddy and MCP integration](references/workbuddy.md). A direct app does not need a local server.

## Verify and hand over

- Build from the generated project with no live key. Check the app's name and bundle identifier, the masked first-run field, and what happens when the key is missing or the request fails.
- Test response parsing using fixtures. For a live check, the user enters their key in the app. Send a short synthetic request only when authorized to consume their HKU credits. Report precisely which model and operation were verified.
- Give the user the source location, built app, supported platform and steps for entering or replacing their key. Keep public packaging, signing, publication and any changes to personal WorkBuddy settings within the user's requested scope.
