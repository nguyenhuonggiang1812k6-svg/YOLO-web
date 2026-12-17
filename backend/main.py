import base64
import json
import logging
import os
import shutil
import subprocess
import tempfile
import time
from collections import Counter

import cv2
import imageio_ffmpeg
import numpy as np
from fastapi import FastAPI, File, HTTPException, Request, UploadFile, status
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from starlette.background import BackgroundTask
from starlette.exceptions import HTTPException as StarletteHTTPException

from detector import Detector
from observability import Metrics, request_id_from, setup_logging

MODEL_NAME = os.getenv("MODEL_NAME", "yolov8n.onnx")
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
LOG_LEVEL = os.getenv("LOG_LEVEL", "INFO")

# Use case: count people and vehicles. Other COCO classes are ignored.
TARGET_CLASSES = ("person", "bicycle", "car", "motorcycle", "bus", "truck")

setup_logging(LOG_LEVEL)
app_log = logging.getLogger("yolo.app")
access_log = logging.getLogger("yolo.access")
metrics = Metrics()
# Health checks and metrics polling are not counted or access-logged (noise).
UNCOUNTED_ROUTES = {"/health", "/ready", "/api/metrics"}


def cleanup_temp_dir(path: str) -> None:
    """Delete a request's temp folder; a failure is logged, never raised."""
    try:
        shutil.rmtree(path)
    except FileNotFoundError:
        pass
    except OSError as exc:
        app_log.warning("temp_cleanup_failed", extra={"error": type(exc).__name__})

def parse_classes(raw: str | None) -> list[str]:
    """Turn the `classes` query value into a list of target classes, in a fixed order."""
    allowed = ", ".join(TARGET_CLASSES)
    if raw is None:
        return list(TARGET_CLASSES)
    names = {name.strip().lower() for name in raw.split(",") if name.strip()}
    if not names:
        raise HTTPException(
            status_code=400, detail=f"Choose at least one class: {allowed}."
        )
    unknown = sorted(names - set(TARGET_CLASSES))
    if unknown:
        raise HTTPException(
            status_code=400,
            detail=f"Unknown class: {', '.join(unknown)}. Allowed: {allowed}.",
        )
    return [name for name in TARGET_CLASSES if name in names]


def transcode_to_h264(src: str, dst: str, request_id: str | None = None) -> None:
    """Re-encode an OpenCV mp4v file to H.264 so browsers can play it."""
    try:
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
        returncode = result.returncode
    except OSError:
        returncode = -1
    if returncode != 0:
        # ffmpeg's own output names temp paths, so only the exit code is logged.
        app_log.error(
            "video_encode_failed",
            extra={"request_id": request_id, "returncode": returncode},
        )
        raise HTTPException(
            status_code=500, detail="Could not encode output video."
        )


app = FastAPI(
    title="YOLO Web Application API",
    description="Backend API for image detection using YOLO",
    version="1.0.0",
)



@app.middleware("http")
async def request_context(request: Request, call_next):
    """Give every request an ID, time it, log one JSON line and count it."""
    request_id = request_id_from(request.headers.get("x-request-id"))
    request.state.request_id = request_id
    request.state.log_fields = {}
    start = time.perf_counter()
    try:
        response = await call_next(request)
    except Exception:
        app_log.exception(
            "unhandled_error",
            extra={"request_id": request_id, "route": request.url.path},
        )
        response = JSONResponse(
            status_code=500,
            content={"detail": "Internal server error.", "request_id": request_id},
        )
    latency_ms = round((time.perf_counter() - start) * 1000, 1)
    response.headers["X-Request-ID"] = request_id

    matched = request.scope.get("route")
    route = getattr(matched, "path", request.url.path)
    # Paths outside /api/ that match no route are browsers asking for
    # /favicon.ico, platform probes of "/" and bots: not API traffic.
    outside_api = matched is None and not request.url.path.startswith("/api/")
    if route not in UNCOUNTED_ROUTES:
        if outside_api:
            metrics.record_unmatched()
            level = logging.INFO
        else:
            metrics.record(response.status_code, latency_ms)
            level = (
                logging.ERROR if response.status_code >= 500
                else logging.WARNING if response.status_code >= 400
                else logging.INFO
            )
        access_log.log(
            level,
            "request",
            extra={
                "request_id": request_id,
                "method": request.method,
                "route": route,
                "status": response.status_code,
                "latency_ms": latency_ms,
                **request.state.log_fields,
            },
        )
    return response


