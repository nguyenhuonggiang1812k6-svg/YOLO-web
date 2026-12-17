// Địa chỉ backend. Để trống = cùng domain (chạy ở máy hoặc Docker có proxy /api).
// Trên Render đặt VITE_API_URL=https://<backend>.onrender.com lúc build.
export const API_BASE = (import.meta.env.VITE_API_URL ?? "").replace(/\/+$/, "");
