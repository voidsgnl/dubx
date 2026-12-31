from engines.lipsync.tracking import (
    FaceDetection,
    FaceTrackSelectionError,
    select_face_track,
    track_faces,
)


def box(center_x: float, center_y: float = 0.5, size: float = 0.2) -> FaceDetection:
    half = size / 2
    return FaceDetection(
        center_x - half,
        center_y - half,
        center_x + half,
        center_y + half,
    )


def test_single_face_keeps_stable_track_id_across_frames() -> None:
    result = track_faces(
        [[box(0.25)], [box(0.27)], [box(0.29)]],
        frame_size=(1000, 1000),
    )

    assert len(result.tracks) == 1
    assert result.tracks[0].track_id == "face_track_0001"
    assert [item.frame_index for item in result.tracks[0].detections] == [0, 1, 2]
    assert not result.ambiguous_frame_indices


def test_two_faces_keep_separate_ids_when_moving() -> None:
    result = track_faces(
        [
            [box(0.2), box(0.8)],
            [box(0.25), box(0.75)],
            [box(0.3), box(0.7)],
        ],
        frame_size=(1000, 1000),
    )

    assert len(result.tracks) == 2
    left, right = result.tracks
    assert left.track_id == "face_track_0001"
    assert right.track_id == "face_track_0002"
    assert [round((d.detection.x1 + d.detection.x2) / 2, 2) for d in left.detections] == [
        0.2, 0.25, 0.3
    ]
    assert [round((d.detection.x1 + d.detection.x2) / 2, 2) for d in right.detections] == [
        0.8, 0.75, 0.7
    ]


def test_ambiguous_detection_is_not_assigned_to_either_track() -> None:
    result = track_faces(
        [
            [box(0.4), box(0.6)],
            [box(0.5)],
        ],
        frame_size=(1000, 1000),
    )

    assert result.ambiguous_frame_indices == (1,)
    assert result.unassigned[-1].ambiguous
    assert result.unassigned[-1].track_id is None
    try:
        select_face_track(
            result, "face_track_0001", start_frame=0, end_frame=1
        )
    except FaceTrackSelectionError as exc:
        assert "ambiguous" in str(exc)
    else:
        raise AssertionError("Ambiguous face selection must fail closed.")


def test_selection_rejects_missing_track_or_insufficient_coverage() -> None:
    result = track_faces(
        [[box(0.3)], [], [box(0.3)]],
        frame_size=(1000, 1000),
        max_gap_frames=1,
    )

    try:
        select_face_track(
            result, "face_track_0001", start_frame=0, end_frame=2,
            minimum_coverage=0.9,
        )
    except FaceTrackSelectionError as exc:
        assert "cover" in str(exc)
    else:
        raise AssertionError("Insufficient coverage must fail closed.")


def test_selection_returns_reviewed_track_detections() -> None:
    result = track_faces(
        [[box(0.3)], [box(0.31)], [box(0.32)]],
        frame_size=(1000, 1000),
    )

    selected = select_face_track(
        result, "face_track_0001", start_frame=0, end_frame=2
    )

    assert len(selected) == 3
    assert all(item.track_id == "face_track_0001" for item in selected)
