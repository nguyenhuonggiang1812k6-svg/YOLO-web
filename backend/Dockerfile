FROM python:3.10-slim

# Cài đặt thư viện hệ thống cần thiết cho OpenCV/YOLO và curl cho healthcheck
RUN apt-get update && apt-get install -y --no-install-recommends \
    libgl1 \
    libglib2.0-0 \
    curl \
    && rm -rf /var/lib/apt/lists/*

# Tạo user non-root
RUN useradd -m -u 1000 appuser

WORKDIR /app

# Tận dụng cache layer Docker bằng cách copy dependencies trước
# Cài torch bản CPU trước: nhỏ hơn bản CUDA rất nhiều (Render không có GPU)
RUN pip install --no-cache-dir torch torchvision \
    --index-url https://download.pytorch.org/whl/cpu

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy toàn bộ mã nguồn backend
COPY . .

# Cấp quyền cho appuser
RUN chown -R appuser:appuser /app
USER appuser

# Tải sẵn model vào image để lúc khởi động trên cloud không phải tải lại
RUN python -c "from ultralytics import YOLO; YOLO('yolov8n.pt')"

EXPOSE 8000

# Healthcheck qua endpoint /health đã làm ở tuần 2
HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
  CMD curl -f http://localhost:${PORT:-8000}/health || exit 1

# Render cấp cổng qua biến PORT; chạy ở máy thì mặc định 8000
CMD ["sh", "-c", "uvicorn main:app --host 0.0.0.0 --port ${PORT:-8000}"]
