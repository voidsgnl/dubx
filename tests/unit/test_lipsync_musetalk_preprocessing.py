import pytest

from engines.lipsync.musetalk_preprocessing import (
    MuseTalkFacePreparationError,
    prepare_reviewed_musetalk_frame,
)
from engines.lipsync.tracking import FaceDetection, TrackedFaceDetection


def _person(face_box):
    x1, y1, x2, y2 = face_box
    points = [[0.0, 0.0, 0.0] for _ in range(91)]
    for index in range(23, 91):
        column = (index - 23) % 8
        row = (index - 23) // 8
        points[index] = [
            x1 + (x2 - x1) * column / 7,
            y1 + (y2 - y1) * row / 8,
        ]
    return points


def _tracked(box=(100, 80, 200, 220)):
    return TrackedFaceDetection(12, FaceDetection(*box), "face_track_0002")


def test_reviewed_pose_person_drives_landmarks_and_musetalk_crop():
    poses = [
        _person((400, 100, 500, 230)),
        _person((105, 90, 195, 210)),
    ]
    prepared = prepare_reviewed_musetalk_frame(
        _tracked(), poses, frame_size=(640, 480)
    )
    assert prepared.track_id == "face_track_0002"
    assert prepared.frame_index == 12
    assert prepared.pose_index == 1
    assert len(prepared.face_landmarks) == 68
    assert prepared.crop_box[0] >= 105
    assert prepared.crop_box[2] <= 195
    assert prepared.crop_box[3] <= 210
    assert not prepared.used_detection_fallback


def test_upper_bond_shift_adjusts_only_the_selected_face_crop():
    poses = [_person((105, 90, 195, 210))]
    baseline = prepare_reviewed_musetalk_frame(
        _tracked(), poses, frame_size=(640, 480)
    )
    shifted = prepare_reviewed_musetalk_frame(
        _tracked(), poses, frame_size=(640, 480), upper_bond_shift=8
    )
    assert shifted.crop_box[1] > baseline.crop_box[1]


def test_rejects_missing_or_ambiguous_pose_instead_of_falling_back_to_first():
    poses = [_person((400, 100, 500, 230))]
    with pytest.raises(MuseTalkFacePreparationError, match="No DWPose"):
        prepare_reviewed_musetalk_frame(
            _tracked(), poses, frame_size=(640, 480)
        )


def test_rejects_non_finite_crop_adjustment():
    with pytest.raises(MuseTalkFacePreparationError, match="finite"):
        prepare_reviewed_musetalk_frame(
            _tracked(), [_person((105, 90, 195, 210))],
            frame_size=(640, 480), upper_bond_shift=float("nan"),
        )


def test_rejects_invalid_frame_dimensions():
    with pytest.raises(MuseTalkFacePreparationError, match="dimensions"):
        prepare_reviewed_musetalk_frame(
            _tracked(), [_person((105, 90, 195, 210))],
            frame_size=(640, 480),
        )
