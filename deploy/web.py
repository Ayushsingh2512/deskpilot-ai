"""Serve the compiled UI and existing same-origin API on the public port."""

from fastapi import Request
from fastapi.staticfiles import StaticFiles

from backend.app.main import app


@app.middleware("http")
async def security_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["Permissions-Policy"] = "microphone=(self)"
    response.headers["Content-Security-Policy"] = (
        "default-src 'self'; style-src 'self'; connect-src 'self'; img-src 'self' data:; "
        "frame-ancestors 'none'; base-uri 'self'; form-action 'self'"
    )
    return response


app.mount("/", StaticFiles(directory="/app/public", html=True), name="frontend")
