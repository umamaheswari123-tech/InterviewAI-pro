"""Refuse oversized requests before they fill the server's memory."""
from starlette.exceptions import HTTPException
from starlette.responses import JSONResponse

MAX_BODY = 8 * 1024 * 1024       # a little above the largest allowed upload (6 MB)
MESSAGE = "That request is too large."


class BodyLimit:
    def __init__(self, app, limit=MAX_BODY):
        self.app, self.limit = app, limit

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        length = dict(scope["headers"]).get(b"content-length", b"")
        if length.isdigit() and int(length) > self.limit:
            return await JSONResponse({"detail": MESSAGE}, status_code=413)(scope, receive, send)
        seen = 0

        async def counted():
            nonlocal seen
            message = await receive()
            seen += len(message.get("body", b""))
            if seen > self.limit:                   # no or wrong Content-Length
                raise HTTPException(413, MESSAGE)
            return message

        await self.app(scope, counted, send)
