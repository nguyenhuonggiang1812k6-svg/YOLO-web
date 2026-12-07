# Tuần 4: CI/CD với GitHub Actions

## Mục đích
Mỗi PR tự kiểm tra (lint, test, build image); merge vào main thì tự đẩy image lên GHCR.

## Mục tiêu
- `.github/workflows/ci.yml` (trigger: pull_request, push main):
  - backend: Python 3.10 (khớp Dockerfile), torch CPU, `ruff check`, `pytest`; cache pip.
  - frontend: Node 20, `npm ci`, `npm run lint`, `npm run build`; cache npm.
  - docker: build 2 image (không push) bằng buildx, cache layer kiểu gha.
- `.github/workflows/build-and-publish.yml` (trigger: push main, tag `v*`):
  - đăng nhập GHCR bằng `GITHUB_TOKEN` (không dùng mật khẩu), quyền `packages: write`.
  - đẩy `ghcr.io/<owner>/yolo-web-backend` và `-frontend`, tag: `latest`, `sha-<7 ký tự>`, và `vX.Y.Z` khi có tag.
- Badge CI trong README (README đầy đủ để cuối tuần 7).

## Không làm
Test frontend (tuần 7), deploy (tuần 5), ruff format (code hiện dùng nhiều kiểu thụt lề), sửa Dockerfile.

## Quyết định (của mình, có thể đổi)
- Registry: **GHCR** (không cần tài khoản/mật khẩu thêm).
- Lint Python: `ruff check` (nhanh, ít cấu hình).
- Test chạy với model YOLO thật; CI tải `yolov8n.pt` (~6 MB) mỗi lần.

## Việc của bạn (trên GitHub, mình không làm được)
Settings → Branches → bảo vệ `main`, bắt buộc status check `backend`, `frontend`, `docker` phải qua trước khi merge.

## Kiểm tra
Workflow chỉ chạy thật trên GitHub: mở PR, xem Actions xanh; rồi merge và xem image xuất hiện ở tab Packages.
