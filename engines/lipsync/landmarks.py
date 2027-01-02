"""Associate a reviewed YuNet face track with MuseTalk DWPose landmarks.

MuseTalk's pinned preprocessing uses COCO-WholeBody keypoints 23:91 as the
68-point face landmark set. This module has no NumPy, MMPose, Torch, or OpenCV
dependency.
"""
from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from math import hypot, isfinite

from engines.lipsync.tracking import FaceDetection, TrackedFaceDetection

DWPOSE_FACE_START = 23
DWPOSE_FACE_END = 91


class FaceLandmarkAssociationError(ValueError):
    """Raised when a reviewed face cannot be matched unambiguously."""


@dataclass(frozen=True, slots=True)
class FaceLandmarkMatch:
    track_id: str
    frame_index: int
    pose_index: int
    landmarks: tuple[tuple[float, float], ...]
    overlap: float
    center_distance: float


def _visible_face_points(
    points: Sequence[Sequence[float]],
    *,
    confidence_threshold: float,
    minimum_visible_points: int,
) -> tuple[tuple[float, float], ...] | None:
    if len(points) < DWPOSE_FACE_END:
        return None
    visible = []
    for point in points[DWPOSE_FACE_START:DWPOSE_FACE_END]:
        if len(point) < 2:
            continue
        x, y = float(point[0]), float(point[1])
        confidence = float(point[2]) if len(point) >= 3 else 1.0
        if not all(isfinite(value) for value in (x, y, confidence)):
            continue
        if confidence < confidence_threshold or (x == 0 and y == 0):
            continue
        visible.append((x, y))
    if len(visible) < minimum_visible_points:
        return None
    return tuple(visible)


def _bounds(points: Sequence[tuple[float, float]]) -> FaceDetection | None:
    x1 = min(point[0] for point in points)
    y1 = min(point[1] for point in points)
    x2 = max(point[0] for point in points)
    y2 = max(point[1] for point in points)
    if x2 <= x1 or y2 <= y1:
        return None
    return FaceDetection(x1, y1, x2, y2)


def _iou(left: FaceDetection, right: FaceDetection) -> float:
    x1, y1 = max(left.x1, right.x1), max(left.y1, right.y1)
    x2, y2 = min(left.x2, right.x2), min(left.y2, right.y2)
    intersection = max(0.0, x2 - x1) * max(0.0, y2 - y1)
    left_area = (left.x2 - left.x1) * (left.y2 - left.y1)
    right_area = (right.x2 - right.x1) * (right.y2 - right.y1)
    union = left_area + right_area - intersection
    return intersection / union if union > 0 else 0.0


def _center_distance(
    left: FaceDetection, right: FaceDetection, frame_size: tuple[int, int]
) -> float:
    width, height = frame_size
    left_center = ((left.x1 + left.x2) / 2, (left.y1 + left.y2) / 2)
    right_center = ((right.x1 + right.x2) / 2, (right.y1 + right.y2) / 2)
    return hypot(
        (left_center[0] - right_center[0]) / width,
        (left_center[1] - right_center[1]) / height,
    )


def associate_face_track_to_pose(
    tracked_face: TrackedFaceDetection,
    pose_keypoints: Sequence[Sequence[Sequence[float]]],
    *,
    frame_size: tuple[int, int],
    minimum_iou: float = 0.05,
    maximum_center_distance: float = 0.06,
    ambiguity_margin: float = 0.06,
    confidence_threshold: float = 0.2,
    minimum_visible_points: int = 8,
) -> FaceLandmarkMatch:
    """Match one tracked YuNet face to exactly one DWPose person.

    pose_keypoints contains per-person COCO-WholeBody keypoints from MMPose.
    Points 23:91 are the 68 face landmarks. Coordinates must use source-frame
    pixels, matching the YuNet detection. Missing or ambiguous matches fail.
    """
    if tracked_face.track_id is None or tracked_face.ambiguous:
        raise FaceLandmarkAssociationError(
            "The selected face detection has no unambiguous tracking identity."
        )
    width, height = frame_size
    if width <= 0 or height <= 0:
        raise FaceLandmarkAssociationError("Frame dimensions must be positive.")
    if not 0 <= minimum_iou <= 1 or maximum_center_distance <= 0:
        raise FaceLandmarkAssociationError("Association thresholds are invalid.")
    if ambiguity_margin < 0 or not 0 <= confidence_threshold <= 1:
        raise FaceLandmarkAssociationError("Association thresholds are invalid.")
    if minimum_visible_points < 3:
        raise FaceLandmarkAssociationError("At least three visible landmarks are required.")

    candidates = []
    for pose_index, person_points in enumerate(pose_keypoints):
        visible = _visible_face_points(
            person_points,
            confidence_threshold=confidence_threshold,
            minimum_visible_points=minimum_visible_points,
        )
        if visible is None:
            continue
        pose_box = _bounds(visible)
        if pose_box is None:
            continue
        overlap = _iou(tracked_face.detection, pose_box)
        distance = _center_distance(tracked_face.detection, pose_box, frame_size)
        if overlap < minimum_iou and distance > maximum_center_distance:
            continue
        proximity = max(0.0, 1.0 - distance / maximum_center_distance)
        score = 0.7 * overlap + 0.3 * proximity
        candidates.append((score, overlap, distance, pose_index, visible))

    candidates.sort(key=lambda item: (-item[0], item[3]))
    if not candidates:
        raise FaceLandmarkAssociationError(
            "No DWPose person landmarks match the reviewed face detection."
        )
    if len(candidates) > 1 and candidates[0][0] - candidates[1][0] <= ambiguity_margin:
        raise FaceLandmarkAssociationError(
            "Multiple DWPose people match the reviewed face; association is ambiguous."
        )

    _, overlap, distance, pose_index, landmarks = candidates[0]
    return FaceLandmarkMatch(
        track_id=tracked_face.track_id,
        frame_index=tracked_face.frame_index,
        pose_index=pose_index,
        landmarks=landmarks,
        overlap=overlap,
        center_distance=distance,
    )
