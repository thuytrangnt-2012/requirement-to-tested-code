# sample-web

Trang đăng nhập tĩnh. `login.js` gọi `POST /login` của sample-auth-api.

Chạy API (trong `sample-auth-api/`):

    python -m uvicorn app.main:app --port 8000

Chạy trang (trong thư mục này):

    python -m http.server 5500 --bind 127.0.0.1

Mở http://127.0.0.1:5500
