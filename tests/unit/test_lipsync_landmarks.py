import pytest

from engines.lipsync.landmarks import (
    DWPOSE_FACE_END,
    DWPOSE_FACE_START,
    FaceLandmarkAssociationError,
    associate_face_track_to_pose,
)
from engines.lipsync.tracking import FaceDetection, TrackedFaceDetection


def _person(face_box, *, confidence=1.0):
    x1, y1, x2, y2 = face_box
    points = [[0.0, 0.0, 0.0] for _ in range(DWPOSE_FACE_END)]
    for index in range(DWPOSE_FACE_START, DWPOSE_FACE_END):
        column = (index - DWPOSE_FACE_START) % 8
        row = (index - DWPOSE_FACE_START) // 8
        x = x1 + (x2 - x1) * column / 7
        y = y1 + (y2 - y1) * row / 8
        points[index] = [x, y, confidence]
    return points


def _tracked(box=(100, 80, 200, 220), *, track_id="face_track_0001"):
    return TrackedFaceDetection(4, FaceDetection(*box), track_id)


def test_associates_reviewed_face_with_matching_dwpose_person():
    poses = [
        _person((420, 90, 520, 230)),
        _person((105, 85, 195, 215)),
    ]
    match = associate_face_track_to_pose(
        _tracked(), poses, frame_size=(640, 480)
    )
    assert match.track_id == "face_track_0001"
    assert match.frame_index == 4
    assert match.pose_index == 1
    assert len(match.landmarks) == 68
    assert match.overlap > 0.5


def test_rejects_missing_pose_match():
    with pytest.raises(FaceLandmarkAssociationError, match="No DWPose"):
        associate_face_track_to_pose(
            _tracked(), [_person((400, 300, 500, 440))],
            frame_size=(640, 480),
        )


def test_rejects_ambiguous_pose_matches():
    poses = [
        _person((100, 80, 200, 220)),
        _person((102, 82, 202, 222)),
    ]
    with pytest.raises(FaceLandmarkAssociationError, match="ambiguous"):
        associate_face_track_to_pose(
            _tracked(), poses, frame_size=(640, 480)
        )


def test_ignores_pose_candidates_without_enough_visible_face_points():
    invalid = _person((100, 80, 200, 220), confidence=0.0)
    with pytest.raises(FaceLandmarkAssociationError, match="No DWPose"):
        associate_face_track_to_pose(
            _tracked(), [invalid], frame_size=(640, 480)
        )


def test_rejects_unassigned_or_ambiguous_face_detection():
    face = TrackedFaceDetection(
        4, FaceDetection(100, 80, 200, 220), None, ambiguous=True
    )
    with pytest.raises(FaceLandmarkAssociationError, match="tracking identity"):
        associate_face_track_to_pose(
            face, [_person((100, 80, 200, 220))], frame_size=(640, 480)
        )


def test_rejects_malformed_pose_without_face_keypoint_range():
    with pytest.raises(FaceLandmarkAssociationError, match="No DWPose"):
        associate_face_track_to_pose(
            _tracked(), [[[1.0, 2.0]] * (DWPOSE_FACE_START + 2)],
            frame_size=(640, 480),
        )
