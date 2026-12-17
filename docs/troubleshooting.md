# Hướng dẫn gỡ lỗi (troubleshooting)

## 1. Quy trình chung

```
Tái hiện lỗi ──► Thu bằng chứng ──► Khoanh vùng tầng bị lỗi ──► Sửa ──► Kiểm tra lại ──► Ghi lại
```

1. **Tái hiện:** làm lại đúng thao tác gây lỗi (file nào, độ tin cậy bao nhiêu, trên máy hay trên Render). Ghi lại thông báo lỗi trên web, nhất là **mã yêu cầu** `(mã: ...)`.
2. **Thu bằng chứng:**
   - Trình duyệt: F12 → tab **Console** và **Network** (request nào đỏ, mã trạng thái bao nhiêu, header `X-Request-ID`).
   - Log backend: tìm theo mã yêu cầu (xem mục 2).
   - Render: tab **Events** (deploy, restart, hết RAM), **Logs**, **Metrics** (CPU, RAM).
   - GitHub Actions: lượt chạy CI gần nhất.
   - `GET /ready` và `GET /api/metrics` của backend.
3. **Khoanh vùng** bằng cây quyết định:

```
Web báo lỗi
├── Không có "(mã: ...)" → request không tới được backend, hoặc trình duyệt chặn
│   ├── Console có "blocked by CORS policy"           → CORS_ORIGINS sai (mục 4.2)
│   ├── Network: request đi tới sai địa chỉ / 404      → VITE_API_URL sai (mục 4.1)
│   ├── /health không trả lời, Events có restart/OOM   → backend sập hoặc đang khởi động (mục 4.5)
│   └── /health trả lời nhưng /ready là 503            → model không nạp được (mục 4.6)
└── Có "(mã: ...)" → backend đã nhận request, tìm mã đó trong log
    ├── status 4xx (WARNING) → dữ liệu đầu vào không hợp lệ: định dạng, dung lượng, độ dài (mục 4.3, 4.4)
    └── status 5xx (ERROR)   → lỗi phía server: xem dòng log ERROR cùng mã (inference_failed, video_encode_failed, unhandled_error)
Code mới không lên Render → xem CI (mục 4.7)
```

4. **Sửa:** sửa đúng tầng bị lỗi (cấu hình Render, code, dữ liệu đầu vào).
5. **Kiểm tra lại:** chạy lại đúng thao tác ở bước 1, xem log có dòng status 200 với mã yêu cầu mới. Nếu sửa code: thêm test tái hiện lỗi trước (test phải đỏ), sửa, test xanh.
6. **Ghi lại:** viết ngắn gọn vào báo cáo sự cố, theo mẫu [incident-report.md](incident-report.md) (triệu chứng, bằng chứng, nguyên nhân, cách sửa, cách phòng tránh).

## 2. Lần theo một request bị lỗi

Mỗi request tới backend có một **mã yêu cầu** (request ID), 12 ký tự, ví dụ `a1b2c3d4e5f6`:

- Trả về trong header `X-Request-ID` và trong nội dung lỗi (`"request_id"`).
- Web hiện trong thông báo lỗi: `Video quá lớn... (mã: a1b2c3d4e5f6)`.
- Backend ghi mỗi request thành **một dòng JSON**:

```json
{"ts": "2026-12-17T09:20:55.799+00:00", "level": "WARNING", "logger": "yolo.access", "message": "request",
 "request_id": "bc59979cae6c", "method": "POST", "route": "/api/detect/image", "status": 400,
 "latency_ms": 0.9, "media_type": "text/plain", "model": "yolov8n.onnx"}
```

Tìm mã yêu cầu:

| Nơi chạy | Cách xem log |
|---|---|
| Render | Dịch vụ `yolo-web-backend` → **Logs** → ô tìm kiếm, dán mã yêu cầu |
| Docker Compose | `docker compose logs backend \| grep a1b2c3d4e5f6` |
| Chạy trực tiếp (uvicorn) | Log in ra ngay trong cửa sổ terminal đang chạy backend |

Các trường trong log: `ts` (giờ UTC), `level`, `request_id`, `method`, `route`, `status`, `latency_ms`, `media_type`, `media_size_bytes`, `model`, `detections`, `frames`. Lỗi có thêm `exc_type` và `traceback`.

**Không bao giờ ghi vào log:** nội dung ảnh/video, tên file người dùng tải lên, đường dẫn file tạm, khoá bí mật. Lỗi mã hoá video chỉ ghi mã thoát của ffmpeg vì thông báo của ffmpeg có chứa đường dẫn tạm.

Các sự kiện khác trong log (`logger: yolo.app`): `startup` (mỗi lần khởi động, đếm số dòng này = số lần restart), `model_loaded`, `model_load_failed`, `inference_failed`, `video_encode_failed`, `temp_cleanup_failed`, `unhandled_error`.

Đổi mức log bằng biến môi trường `LOG_LEVEL` (`DEBUG`, `INFO`, `WARNING`, `ERROR`).

## 3. Theo dõi các chỉ số cơ bản

| Chỉ số | Xem ở đâu |
|---|---|
| Số request, số lỗi 4xx/5xx, tỉ lệ lỗi | `GET /api/metrics` (`requests_total`, `client_errors_total`, `server_errors_total`, `error_rate`) |
| Thời gian phản hồi | `GET /api/metrics` → `latency_ms.avg`, `p95`, `max`; từng request: `latency_ms` trong log |
| RAM | `GET /api/metrics` → `memory_rss_mb`; Render → **Metrics** → Memory |
| CPU | Render → **Metrics** → CPU |
| Số lần restart | Render → **Events**; số dòng `startup` trong Logs; `uptime_seconds` bị đặt lại về gần 0 |
| Model sẵn sàng chưa | `GET /ready` (200 = sẵn sàng, 503 = chưa) |

