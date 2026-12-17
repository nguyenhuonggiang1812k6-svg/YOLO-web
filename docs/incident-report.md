# Báo cáo sự cố: tỉ lệ lỗi 80% ngay sau khi triển khai tuần 6

| | |
|---|---|
| Ngày | 17/12/2026 (giờ Việt Nam, UTC+7) |
| Dịch vụ | `yolo-web-backend` trên Render |
| Mức độ | Thấp: người dùng không bị ảnh hưởng, nhưng số liệu theo dõi báo sai |
| Phát hiện bởi | Kiểm tra `/api/metrics` sau khi triển khai |
| Trạng thái | Đã tìm ra nguyên nhân, đã sửa và có test |

## 1. Triệu chứng

Khoảng 17:26, sau khi PR #12 (log và theo dõi) được merge và Render triển khai xong, `https://yolo-web-backend.onrender.com/api/metrics` trả về:

```
requests_total: 5, client_errors_total: 4, server_errors_total: 0,
error_rate: 0.8, latency_ms: {avg: 0.5, p95: 0.9, max: 0.9}
```

Tức là 80% request bị lỗi, trong khi trang web vẫn nhận diện ảnh bình thường và không ai thấy thông báo lỗi.

## 2. Bằng chứng

1. **Độ trễ:** trung bình 0.5 ms, lớn nhất 0.9 ms. Một lần nhận diện ảnh thật mất khoảng 100 ms, nên không request nào trong 5 request trên là nhận diện. Các lỗi đến từ những request rất nhẹ.
2. **Log trên Render** (Logs, lọc chữ `WARNING`, bản triển khai mới `6nfdl`). Tất cả các dòng lỗi đều là 404 tới đường dẫn không thuộc API:

   | Giờ | Request | Status | Độ trễ |
   |---|---|---|---|
   | 17:19:16 | `HEAD /` | 404 | 0.5 ms |
   | 17:19:19 | `GET /` | 404 | 0.4 ms |
   | 17:22:03 | `GET /favicon.ico` | 404 | 0.3 ms |
   | 17:25:33 | `GET /favicon.ico` | 404 | 0.5 ms |
   | 17:25:57 | `GET /favicon.ico` | 404 | 0.5 ms |

   Bản triển khai trước đó (`prwc4`, 17:18) cũng có đúng mẫu này: `HEAD /`, `GET /`, rồi `GET /favicon.ico`.
3. **Tái hiện trên máy:** chạy backend, gọi `GET /favicon.ico` hai lần rồi xem `/api/metrics`: `requests_total: 2, client_errors_total: 2, error_rate: 1.0`.

## 3. Khoanh vùng

| Tầng | Kết luận |
|---|---|
| Frontend | Không liên quan. Các request lỗi không đi qua trang web: chúng đến khi mở trực tiếp link backend trên trình duyệt, hoặc từ Render lúc khởi động. |
| Mạng, CORS, Render | Bình thường. Request tới được backend và backend trả lời đúng. |
| Backend API | Đúng. Đường dẫn không tồn tại thì 404 là câu trả lời đúng. |
| **Phần đếm số liệu của backend** | **Sai.** Nó coi mọi 404 là lỗi của người dùng API. |

## 4. Nguyên nhân gốc

Middleware `request_context` trong `backend/main.py` (thêm ở commit `0b62572`, tuần 6) ghi mọi response vào `metrics.record()`, chỉ trừ `/health`, `/ready`, `/api/metrics`. Nên các request không nhắm vào API cũng bị đếm là lỗi 4xx:

- Trình duyệt tự xin `/favicon.ico` (icon của tab) mỗi khi mở một link backend.
- `HEAD /` và `GET /` ngay lúc bản mới khởi động. Khả năng cao là Render kiểm tra dịch vụ.

