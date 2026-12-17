# YOLO-web
[![CI](https://github.com/nguyenhuonggiang1812k6-svg/YOLO-web/actions/workflows/ci.yml/badge.svg)](https://github.com/nguyenhuonggiang1812k6-svg/YOLO-web/actions/workflows/ci.yml)

Ứng dụng web nhận diện vật thể trong ảnh và video bằng YOLOv8 (FastAPI + React).

## Bản chạy trên cloud (Render)

- Trang web: https://yolo-web-frontend.onrender.com
- Health check backend: https://yolo-web-backend.onrender.com/health
- Backend sẵn sàng (model đã nạp): https://yolo-web-backend.onrender.com/ready
- Giới hạn hiện tại của backend: https://yolo-web-backend.onrender.com/api/limits
- Số liệu (số request, tỉ lệ lỗi, độ trễ, RAM): https://yolo-web-backend.onrender.com/api/metrics

Cách triển khai, biến môi trường, rollback: xem [docs/deployment.md](docs/deployment.md).
Đọc log, theo dõi và xử lý lỗi thường gặp: xem [docs/troubleshooting.md](docs/troubleshooting.md).

## Giới hạn

- Gói Free của Render: CPU yếu, RAM 512MB, chỉ chạy model nhỏ `yolov8n` bằng CPU.
- Backend ngủ sau 15 phút không dùng; lần mở đầu tiên sau đó chờ khoảng 1 phút.
- Trên cloud: ảnh/video tối đa 10MB; video MP4 tối đa 5 giây, độ phân giải tối đa 1280x720, chỉ nhận diện 1 trên 3 khung hình.
- Chạy ở máy (mặc định): tối đa 20MB, video 10 giây, nhận diện mọi khung hình.
