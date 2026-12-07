# Bước 1: Test backend, CORS, cấu hình môi trường (tuần 2–3)

## Mục đích
Lấp phần còn thiếu của tuần 2–3 trước hạn nộp (1 tuần): đề bắt buộc ≥3 test backend,
CORS chỉ cho origin frontend, lỗi 4xx rõ ràng, và cấu hình qua biến môi trường.

## Mục tiêu
- Test pytest + FastAPI TestClient trong `backend/tests/`, dùng **model YOLO thật** (yolov8n):
  1. `GET /health` → 200
  2. Upload `bus.jpg` (ảnh mẫu Ultralytics) → 200, có detections, total_detections, processing_time, ảnh base64
  3. Upload `.txt` → 400
  4. Upload ảnh hỏng → 400 (hiện đang trả 500 vì `except Exception` nuốt HTTPException)
  5. File vượt `MAX_UPLOAD_SIZE_MB` → 413
- Backend đọc `MODEL_NAME`, `CONFIDENCE_DEFAULT`, `MAX_UPLOAD_SIZE_MB`, `CORS_ORIGINS` từ env.
- Cập nhật `.env.example`, `compose.yaml`.

## Không làm
Logging, CI, deploy, thay đổi frontend.

## Phương án đã cân nhắc
- **Model thật (chọn):** chứng minh YOLO chạy đúng; tốn ~6 MB tải và vài giây.
- Model giả: nhanh, không mạng, nhưng không chứng minh được inference.

## Kiểm tra
pytest pass; `docker compose up --build`, upload ảnh + video thật trên trình duyệt, chụp màn hình.
Chỉ push/mở PR khi người dùng đồng ý.