Khi có ít request thật (như ngay sau khi triển khai), các request này chiếm gần hết, làm tỉ lệ lỗi vọt lên. Các test của tuần 6 chỉ gọi các đường dẫn API nên không phát hiện ra.

## 5. Cách sửa

Trong `backend/main.py` và `backend/observability.py`:

- Request **ngoài `/api/`** mà **không khớp đường dẫn nào** thì không tính vào `requests_total` và `error_rate`. Chúng được đếm riêng ở `unmatched_requests_total` và ghi log mức `INFO` thay vì `WARNING`.
- Request **trong `/api/`** mà sai đường dẫn (ví dụ frontend gọi nhầm URL) **vẫn tính là lỗi 4xx**, để không che mất lỗi thật.

Ba test mới trong `backend/tests/test_observability.py`:

- `test_non_api_paths_with_no_route_are_not_counted_as_errors`: `/favicon.ico`, `GET /`, `HEAD /` không làm tăng số lỗi, chỉ tăng `unmatched_requests_total`.
- `test_unknown_api_path_still_counts_as_client_error`: `/api/detect/nope` vẫn bị tính là lỗi.
- `test_non_api_unmatched_request_is_logged_at_info`: log của `/favicon.ico` ở mức INFO.

Test thứ nhất và thứ ba đã đỏ trước khi sửa và xanh sau khi sửa. Test thứ hai vốn đã xanh: nó canh để bản sửa không che mất lỗi thật. Cả bộ test backend: 44 passed.

## 6. Đường đi của bản sửa (ôn lại Git, CI/CD, Docker, triển khai)

1. **Git:** sửa trên một nhánh riêng, commit kèm test, mở pull request vào `main`. Nhánh `main` được bảo vệ, không đẩy thẳng lên được.
2. **CI (GitHub Actions):** PR chạy 4 check: `backend` (ruff + pytest), `frontend` (lint, test, build), `docker (backend)` và `docker (frontend)` (build image). Thiếu một check xanh thì không merge được.
3. **CD (Render):** sau khi merge, Render chờ CI trên `main` xanh (`autoDeployTrigger: checksPass`), rồi build lại image Docker của backend.
4. **Triển khai an toàn:** Render chỉ chuyển traffic sang bản mới khi `/ready` trả 200. Nếu bản mới hỏng, bản cũ vẫn chạy.
5. **Quay lại bản cũ nếu cần:** Render → Events → Rollback, hoặc Revert PR trên GitHub (xem `docs/deployment.md`).

## 7. Kiểm tra sau khi triển khai và khởi động lại có kiểm soát

Sau khi bản sửa lên Render:

1. Mở `/ready`: phải trả `{"status":"ready",...}`.
2. Mở `/api/metrics` vài lần (trình duyệt sẽ xin `/favicon.ico` mỗi lần): `client_errors_total` phải giữ ở 0, `unmatched_requests_total` tăng dần.
3. Khởi động lại có kiểm soát: Render → backend → **Manual Deploy** → **Restart service**. Sau khoảng 1 phút: `/ready` trả 200 trở lại, `uptime_seconds` về gần 0, Logs có thêm một dòng `startup` và `model_loaded`, nhận diện ảnh trên web vẫn chạy.

Kết quả thực tế được ghi bổ sung vào cuối báo cáo này.

## 8. Phòng tránh

- Các test mới giữ đúng quy tắc đếm, lần sau sửa middleware mà làm hỏng là CI báo đỏ.
- `docs/troubleshooting.md` (mục 3) ghi rõ những gì được đếm, những gì không.
- Sau mỗi lần triển khai, xem `/api/metrics` **và** đối chiếu với Logs. Bài học: một con số theo dõi chưa đáng tin khi chưa kiểm tra bằng log.
- Nếu sau này đặt cảnh báo theo tỉ lệ lỗi, chỉ tính trên traffic API và đặt số request tối thiểu (ví dụ ít nhất 20 request), để vài request lẻ không gây báo động giả.
