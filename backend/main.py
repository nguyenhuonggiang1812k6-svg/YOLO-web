import base64
import os
import shutil
import subprocess
import tempfile
import time
from collections import Counter

import cv2
import imageio_ffmpeg
import numpy as np
from fastapi import FastAPI, File, HTTPException, UploadFile, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from starlette.background import BackgroundTask
from ultralytics import YOLO

MODEL_NAME = os.getenv("MODEL_NAME", "yolov8n.pt")
CONFIDENCE_DEFAULT = float(os.getenv("CONFIDENCE_DEFAULT", "0.25"))
MAX_UPLOAD_BYTES = int(os.getenv("MAX_UPLOAD_SIZE_MB", "20")) * 1024 * 1024
MAX_VIDEO_SECONDS = int(os.getenv("MAX_VIDEO_SECONDS", "10"))
# Run YOLO on every Nth frame only: keeps short videos fast on a slow cloud CPU.
VIDEO_FRAME_STEP = max(1, int(os.getenv("VIDEO_FRAME_STEP", "1")))
MAX_VIDEO_WIDTH = 1280
MAX_VIDEO_HEIGHT = 720
CORS_ORIGINS = [
    origin.strip()
    for origin in os.getenv(
        "CORS_ORIGINS", "http://localhost:5173,http://localhost:3000"
    ).split(",")
    if origin.strip()
]

def transcode_to_h264(src: str, dst: str) -> None:
    """Re-encode an OpenCV mp4v file to H.264 so browsers can play it."""
    result = subprocess.run(
        [
            imageio_ffmpeg.get_ffmpeg_exe(),
            "-y", "-loglevel", "error",
            "-i", src,
            "-c:v", "libx264", "-preset", "veryfast",
            "-pix_fmt", "yuv420p", "-movflags", "+faststart",
            "-an", dst,
        ],
        capture_output=True,
        text=True,
    )
    if result.returncode != 0:
        raise HTTPException(
            status_code=500, detail="Could not encode output video."
        )


app = FastAPI(
    title="YOLO Web Application API",
    description="Backend API for image detection using YOLO",
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ORIGINS,
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["X-Processed-Frames", "X-Total-Detections"],
)

model = YOLO(MODEL_NAME)


@app.get("/health", status_code=status.HTTP_200_OK)
async def health_check():
  return {"status": "healthy"}


@app.get("/api/limits")
async def limits():
    """Current upload limits, so the frontend can show the right numbers."""
    return {
        "max_upload_mb": MAX_UPLOAD_BYTES // (1024 * 1024),
        "max_video_seconds": MAX_VIDEO_SECONDS,
        "max_video_width": MAX_VIDEO_WIDTH,
        "max_video_height": MAX_VIDEO_HEIGHT,
    }


@app.post("/api/detect/image")
async def detect_image(
    file: UploadFile = File(...), confidence: float | None = None
):
  if confidence is None:
    confidence = CONFIDENCE_DEFAULT

  if not 0 <= confidence <= 1:
    raise HTTPException(
        status_code=400, detail="Confidence must be between 0 and 1."
    )

  if file.content_type not in ["image/jpeg", "image/png", "image/jpg"]:
    raise HTTPException(
        status_code=400,
        detail=(
            "Invalid file type. Only JPG, JPEG, and PNG are supported."
        ),
    )

  try:
    contents = await file.read(MAX_UPLOAD_BYTES + 1)
    if len(contents) > MAX_UPLOAD_BYTES:
      raise HTTPException(
          status_code=413,
          detail=f"File must be under {MAX_UPLOAD_BYTES // (1024 * 1024)} MB.",
      )
    if not contents:
      raise HTTPException(status_code=400, detail="Uploaded file is empty.")

    nparr = np.frombuffer(contents, np.uint8)
    img = cv2.imdecode(nparr, cv2.IMREAD_COLOR)

    if img is None:
      raise HTTPException(
          status_code=400, detail="Could not decode image file."
      )

    start_time = time.time()
    results = model(img, conf=confidence)
    processing_time = time.time() - start_time

    result = results[0]
    detections = []
    class_names = result.names

    for box in result.boxes:
      cls_id = int(box.cls[0])
      conf = float(box.conf[0])
      xyxy = box.xyxy[0].tolist()
      detections.append({
          "class_id": cls_id,
          "class_name": class_names[cls_id],
          "confidence": round(conf, 4),
          "box": {
              "xmin": round(xyxy[0], 2),
              "ymin": round(xyxy[1], 2),
              "xmax": round(xyxy[2], 2),
              "ymax": round(xyxy[3], 2),
          },
      })

    annotated_img = result.plot()
    _, encoded_img = cv2.imencode(".jpg", annotated_img)
    encoded_b64 = base64.b64encode(encoded_img).decode("utf-8")

    return JSONResponse(content={
        "filename": file.filename,
        "processing_time_seconds": round(processing_time, 4),
        "total_detections": len(detections),
        "detections": detections,
        "annotated_image_base64": encoded_b64,
    })

  except HTTPException:
    raise
  except Exception as e:
    raise HTTPException(status_code=500, detail=str(e))



