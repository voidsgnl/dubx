# DUBX face tracking and reviewed selection

## Purpose

`engines/lipsync/tracking.py` provides a detector-independent tracking layer.
It consumes per-frame face bounding boxes and assigns deterministic IDs within
one tracking run. It does not load MuseTalk, PyTorch, CUDA, or a face detector.
A GPU worker supplies detections from its chosen detector.

## Tracking policy

- Associate detections only across adjacent frames (with a configurable small
  frame gap) using bounding-box IoU and normalized center distance.
- Resolve candidate matches globally in descending score order so one previous
  track cannot be assigned to two detections in the same frame.
- If a detection is similarly compatible with two existing tracks, leave it
  unassigned and mark the frame ambiguous.
- IDs are ordered by first appearance and are stable only within one tracking
  run. They are not persistent identities across separate analyses.
- A reviewed selection must exist, cover the requested frame range to the
  configured minimum, and have no ambiguous frame in that range. Otherwise
  selection raises `FaceTrackSelectionError`.

The tracker does not infer a speaker from appearance, voice, screen position,
or diarization. Speaker-to-face association remains a separate review step.

## MuseTalk integration boundary

The pinned upstream preprocessing routine currently chooses
`keypoints[0]` for face landmarks and does not accept a caller-selected face
track. The DUBX worker must therefore obtain per-frame detections, run this
tracker, resolve the reviewed `face_track_id`, and feed only those selected
frame boxes/landmarks into a maintained MuseTalk preprocessing adapter. It
must not call upstream `get_landmark_and_bbox` unchanged and then claim that
the reviewed ID was honored.

This module is a tested tracking/selection primitive, not a complete face
detector or a GPU inference worker. Until the detector adapter and maintained
MuseTalk preprocessing patch are integrated and validated together, the
worker must not return `synchronized`.
