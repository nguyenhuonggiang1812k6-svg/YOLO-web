FROM python:3.10-slim

# curl cho healthcheck (OpenCV bản headless không cần thư viện đồ hoạ)
RUN apt-get update && apt-get install -y --no-install-recommends \
    curl \
    && rm -rf /var/lib/apt/lists/*

# Tạo user non-root
RUN useradd -m -u 1000 appuser

WORKDIR /app

# Tận dụng cache layer Docker bằng cách copy dependencies trước
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy mã nguồn backend và model yolov8n.onnx (chạy bằng ONNX Runtime, không cần torch)
COPY . .

# Cấp quyền cho appuser
RUN chown -R appuser:appuser /app
USER appuser

EXPOSE 8000

# Healthcheck qua /ready: chỉ "khoẻ" khi model đã nạp xong
HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
  CMD curl -f http://localhost:${PORT:-8000}/ready || exit 1

# Render cấp cổng qua biến PORT; chạy ở máy thì mặc định 8000
CMD ["sh", "-c", "uvicorn main:app --host 0.0.0.0 --port ${PORT:-8000}"]
