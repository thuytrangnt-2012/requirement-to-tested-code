# Quy ước bảo mật

## Mật khẩu

- Không lưu mật khẩu dạng chữ thường, chỉ lưu mã băm.
- So sánh mã băm bằng hàm chạy thời gian cố định.
- Không ghi mật khẩu vào log.

## Thông báo lỗi

Áp dụng cho mọi màn hình và API có đăng nhập.
Thông báo đăng nhập thất bại không được cho biết email có tồn tại hay không.
Email lạ và mật khẩu sai dùng chung một thông báo.

## Dữ liệu gửi lên

- Thông tin đăng nhập chỉ gửi trong thân yêu cầu POST, không đưa vào URL.
