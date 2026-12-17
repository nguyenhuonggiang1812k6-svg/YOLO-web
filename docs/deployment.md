# Hướng dẫn triển khai lên Render

Ứng dụng gồm 2 dịch vụ trên Render, mô tả trong file [`render.yaml`](../render.yaml):

| Dịch vụ | Loại | Gói | Ghi chú |
|---|---|---|---|
| `yolo-web-backend` | Web Service (Docker, thư mục `backend/`) | Free, Singapore | FastAPI + YOLOv8n, health check `/ready`, giới hạn hiện tại ở `/api/limits`, số liệu ở `/api/metrics` |
| `yolo-web-frontend` | Static Site (thư mục `frontend/`) | Free (CDN) | React build bằng `npm ci && npm run build`, xuất bản `dist/` |

## Triển khai lần đầu

1. Đăng nhập https://dashboard.render.com bằng GitHub, cho Render quyền đọc repo `YOLO-web`.
2. Bấm **New → Blueprint**, chọn repo `YOLO-web`, nhánh `main`. Render đọc `render.yaml` và hiện 2 dịch vụ.
3. Render hỏi 2 biến `sync: false`. Lần đầu chưa biết link nên nhập tạm:
   - `CORS_ORIGINS` = `https://yolo-web-frontend.onrender.com`
   - `VITE_API_URL` = `https://yolo-web-backend.onrender.com`
4. Bấm **Deploy Blueprint**. Backend build khoảng 5 đến 10 phút.
5. Khi xong, mở từng dịch vụ để xem link thật (Render có thể thêm đuôi ngẫu nhiên, ví dụ `yolo-web-backend-abcd.onrender.com`). Nếu link khác với giá trị tạm:
   - Backend → **Environment** → sửa `CORS_ORIGINS` thành link frontend thật → chọn **Save, rebuild, and deploy**.
   - Frontend → **Environment** → sửa `VITE_API_URL` thành link backend thật → chọn **Save, rebuild, and deploy** (biến `VITE_` chỉ được đọc lúc build, nên frontend phải build lại).
6. Kiểm tra:
   - `https://<backend>/health` trả về `{"status":"healthy"}`.
   - `https://<backend>/ready` trả về `{"status":"ready","model":"yolov8n.onnx"}`.
   - Mở link frontend, nhận diện một ảnh và một video MP4 ngắn (≤ 5 giây).

## Biến môi trường

| Biến | Dịch vụ | Giá trị trên Render | Mặc định ở máy | Ý nghĩa |
|---|---|---|---|---|
| `MODEL_NAME` | backend | `yolov8n.onnx` | `yolov8n.onnx` | File model YOLO (ONNX) trong thư mục `backend/` |
| `CONFIDENCE_DEFAULT` | backend | `0.25` | `0.25` | Ngưỡng tin cậy mặc định |
| `MAX_UPLOAD_SIZE_MB` | backend | `10` | `20` | File lớn hơn bị trả lỗi 413 |
| `MAX_VIDEO_SECONDS` | backend | `5` | `10` | Video dài hơn bị trả lỗi 400 |
| `VIDEO_FRAME_STEP` | backend | `3` | `1` | Chỉ nhận diện 1 trên N khung hình để chạy kịp trên CPU yếu |
| `LOG_LEVEL` | backend | `INFO` | `INFO` | Mức log: `DEBUG`, `INFO`, `WARNING`, `ERROR` |
| `CORS_ORIGINS` | backend | link frontend | `http://localhost:5173,http://localhost:3000` | Domain được phép gọi API |
| `VITE_API_URL` | frontend (lúc build) | link backend | trống (cùng domain) | Địa chỉ backend mà trình duyệt gọi tới |

**Bí mật:** ứng dụng hiện không dùng khoá bí mật nào. Mọi giá trị khác nhau giữa các môi trường được đặt trên dashboard Render, không ghi vào code. Nếu sau này có khoá (API key...), thêm vào **Environment** của dịch vụ dưới dạng secret, không commit vào repo và không đặt tên bắt đầu bằng `VITE_` (vì biến `VITE_` sẽ lộ ra code trình duyệt).

## Chỉ triển khai khi CI xanh

Cả 2 dịch vụ dùng `autoDeployTrigger: checksPass`: khi có commit mới trên `main`, Render chờ các check GitHub Actions (`backend`, `frontend`, `docker (...)`) qua hết mới triển khai. Check đỏ thì Render bỏ qua commit đó. Nhánh `main` cũng được bảo vệ, chỉ merge được qua PR có CI xanh.

## Health check và triển khai an toàn

Render gọi `/ready` của backend. `/ready` chỉ trả 200 khi model đã nạp xong, nên bản mới thiếu file model sẽ không nhận traffic. Nếu bản mới build lỗi hoặc không sẵn sàng, Render giữ nguyên bản đang chạy (bản cũ không bị thay).

`/health` vẫn còn, chỉ cho biết tiến trình đang sống. Khác nhau giữa 2 endpoint và cách đọc log, số liệu: xem [troubleshooting.md](troubleshooting.md).

## Rollback (quay về bản trước)

- **Cách nhanh:** dashboard → dịch vụ → **Events** → chọn một lần deploy cũ đang tốt → **Rollback**. Lưu ý: rollback sẽ tắt auto-deploy của dịch vụ đó, nhớ bật lại sau khi sửa xong.
- **Cách qua Git:** trên GitHub mở PR đã gây lỗi → **Revert** → merge PR revert. CI chạy xanh thì Render tự triển khai lại bản đúng.

## Model và bộ nhớ

Backend chạy YOLOv8n bằng **ONNX Runtime** (file `backend/yolov8n.onnx`, khoảng 13MB), không cần PyTorch lúc chạy. Đo trên máy: bản dùng PyTorch tốn khoảng 540 đến 850MB RAM, vượt 512MB của gói Free; bản ONNX chỉ khoảng 300MB lúc xử lý video.

Muốn tạo lại file model (cần máy có `ultralytics`):

```
pip install ultralytics onnx
yolo export model=yolov8n.pt format=onnx opset=12 simplify=True
mv yolov8n.onnx backend/
```

## Giới hạn của gói Free

- **CPU yếu (0.1 CPU), RAM 512MB:** chỉ chạy suy luận bằng CPU với model nhỏ `yolov8n` (ONNX). Ảnh mất vài giây, video 5 giây có thể mất 1 đến vài phút.
- **Ngủ khi rảnh:** backend tự ngủ sau 15 phút không có ai dùng. Lần gọi đầu tiên sau đó phải chờ khoảng 1 phút để khởi động lại.
- **Kích thước:** ảnh/video tối đa 10MB, video MP4 tối đa 5 giây và 1280x720.
- **Bộ nhớ tạm:** file upload chỉ lưu tạm trong lúc xử lý rồi xoá, không lưu lại giữa các lần gọi.
- **Tràn RAM:** nếu Render báo dịch vụ bị khởi động lại vì hết bộ nhớ, hãy dùng ảnh/video nhỏ hơn hoặc nâng lên gói trả phí.
