# Đếm người và phương tiện (tuần 7)

Đã duyệt: 17/12/2026.

## Mục tiêu

Biến ứng dụng nhận diện chung thành bài toán hẹp: **đếm người và phương tiện** trong ảnh và video ngắn. Đề bài tuần 7 yêu cầu một bài toán hẹp và ít nhất một tính năng hữu ích. Ở đây có 3 tính năng: lọc theo loại, bảng đếm, tải file tóm tắt.

Không làm: slide thuyết trình (chỉ demo trực tiếp), đổi model, theo dõi đối tượng qua các khung hình (tracking).

## Loại được đếm

6 loại có sẵn trong model YOLOv8n (COCO): `person`, `bicycle`, `car`, `motorcycle`, `bus`, `truck`. Tên hiển thị: Người, Xe đạp, Ô tô, Xe máy, Xe buýt, Xe tải.

## Backend

- Tham số `classes` (chuỗi cách nhau bởi dấu phẩy) cho `POST /api/detect/image` và `POST /api/detect/video`. Không truyền thì mặc định cả 6 loại. Chỉ giữ lại và vẽ khung các loại được chọn.
- Loại không nằm trong 6 loại trên, hoặc danh sách rỗng: trả 400 với thông báo nêu các loại hợp lệ.
- Ảnh: JSON trả thêm `classes` (danh sách đã áp dụng) và `counts` (mỗi loại đã chọn một số, kể cả 0). `total_detections` là tổng sau khi lọc.
- Video: header `X-Detection-Summary` dạng JSON gồm `classes`, `frames`, `max_per_frame` (số nhiều nhất của mỗi loại xuất hiện cùng lúc trong một khung) và `avg_per_frame` (trung bình mỗi khung, làm tròn 2 chữ số). CORS cho phép trình duyệt đọc header này.

## Frontend

- Trang ảnh và trang video: 6 ô tick chọn loại (mặc định chọn hết, phải chọn ít nhất 1).
- Bảng đếm dưới kết quả. Ảnh: loại và số lượng. Video: loại, nhiều nhất cùng lúc, trung bình mỗi khung.
- Nút "Tải tóm tắt (CSV)": tạo file ngay trên trình duyệt, gồm tên file, thời điểm, độ tin cậy, chế độ (ảnh/video) và số lượng từng loại. Có BOM UTF-8 để Excel hiện đúng tiếng Việt.
- Phần logic (tên loại, tạo CSV, đọc header tóm tắt) để trong `frontend/src/counting.js` và có test bằng vitest.

## Vì sao video đếm "nhiều nhất cùng lúc"

Không có tracking thì một người đứng yên trong 50 khung bị đếm 50 lần nếu cộng dồn. "Nhiều nhất cùng lúc" là con số trung thực mà không cần tracking. README ghi đây là **giới hạn**, và hướng cải tiến là thêm tracking (ví dụ ByteTrack) để đếm số người/xe khác nhau đi qua.

## Kiểm thử

- Backend: lọc loại trên ảnh mẫu (`bus.jpg` có người và xe buýt), mặc định 6 loại, loại không hợp lệ trả 400, `counts` có đủ loại đã chọn, header tóm tắt video có đủ trường.
- Frontend: tạo CSV (thứ tự cột, BOM, ký tự đặc biệt trong tên file), đọc header tóm tắt (header thiếu hoặc hỏng thì không lỗi).
