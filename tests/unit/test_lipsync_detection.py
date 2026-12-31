from pathlib import Path

import pytest

from engines.lipsync.detection import (
    FaceDetectorUnavailable,
    YuNetFaceDetector,
    detect_frame_sequence,
)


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


def _model_file(tmp_path: Path) -> Path:
    model = tmp_path / "yunet.onnx"
    model.write_bytes(b"model")
    return model


def test_yunet_converts_detections_to_frame_pixel_boxes(tmp_path: Path) -> None:
    FakeFaceDetectorYN.create = classmethod(
        lambda cls, **kwargs: (
            setattr(cls, "arguments", kwargs)
            or setattr(cls, "detector", FakeYuNet([[10, 20, 100, 120, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0.95]))
            or cls.detector
        )
    )
    detector = YuNetFaceDetector(_model_file(tmp_path), cv2_module=FakeCV2)

    faces = detector.detect(FakeFrame())

    assert len(faces) == 1
    assert (faces[0].x1, faces[0].y1, faces[0].x2, faces[0].y2) == (
        10, 20, 110, 140
    )
    assert faces[0].confidence == 0.95
    assert detector._detector.input_sizes == [(640, 480)]


def test_yunet_preserves_frames_with_no_detected_faces(tmp_path: Path) -> None:
    FakeFaceDetectorYN.create = classmethod(
        lambda cls, **kwargs: setattr(cls, "detector", FakeYuNet(None)) or cls.detector
    )
    detector = YuNetFaceDetector(_model_file(tmp_path), cv2_module=FakeCV2)

    assert detect_frame_sequence([FakeFrame(), FakeFrame()], detector) == [[], []]


def test_yunet_rejects_missing_model(tmp_path: Path) -> None:
    with pytest.raises(FaceDetectorUnavailable, match="missing or empty"):
        YuNetFaceDetector(tmp_path / "missing.onnx", cv2_module=FakeCV2)


def test_yunet_rejects_invalid_detector_rows(tmp_path: Path) -> None:
    FakeFaceDetectorYN.create = classmethod(
        lambda cls, **kwargs: (
            setattr(cls, "detector", FakeYuNet([[float("nan"), 0, 10, 10, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0.9]]))
            or cls.detector
        )
    )
    detector = YuNetFaceDetector(_model_file(tmp_path), cv2_module=FakeCV2)

    assert detector.detect(FakeFrame()) == []
