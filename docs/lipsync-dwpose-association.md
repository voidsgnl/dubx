# DWPose landmark association

## Purpose

engines/lipsync/landmarks.py associates a reviewed YuNet face detection with
the matching person's face landmarks from the pinned MuseTalk DWPose
preprocessing path. It is independent of NumPy, OpenCV, MMPose, PyTorch, and
CUDA so its matching policy can be tested on CPU.

## Pinned upstream contract

At MuseTalk revision
TMElyralab/MuseTalk@69963839c0cdb66f63a6530c98a329dc3015138b,
musetalk/utils/preprocessing.py calls MMPose inference_topdown, merges the
samples, reads results.pred_instances.keypoints, and slices
keypoints[0][23:91]. The slice is the 68-point face landmark collection in
the COCO-WholeBody keypoint layout. The upstream code chooses person zero,
irrespective of the face detection selected by DUBX.

DUBX instead passes the per-person keypoint collection to
associate_face_track_to_pose. The helper derives a face box from visible
landmarks 23:91 and compares it with the selected YuNet box using IoU and
normalized center distance. It returns the exact pose index and the selected
68 landmarks only when one candidate is clearly better than the others.

## Failure behavior

- Unassigned or ambiguous YuNet detections are rejected.
- Pose candidates with too few visible face points are ignored.
- No geometric match is an explicit association error.
- Near-equal candidate scores are rejected as ambiguous.
- Coordinates must share the same source-frame pixel space.
- The returned track ID and frame index are preserved for downstream review.

This is geometric association, not face recognition or speaker identification.
The worker must call it for each selected frame and pass only the returned
landmarks into the maintained MuseTalk preprocessing adapter. It must not
fall back to keypoints[0] when association fails.

## Verification boundary

Unit tests use synthetic per-person keypoint arrays and do not load MMPose or
model weights. Real-video evaluation is still required for profile views,
occlusion, multiple nearby people, scene cuts, and DWPose confidence behavior.
The association thresholds must be calibrated against representative footage
before automatic synchronization is enabled.
