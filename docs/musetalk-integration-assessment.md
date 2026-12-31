# MuseTalk 1.5 integration assessment

## Pinned upstream source

- Repository: `TMElyralab/MuseTalk`
- Revision: `69963839c0cdb66f63a6530c98a329dc3015138b`
- Selected path: normal inference, `scripts.inference`, version argument `v15`
- Upstream entry point: `python -m scripts.inference`
- Upstream configuration: YAML mapping with `video_path` and `audio_path`
- Model arguments: `--unet_model_path`, `--unet_config`, `--version v15`
- Required model assets are provisioned separately; no model weights are vendored in DUBX.

The source pin is a reproducible code reference, not a claim that model weights or all third-party assets are licensed for every deployment. Review the pinned upstream `LICENSE` and `NOTICE` files and the licenses of downloaded checkpoints before redistributing a worker or offering a commercial service. In particular, upstream NOTICE calls out HDTF dataset commercialization questions.

## What the upstream path actually does

The normal inference script loads MuseTalk models, reads the YAML task list, extracts video frames, derives audio features, performs face/pose preprocessing, generates frames, reconstructs the video, and muxes the supplied audio into the output.

MuseTalk's preprocessing initializes DWPose and face-alignment models. In `get_landmark_and_bbox`, the current implementation reads the first pose keypoint set (`keypoints[0]`) and combines it with detected face boxes. It does not expose a stable face-track identifier or a caller-selected face index through the normal inference YAML/CLI interface.

This matters for DUBX: diarization tells us who speaks and when; it does not establish which visible person is that speaker. Passing a DUBX `face_track_id` through the worker protocol does not make upstream MuseTalk honor it.

The upstream normal inference script also constructs some FFmpeg commands as shell strings and calls `os.system`. Its per-task exception handler prints errors but does not reliably propagate them as a non-zero process exit. Those behaviors conflict with DUBX's worker requirements (argument-safe process invocation and trustworthy success/failure signaling).

## Required DUBX integration work

Before enabling this worker in production:

1. Maintain a DUBX adapter/fork or a small upstream patch pinned to this exact revision.
2. Replace shell-string FFmpeg calls with `subprocess.run([...], check=True)` and validate every expected intermediate/output file.
3. Refactor face preprocessing to return per-frame detections/landmarks with stable track identity, not just the first pose keypoint set.
4. Accept an explicit reviewed face-track selection from the DUBX request and apply only that track across the segment.
5. Until multi-face tracking and speaker association are implemented and evaluated, return an explicit `skipped` result for ambiguous multi-face scenes. Never guess which actor is speaking.
6. Make the worker write exactly one JSON response to stdout, diagnostics to stderr, and exit non-zero on model, inference, or mux failures.
7. Verify the final segment has the supplied dubbed audio, expected frame rate/dimensions, and a duration aligned with the requested dialogue window.
8. Run integration tests on a supported NVIDIA CUDA host with licensed model assets and representative single-face, no-face, multi-face, profile, and scene-cut footage.

## Worker environment separation

Keep the MuseTalk Python/CUDA environment separate from the DUBX API environment. The upstream README recommends Python 3.10+ and CUDA 11.7; its dependency set includes PyTorch, Diffusers, Transformers, OpenCV, and MMLab components (MMEngine, MMCV, MMDetection, MMPose). DUBX's core project should not inherit these heavy dependencies.

The worker may be installed on a separate GPU host and invoked through the existing versioned JSON-over-stdin protocol. The current Intel HD 620 development laptop is not a CUDA inference target.

## Verified versus outstanding

Verified by source inspection at the pinned revision:
- The normal inference module and supported version flag.
- YAML input shape and model-path arguments.
- Internal face/pose preprocessing and audio-driven frame generation.
- The first-pose-keypoint behavior and internal shell-based FFmpeg invocations.
- The upstream license and NOTICE caveat.

Not verified:
- Running MuseTalk inference.
- Model/checkpoint compatibility or availability.
- GPU memory/runtime on a target deployment.
- DUBX face tracking, speaker-to-face association, or synchronized output quality.
