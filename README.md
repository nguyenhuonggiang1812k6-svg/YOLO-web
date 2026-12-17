# YOLO-web: đếm người và phương tiện
[![CI](https://github.com/nguyenhuonggiang1812k6-svg/YOLO-web/actions/workflows/ci.yml/badge.svg)](https://github.com/nguyenhuonggiang1812k6-svg/YOLO-web/actions/workflows/ci.yml)

Ứng dụng web đếm người và phương tiện (xe đạp, ô tô, xe máy, xe buýt, xe tải) trong ảnh và video ngắn bằng YOLOv8. Người dùng tải ảnh hoặc video MP4 lên, chọn loại cần đếm và độ tin cậy, rồi xem ảnh/video đã vẽ khung, bảng số lượng từng loại và tải bản tóm tắt CSV.

- Trang web: https://yolo-web-frontend.onrender.com
- Backend: https://yolo-web-backend.onrender.com (xem [API](#5-api))
- Image Docker: `ghcr.io/nguyenhuonggiang1812k6-svg/yolo-web-backend` và `ghcr.io/nguyenhuonggiang1812k6-svg/yolo-web-frontend`

> Backend trên gói Free của Render ngủ sau 15 phút không dùng. Lần mở đầu tiên phải chờ khoảng 1 phút.

## Mục lục

1. [Tổng quan](#1-tổng-quan)
2. [Kiến trúc](#2-kiến-trúc)
3. [Chạy ở máy (không Docker)](#3-chạy-ở-máy-không-docker)
4. [Chạy bằng Docker Compose](#4-chạy-bằng-docker-compose)
5. [API](#5-api)
6. [CI/CD](#6-cicd)
7. [Triển khai](#7-triển-khai)
8. [Theo dõi (monitoring)](#8-theo-dõi-monitoring)
9. [Gỡ lỗi](#9-gỡ-lỗi)
10. [Giới hạn](#10-giới-hạn)
11. [Hướng phát triển](#11-hướng-phát-triển)

## 1. Tổng quan

### Thành viên

| Thành viên | Phần việc |
|---|---|
| Nguyễn Thị Hương Giang | Làm một mình toàn bộ dự án: backend FastAPI và model, frontend React, test, Docker, CI/CD, triển khai Render, log và theo dõi, tài liệu |

### Tính năng

- Nhận diện trên **ảnh** (JPG, PNG, WEBP) và **video MP4 ngắn**.
- **Lọc theo loại**: chọn một hoặc nhiều loại trong 6 loại người, xe đạp, ô tô, xe máy, xe buýt, xe tải.
- **Đếm số lượng**: ảnh có bảng số lượng từng loại; video có số nhiều nhất cùng lúc trong một khung và trung bình mỗi khung.
- **Chỉnh độ tin cậy** (confidence) bằng thanh trượt.
- **Tải tóm tắt CSV** (tên file, thời điểm, độ tin cậy, số lượng từng loại). File có BOM UTF-8 nên Excel hiện đúng tiếng Việt.
- Thông báo lỗi có **mã request** để tra log ở backend.

### Công nghệ

| Phần | Công nghệ |
|---|---|
| Frontend | React 19, Vite, axios; test bằng Vitest, lint bằng oxlint |
| Backend | Python, FastAPI, Uvicorn, OpenCV, NumPy; test bằng pytest, lint bằng ruff |
| Model | YOLOv8n (bộ dữ liệu COCO) xuất sang ONNX, chạy bằng ONNX Runtime trên CPU |
| Video | OpenCV đọc/ghi khung hình, ffmpeg (imageio-ffmpeg) chuyển sang H.264 để trình duyệt phát được |
| Container | Docker, Docker Compose, nginx (phục vụ frontend và chuyển `/api/` sang backend) |
| CI/CD | GitHub Actions, GitHub Container Registry (GHCR) |
| Cloud | Render: backend là Web Service (Docker), frontend là Static Site |

### Cấu trúc thư mục

```text
YOLO-web/
├── backend/                 FastAPI + model
│   ├── main.py              các endpoint, kiểm tra đầu vào, đếm, log mỗi request
│   ├── detector.py          chạy YOLOv8n bằng ONNX Runtime, vẽ khung
│   ├── observability.py     log JSON, request ID, số liệu /api/metrics
│   ├── yolov8n.onnx         file model
│   ├── tests/               test pytest (ảnh mẫu tests/assets/bus.jpg)
│   └── Dockerfile
├── frontend/                React + Vite
│   ├── src/App.jsx          trang ảnh
│   ├── src/VideoDetection.jsx  trang video
│   ├── src/CountPanel.jsx   ô chọn loại, bảng số lượng, nút tải CSV
│   ├── src/counting.js      danh sách loại, đọc tóm tắt video, tạo CSV
│   ├── src/api.js           địa chỉ backend, đọc lỗi kèm mã request
│   ├── nginx.conf
│   └── Dockerfile
├── compose.yaml             chạy cả hai bằng Docker Compose
├── render.yaml              cấu hình Render (Blueprint)
├── .github/workflows/       ci.yml, build-and-publish.yml
└── docs/                    triển khai, gỡ lỗi, báo cáo sự cố, thiết kế
```

## 2. Kiến trúc

```mermaid
flowchart LR
    user["Trình duyệt"]
    dev["Lập trình viên"]

    subgraph gh["GitHub"]
        repo["Repo YOLO-web<br/>nhánh main được bảo vệ"]
        ci["GitHub Actions<br/>test, lint, build image"]
        ghcr["GHCR<br/>yolo-web-backend<br/>yolo-web-frontend"]
    end

    subgraph render["Render (cloud)"]
        fe["Frontend<br/>React build tĩnh<br/>Static Site"]
        be["Backend FastAPI<br/>Docker, gói Free"]
        yolo["YOLOv8n ONNX<br/>ONNX Runtime, CPU"]
    end

    dev -->|"nhánh + pull request"| repo
    repo -->|"mỗi PR và mỗi lần merge"| ci
    ci -->|"merge vào main: đẩy image"| ghcr
    ci -.->|"check xanh thì mới deploy"| render
    repo -->|"Render build từ mã nguồn"| fe
    repo -->|"Render build từ mã nguồn"| be
    user -->|"1. tải trang"| fe
    user -->|"2. POST /api/detect/...<br/>(địa chỉ trong VITE_API_URL)"| be
    be -->|"ảnh/khung hình"| yolo
    yolo -->|"khung, loại, độ tin cậy"| be
```

- **Frontend** và **backend** là hai dịch vụ riêng, chỉ nói chuyện qua API HTTP ở [mục 5](#5-api). Frontend không biết gì về model; backend không biết gì về giao diện.
- Trên Render, trình duyệt gọi thẳng backend theo địa chỉ `VITE_API_URL` (gắn vào lúc build frontend). Backend chỉ nhận request từ địa chỉ frontend nhờ CORS (`CORS_ORIGINS`).
- Khi chạy bằng Docker Compose, trình duyệt chỉ nói chuyện với nginx ở cổng 3000. nginx trả trang web và chuyển mọi đường dẫn `/api/` sang container backend.
- Image trên GHCR dùng để chạy lại đúng bản đã qua CI ở bất kỳ máy nào có Docker. Render không lấy image từ GHCR mà tự build từ mã nguồn trên nhánh `main`.

Một request nhận diện ảnh đi như sau:

```mermaid
sequenceDiagram
    participant B as Trình duyệt
    participant F as Frontend (React)
    participant A as Backend (FastAPI)
    participant M as YOLOv8n (ONNX Runtime)
    B->>F: chọn ảnh, chọn loại, bấm nhận diện
    F->>A: POST /api/detect/image?confidence=0.25&classes=person,car
    A->>A: gán X-Request-ID, kiểm tra loại file, cỡ file, tham số
    A->>M: ảnh đã giải mã
    M-->>A: danh sách khung + loại + độ tin cậy
    A->>A: lọc theo loại đã chọn, đếm, vẽ khung, ghi 1 dòng log JSON
    A-->>F: JSON: counts, detections, ảnh đã vẽ (base64)
    F-->>B: ảnh kết quả, bảng số lượng, nút tải CSV
```

## 3. Chạy ở máy (không Docker)

Cần: Python 3.10 trở lên, Node.js 20 trở lên, Git.

```bash
git clone https://github.com/nguyenhuonggiang1812k6-svg/YOLO-web.git
cd YOLO-web
```

### Backend (terminal thứ nhất)

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt
uvicorn main:app --reload --port 8000
```

Mở http://localhost:8000/ready, thấy `{"status":"ready","model":"yolov8n.onnx"}` là backend đã nạp xong model.

### Frontend (terminal thứ hai)

```bash
cd frontend
npm ci
VITE_API_URL=http://localhost:8000 npm run dev
```

Mở http://localhost:5173. `VITE_API_URL` cho frontend biết backend ở đâu. Backend mặc định cho phép `http://localhost:5173` gọi tới (CORS).

### Chạy test

```bash
# trong backend/, đã bật .venv
pip install ruff
ruff check .
pytest -q

# trong frontend/
npm run lint
npm test
npm run build
```

Backend có test cho API, cho model và cho phần log/số liệu. `tests/test_counting.py` kiểm tra phần đếm: ảnh `bus.jpg` phải ra 4 người và 1 xe buýt, lọc chỉ "bus" thì chỉ còn xe buýt, loại không hợp lệ thì trả lỗi 400. Frontend có test cho `api.js` (đọc lỗi kèm mã request) và `counting.js` (chọn loại, đọc tóm tắt video, tạo CSV).

### Biến môi trường của backend

Xem [`.env.example`](.env.example). Các giá trị mặc định khi chạy ở máy:

| Biến | Mặc định | Ý nghĩa |
|---|---|---|
| `MODEL_NAME` | `yolov8n.onnx` | file model trong `backend/` |
| `CONFIDENCE_DEFAULT` | `0.25` | độ tin cậy khi request không gửi `confidence` |
| `MAX_UPLOAD_SIZE_MB` | `20` | cỡ file tối đa (giữ ≤ 21 vì nginx chặn từ 21MB) |
| `MAX_VIDEO_SECONDS` | `10` | video dài hơn bị từ chối |
| `VIDEO_FRAME_STEP` | `1` | nhận diện 1 trên N khung hình |
| `CORS_ORIGINS` | `http://localhost:5173,http://localhost:3000` | địa chỉ frontend được phép gọi API |
| `LOG_LEVEL` | `INFO` | mức log |

## 4. Chạy bằng Docker Compose

Cần Docker và Docker Compose.

```bash
cp .env.example .env               # không bắt buộc, để đổi giới hạn
docker compose up --build
```

- Trang web: http://localhost:3000
- Backend trực tiếp: http://localhost:8000/ready

`docker compose ps` phải thấy backend `healthy` (Docker tự gọi `/ready` mỗi 30 giây). Frontend chỉ khởi động sau khi backend healthy. Xem log JSON của backend bằng `docker compose logs -f backend`. Dừng bằng `docker compose down`.

### Dùng image có sẵn trên GHCR

Mỗi lần merge vào `main`, CI build và đẩy image lên GitHub Container Registry. Ai cũng tải được, không cần đăng nhập:

```bash
docker pull ghcr.io/nguyenhuonggiang1812k6-svg/yolo-web-backend:latest
docker pull ghcr.io/nguyenhuonggiang1812k6-svg/yolo-web-frontend:latest
```

| Tag | Ý nghĩa |
|---|---|
| `latest` | bản mới nhất trên `main` |
| `sha-<7 ký tự>` | đúng một commit, dùng để quay về bản cũ |
| `1.0.0` | khi đẩy tag `v1.0.0` |

## 5. API

Địa chỉ gốc: `https://yolo-web-backend.onrender.com` trên cloud, `http://localhost:8000` khi chạy ở máy.

| Phương thức | Đường dẫn | Dùng để |
|---|---|---|
| `GET` | `/health` | backend còn sống: `{"status":"healthy"}` |
| `GET` | `/ready` | model đã nạp: `200 {"status":"ready","model":"yolov8n.onnx"}`, chưa nạp thì `503 {"status":"not_ready", ...}` |
| `GET` | `/api/limits` | giới hạn hiện tại: `max_upload_mb`, `max_video_seconds`, `max_video_width`, `max_video_height` |
| `GET` | `/api/metrics` | số liệu từ lúc backend khởi động (xem [mục 8](#8-theo-dõi-monitoring)) |
| `POST` | `/api/detect/image` | nhận diện và đếm trên ảnh |
| `POST` | `/api/detect/video` | nhận diện và đếm trên video MP4 |

### Tham số chung của hai endpoint nhận diện

| Tham số | Ở đâu | Bắt buộc | Giá trị |
|---|---|---|---|
| `file` | form `multipart/form-data` | có | ảnh `image/jpeg`, `image/png`, `image/webp`; video `video/mp4` |
| `confidence` | query | không | số từ 0 đến 1, mặc định `0.25` |
| `classes` | query | không | danh sách cách nhau bởi dấu phẩy, trong `person`, `bicycle`, `car`, `motorcycle`, `bus`, `truck`. Không gửi thì đếm cả 6 loại. Không phân biệt hoa thường, bỏ trùng |

### `POST /api/detect/image`

```bash
curl -F "file=@backend/tests/assets/bus.jpg;type=image/jpeg" \
  "http://localhost:8000/api/detect/image?confidence=0.3&classes=person,bus"
```

Trả về `200` với JSON (rút gọn):

```json
{
  "filename": "bus.jpg",
  "processing_time_seconds": 0.0915,
  "classes": ["person", "bus"],
  "counts": {"person": 4, "bus": 1},
  "total_detections": 5,
  "detections": [
    {
      "class_id": 0,
      "class_name": "person",
      "confidence": 0.8902,
      "box": {"xmin": 670.45, "ymin": 380.56, "xmax": 809.92, "ymax": 879.65}
    }
  ],
  "annotated_image_base64": "/9j/4AAQSkZJRgABAQAA..."
}
```

- `counts` luôn có đủ các loại đã chọn, loại không thấy thì là `0`.
- `box` tính bằng pixel trên ảnh gốc.
- `annotated_image_base64` là ảnh JPG đã vẽ khung, mã hoá base64.

### `POST /api/detect/video`

```bash
curl -D headers.txt -o ketqua.mp4 \
  -F "file=@video.mp4;type=video/mp4" \
  "http://localhost:8000/api/detect/video?classes=person,bus"
```

Trả về `200`, nội dung là file `detected_video.mp4` (H.264) đã vẽ khung. Kết quả đếm nằm ở header:

| Header | Ví dụ | Ý nghĩa |
|---|---|---|
| `X-Processed-Frames` | `10` | số khung hình đã nhận diện |
| `X-Total-Detections` | `50` | tổng số khung (box) trên mọi khung hình |
| `X-Detection-Summary` | `{"classes":["person","bus"],"frames":10,"max_per_frame":{"person":4,"bus":1},"avg_per_frame":{"person":4.0,"bus":1.0}}` | nhiều nhất cùng lúc và trung bình mỗi khung, theo từng loại |

Video phải là MP4, độ phân giải tối đa 1280x720, không dài quá `MAX_VIDEO_SECONDS`.

### Lỗi

Mọi lỗi trả JSON cùng một dạng, kèm mã request:

```json
{"detail": "Unknown class: cat. Allowed: person, bicycle, car, motorcycle, bus, truck.", "request_id": "c6546321ba0a"}
```

| Mã | Khi nào |
|---|---|
| `400` | sai loại file, file rỗng, ảnh hỏng, `confidence` ngoài 0 đến 1, `classes` rỗng hoặc có loại lạ, video quá dài, quá lớn hoặc không có khung hình |
| `413` | file lớn hơn `MAX_UPLOAD_SIZE_MB` |
| `422` | thiếu trường `file` |
| `500` | lỗi khi nhận diện hoặc khi mã hoá video |
| `503` | model chưa nạp được |

Mọi response đều có header `X-Request-ID`. Frontend hiện mã này trong thông báo lỗi, ví dụ "(mã: c6546321ba0a)", để tìm đúng dòng log ở backend.

## 6. CI/CD

```mermaid
flowchart LR
    a["Nhánh tính năng"] --> b["Pull request vào main"]
    b --> c{"CI: 4 check"}
    c -->|"đỏ: sửa và push lại"| a
    c -->|"xanh + review"| d["Merge vào main"]
    d --> e["Build and publish images<br/>đẩy lên GHCR"]
    d --> f["Render chờ check xanh,<br/>build và deploy"]
    f --> g["/ready trả 200 thì<br/>chuyển người dùng sang bản mới"]
```

1. Mỗi thay đổi làm trên một nhánh riêng và mở pull request vào `main`.
2. [`ci.yml`](.github/workflows/ci.yml) chạy 4 check trên mỗi pull request:
   - `backend`: `ruff check .` và `pytest -q` (Python 3.10).
   - `frontend`: `npm run lint`, `npm test`, `npm run build` (Node 20).
   - `docker (backend)` và `docker (frontend)`: build image để chắc Dockerfile còn chạy.
3. Nhánh `main` được bảo vệ: phải qua pull request và đủ 4 check xanh mới merge được.
4. Sau khi merge, [`build-and-publish.yml`](.github/workflows/build-and-publish.yml) build cả hai image và đẩy lên GHCR với tag `latest` và `sha-<commit>`. Đẩy tag `v*` thì có thêm tag phiên bản.
5. Render theo dõi nhánh `main`. Nhờ `autoDeployTrigger: checksPass` trong [`render.yaml`](render.yaml), Render chỉ deploy khi CI của commit đó đã xanh.

## 7. Triển khai

Cả hai dịch vụ được mô tả trong [`render.yaml`](render.yaml) và tạo bằng Render Blueprint:

| Dịch vụ | Loại | Địa chỉ |
|---|---|---|
| `yolo-web-backend` | Web Service (Docker), gói Free, Singapore | https://yolo-web-backend.onrender.com |
| `yolo-web-frontend` | Static Site | https://yolo-web-frontend.onrender.com |

Cấu hình trên cloud khác ở máy để chạy được trên CPU yếu và RAM 512MB: file tối đa 10MB, video tối đa 5 giây, nhận diện 1 trên 3 khung hình (`VIDEO_FRAME_STEP=3`).

Các bước triển khai lần đầu, danh sách biến môi trường, cách quay về bản cũ (rollback) và lý do dùng ONNX thay cho PyTorch: xem [docs/deployment.md](docs/deployment.md).

## 8. Theo dõi (monitoring)

| Tín hiệu | Xem ở đâu |
|---|---|
| Backend còn sống | `GET /health` |
| Model đã sẵn sàng | `GET /ready`. Render và Docker dùng endpoint này làm health check |
| Số request, tỉ lệ lỗi, độ trễ, RAM | `GET /api/metrics` |
| CPU, RAM, số lần khởi động lại | Render: trang dịch vụ, tab **Metrics** và **Events** |
| Log từng request | Render: tab **Logs**; ở máy: terminal chạy uvicorn hoặc `docker compose logs -f backend` |

`/api/metrics` trả về (ví dụ khi chạy ở máy, sau 1 ảnh thành công, 1 ảnh lỗi 400 và 1 video):

```json
{
  "uptime_seconds": 94.2,
  "requests_total": 3,
  "client_errors_total": 1,
  "server_errors_total": 0,
  "unmatched_requests_total": 0,
  "error_rate": 0.3333,
  "latency_ms": {"avg": 378.9, "p95": 1014.5, "max": 1014.5},
  "memory_rss_mb": 192.6,
  "model": "yolov8n.onnx",
  "model_loaded": true
}
```

Số liệu nằm trong bộ nhớ, nên về 0 mỗi khi backend khởi động lại. `unmatched_requests_total` đếm riêng các request không thuộc API (như `/favicon.ico` hay bot gọi `/`) để chúng không làm sai tỉ lệ lỗi.

Mỗi request ghi đúng một dòng log JSON:

```json
{"ts": "2026-12-17T12:57:20.945+00:00", "level": "INFO", "logger": "yolo.access", "message": "request", "request_id": "a091edb4b56f", "method": "POST", "route": "/api/detect/image", "status": 200, "latency_ms": 120.9, "media_type": "image/jpeg", "media_size_bytes": 137419, "model": "yolov8n.onnx", "detections": 5}
```

Log không bao giờ ghi nội dung file, tên file người dùng tải lên hay đường dẫn tạm. Lỗi 4xx ghi mức `WARNING`, lỗi 5xx ghi mức `ERROR`. Lỗi khi chạy model ghi thêm traceback để biết lỗi ở dòng nào; lỗi mã hoá video ghi mã thoát (`returncode`) của ffmpeg.

## 9. Gỡ lỗi

Quy trình chung: **tái hiện lỗi → thu bằng chứng → khoanh vùng (trình duyệt, frontend, mạng, backend, model, cloud) → sửa → viết test → ghi lại**.

Lần theo một request lỗi:

1. Trên trang web, thông báo lỗi có mã, ví dụ "(mã: d40e087f80d1)".
2. Render → `yolo-web-backend` → **Logs**, tìm mã đó.
3. Dòng log cho biết đường dẫn, mã lỗi, loại file, cỡ file, độ trễ.

| Triệu chứng | Nguyên nhân hay gặp |
|---|---|
| Trang web báo "không kết nối được backend" | sai `VITE_API_URL`, hoặc backend đang ngủ (chờ 1 phút rồi thử lại) |
| Console trình duyệt báo lỗi CORS | `CORS_ORIGINS` của backend không có địa chỉ frontend |
| Video tải lên báo lỗi định dạng | không phải MP4, hoặc lớn hơn 1280x720 |
| Lỗi 413 | file vượt giới hạn trong `/api/limits` |
| Render báo backend khởi động lại liên tục | hết RAM, xem tab **Metrics** |
| `/ready` trả 503 | thiếu hoặc sai file model |

Chi tiết từng tình huống: [docs/troubleshooting.md](docs/troubleshooting.md). Một sự cố thật đã xử lý từ đầu đến cuối (tỉ lệ lỗi 0.8 do `/favicon.ico` bị tính là lỗi): [docs/incident-report.md](docs/incident-report.md).

## 10. Giới hạn

- **Độ chính xác chưa cao với giao thông Việt Nam.** YOLOv8n là model nhỏ nhất, học trên bộ COCO. Thử với một ảnh giao thông đông ở TP.HCM, ứng dụng đếm được 34 đối tượng (9 người, 14 ô tô, 5 xe máy, 2 xe buýt, 4 xe tải) nhưng bỏ sót nhiều xe máy nhỏ ở xa và xe máy bị che khuất.
- **Video không đếm được số xe đi qua.** Ứng dụng nhận diện từng khung hình riêng lẻ, không theo dấu (tracking) một xe qua nhiều khung. Vì vậy video chỉ cho "nhiều nhất cùng lúc" và "trung bình mỗi khung", không cho tổng số xe khác nhau.
- **Gói Free của Render**: CPU yếu, RAM 512MB, backend ngủ sau 15 phút không dùng. Video bị giới hạn 5 giây, 10MB, và chỉ nhận diện 1 trên 3 khung hình.
- Video chỉ nhận MP4, tối đa 1280x720.
- Số liệu ở `/api/metrics` mất khi khởi động lại; không có lịch sử kết quả; không có đăng nhập.

## 11. Hướng phát triển

- Thêm theo dấu đối tượng (ví dụ ByteTrack) để đếm số xe khác nhau đi qua một vạch.
- Dùng model lớn hơn (YOLOv8s/m) hoặc huấn luyện thêm trên ảnh giao thông Việt Nam để bắt xe máy tốt hơn.
- Lưu lịch sử kết quả trong phiên làm việc.
- Lưu số liệu lâu dài và cảnh báo (Prometheus, Grafana) thay vì giữ trong bộ nhớ.
- Chạy trên máy có GPU hoặc gói trả phí để xử lý video dài hơn, nhận diện mọi khung hình.
