# Week 5: Deploy to Render (design)

## Why

Week 5 of the course asks for a public, working deployment: anyone can open the
web app without local setup, image detection and a short video work in the
cloud, `/health` is the health check, deploys only happen after CI passes, no
secret is exposed, and a deployment guide explains env vars, limits and rollback.

## Goals

- Live frontend URL and live backend `/health` URL on Render's free plan.
- Image detection and a short video work end to end in the cloud.
- Render deploys `main` only after the GitHub CI checks pass.
- README and `docs/deployment.md` state the limits and the rollback steps.

## Non-goals

- Paid plans, custom domains, GPU.
- Changing how the app runs locally or with `docker compose` (must keep working).

## Constraints (Render free plan)

- 512 MB RAM and a small shared CPU: inference is slow, memory is tight.
- The web service sleeps after 15 minutes idle; the first request after that
  waits about a minute (cold start).
- Disk is temporary: nothing is stored between requests (we already use temp dirs).
- Render sets `PORT`; the container must listen on it.

## Approaches

1. **Backend = Docker web service, frontend = Static Site (chosen).** The static
   site is free, never sleeps and is served over a CDN. The browser calls the
   backend URL directly, so the frontend needs `VITE_API_URL` at build time and the
   backend must allow the frontend domain in `CORS_ORIGINS`.
2. Both as Docker web services, nginx in the frontend proxies `/api` to the
   backend. No CORS work, but the frontend also sleeps, so users wait for two cold
   starts. Rejected.
3. Static site with a Render rewrite rule `/api/*` to the backend. Hides the
   backend URL, but the course asks to configure the frontend with the public
   backend URL and verify CORS. Rejected.

## Design

**Backend**
- Dockerfile installs CPU-only `torch`/`torchvision` from the PyTorch CPU index
  before `requirements.txt`, so pip does not pull the multi-GB CUDA build.
- Start command listens on `${PORT:-8000}` (works on Render and locally).
- New env settings, read like the existing ones:
  - `MAX_VIDEO_SECONDS` (default 10): longer videos get HTTP 400.
  - `VIDEO_FRAME_STEP` (default 1): run YOLO on every Nth frame and write the
    output at `fps / N`, so a short video finishes in reasonable time on a slow CPU.
  - Cloud values: `MAX_VIDEO_SECONDS=5`, `VIDEO_FRAME_STEP=3`, `MAX_UPLOAD_SIZE_MB=10`.
- `CORS_ORIGINS` on Render = the static site's `https://...onrender.com` URL.

**Frontend**
- One small module exports `API_BASE = import.meta.env.VITE_API_URL ?? ""`.
  Image and video calls use `${API_BASE}/api/detect/...`. Empty means same origin,
  so local dev and docker compose behave as today.

**Render setup (`render.yaml` Blueprint, region Singapore)**
- `yolo-web-backend`: `runtime: docker`, `plan: free`, `healthCheckPath: /health`,
  `autoDeployTrigger: checksPass`, env vars above; `CORS_ORIGINS` is `sync: false`
  (typed in the dashboard).
- `yolo-web-frontend`: `runtime: static`, build `npm ci && npm run build` in
  `frontend`, publish `dist`, `autoDeployTrigger: checksPass`, `VITE_API_URL` is
  `sync: false`.
- No secrets exist in this app. Values that differ per environment live in the
  Render dashboard, never in code.

**Docs**
- `docs/deployment.md`: services, env vars, health check, limits, how to deploy,
  how to roll back (Render "Rollback" on a previous deploy, or revert the commit on
  `main`), and that a deploy failing its health check does not replace the live one.
- README: live links and a "Limits" section (cold start, 5 s video, 10 MB upload).

## Tests (written first)

- Video longer than `MAX_VIDEO_SECONDS` returns 400.
- `VIDEO_FRAME_STEP=3` processes about a third of the frames (`X-Processed-Frames`).
- Settings defaults for the two new env vars.
- Frontend: build with `VITE_API_URL` set and check the URL appears in the bundle.

## Risks

- 512 MB may still be too little for torch + YOLO. If Render kills the service for
  memory, we document it and fall back to a smaller input size (`imgsz=320`).
- Exact Render field names are checked against the Render docs while building.

## Left to the builder

Names of helper functions, exact wording of docs, test file layout.