# Added after the request middleware so it wraps it: error responses get CORS too.
app.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ORIGINS,
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=[
        "X-Processed-Frames", "X-Total-Detections", "X-Detection-Summary", "X-Request-ID",
    ],
)


@app.exception_handler(StarletteHTTPException)
async def http_error(request: Request, exc: StarletteHTTPException):
    return JSONResponse(
        status_code=exc.status_code,
        content={
            "detail": exc.detail,
            "request_id": getattr(request.state, "request_id", None),
        },
        headers=getattr(exc, "headers", None),
    )


@app.exception_handler(RequestValidationError)
async def validation_error(request: Request, exc: RequestValidationError):
    return JSONResponse(
        status_code=422,
        content={
            "detail": jsonable_encoder(exc.errors()),
            "request_id": getattr(request.state, "request_id", None),
        },
    )


def load_model() -> Detector | None:
    """Load the ONNX model; on failure keep the API up and report not ready."""
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), MODEL_NAME)
    try:
        detector = Detector(path)
    except Exception as exc:
        reason = "model file not found" if not os.path.exists(path) else type(exc).__name__
        app_log.error("model_load_failed", extra={"model": MODEL_NAME, "error": reason})
        return None
    app_log.info("model_loaded", extra={"model": MODEL_NAME})
    return detector


model = load_model()
app_log.info("startup", extra={"model": MODEL_NAME})


def require_model() -> Detector:
    if model is None:
        raise HTTPException(
            status_code=503,
            detail=(
                "Model is not loaded. Check MODEL_NAME and that the model "
                "file exists, then redeploy."
            ),
        )
    return model


@app.get("/health", status_code=status.HTTP_200_OK)
async def health_check():
    """Liveness: the web server answers."""
    return {"status": "healthy"}


@app.get("/ready")
async def ready():
    """Readiness: the model is loaded and requests can be served."""
    if model is None:
        return JSONResponse(
            status_code=503,
            content={"status": "not_ready", "reason": "model not loaded", "model": MODEL_NAME},
        )
    return {"status": "ready", "model": MODEL_NAME}


