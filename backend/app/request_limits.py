"""Bound JSON intake before parsing or invoking import/retrieval providers."""

from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Receive, Scope, Send

MAX_REQUEST_BYTES = 64 * 1024


class RequestBodyLimit:
    def __init__(self, app: ASGIApp, max_bytes: int = MAX_REQUEST_BYTES) -> None:
        self.app, self.max_bytes = app, max_bytes

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if (
            scope["type"] != "http"
            or scope["method"] != "POST"
            or not scope["path"].startswith("/api/")
        ):
            await self.app(scope, receive, send)
            return
        rejected = JSONResponse(
            {"detail": "Request body exceeds the 64 KiB limit."}, status_code=413
        )
        lengths = [
            value for name, value in scope.get("headers", []) if name.lower() == b"content-length"
        ]
        try:
            if len(lengths) > 1 or any(not value.isdigit() for value in lengths):
                raise ValueError
            if any(int(value) > self.max_bytes for value in lengths):
                await rejected(scope, receive, send)
                return
        except ValueError:
            await JSONResponse({"detail": "Invalid Content-Length."}, status_code=400)(
                scope, receive, send
            )
            return
        body = bytearray()
        while True:
            message = await receive()
            if message["type"] == "http.disconnect":
                return
            part = message.get("body", b"")
            if len(body) + len(part) > self.max_bytes:
                await rejected(scope, receive, send)
                return
            body.extend(part)
            if not message.get("more_body", False):
                break

        async def replay():
            nonlocal body
            if body is not None:
                captured, body = bytes(body), None
                return {"type": "http.request", "body": captured, "more_body": False}
            return await receive()

        await self.app(scope, replay, send)
