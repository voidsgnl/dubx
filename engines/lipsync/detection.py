"""OpenCV YuNet face detection adapter for DUBX lip-sync analysis.

The OpenCV runtime and ONNX weights are optional and are loaded only when a
worker constructs the detector. This keeps the API environment lightweight.
"""

from __future__ import annotations

import importlib
import math
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable

from engines.lipsync.tracking import (
    FaceDetection,
    FaceTrackingResult,
    track_faces,
)


class FaceDetectorUnavailable(RuntimeError):
    """Raised when the optional OpenCV YuNet detector cannot be initialized."""


class YuNetFaceDetector:
    """Run OpenCV's FaceDetectorYN (YuNet) on decoded BGR frames."""

    def __init__(
        self,
        model_path: Path,
        *,
        score_threshold: float = 0.6,
        nms_threshold: float = 0.3,
        top_k: int = 5000,
        cv2_module: Any | None = None,
    ) -> None:
        model_path = Path(model_path).expanduser().resolve()
        if not model_path.is_file() or model_path.stat().st_size == 0:
            raise FaceDetectorUnavailable(f"YuNet ONNX model is missing or empty: {model_path}")
        if not 0 < score_threshold <= 1:
            raise ValueError("YuNet score threshold must be in (0, 1].")
        if not 0 < nms_threshold <= 1:
            raise ValueError("YuNet NMS threshold must be in (0, 1].")
        if top_k < 1:
            raise ValueError("YuNet top_k must be positive.")

        if cv2_module is None:
            try:
                cv2_module = importlib.import_module("cv2")
            except ImportError as exc:
                raise FaceDetectorUnavailable(
                    "YuNet requires OpenCV in the isolated lip-sync worker. "
                    "Install opencv-python-headless>=4.10."
                ) from exc
        if not hasattr(cv2_module, "FaceDetectorYN"):
            raise FaceDetectorUnavailable(
                "This OpenCV build does not expose FaceDetectorYN; "
                "install opencv-python-headless>=4.10."
            )

        self._detector = cv2_module.FaceDetectorYN.create(
            model=str(model_path),
            config="",
            input_size=(320, 320),
            score_threshold=score_threshold,
            nms_threshold=nms_threshold,
            top_k=top_k,
        )

    def detect(self, frame: Any) -> list[FaceDetection]:
        """Return face boxes in the original frame's pixel coordinate space."""

        shape = getattr(frame, "shape", None)
        if shape is None or len(shape) < 2:
            raise ValueError("YuNet expects a decoded image frame with height and width.")
        height, width = int(shape[0]), int(shape[1])
        if width <= 0 or height <= 0:
            raise ValueError("YuNet received a frame with invalid dimensions.")

        self._detector.setInputSize((width, height))
        _, faces = self._detector.detect(frame)
        if faces is None:
            return []

        detections: list[FaceDetection] = []
        for row in faces:
            if len(row) < 5:
                continue
            x, y, box_width, box_height = (float(value) for value in row[:4])
            confidence = float(row[-1])
            values = (x, y, box_width, box_height, confidence)
            if not all(math.isfinite(value) for value in values):
                continue
            x1 = min(max(x, 0.0), float(width))
            y1 = min(max(y, 0.0), float(height))
            x2 = min(max(x + box_width, 0.0), float(width))
            y2 = min(max(y + box_height, 0.0), float(height))
            if x2 <= x1 or y2 <= y1 or not 0 <= confidence <= 1:
                continue
            detections.append(FaceDetection(x1, y1, x2, y2, confidence))
        return detections


@dataclass(frozen=True, slots=True)
class FaceSequenceAnalysis:
    """Frame-aligned detections and their run-local tracking result."""

    frame_size: tuple[int, int]
    detections_by_frame: tuple[tuple[FaceDetection, ...], ...]
    tracking: FaceTrackingResult


def analyze_frame_sequence(
    frames: Iterable[Any],
    detector: YuNetFaceDetector,
    **tracking_options: Any,
) -> FaceSequenceAnalysis:
    """Run detection and tracking as one frame-aligned analysis operation."""

    detections_by_frame: list[tuple[FaceDetection, ...]] = []
    frame_size: tuple[int, int] | None = None

    for frame in frames:
        shape = getattr(frame, "shape", None)
        if shape is None or len(shape) < 2:
            raise ValueError("Every frame must expose height and width.")
        height, width = int(shape[0]), int(shape[1])
        if width <= 0 or height <= 0:
            raise ValueError("Frame dimensions must be positive.")
        current_size = (width, height)
        if frame_size is None:
            frame_size = current_size
        elif current_size != frame_size:
            raise ValueError("All frames in a tracking sequence must have the same dimensions.")
        detections_by_frame.append(tuple(detector.detect(frame)))

    if frame_size is None:
        raise ValueError("At least one decoded frame is required for face analysis.")

    tracking = track_faces(
        detections_by_frame,
        frame_size=frame_size,
        **tracking_options,
    )
    return FaceSequenceAnalysis(
        frame_size=frame_size,
        detections_by_frame=tuple(detections_by_frame),
        tracking=tracking,
    )


def detect_frame_sequence(
    frames: Iterable[Any],
    detector: YuNetFaceDetector,
) -> list[list[FaceDetection]]:
    """Detect faces in each supplied frame, preserving empty/no-face frames."""

    return [detector.detect(frame) for frame in frames]