@app.post("/api/detect/video")
def detect_video(
    file: UploadFile = File(...),
    confidence: float | None = None
):
    if confidence is None:
        confidence = CONFIDENCE_DEFAULT

    if file.content_type != "video/mp4":
        raise HTTPException(
            status_code=400,
            detail="Only MP4 videos are supported."
        )

    if not 0 <= confidence <= 1:
        raise HTTPException(
            status_code=400,
            detail="Invalid confidence."
        )

    temp_dir = tempfile.mkdtemp()
    input_path = os.path.join(temp_dir, "input.mp4")
    output_path = os.path.join(temp_dir, "output.mp4")

    cap = None
    writer = None
    counts = Counter()

    try:
        contents = file.file.read(MAX_UPLOAD_BYTES + 1)

        if len(contents) > MAX_UPLOAD_BYTES:
            raise HTTPException(
                status_code=413,
                detail=f"Video must be under {MAX_UPLOAD_BYTES // (1024 * 1024)} MB."
            )

        with open(input_path, "wb") as f:
            f.write(contents)

        cap = cv2.VideoCapture(input_path)

        if not cap.isOpened():
            raise HTTPException(
                status_code=400,
                detail="Cannot open video."
            )

        fps = cap.get(cv2.CAP_PROP_FPS)

        if not 1 <= fps <= 60:
            raise HTTPException(
                status_code=400,
                detail="Invalid video FPS."
            )

        width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
        height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))

        if width <= 0 or height <= 0 or width > MAX_VIDEO_WIDTH or height > MAX_VIDEO_HEIGHT:
            raise HTTPException(
                status_code=400,
                detail=f"Maximum resolution is {MAX_VIDEO_WIDTH}x{MAX_VIDEO_HEIGHT}."
            )

        fourcc = cv2.VideoWriter_fourcc(*"mp4v")

        step = max(1, VIDEO_FRAME_STEP)

        writer = cv2.VideoWriter(
            output_path,
            fourcc,
            max(1.0, fps / step),
            (width, height)
        )

        if not writer.isOpened():
            raise HTTPException(
                status_code=500,
                detail="Cannot create output video."
            )

        frames = 0
        source_frames = 0

        while True:
            ret, frame = cap.read()

            if not ret:
                break

            if source_frames >= int(fps * MAX_VIDEO_SECONDS):
                raise HTTPException(
                    status_code=400,
                    detail=f"Maximum video duration is {MAX_VIDEO_SECONDS} seconds."
                )

            source_frames += 1

            if (source_frames - 1) % step != 0:
                continue

            results = model(frame, conf=confidence)
            result = results[0]

            for box in result.boxes:
                class_id = int(box.cls[0])
                counts[result.names[class_id]] += 1

            annotated_frame = result.plot()
            writer.write(annotated_frame)

            frames += 1

        cap.release()
        writer.release()

        if frames == 0:
            raise HTTPException(
                status_code=400,
                detail="Video contains no valid frames."
            )

        playable_path = os.path.join(temp_dir, "output_h264.mp4")
        transcode_to_h264(output_path, playable_path)

        return FileResponse(
            playable_path,
            media_type="video/mp4",
            filename="detected_video.mp4",
            headers={
                "X-Processed-Frames": str(frames),
                "X-Total-Detections": str(sum(counts.values()))
            },
            background=BackgroundTask(
                shutil.rmtree, temp_dir, ignore_errors=True
            )
        )

    except Exception:
        if cap is not None:
            cap.release()

        if writer is not None:
            writer.release()

        shutil.rmtree(temp_dir, ignore_errors=True)
        raise
