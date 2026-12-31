# DUBX lip-sync worker protocol

DUBX keeps MuseTalk and its CUDA/PyTorch stack outside the API environment. The
host-side `MuseTalkWorkerProvider` launches a trusted, separately provisioned
worker executable. The executable may run on a GPU machine or be a thin client
for a remote GPU service.

## Host configuration

Set the worker command as a JSON array so arguments are passed directly without
a shell:

```bash
export DUBX_LIPSYNC_WORKER_COMMAND='["/opt/dubx-musetalk-worker/.venv/bin/python", "-m", "dubx_musetalk_worker"]'
export DUBX_LIPSYNC_TIMEOUT_SECONDS=1800
export DUBX_FFPROBE_EXECUTABLE=ffprobe
```

The command is trusted server-side configuration. Never accept it from an API
request or an imported project. The worker inherits the host process environment
so deployments can provide model/cache configuration and GPU runtime variables.
Keep credentials out of logs and worker responses.

## Request

The host writes one JSON object to worker stdin:

```json
{
  "protocol_version": 1,
  "provider": "musetalk-1.5-worker",
  "model_version": "1.5",
  "source_video": "/absolute/path/source.mp4",
  "dialogue_audio": "/absolute/path/dialogue.wav",
  "output_video": "/absolute/path/new-segment.mp4",
  "segment": {
    "source_segment_index": 12,
    "start": 31.2,
    "end": 34.8,
    "speaker_id": "speaker_02",
    "face_track_id": "face_track_04"
  }
}
```

Paths are absolute. The source video and generated dialogue audio are read-only.
The output path is new and must not already exist. The worker is responsible for preparing the requested time window, running the pinned MuseTalk 1.5 inference entry point, selecting only the reviewed face track when supplied, and muxing the supplied dubbed dialogue audio into the result. It must not substitute the original source dialogue. The upstream normal inference script does not currently accept DUBX face-track IDs; a maintained adapter/patch must implement this contract before the worker may report synchronization. Until deterministic association exists, ambiguous multi-face scenes must be returned as skipped.

## Response

Write exactly one JSON object to stdout and send progress/diagnostics to stderr.
A successful response:

```json
{
  "status": "synchronized",
  "confidence": 0.94,
  "face_track_id": "face_track_04",
  "warnings": []
}
```

An intentionally skipped segment:

```json
{
  "status": "skipped",
  "warnings": ["No unambiguous visible face was available for this dialogue."]
}
```

The worker exits with status zero only when it has returned a valid response.
Infrastructure, model, or processing failures must exit non-zero and write a
useful diagnostic to stderr. Do not print banners or progress bars to stdout.

## Host validation

Before launch, DUBX verifies that both inputs exist, that FFprobe can read the
expected source stream types, that the segment fits inside the source video,
and that the output path is fresh and does not alias either input. It invokes
the worker without a shell and applies a configurable timeout.

After a synchronized response, DUBX requires a non-empty output containing
exactly one video stream and one dubbed audio stream. Its duration must be
within the larger of one second or 15 percent of the requested segment length.
A skipped response must include at least one warning and must not leave output
behind. Invalid responses and failed runs are rejected; partial output created
by the worker is removed.

## Scope and current limitations

This is a versioned process boundary and host-side adapter, not the MuseTalk
worker implementation itself. The initial upstream source is pinned to
`TMElyralab/MuseTalk@69963839c0cdb66f63a6530c98a329dc3015138b`; see
`docs/musetalk-integration-assessment.md` for the source-level compatibility
review and required adapter changes. The worker must still be built against a pinned
upstream revision, with model files provisioned separately and their licenses
recorded. Face detection/tracking and automatic speaker-to-face association
are not implemented by this host adapter. The current Intel HD 620 development
machine is not a supported CUDA inference host.
