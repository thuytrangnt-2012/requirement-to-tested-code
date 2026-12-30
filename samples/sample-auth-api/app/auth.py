"""Đăng nhập và khoá tài khoản. Dữ liệu giữ trong bộ nhớ."""
import hashlib
import hmac
import time
from dataclasses import dataclass

MAX_FAILED = 5
OK = "Đăng nhập thành công"
INVALID = "Email hoặc mật khẩu không đúng"
LOCKED = "Tài khoản đã bị khoá"
STILL_LOCKED = "Tài khoản đang bị khoá"


def hash_password(password):
    return hashlib.sha256(password.encode("utf-8")).hexdigest()


@dataclass
class User:
    email: str
    password_hash: str
    failed: int = 0
    locked_at: float | None = None


class AuthService:
    def __init__(self, clock=time.time):
        self.clock = clock
        self.users = {}
        self.add_user("an@example.com", "Demo-pass-1")

    def add_user(self, email, password):
        self.users[email] = User(email, hash_password(password))

    def login(self, email, password):
        """Trả về (mã HTTP, thông báo)."""
        user = self.users.get(email)
        if user is None:
            return 401, INVALID
        if user.locked_at is not None:
            return 423, STILL_LOCKED
        if hmac.compare_digest(user.password_hash, hash_password(password)):
            return 200, OK
        user.failed += 1
        if user.failed >= MAX_FAILED:
            user.locked_at = self.clock()
            return 423, LOCKED
        return 401, INVALID
