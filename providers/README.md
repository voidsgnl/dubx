# Provider adapters

DUBX uses provider-neutral capability contracts. Hosted AI providers are configured independently and called only when the user requests the corresponding operation.

## Shared configuration

- `OPENAI_API_KEY` — API credential.
- `OPENAI_BASE_URL` — optional OpenAI-compatible API base URL.
- `DUBX_SPEECH_PROVIDER=openai-compatible` — hosted speech recognition.
- `DUBX_TRANSCRIPTION_MODEL` — speech model (default: `whisper-1`).
- `DUBX_TRANSLATION_PROVIDER=openai-compatible` — hosted translation.
- `DUBX_TRANSLATION_MODEL` — translation model (default: `gpt-4o-mini`).
- `DUBX_ADAPTATION_MODEL` — optional dialogue-adaptation model; defaults to the translation model.
- `DUBX_TTS_PROVIDER=openai-compatible` — hosted text-to-speech.
- `DUBX_TTS_MODEL` — speech-generation model (default: `tts-1`).
- `DUBX_TTS_VOICES` — comma-separated voice IDs exposed by the configured TTS provider.

The current hosted adapters use Python's standard library for HTTP requests; they do not add AI SDK dependencies or download model files. API requests require internet access and may incur provider charges. Credentials are read from environment configuration and are never returned by readiness endpoints.

## Capability status

| Capability | Current state |
|---|---|
| Speech transcription | OpenAI-compatible hosted API adapter |
| Translation | OpenAI-compatible hosted API adapter |
| Dialogue adaptation | OpenAI-compatible chat API adapter |
| Voice generation | OpenAI-compatible hosted TTS adapter |
| Speaker diarization | Remote provider integration pending; manual speaker assignment remains available |
| Lip synchronization | Remote provider integration pending |

## Adding another provider

1. Implement the capability protocol in its engine module.
2. Normalize the response into the shared core result models.
3. Add explicit provider configuration and validation.
4. Test success, malformed responses, missing credentials, timeouts and provider errors.
5. Document data transfer, supported languages, usage costs and configuration.

No local AI model runtime, model weights, voice packs or GPU stack is part of DUBX's installation.
