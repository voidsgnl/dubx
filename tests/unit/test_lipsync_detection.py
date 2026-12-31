from pathlib import Path

import pytest

from engines.lipsync.detection import (
    FaceDetectorUnavailable,
    YuNetFaceDetector,
    analyze_frame_sequence,
    detect_frame_sequence,
)
from engines.lipsync.tracking import FaceDetection


class FakeFrame:
    shape = (480, 640, 3)


class FakeYuNet:
    def __init__(self, rows):
        self.rows = rows
        self.input_sizes = []

    def setInputSize(self, size):
        self.input_sizes.append(size)

    def detect(self, frame):
        return 1, self.rows


class FakeFaceDetectorYN:
    detector = None
    arguments = None

    @classmethod
    def create(cls, **kwargs):
        cls.arguments = kwargs
        cls.detector = FakeYuNet(kwargs.pop("rows", None))
        return cls.detector


class FakeCV2:
    FaceDetectorYN = FakeFaceDetectorYN


class SequenceDetector:
    def __init__(self):
        self.index = 0

    def detect(self, frame):
        center = 200 + self.index * 5
        self.index += 1
        return [FaceDetection(center - 40, 100, center + 40, 220, 0.95)]


def _model_file(tmp_path: Path) -> Path:
    model = tmp_path / "yunet.onnx"
    model.write_bytes(b"model")
    return model


def _fake_cv2_with_rows(rows):
    class DetectorFactory:
        @staticmethod
        def create(**kwargs):
            return FakeYuNet(rows)

    class CV2:
        FaceDetectorYN = DetectorFactory

    return CV2


def test_yunet_converts_detections_to_frame_pixel_boxes(tmp_path: Path) -> None:
    detector = YuNetFaceDetector(
        _model_file(tmp_path),
        cv2_module=_fake_cv2_with_rows(
            [[10, 20, 100, 120, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0.95]]
        ),
    )

    faces = detector.detect(FakeFrame())

    assert len(faces) == 1
    assert (faces[0].x1, faces[0].y1, faces[0].x2, faces[0].y2) == (
        10, 20, 110, 140
    )
    assert faces[0].confidence == 0.95
    assert detector._detector.input_sizes == [(640, 480)]


def test_yunet_preserves_frames_with_no_detected_faces(tmp_path: Path) -> None:
    detector = YuNetFaceDetector(
        _model_file(tmp_path),
        cv2_module=_fake_cv2_with_rows(None),
    )

    assert detect_frame_sequence([FakeFrame(), FakeFrame()], detector) == [[], []]


def test_yunet_rejects_missing_model(tmp_path: Path) -> None:
    with pytest.raises(FaceDetectorUnavailable, match="missing or empty"):
        YuNetFaceDetector(tmp_path / "missing.onnx", cv2_module=FakeCV2)


def test_yunet_rejects_invalid_detector_rows(tmp_path: Path) -> None:
    detector = YuNetFaceDetector(
        _model_file(tmp_path),
        cv2_module=_fake_cv2_with_rows(
            [[float("nan"), 0, 10, 10, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0.9]]
        ),
    )

    assert detector.detect(FakeFrame()) == []


def test_analysis_connects_detection_to_face_tracking() -> None:
    analysis = analyze_frame_sequence(
        [FakeFrame(), FakeFrame(), FakeFrame()],
        SequenceDetector(),
    )

    assert analysis.frame_size == (640, 480)
    assert len(analysis.detections_by_frame) == 3
    assert len(analysis.tracking.tracks) == 1
    assert analysis.tracking.tracks[0].track_id == "face_track_0001"
    assert [item.frame_index for item in analysis.tracking.tracks[0].detections] == [
        0, 1, 2
    ]


def test_analysis_rejects_empty_or_mixed_size_frame_sequences() -> None:
    with pytest.raises(ValueError, match="At least one"):
        analyze_frame_sequence([], SequenceDetector())

    class OtherFrame:
        shape = (720, 1280, 3)

    with pytest.raises(ValueError, match="same dimensions"):
        analyze_frame_sequence(
            [FakeFrame(), OtherFrame()],
            SequenceDetector(),
        )
