# YuNet face-detection adapter

## Implementation

`engines/lipsync/detection.py` provides a lazy OpenCV YuNet adapter. It accepts
decoded BGR frames and returns DUBX `FaceDetection` boxes in original-frame
pixel coordinates, including confidence. Frames with no detections remain
empty entries so the tracker does not lose temporal alignment.

The adapter is intentionally separate from the FastAPI environment. Install
`opencv-python-headless>=4.10` in the isolated lip-sync worker and provision
the ONNX model separately. No model weights are committed to this repository.

Example worker setup:

```bash
python -m pip install "opencv-python-headless>=4.10"
export DUBX_YUNET_MODEL=/opt/dubx-models/face_detection_yunet_2023mar.onnx
```

The worker should construct `YuNetFaceDetector(Path(os.environ["DUBX_YUNET_MODEL"]))`,
decode the requested source-video frame window, call `detect_frame_sequence`,
then pass the returned detections and the actual frame dimensions to
`track_faces`. Detection IDs are not speaker identities; the speaker-to-face
mapping still requires explicit review.

## Model provenance and limitations

- Model family: YuNet, OpenCV Zoo `models/face_detection_yunet`.
- Reference source revision: `opencv/opencv_zoo@47534e27c9851bb1128ccc0102f1145e27f23f98`.
- Model filename: `face_detection_yunet_2023mar.onnx`.
- The OpenCV Zoo model directory declares MIT licensing. The model is not
  bundled or downloaded automatically; deployments must retain the upstream
  model license and record the exact artifact checksum they provision.
- The model's training-data provenance and commercial-use implications should
  be reviewed separately; an MIT notice on the model directory does not resolve
  every question about training datasets.

YuNet provides face bounding boxes, not facial landmarks, face recognition, or
speaker diarization. It can miss small, occluded, profile, blurred, or
off-angle faces. A successful detection is not proof that the person is the
speaker. The current geometry-based tracker is a conservative association
primitive, not a learned identity tracker. Crossings, cuts, occlusion, and
similar motion must be reviewed; uncertain windows remain ineligible for
automatic lip-sync.

This adapter has unit tests using a fake OpenCV detector. It has not yet been
validated against real video frames or the separately provisioned ONNX weights.
