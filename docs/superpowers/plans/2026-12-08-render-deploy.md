# Week 5 Render Deployment Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** Make the app deployable on Render's free plan (backend Docker service + frontend static site) with documented limits.

**Architecture:** Backend keeps one FastAPI file; two new env settings bound video work. Frontend gets one `api.js` module with the base URL. `render.yaml` describes both services.

**Tech Stack:** FastAPI, Ultralytics, pytest; React + Vite; Render Blueprint.

**Spec:** docs/superpowers/specs/2026-12-08-render-deploy-design.md

## Global Constraints

- Defaults keep current local behaviour: `MAX_VIDEO_SECONDS=10`, `VIDEO_FRAME_STEP=1`, `VITE_API_URL` empty.
- Cloud values: `MAX_VIDEO_SECONDS=5`, `VIDEO_FRAME_STEP=3`, `MAX_UPLOAD_SIZE_MB=10`.
- Commits authored by the user, no AI trailers. No push without the user's approval.

## Review Focus

- `VIDEO_FRAME_STEP` larger than the video length: still returns at least one frame.
- `VIDEO_FRAME_STEP` < 1 or non-numeric env: clamp to 1 rather than crash.
- Output video fps when step > 1 must stay >= 1.
- Duration check counts source frames, not processed frames.
- `VITE_API_URL` with a trailing slash must not produce `//api`.

### Task 1: Backend video limits

**Files:** Modify `backend/main.py`; Test `backend/tests/test_api.py`

- [ ] Tests: `test_video_settings_defaults` (clean subprocess prints `10 1`); `test_detect_video_rejects_longer_than_max_seconds` (monkeypatch `main.MAX_VIDEO_SECONDS=1`, 20 frames at 10 fps → 400 mentioning "1 seconds"); `test_detect_video_frame_step_skips_frames` (monkeypatch `main.VIDEO_FRAME_STEP=3`, 10 frames → `x-processed-frames == "4"`, output still h264).
- [ ] Run, expect FAIL (AttributeError / 200 / "10").
- [ ] Implement `MAX_VIDEO_SECONDS: int`, `VIDEO_FRAME_STEP: int` (max(1, …)); loop counts source frames, runs YOLO on `index % step == 0`, writer fps = `max(1.0, fps / step)`.
- [ ] Run full backend suite + ruff, expect all pass.
- [ ] Commit.

### Task 2: Docker for Render

**Files:** Modify `backend/Dockerfile`, `.env.example`, `compose.yaml`

- [ ] CPU torch install line before requirements; `CMD` uses `sh -c "uvicorn ... --port ${PORT:-8000}"`.
- [ ] Add the two env vars to `.env.example` and compose.
- [ ] Verified by CI docker job (no network locally).

### Task 3: Frontend API base URL

**Files:** Create `frontend/src/api.js`; Modify `frontend/src/App.jsx`, `frontend/src/VideoDetection.jsx`

- [ ] `export const API_BASE = (import.meta.env.VITE_API_URL ?? "").replace(/\/+$/, "")`; both calls use `${API_BASE}/api/detect/...`.
- [ ] Verify: `VITE_API_URL=https://example-backend.onrender.com/ npm run build` then grep dist for `https://example-backend.onrender.com/api/detect` ; plain build has no `onrender`. Lint 0 errors.
- [ ] Commit.

### Task 4: render.yaml + docs

**Files:** Create `render.yaml`, `docs/deployment.md`; Modify `README.md`

- [ ] Blueprint per spec (field names checked against Render docs).
- [ ] Deployment guide + README "Limits" section.
- [ ] Commit.
