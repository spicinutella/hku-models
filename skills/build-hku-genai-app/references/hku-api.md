# HKU GenAI access and request formats

## Obtain a key

1. Sign in with your own HKU Portal account and select the product for your role. [Staff GenAI Services](https://developer.hku.hk/product#product=azure-openai-service-api) · [Student GenAI Services](https://developer.hku.hk/product#product=student-genai-services)
2. For staff, enter `<department>.staff-genai-services.<UID>.<project-name>`. Students use `student-genai-services.<UID>.<project-name>`. Use your own HKU UID of up to eight characters and a project label. Keep dots out of the individual fields.
3. Read the terms. If you agree, tick **I agree to the Terms of Use** and choose **Subscribe**. When your subscription is **Active**, open **Profile**, find the entry and select **Show** next to either the primary or secondary key. [HKU developer profile](https://developer.hku.hk/profile)
4. Enter the key in your app’s masked field. Each person's requests use the credits available on their subscription. Verify the product includes the desired model. [HKU ITS service and quotas](https://its.hku.hk/services/ai-as-a-service/hku-genai/)

## Send a request

Use the operations published for the signed-in account. The following examples reflect the staff gateway used by the reference project. Send `Content-Type: application/json` and the subscription key in the `api-key` header to `https://api.hku.hk`. Set a request timeout and disable credential-bearing redirects. Keep keys out of URLs, logs, user-visible provider errors, static assets and source control. [HKU API catalogue](https://developer.hku.hk/apis)

| Feature | HKU request | Response or option |
| --- | --- | --- |
| GPT text | `POST /openai/deployments/{deployment}/chat/completions?api-version=2025-04-01-preview` with `messages` | Read `choices[0].message.content`. Sol and Astra have accepted `reasoning_effort: "xhigh"`. |
| Gemini text | `POST /vertexai-gemini/{model}:generateContent` with `contents[].parts[].text` | Read candidate text parts, excluding parts marked as thoughts. Native `generationConfig.thinkingConfig.thinkingLevel` accepted `HIGH` for Carbon and `XHIGH` for Hydrogen. |
| Gemini streaming text | `POST /vertexai-gemini/{model}:streamGenerateContent?alt=sse` with the native request body | Parse SSE data incrementally. Surface provider errors and incomplete streams. |
| GPT Image Sunburst | `POST /openai/gpt-image-2.5-sunburst/images/generations?api-version=2025-04-01-preview` with a prompt, size and quality | Decode the returned `data[0].b64_json`. |
| Gemini Nano Banana | `POST /vertexai-gemini/gemini-nano-banana-2.1:generateContent` with a prompt and image output in `generationConfig.responseModalities` | Decode an image from the candidate’s `inlineData.data`. |

To support a PDF or image, check that model's specific operation, input limits and consent flow. Gemini 4 Carbon accepted a small inline PDF and PNG in the same request: supply separate `parts` with `inlineData.mimeType` and base64 `inlineData.data`, plus a text instruction. GPT-6.2 Sol accepted a PNG in a chat `image_url` part using a data URL. Treat separate file storage, reference-image editing, Word and Excel as distinct features requiring their own verification.

For a smoke test, use synthetic input and check the answer contains a marker present only in the input. On HTTP 401 or 403, check the key, subscription state and permitted product. On 429, inspect the quota or rate limit and respect any retry delay. [HKU model and quota information](https://its.hku.hk/services/ai-as-a-service/hku-genai/)
