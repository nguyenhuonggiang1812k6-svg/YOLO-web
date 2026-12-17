// Địa chỉ backend. Để trống = cùng domain (chạy ở máy hoặc Docker có proxy /api).
// Trên Render đặt VITE_API_URL=https://<backend>.onrender.com lúc build.
export const API_BASE = (import.meta.env.VITE_API_URL ?? "").replace(/\/+$/, "");

// Biến lỗi từ axios thành câu dễ hiểu, kèm mã yêu cầu để tìm trong log backend.
export async function describeError(err, fallback) {
  const res = err?.response;
  if (!res) {
    return (
      "Không kết nối được backend. Nếu đang dùng bản trên Render, backend có thể " +
      "đang khởi động lại, chờ khoảng 1 phút rồi thử lại."
    );
  }

  let data = res.data;
  if (typeof Blob !== "undefined" && data instanceof Blob) {
    try {
      data = JSON.parse(await data.text());
    } catch {
      data = null;
    }
  }

  const detail = typeof data?.detail === "string" ? data.detail : null;
  const requestId = data?.request_id || res.headers?.["x-request-id"];
  const message = detail || `${fallback} (lỗi HTTP ${res.status})`;
  return requestId ? `${message} (mã: ${requestId})` : message;
}
