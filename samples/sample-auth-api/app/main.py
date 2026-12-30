"""API đăng nhập: POST /login."""
import time

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from .auth import AuthService

WEB_ORIGINS = ["http://127.0.0.1:5500", "http://localhost:5500"]


class Credentials(BaseModel):
    email: str
    password: str


def create_app(clock=time.time):
    app = FastAPI()
    app.add_middleware(CORSMiddleware, allow_origins=WEB_ORIGINS, allow_methods=["POST"], allow_headers=["*"])
    auth = AuthService(clock)
    app.state.auth = auth

    @app.post("/login")
    def login(body: Credentials):
        status, message = auth.login(body.email, body.password)
        return JSONResponse({"message": message}, status_code=status)

    return app


app = create_app()
