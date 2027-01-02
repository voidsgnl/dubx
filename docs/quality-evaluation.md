# DUBX quality evaluation

The quality evaluator creates repeatable, offline reports without downloading models or sending media to a service.

## Run

Create a JSON manifest and run:

```bash
uv run python -m tools.quality_eval samples/evaluation.json --output evaluation-report.json
```

Paths in `audio_wav` are resolved relative to the manifest file. The optional WAV analysis currently accepts 16-bit PCM WAV files.

## Manifest shape

Use manifest-level metadata for the overall evaluation run and case-level metadata for the exact provider/configuration used to produce each case. Metadata is copied into the report so provider comparisons remain traceable.

```json
{
  "metadata": {
    "evaluation_date": "2027-01-02",
    "reviewer": "reviewer-01",
    "notes": "Same source scenes across all provider runs"
  },
  "cases": [
    {
      "case_id": "scene-01-provider-a",
      "metadata": {
        "speech_provider": "openai-compatible",
        "speech_model": "whisper-1",
        "translation_provider": "openai-compatible",
        "translation_model": "gpt-4o-mini",
        "tts_provider": "openai-compatible",
        "tts_model": "tts-1",
        "language_pair": "en-ny",
        "configuration": "baseline-a"
      },
      "transcription": {
        "reference": "The human-verified source-language dialogue.",
        "hypothesis": "The transcription produced by DUBX."
      },
      "translation": {
        "reference": "A human-approved target-language translation.",
        "hypothesis": "The translation produced by DUBX."
      },
      "timing": {
        "reference_segments": [{"start": 0.4, "end": 1.8}],
        "hypothesis_segments": [{"start": 0.5, "end": 1.9}]
      },
      "audio_wav": "scene-01-dub.wav",
      "human_ratings": {
        "translation_accuracy": 4,
        "translation_naturalness": 4,
        "voice_naturalness": 3,
        "speaker_consistency": 5,
        "sync_quality": 4
      }
    }
  ]
}
```

Metadata objects are optional. Use only non-secret identifiers and configuration labels; never put API keys, access tokens, private media paths, or personal information in a report intended for sharing.

## Metrics and interpretation

- **WER/CER:** reference-based transcription error rates. Translation text similarity is also reported, but is not a semantic translation-quality score.
- **Timing boundary MAE:** mean absolute start/end timestamp error for ordered, corresponding segments. The report flags unmatched segment counts.
- **WAV health:** duration, sample rate, channels, RMS, silence ratio and clipped-sample ratio. These detect technical issues, not whether a voice sounds natural.
- **Human ratings:** optional 1–5 reviewer scores. Suggested dimensions are translation accuracy/naturalness, voice naturalness, speaker consistency and sync quality. Reviewers must supply these; the tool never invents them.

Use media that you have the rights to evaluate. Keep private source media and evaluation manifests outside the public repository. Do not commit provider keys, private audio, transcripts containing personal information, or generated media.

## Evaluation protocol

Use the same short scenes for each provider and configuration. Include clean dialogue, overlapping speakers, background music/noise, accents, fast speech, and emotional delivery. Record provider/model, language pair, date, and configuration in the manifest metadata. Have a fluent reviewer verify the reference transcript and translation. Compare WER, timing and WAV metrics alongside human ratings; do not select a provider from a single automated score.
