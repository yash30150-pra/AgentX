"""HTTP timing and server-issued correlation IDs without request contents."""
import logging
from time import perf_counter
from uuid import uuid4

from starlette.datastructures import MutableHeaders

logger = logging.getLogger("agentx.http")


class RequestLoggingMiddleware:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        started = perf_counter()
        request_id = uuid4().hex
        scope.setdefault("state", {})["request_id"] = request_id
        status = 500

        async def record_response(message):
            nonlocal status
            if message["type"] == "http.response.start":
                status = message["status"]
                MutableHeaders(scope=message)["X-Request-ID"] = request_id
            await send(message)

        try:
            await self.app(scope, receive, record_response)
        finally:
            route = getattr(scope.get("route"), "path", "unmatched")
            duration = round((perf_counter() - started) * 1000)
            logger.info("http_request id=%s route=%s status=%d duration_ms=%d",
                        request_id, route, status, duration)
