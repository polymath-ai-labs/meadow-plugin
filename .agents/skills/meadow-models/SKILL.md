---
name: meadow-models
description: >-
  Route BYOK model calls through Meadow across OpenAI, Anthropic, Gemini, and
  other model providers with provider ordering, fallbacks, zero data retention
  (ZDR), and spend tracking. Use whenever wiring an SDK or calling models via
  Meadow.
---

# Meadow Models

Meadow relays model calls using your own stored provider keys. Keep the official OpenAI, Anthropic, or Google GenAI SDK and change only the base URL and API key. There is no model-calling MCP tool because your coding agent already has a model.

## 1. Discover Available Models First

Model IDs belong to Meadow's catalog for your key's stored provider keys. Check what is reachable before guessing an ID from provider docs:

- **MCP:** `list_models`, `get_model`, `get_pricing`
- **CLI:** `meadow models list`, `meadow models get`, `meadow models call`, `meadow pricing`
- **HTTP:** `GET $MEADOW_BASE_URL/v1/models`

## 2. Official SDK Base URLs

Always pass `MEADOW_API_KEY` from the environment (never a raw provider key):

| Format | Endpoint | Auth header | SDK base URL |
| --- | --- | --- | --- |
| OpenAI Chat Completions | `POST /v1/chat/completions` | `Authorization: Bearer $MEADOW_API_KEY` | `$MEADOW_BASE_URL/v1` |
| OpenAI Responses | `POST /v1/responses` | `Authorization: Bearer $MEADOW_API_KEY` | `$MEADOW_BASE_URL/v1` |
| Anthropic Messages | `POST /v1/messages` | `x-api-key: $MEADOW_API_KEY` | `$MEADOW_BASE_URL` (no `/v1`) |
| Google Gemini | `POST /v1beta/models/{model}:generateContent` | `x-goog-api-key: $MEADOW_API_KEY` | `$MEADOW_BASE_URL` (`api_version="v1beta"`) |

Quick smoke test with the CLI:

```bash
meadow models call --model gpt-4o-mini --max-tokens 32 "Say hello in five words."
```

## 3. Provider Routing and Fallbacks

Pass a `provider` object in the JSON body (in Python OpenAI SDK, use `extra_body={"provider": ...}`):

- `order`: try listed providers first (for example `["anthropic", "bedrock", "vertex"]`).
- `only` / `ignore`: allowlist or exclude specific providers.
- `allow_fallbacks: false`: stop after the first eligible provider.
- `sort: "price"`: try lowest list price first (ignored when `order` is set).
- `max_price: {"prompt": 1.0, "completion": 5.0}`: reject providers above US dollars per million tokens (`404 no_provider_under_max_price`).
- **Model prefix pinning:** prefix the model ID (for example `google/gemini-3.1-flash-lite-preview` or `vertex/claude-haiku-5-5`) to target one provider directly.
- **Named keys:** target a specific stored key with `provider:key_name` (for example `anthropic:batch`).
- **Model fallbacks:** pass a `models` array of backup model IDs when the primary model fails across its providers.

Inspect routing outcomes via response headers: `x-request-id`, `x-meadow-provider`, `x-meadow-model`, `x-meadow-attempts`, `x-meadow-route`, `x-meadow-dropped-params`, and `x-meadow-translated-params`.

## 4. Zero Data Retention (ZDR)

Request ZDR per call with `"provider": {"zdr": true}` on `/v1/chat/completions`, `/v1/messages`, or `/v1/responses`, or enforce it on a key or project.

- Meadow routes ZDR calls only to ZDR-eligible provider keys (`provider_default`, `attested`, or `verified`), writes `store: false` and provider ZDR headers automatically, and returns `x-meadow-zdr: on` and `x-meadow-zdr-basis`.
- Unsupported features (`store: true`, `previous_response_id`, `conversation`, file uploads, batches) fail closed with `400 zdr_feature_refused` or `422 zdr_*_refused`.
- If no provider key meets ZDR, Meadow fails closed with `422 no_provider_meets_zdr`.

## 5. Budgets, Holds, and Usage Telemetry

- On keys with dollar or token limits, or under a hard budget, always set an output token cap (`max_tokens`, `max_completion_tokens`, `max_output_tokens`, or `generationConfig.maxOutputTokens`) so spend holds stay small.
- Inspect model usage and cost with MCP `get_usage`, `list_usage_requests`, `get_generation`, and `get_retention`, or CLI `meadow usage`, `meadow usage requests`, `meadow usage generation`, and `meadow usage retention`.
- Never retry a `402 budget_exceeded` or `402` spend limit error, and never resend a started model stream on 5xx or timeout.