Số liệu trong `/api/metrics` nằm trong bộ nhớ, sẽ về 0 khi backend khởi động lại. Các request tới `/health`, `/ready`, `/api/metrics` không được đếm.

Request ngoài `/api/` mà không khớp đường dẫn nào (trình duyệt xin `/favicon.ico`, Render gõ thử `/`, bot dò đường dẫn) không tính vào `requests_total` và `error_rate`. Chúng được đếm riêng ở `unmatched_requests_total` và ghi log mức INFO. Gọi sai đường dẫn trong `/api/` thì vẫn tính là lỗi 4xx. Lý do: xem [incident-report.md](incident-report.md).

`/health` = server còn sống. `/ready` = model đã nạp, nhận request được. Render kiểm tra sức khoẻ qua `/ready`: bản deploy mới không nạp được model sẽ không thay bản cũ.

## 4. Bảy tình huống thường gặp

### 4.1. Sai địa chỉ backend (`VITE_API_URL`)
- **Triệu chứng:** mọi thao tác đều báo "Không kết nối được backend", không có mã yêu cầu. Dòng giới hạn trên trang video có thể hiện số mặc định (10 giây, 20 MB) thay vì số của cloud.
- **Bằng chứng:** F12 → Network: request đi tới địa chỉ sai (lỗi DNS, 404). Log backend **không có** dòng nào tương ứng.
- **Sửa:** Render → `yolo-web-frontend` → Environment → sửa `VITE_API_URL` thành link backend thật → **Save, rebuild, and deploy**. Biến `VITE_` chỉ được đọc lúc build nên bắt buộc build lại.

### 4.2. Lỗi CORS
- **Triệu chứng:** web báo không kết nối được backend, nhưng `/health` vẫn mở được bình thường.
- **Bằng chứng:** Console: `blocked by CORS policy: No 'Access-Control-Allow-Origin' header`. Log backend **vẫn có** dòng request (thường status 200) vì request vẫn tới nơi, chỉ là trình duyệt không cho trang đọc kết quả.
- **Sửa:** Render → `yolo-web-backend` → Environment → `CORS_ORIGINS` phải đúng link frontend (có `https://`, không có `/` ở cuối). Nhiều link cách nhau bằng dấu phẩy.

### 4.3. Video mã hoá không hỗ trợ
- **Triệu chứng:** `Cannot open video.` hoặc `Video contains no valid frames.` (status 400), có mã yêu cầu.
- **Bằng chứng:** log status 400, `media_type: video/mp4`, không có `frames`.
- **Sửa:** chuyển video sang MP4 H.264: `ffmpeg -i input.mov -c:v libx264 -pix_fmt yuv420p -an output.mp4`. Video kết quả luôn được mã hoá H.264 để trình duyệt phát được.

### 4.4. File quá lớn
- **Triệu chứng:** `File must be under 10 MB.` hoặc `Maximum video duration is 5 seconds.` (status 413 hoặc 400).
- **Bằng chứng:** log `status: 413`, `media_size_bytes` lớn hơn giới hạn. Giới hạn hiện tại: `GET /api/limits`.
- **Sửa:** dùng file nhỏ/ngắn hơn, hoặc đổi `MAX_UPLOAD_SIZE_MB`, `MAX_VIDEO_SECONDS` (khi chạy Docker, `MAX_UPLOAD_SIZE_MB` phải ≤ 21 vì nginx giới hạn 21MB).

### 4.5. Backend khởi động lại vì hết RAM
- **Triệu chứng:** đang xử lý video thì web báo không kết nối được backend; thử lại sau 1 phút thì được.
- **Bằng chứng:** Render → Events có sự kiện hết bộ nhớ / instance restart; Metrics → Memory chạm 512MB; Logs có dòng `startup` mới; `/api/metrics` có `uptime_seconds` nhỏ.
- **Sửa:** dùng video ngắn/nhỏ hơn, tăng `VIDEO_FRAME_STEP`, giữ model ONNX (bản PyTorch dùng khoảng 540MB trở lên), hoặc nâng gói Render.

### 4.6. Thiếu file model
- **Triệu chứng:** nhận diện báo `Model is not loaded...` (status 503); `/health` vẫn 200 nhưng `/ready` là 503.
- **Bằng chứng:** log `model_load_failed` với `error: model file not found`. Trên Render, health check `/ready` thất bại nên bản deploy mới bị đánh dấu failed và **bản cũ vẫn chạy**.
- **Sửa:** kiểm tra `MODEL_NAME` khớp tên file trong `backend/` (mặc định `yolov8n.onnx`), file đã được commit, rồi deploy lại.

### 4.7. CI build lỗi
- **Triệu chứng:** PR có dấu ✗ đỏ, nút Merge bị khoá (nhánh `main` được bảo vệ), Render không triển khai (chỉ deploy khi CI xanh).
- **Bằng chứng:** GitHub → tab **Actions** → lượt chạy đỏ → job đỏ (`backend`, `frontend`, `docker (...)`) → bước đỏ và dòng lỗi.
- **Sửa:** chạy lại đúng bước đó trên máy:
  - backend: `cd backend && ruff check . && pytest -q`
  - frontend: `cd frontend && npm ci && npm run lint && npm test && npm run build`

  Sửa, push lên cùng nhánh, CI tự chạy lại.

## 5. Khởi động lại có kiểm soát

Render → `yolo-web-backend` → **Manual Deploy** → **Restart service**. Kiểm tra:
1. Events có sự kiện restart.
2. Logs có dòng `startup` và `model_loaded`.
3. `/ready` trả `{"status": "ready", ...}`, `/api/metrics` có `uptime_seconds` mới.
4. Thử nhận diện một ảnh trên web.
