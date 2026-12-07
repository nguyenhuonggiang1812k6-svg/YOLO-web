# Backend tests & env config Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add pytest coverage for the image API, fix the broken-image 500, and drive model/limits/CORS from env vars.

**Architecture:** Settings are read once at import in `backend/main.py` as module constants. Tests use FastAPI `TestClient` against the real `yolov8n.pt` model; `bus.jpg` comes from `ultralytics.utils.ASSETS`.

**Tech Stack:** FastAPI, Ultralytics YOLO, pytest, httpx.

**Spec:** `docs/superpowers/specs/2026-12-07-backend-tests-config-design.md`

## Global Constraints
- Real YOLO model in tests, no mocks.
- Env vars: `MODEL_NAME` (default `yolov8n.pt`), `CONFIDENCE_DEFAULT` (default `0.25`), `MAX_UPLOAD_SIZE_MB` (default `20`), `CORS_ORIGINS` (comma-separated, default `http://localhost:5173,http://localhost:3000`).
- `MAX_UPLOAD_SIZE_MB` applies to both image and video (my call: default 20 to match nginx `client_max_body_size 21M`; `.env.example` changes 25 → 20).
- No frontend, logging or CI changes.

## Review Focus
1. Empty (0-byte) image upload → 400, not 500. (Task 2)
2. `confidence` outside 0–1 on image endpoint → 400. (Task 2)
3. Request from an origin not in `CORS_ORIGINS` gets no `access-control-allow-origin` header. (Task 3)
4. Video over the size limit still → 413 using the shared limit. (Task 3, covered by reading the same constant; manual check in Docker run)
5. Missing `confidence` uses `CONFIDENCE_DEFAULT`. (Task 3)

---

### Task 1: Test harness + baseline tests

**Files:**
- Create: `backend/requirements-dev.txt` (`-r requirements.txt`, `pytest`, `httpx`)
- Create: `backend/tests/conftest.py` — session fixture `client` (TestClient(main.app)), fixture `bus_jpg_bytes`
- Create: `backend/tests/test_api.py`
- Create: `backend/pytest.ini` (`testpaths = tests`, `pythonpath = .`)

- [ ] Tests: `test_health_ok` (200, `{"status": "healthy"}`); `test_detect_image_valid` (bus.jpg → 200, `total_detections > 0`, `total_detections == len(detections)`, each detection has `class_name`, `confidence` in [0,1], `box` keys xmin/ymin/xmax/ymax, `processing_time_seconds >= 0`, `annotated_image_base64` decodes to bytes starting `\xff\xd8`, at least one `class_name == "person"`); `test_detect_image_rejects_text_file` (`.txt`, `text/plain` → 400).
- [ ] Run `cd backend && pytest -v` → 3 PASS (characterises current behaviour).
- [ ] Commit `test(backend): add pytest harness and baseline API tests`.

### Task 2: Clear 4xx for bad image input

**Files:** Modify `backend/main.py` (`detect_image`); Test `backend/tests/test_api.py`

- [ ] Tests: `test_detect_image_corrupt_returns_400` (b"not an image" as image/jpeg → 400); `test_detect_image_empty_returns_400` (b"" → 400); `test_detect_image_bad_confidence_returns_400` (`?confidence=1.5` → 400).
- [ ] Run → FAIL (500 / 200).
- [ ] Fix: add `except HTTPException: raise` before the generic `except Exception`; validate `0 <= confidence <= 1`; move `import time` to top.
- [ ] Run → all PASS. Commit `fix(backend): return 400 for corrupt or empty images`.

### Task 3: Env-driven config, size limit, CORS

**Files:** Modify `backend/main.py`, `.env.example`, `compose.yaml`; Test `backend/tests/test_api.py`

**Produces:** module constants in `main.py`: `MODEL_NAME: str`, `CONFIDENCE_DEFAULT: float`, `MAX_UPLOAD_BYTES: int`, `CORS_ORIGINS: list[str]`.

- [ ] Tests: `test_detect_image_too_large_returns_413` (monkeypatch `main.MAX_UPLOAD_BYTES = 1000`, upload bus.jpg → 413); `test_cors_allows_frontend_origin` (OPTIONS preflight with `Origin: http://localhost:5173` → header equals that origin); `test_cors_blocks_other_origin` (`Origin: http://evil.example` → header absent); `test_settings_defaults` (`MODEL_NAME == "yolov8n.pt"`, `CONFIDENCE_DEFAULT == 0.25`, `MAX_UPLOAD_BYTES == 20*1024*1024`).
- [ ] Run → FAIL.
- [ ] Implement: read env with `os.getenv`; `YOLO(MODEL_NAME)`; image/video read limit `MAX_UPLOAD_BYTES` checked at call time (read `MAX_UPLOAD_BYTES + 1` bytes); endpoint `confidence: float | None = None` → default `CONFIDENCE_DEFAULT`; CORSMiddleware `allow_origins=CORS_ORIGINS`, `allow_credentials=False`, `expose_headers=["X-Processed-Frames","X-Total-Detections"]`. Add `CORS_ORIGINS` to `.env.example` and compose; set `MAX_UPLOAD_SIZE_MB=20`.
- [ ] Run full suite → all PASS. Commit `feat(backend): read model, limits and CORS origins from env`.

### Task 4: Real run check
- [ ] `docker compose up --build -d`; both containers `healthy`.
- [ ] In browser (Playwright) at http://localhost:3000: upload bus.jpg and a short MP4, screenshot results; upload a .txt and screenshot the error.
- [ ] Send screenshots + pytest output to the user; push only on their OK.
