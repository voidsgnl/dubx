"""Deterministic, fail-closed face tracking for reviewed lip-sync selections.

This module consumes face detections from a detector supplied by the worker.
It deliberately contains no detector or model dependency, so tracking policy
can be tested independently from MuseTalk and CUDA.
"""

from __future__ import annotations

from dataclasses import dataclass
from math import hypot
from typing import Sequence


@dataclass(frozen=True, slots=True)
class FaceDetection:
    """One face bounding box in source-frame pixel coordinates."""

    x1: float
    y1: float
    x2: float
    y2: float
    confidence: float = 1.0

    def __post_init__(self) -> None:
        if self.x2 <= self.x1 or self.y2 <= self.y1:
            raise ValueError("Face detection must have positive width and height.")
        if not 0 <= self.confidence <= 1:
            raise ValueError("Face detection confidence must be between zero and one.")


@dataclass(frozen=True, slots=True)
class TrackedFaceDetection:
    frame_index: int
    detection: FaceDetection
    track_id: str | None
    ambiguous: bool = False


@dataclass(frozen=True, slots=True)
class FaceTrack:
    track_id: str
    detections: tuple[TrackedFaceDetection, ...]


@dataclass(frozen=True, slots=True)
class FaceTrackingResult:
    tracks: tuple[FaceTrack, ...]
    unassigned: tuple[TrackedFaceDetection, ...]
    ambiguous_frame_indices: tuple[int, ...]


class FaceTrackSelectionError(ValueError):
    """Raised when a reviewed face track cannot safely cover a segment."""


@dataclass(slots=True)
class _ActiveTrack:
    track_id: str
    last_frame: int
    last_detection: FaceDetection
    detections: list[TrackedFaceDetection]


def _iou(left: FaceDetection, right: FaceDetection) -> float:
    x1 = max(left.x1, right.x1)
    y1 = max(left.y1, right.y1)
    x2 = min(left.x2, right.x2)
    y2 = min(left.y2, right.y2)
    intersection = max(0.0, x2 - x1) * max(0.0, y2 - y1)
    left_area = (left.x2 - left.x1) * (left.y2 - left.y1)
    right_area = (right.x2 - right.x1) * (right.y2 - right.y1)
    union = left_area + right_area - intersection
    return intersection / union if union else 0.0


def _center_distance(
    left: FaceDetection, right: FaceDetection, frame_width: int, frame_height: int
) -> float:
    left_center = ((left.x1 + left.x2) / 2, (left.y1 + left.y2) / 2)
    right_center = ((right.x1 + right.x2) / 2, (right.y1 + right.y2) / 2)
    return hypot(
        (left_center[0] - right_center[0]) / frame_width,
        (left_center[1] - right_center[1]) / frame_height,
    )


