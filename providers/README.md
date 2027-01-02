# Provider adapters

DUBX uses provider-neutral contracts in `engines/*/provider.py`. Pipeline services resolve an adapter at runtime; provider selection is configuration, not a pipeline rewrite.

## Speech transcription

- `faster-whisper` (default): optional local CPU/int8 transcription. Install with `uv sync --extra speech`; model weights are fetched only when transcription is requested.
- `openai-compatible`: optional hosted transcription. Set `DUBX_SPEECH_PROVIDER=openai-compatible`, `OPENAI_API_KEY`, and optionally `OPENAI_BASE_URL` and `DUBX_TRANSCRIPTION_MODEL`. The default model is `whisper-1`.

The hosted adapter requests timestamped segments and normalizes them into the shared transcript model. It currently enforces a 25 MiB upload ceiling; longer WAV files may need to be compressed or split before using this hosted path. Hosted requests send audio to the configured service and incur provider charges.

## Translation

- `argos` (default): optional offline Argos Translate packages. Install with `uv sync --extra translation` and install the required language pair packages.
- `openai-compatible`: optional hosted translation through a Chat Completions-compatible endpoint. Configure `DUBX_TRANSLATION_PROVIDER=openai-compatible`, `OPENAI_API_KEY`, and optionally `OPENAI_BASE_URL` and `DUBX_TRANSLATION_MODEL`. The default base URL is `https://api.openai.com/v1`; the default model is `gpt-4o-mini`.

The hosted adapter uses the standard library only. It sends dialogue text to the configured endpoint and asks for a JSON translation response. API credentials are read from the process environment and are never returned by the API. Hosted requests incur provider charges and require an internet connection. No API key is required for the default offline path.

## Text-to-speech

- `piper` (default): optional local Piper CLI and installed `.onnx` voice models. Set `DUBX_TTS_PROVIDER=piper` and `DUBX_PIPER_VOICES` if using a non-default model directory. No model is downloaded by DUBX.
- `openai-compatible`: optional hosted WAV synthesis. Set `DUBX_TTS_PROVIDER=openai-compatible`, `OPENAI_API_KEY`, and optionally `OPENAI_BASE_URL` and `DUBX_TTS_MODEL` (default `tts-1`). The endpoint is `/audio/speech`; `DUBX_TTS_VOICES` can override the comma-separated voice catalog shown by the API.

Hosted synthesis sends translated dialogue text to the configured provider and incurs provider charges. Requests are made per dialogue segment; no audio or voice model is downloaded into the application. Credentials are read from the process environment and are never returned by the API. The hosted adapter requests WAV output so the existing mixing and timing pipeline remains provider-neutral. The standard Piper path remains the default and requires no API key.

## Adding another provider

1. Implement the relevant protocol in the corresponding engine provider module.
2. Normalize the provider's output into the shared `core` result models.
3. Add explicit configuration-based selection in the engine service.
4. Add tests for success, invalid responses, missing credentials, timeouts, and provider errors.
5. Document its dependencies, configuration, supported languages, and cost/network requirements.

Provider-specific SDKs and model assets must remain optional. The core installation must not download AI model weights.


## Provider readiness

The Studio reads `GET /api/v1/providers/readiness` to report selected adapters, optional local dependencies, installed Argos language routes, and configured voice IDs. Hosted providers are marked configured when `OPENAI_API_KEY` is present; this is a configuration check, not a live connectivity test. The endpoint never returns credentials and does not send dialogue to providers or make paid requests. Hosted language support remains provider-dependent and is not inferred from the starter language catalog.
