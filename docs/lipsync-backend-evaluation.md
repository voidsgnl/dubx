# Lip-sync backend evaluation

**Decision:** MuseTalk 1.5 is the first backend candidate for DUBX. This is an architecture decision, not a claim that the model has been integrated or tested in DUBX.

## Requirements

DUBX needs a segment-oriented backend that accepts a source video, a generated dialogue WAV, and a time window; produces a video segment; and reports explicit failures or skipped scenes. It must be replaceable, keep model dependencies out of the core API environment, and support a GPU worker where available.

Face detection and speaker-to-face association are separate concerns. A lip-sync model should not be assumed to identify which of several visible people is the current speaker. DUBX must pass a reviewed face track or an explicit selection decision into the provider.

## Candidates

| Candidate | Strengths | Constraints | Decision |
|---|---|---|---|
| MuseTalk 1.5 | Built specifically for audio-driven video dubbing; supports multilingual audio; official project reports 30+ FPS on an NVIDIA Tesla V100; has an inference script and an MIT-licensed code release. | CUDA/PyTorch and several model assets are required. The project notes identity-detail changes and frame jitter. It also says HDTF dataset rights should be clarified for commercial use, and third-party model assets have separate licenses. | **First integration candidate.** Isolate it in an optional GPU worker and verify all model/data terms before distribution. |
| LatentSync 1.6 | Audio-conditioned latent diffusion approach; temporal layer aims to improve consistency; official repository documents inference and sync-confidence evaluation. | Official inference minimum is 18 GB VRAM for 1.6 (8 GB for 1.5); therefore unsuitable for the current target hardware. | Keep as a quality-comparison candidate for higher-memory GPU deployments. |
| Original Wav2Lip | Established baseline and relatively simple inference workflow. | Official repository restricts the released implementation to personal/research/non-commercial use; commercial use requires a separate arrangement. | Do not make this the default DUBX backend. |

## Hardware fit

The current development laptop has Intel HD 620 integrated graphics and approximately 7 GiB usable system RAM. It does not provide an NVIDIA CUDA GPU. MuseTalk's published setup recommends Python 3.10 and CUDA 11.7, and its inference stack includes PyTorch, MMLab components, FFmpeg, and multiple model checkpoints. Its Gradio demo reports a tested minimum of an RTX 3050 Ti Laptop GPU with 4 GB VRAM and roughly five minutes to generate an eight-second clip in fp16. These figures are upstream-reported, not DUBX benchmarks.

Consequently:

- Do not install MuseTalk's full model stack into DUBX's base Python environment.
- Do not claim the current laptop can perform local GPU inference.
- Keep the API and CPU-only pipeline usable without lip-sync dependencies.
- Run inference in an optional, separately provisioned CUDA worker or supported remote GPU host.
- Treat CPU-only MuseTalk inference as unsupported until measured; do not promise it.

## Licensing and model assets

The MuseTalk project states that its code is MIT-licensed and that MuseTalk 1.5 weights are available for commercial inference, while separately advising users to clarify HDTF dataset-related commercialization questions. It also explicitly requires checking licenses for third-party components and checkpoints (including face parsing, S3FD, DWPose, and related assets).

Before bundling or redistributing a complete worker image, record the exact revision and license for every code dependency and checkpoint. Prefer downloading weights at worker provisioning time and do not commit model weights to this repository.

The original Wav2Lip repository says its released code is for personal, research, and non-commercial use. It is not a safe default for a product that may later be commercialized.

## Integration shape

The first adapter should be an isolated worker-side implementation of `LipSyncProvider`:

1. Receive an immutable source-video path, generated dialogue WAV, output path, and reviewed segment window/face-track choice.
2. Extract or prepare the exact source clip with FFmpeg without modifying the original asset.
3. Invoke a pinned MuseTalk 1.5 inference entry point in the worker environment.
4. Validate the generated video with FFprobe: file exists, video stream exists, duration is plausible, frame rate and dimensions are readable, and output is non-empty.
5. Verify audio behavior explicitly. The adapter must either preserve the supplied dubbed audio or return a video-only artifact with a documented muxing contract; never silently use the source dialogue audio.
6. Return a `synchronized` result only after validation. Return `skipped` with a reason for unsupported/ambiguous face selection; raise a provider error for infrastructure/model failures.
7. Store generated output as a new artifact. Never overwrite source video or existing voice revisions.

## Multi-face and speaker selection

MuseTalk's inference pipeline includes pose/face processing, but DUBX must not infer that this solves diarization-to-face association in arbitrary movie scenes. Initially require a reviewed face-track selection for ambiguous multi-person scenes. Off-screen speech, profile/occluded faces, scene cuts, and low-confidence tracking should be explicit skip/review states. Automatic speaker-face association can be added after a separate face-tracking evaluation.

## Acceptance tests for the first adapter

- Missing worker executable or model assets produces a clear unavailable-provider error.
- Invalid or out-of-range source segment windows are rejected before inference.
- Source video and input voice WAV remain byte-for-byte unchanged.
- Output is non-empty and contains a readable video stream.
- Output duration is within a defined tolerance of the requested clip window.
- Dubbed audio is present exactly once and is not replaced by source dialogue audio.
- A skipped face match contains a human-readable warning and no output path.
- Multi-face ambiguity is not silently resolved by choosing the first detected face.
- Provider metadata records backend name, model version/revision, and relevant configuration without exposing secrets.

## References

- MuseTalk repository and installation/inference documentation: https://github.com/TMElyralab/MuseTalk
- MuseTalk commercial-use FAQ and third-party notices: https://github.com/TMElyralab/MuseTalk#commercial-use-faq
- LatentSync repository and documented inference VRAM requirements: https://github.com/bytedance/LatentSync
- Original Wav2Lip repository and non-commercial restriction: https://github.com/Rudrabha/Wav2Lip

## Status

Evaluation complete; no DUBX runtime provider, face detector, GPU worker, API endpoint, or synchronized video output has been implemented. The next engineering task is the isolated worker contract and pinned MuseTalk adapter.