def track_faces(
    frames: Sequence[Sequence[FaceDetection]],
    *,
    frame_size: tuple[int, int],
    max_gap_frames: int = 1,
    max_center_distance: float = 0.12,
    min_iou: float = 0.05,
    ambiguity_margin: float = 0.08,
) -> FaceTrackingResult:
    """Assign deterministic IDs using adjacent-frame geometry only.

    This is intentionally conservative: if a detection is similarly close to
    two existing tracks, it is left unassigned and its frame is marked
    ambiguous. It never guesses identity from speaker labels or face position
    alone. IDs are stable only within this tracking run.
    """

    width, height = frame_size
    if width <= 0 or height <= 0:
        raise ValueError("Frame dimensions must be positive.")
    if max_gap_frames < 0 or max_center_distance <= 0 or min_iou < 0:
        raise ValueError("Tracking thresholds are outside their valid range.")
    if ambiguity_margin < 0:
        raise ValueError("Ambiguity margin cannot be negative.")

    active: dict[str, _ActiveTrack] = {}
    all_tracks: dict[str, list[TrackedFaceDetection]] = {}
    unassigned: list[TrackedFaceDetection] = []
    ambiguous_frames: set[int] = set()
    next_id = 1

    for frame_index, frame_detections in enumerate(frames):
        active = {
            key: track
            for key, track in active.items()
            if frame_index - track.last_frame <= max_gap_frames + 1
        }
        candidates: list[tuple[float, int, str]] = []
        ambiguous_detection_indices: set[int] = set()

        for detection_index, detection in enumerate(frame_detections):
            ranked: list[tuple[float, str]] = []
            for track_id, track in active.items():
                overlap = _iou(detection, track.last_detection)
                distance = _center_distance(
                    detection, track.last_detection, width, height
                )
                if overlap < min_iou and distance > max_center_distance:
                    continue
                proximity = max(0.0, 1.0 - distance / max_center_distance)
                ranked.append((0.65 * overlap + 0.35 * proximity, track_id))
            ranked.sort(key=lambda item: (-item[0], item[1]))
            if len(ranked) > 1 and ranked[0][0] - ranked[1][0] <= ambiguity_margin:
                ambiguous_detection_indices.add(detection_index)
                ambiguous_frames.add(frame_index)
                continue
            if ranked:
                candidates.append((ranked[0][0], detection_index, ranked[0][1]))

        candidates.sort(key=lambda item: (-item[0], item[2], item[1]))
        assigned_detections: set[int] = set()
        assigned_tracks: set[str] = set()

        for _, detection_index, track_id in candidates:
            if detection_index in assigned_detections or track_id in assigned_tracks:
                continue
            detection = frame_detections[detection_index]
            tracked = TrackedFaceDetection(frame_index, detection, track_id)
            active[track_id].last_frame = frame_index
            active[track_id].last_detection = detection
            active[track_id].detections.append(tracked)
            all_tracks[track_id].append(tracked)
            assigned_detections.add(detection_index)
            assigned_tracks.add(track_id)

        for detection_index, detection in enumerate(frame_detections):
            if detection_index in assigned_detections:
                continue
            if detection_index in ambiguous_detection_indices:
                unassigned.append(
                    TrackedFaceDetection(frame_index, detection, None, ambiguous=True)
                )
                continue
            track_id = f"face_track_{next_id:04d}"
            next_id += 1
            tracked = TrackedFaceDetection(frame_index, detection, track_id)
            active[track_id] = _ActiveTrack(
                track_id, frame_index, detection, [tracked]
            )
            all_tracks[track_id] = [tracked]

    tracks = tuple(
        FaceTrack(track_id, tuple(detections))
        for track_id, detections in sorted(
            all_tracks.items(),
            key=lambda item: item[1][0].frame_index,
        )
    )
    return FaceTrackingResult(
        tracks=tracks,
        unassigned=tuple(unassigned),
        ambiguous_frame_indices=tuple(sorted(ambiguous_frames)),
    )


def select_face_track(
    result: FaceTrackingResult,
    track_id: str,
    *,
    start_frame: int,
    end_frame: int,
    minimum_coverage: float = 0.8,
) -> tuple[TrackedFaceDetection, ...]:
    """Resolve a reviewed track for an inclusive frame range or fail closed."""

    if start_frame < 0 or end_frame < start_frame:
        raise FaceTrackSelectionError("Requested face-track frame range is invalid.")
    if not 0 < minimum_coverage <= 1:
        raise FaceTrackSelectionError("Minimum face-track coverage must be in (0, 1].")
    if any(start_frame <= frame <= end_frame for frame in result.ambiguous_frame_indices):
        raise FaceTrackSelectionError(
            "Face identity is ambiguous inside the requested segment."
        )

    track = next((item for item in result.tracks if item.track_id == track_id), None)
    if track is None:
        raise FaceTrackSelectionError(f"Reviewed face track does not exist: {track_id}")

    selected = tuple(
        item for item in track.detections if start_frame <= item.frame_index <= end_frame
    )
    expected_frames = end_frame - start_frame + 1
    if len(selected) / expected_frames < minimum_coverage:
        raise FaceTrackSelectionError(
            "Reviewed face track does not cover enough frames in the requested segment."
        )
    return selected
