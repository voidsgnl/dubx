# DUBX MuseTalk reviewed-face preprocessing adapter

## Purpose

engines/lipsync/musetalk_preprocessing.py is the DUBX-owned adapter boundary
between MMPose inference and MuseTalk face crop/mask/blend preprocessing. It
replaces the upstream assumption that the first pose (keypoints[0]) is the
intended face.

## Per-frame integration contract

For each decoded source frame:

1. Run MMPose inference_topdown as in the pinned MuseTalk preprocessing.
2. Read the complete per-person results.pred_instances.keypoints collection.
3. Obtain the reviewed YuNet TrackedFaceDetection for this exact frame from
   the already-selected run-local face track.
4. Call prepare_reviewed_musetalk_frame(tracked_face, pose_keypoints,
   frame_size=(width, height)).
5. Use the returned pose_index, face_landmarks, and crop_box for all
   face-specific crop, mask, and blending operations for this frame. Do not
   independently select keypoints[0].

The helper uses the pinned upstream COCO-WholeBody face slice 23:91 and
MuseTalk's 68-point upper-bound crop convention (landmark 29 and the
bottom-most landmark). If that derived crop is degenerate, it falls back only
to the same selected YuNet detection box; it never switches to another person.
If no unique pose association exists, preparation raises an explicit error.

## Important boundary

This adapter prepares the selected face landmarks and crop geometry. It does
not itself run MMPose, create face masks, crop image arrays, blend generated
mouth patches, or execute MuseTalk inference. The maintained worker must pass
these outputs through every downstream face-specific operation. In particular,
it must not call upstream get_landmark_and_bbox unchanged after this step,
because that function repeats the first-pose selection.

## Verification

Unit tests use synthetic MMPose keypoint arrays. They verify that a non-first
pose can be selected, the crop comes from that pose, the upper-bound shift is
applied, and missing matches fail closed. No model weights, CUDA, or real
footage are loaded by these tests.
