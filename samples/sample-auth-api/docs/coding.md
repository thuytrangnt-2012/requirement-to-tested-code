# Quy ước viết code

## Python

- Nghiệp vụ nằm trong `app/auth.py`, `app/main.py` chỉ nhận và trả HTTP.
- Đọc thời gian qua `clock` truyền vào, không gọi thẳng `time.time()` trong nghiệp vụ, để test giả lập được.
- Chuỗi thông báo cho người dùng khai báo thành hằng số ở đầu file.

## Test

- Test dùng pytest, đặt trong `tests/`.
- Tạo app bằng `create_app(clock=...)` để mỗi test có dữ liệu riêng.
