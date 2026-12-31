"""DUBX-owned MuseTalk preprocessing adapter for reviewed face selection.

Call this immediately after MMPose inference for each source frame. It returns
the reviewed person's face landmarks and crop box for MuseTalk preprocessing.
"""
from __future__ import annotations

from dataclasses import dataclass
from math import floor, isfinite

from engines.lipsync.landmarks import FaceLandmarkMatch, associate_face_track_to_pose
from engines.lipsync.tracking import TrackedFaceDetection


class MuseTalkFacePreparationError(ValueError):
    """Raised when reviewed-face preprocessing cannot produce a safe crop."""


@dataclass(frozen=True, slots=True)
class ReviewedMuseTalkFrame:
    """Per-frame face inputs selected for MuseTalk crop and blend processing."""

    track_id: str
    frame_index: int
    pose_index: int
    face_landmarks: tuple[tuple[float, float], ...]
    crop_box: tuple[int, int, int, int]
    association_iou: float
    association_center_distance: float
    used_detection_fallback: bool


def _crop_from_landmarks(
    match: FaceLandmarkMatch,
    *,
    frame_size: tuple[int, int],
    upper_bond_shift: float,
) -> tuple[int, int, int, int] | None:
    width, height = frame_size
    points = match.landmarks
    if len(points) != 68:
        return None

    # Preserve MuseTalk's upstream 68-point crop convention: point 29 anchors
    # the upper boundary, reflected around the bottom-most facial landmark.
    half_face_y = points[29][1] + upper_bond_shift
    max_y = max(point[1] for point in points)
    upper_bound = max(0.0, half_face_y - (max_y - half_face_y))

    x1 = max(0, min(width, floor(min(point[0] for point in points))))
    y1 = max(0, min(height, floor(upper_bound)))
    x2 = max(0, min(width, floor(max(point[0] for point in points))))
    y2 = max(0, min(height, floor(max_y)))
    if x2 <= x1 or y2 <= y1:
        return None
    return x1, y1, x2, y2


def prepare_reviewed_musetalk_frame(
    tracked_face: TrackedFaceDetection,
    pose_keypoints: list[list[list[float]]] | tuple,
    *,
    frame_size: tuple[int, int],
    upper_bond_shift: float = 0.0,
) -> ReviewedMuseTalkFrame:
    """Select the reviewed person and derive MuseTalk's crop for one frame.

    pose_keypoints is the per-person MMPose pred_instances.keypoints collection.
    The returned pose_index identifies the selected person. Downstream MuseTalk
    crop, face-mask, and blending operations must use face_landmarks and
    crop_box from this result; selecting person zero independently is forbidden.

    If landmark-derived crop geometry is degenerate, the selected YuNet
    detection box is used as fallback. This never switches to another face.
    """
    if not isfinite(upper_bond_shift):
        raise MuseTalkFacePreparationError("Upper-bound shift must be finite.")
    width, height = frame_size
    if width <= 0 or height <= 0:
        raise MuseTalkFacePreparationError("Frame dimensions must be positive.")

    try:
        match = associate_face_track_to_pose(
            tracked_face, pose_keypoints, frame_size=frame_size
        )
    except ValueError as exc:
        raise MuseTalkFacePreparationError(str(exc)) from exc

    crop_box = _crop_from_landmarks(
        match, frame_size=frame_size, upper_bond_shift=upper_bond_shift
    )
    used_detection_fallback = crop_box is None
    if crop_box is None:
        detection = tracked_face.detection
        x1 = max(0, min(width, floor(detection.x1)))
        y1 = max(0, min(height, floor(detection.y1)))
        x2 = max(0, min(width, floor(detection.x2)))
        y2 = max(0, min(height, floor(detection.y2)))
        if x2 <= x1 or y2 <= y1:
            raise MuseTalkFacePreparationError(
                "Neither DWPose landmarks nor the selected face detection yields a valid crop."
            )
        crop_box = (x1, y1, x2, y2)

    return ReviewedMuseTalkFrame(
        track_id=match.track_id,
        frame_index=match.frame_index,
        pose_index=match.pose_index,
        face_landmarks=match.landmarks,
        crop_box=crop_box,
        association_iou=match.overlap,
        association_center_distance=match.center_distance,
        used_detection_fallback=used_detection_fallback,
    )