@app.get("/api/metrics")
async def get_metrics():
    """Basic signals since the process started (they reset on restart)."""
    return {**metrics.snapshot(), "model": MODEL_NAME, "model_loaded": model is not None}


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
    request: Request,
    file: UploadFile = File(...),
    confidence: float | None = None,
    classes: str | None = None,
):
    log_fields = request.state.log_fields
    log_fields.update(media_type=file.content_type, model=MODEL_NAME)

    if confidence is None:
        confidence = CONFIDENCE_DEFAULT

    if not 0 <= confidence <= 1:
        raise HTTPException(
            status_code=400, detail="Confidence must be between 0 and 1."
        )

    selected = parse_classes(classes)

    if file.content_type not in ["image/jpeg", "image/png", "image/jpg", "image/webp"]:
        raise HTTPException(
            status_code=400,
            detail="Invalid file type. Only JPG, PNG and WEBP are supported.",
        )

    detector = require_model()

    contents = await file.read(MAX_UPLOAD_BYTES + 1)
    log_fields["media_size_bytes"] = len(contents)
    if len(contents) > MAX_UPLOAD_BYTES:
        raise HTTPException(
            status_code=413,
            detail=f"File must be under {MAX_UPLOAD_BYTES // (1024 * 1024)} MB.",
        )
    if not contents:
        raise HTTPException(status_code=400, detail="Uploaded file is empty.")

    img = cv2.imdecode(np.frombuffer(contents, np.uint8), cv2.IMREAD_COLOR)
    if img is None:
        raise HTTPException(status_code=400, detail="Could not decode image file.")

    try:
        start_time = time.time()
        dets = [d for d in detector.detect(img, conf=confidence) if d.class_name in selected]
        processing_time = time.time() - start_time
        annotated_img = detector.annotate(img, dets)
    except Exception:
        app_log.exception(
            "inference_failed", extra={"request_id": request.state.request_id}
        )
        raise HTTPException(status_code=500, detail="Detection failed.")
    log_fields["detections"] = len(dets)

    detections = [
        {
            "class_id": d.class_id,
            "class_name": d.class_name,
            "confidence": round(d.confidence, 4),
            "box": {
                "xmin": round(d.box[0], 2),
                "ymin": round(d.box[1], 2),
                "xmax": round(d.box[2], 2),
                "ymax": round(d.box[3], 2),
            },
        }
        for d in dets
    ]

    counts = {name: 0 for name in selected}
    for d in dets:
        counts[d.class_name] += 1

    _, encoded_img = cv2.imencode(".jpg", annotated_img)
    encoded_b64 = base64.b64encode(encoded_img).decode("utf-8")

    return JSONResponse(content={
        "filename": file.filename,
        "processing_time_seconds": round(processing_time, 4),
        "classes": selected,
        "counts": counts,
        "total_detections": len(detections),
        "detections": detections,
        "annotated_image_base64": encoded_b64,
    })


@app.post("/api/detect/video")
def detect_video(
    request: Request,
    file: UploadFile = File(...),
    confidence: float | None = None,
    classes: str | None = None,
):
    log_fields = request.state.log_fields
    log_fields.update(media_type=file.content_type, model=MODEL_NAME)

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

    selected = parse_classes(classes)

    detector = require_model()

    temp_dir = tempfile.mkdtemp()
    input_path = os.path.join(temp_dir, "input.mp4")
    output_path = os.path.join(temp_dir, "output.mp4")

    cap = None
    writer = None
    counts = Counter()
    peak = {name: 0 for name in selected}

    try:
        contents = file.file.read(MAX_UPLOAD_BYTES + 1)
        log_fields["media_size_bytes"] = len(contents)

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

            try:
                dets = [
                    d for d in detector.detect(frame, conf=confidence)
                    if d.class_name in selected
                ]
                annotated_frame = detector.annotate(frame, dets)
            except Exception:
                app_log.exception(
                    "inference_failed",
                    extra={"request_id": request.state.request_id},
                )
                raise HTTPException(status_code=500, detail="Detection failed.")
            in_frame = Counter(d.class_name for d in dets)
            counts.update(in_frame)
            for name in selected:
                peak[name] = max(peak[name], in_frame[name])
            writer.write(annotated_frame)

            frames += 1

        cap.release()
        writer.release()

        if frames == 0:
            raise HTTPException(
                status_code=400,
                detail="Video contains no valid frames."
            )

        log_fields["frames"] = frames
        log_fields["detections"] = sum(counts.values())

        summary = {
            "classes": selected,
            "frames": frames,
            "max_per_frame": peak,
            "avg_per_frame": {name: round(counts[name] / frames, 2) for name in selected},
        }

        playable_path = os.path.join(temp_dir, "output_h264.mp4")
        transcode_to_h264(output_path, playable_path, request.state.request_id)

        return FileResponse(
            playable_path,
            media_type="video/mp4",
            filename="detected_video.mp4",
            headers={
                "X-Processed-Frames": str(frames),
                "X-Total-Detections": str(sum(counts.values())),
                "X-Detection-Summary": json.dumps(summary, separators=(",", ":")),
            },
            background=BackgroundTask(cleanup_temp_dir, temp_dir)
        )

    except Exception:
        if cap is not None:
            cap.release()

        if writer is not None:
            writer.release()

        cleanup_temp_dir(temp_dir)
        raise
