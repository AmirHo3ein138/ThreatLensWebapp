"""Local FastAPI entry point: uvicorn threatlens.main:app --host 127.0.0.1 --no-proxy-headers."""

from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.trustedhost import TrustedHostMiddleware

from threatlens import __version__
from threatlens.api.routes import router
from threatlens.core.config import load_config
from threatlens.core.engine import Scanner
from threatlens.services.scans import ScanService


class SPAFiles(StaticFiles):
    async def get_response(self, path, scope):
        from starlette.exceptions import HTTPException

        try:
            return await super().get_response(path, scope)
        except HTTPException as exc:
            if exc.status_code != 404 or Path(path).suffix:
                raise
            return FileResponse(Path(self.directory) / "index.html")


def create_app(*, config=None, scanner_factory=Scanner, queue_size=16, frontend_dist=None):
    @asynccontextmanager
    async def lifespan(application):
        service = ScanService(
            config or load_config(), scanner_factory=scanner_factory, queue_size=queue_size
        )
        application.state.scans = service
        try:
            yield
        finally:
            service.close()

    application = FastAPI(title="ThreatLens Local API", version=__version__, lifespan=lifespan)
    application.add_middleware(
        TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1", "testserver"]
    )

    @application.middleware("http")
    async def local_origin(request: Request, call_next):
        # Direct connections only. Uvicorn may already have rewritten the ASGI
        # client address if launched manually with proxy support enabled.
        if any(name in request.headers for name in ("forwarded", "x-forwarded-for", "x-real-ip")):
            return JSONResponse(
                {"detail": "Forwarded addresses are not supported."}, status_code=400
            )
        origin = request.headers.get("origin")
        if origin:
            if origin.rstrip("/") != str(request.base_url).rstrip("/"):
                return JSONResponse({"detail": "Origin is not allowed."}, status_code=403)
        response = await call_next(request)
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["X-Content-Type-Options"] = "nosniff"
        if request.url.path.startswith("/api/"):
            response.headers["Cache-Control"] = "no-store"
        return response

    @application.exception_handler(RequestValidationError)
    async def validation_error(_request, _exc):
        # The default validation errors echo rejected input, which could contain secrets.
        return JSONResponse({"detail": "Invalid request body or parameters."}, status_code=422)

    @application.exception_handler(Exception)
    async def internal_error(_request, _exc):
        return JSONResponse({"detail": "The request could not be completed."}, status_code=500)

    application.include_router(router)

    @application.api_route(
        "/api/{path:path}",
        methods=["GET", "POST", "PUT", "DELETE", "PATCH"],
        include_in_schema=False,
    )
    def unknown_api(path: str):
        return JSONResponse({"detail": "API endpoint not found."}, status_code=404)

    dist = (
        Path(frontend_dist)
        if frontend_dist is not None
        else Path(__file__).resolve().parents[3] / "threatlens-frontend" / "dist"
    )
    if (dist / "index.html").is_file():
        application.mount("/", SPAFiles(directory=str(dist), html=True), name="frontend")
    return application


app = create_app()
