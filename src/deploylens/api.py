import json
import os
from contextlib import asynccontextmanager
from pathlib import Path
from uuid import UUID

from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.trustedhost import TrustedHostMiddleware

from deploylens import __version__
from deploylens.engine import analyze
from deploylens.models import Incident, IncidentRequest
from deploylens.parser import InputError
from deploylens.report import markdown
from deploylens.store import Store

ROOT = Path(__file__).parent
MAX_REQUEST_BYTES = 2_000_000


class RequestBoundary:
    """Bound actual streamed bytes, including requests with no Content-Length header."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        headers = dict(scope.get("headers", []))
        if scope["method"] in ("POST", "PUT", "PATCH", "DELETE"):
            # Local tool: block cross-site writes without requiring login.
            if headers.get(b"sec-fetch-site") == b"cross-site":
                return await JSONResponse({"detail": "Cross-site writes are blocked."}, 403)(
                    scope, receive, send
                )
            origin = headers.get(b"origin")
            scheme = scope.get("scheme", "http").encode()
            host = headers.get(b"host", b"")
            if origin and origin != scheme + b"://" + host:
                return await JSONResponse({"detail": "Origin must match the server."}, 403)(
                    scope, receive, send
                )
        if scope["method"] in ("POST", "PUT", "PATCH"):
            body = bytearray()
            while True:
                message = await receive()
                if message["type"] == "http.disconnect":
                    return
                body.extend(message.get("body", b""))
                if len(body) > MAX_REQUEST_BYTES:
                    return await JSONResponse({"detail": "Request exceeds 2,000,000 bytes."}, 413)(
                        scope, receive, send
                    )
                if not message.get("more_body"):
                    break

            async def replay():
                return {"type": "http.request", "body": bytes(body), "more_body": False}

            receive = replay
        return await self.app(scope, receive, send)


def create_app(database_path: Path | None = None) -> FastAPI:
    db_path = database_path or Path(
        os.getenv("DEPLOYLENS_DB", str(Path.home() / ".deploylens" / "incidents.sqlite3"))
    )

    @asynccontextmanager
    async def lifespan(app):
        app.state.store = Store(db_path)
        yield

    app = FastAPI(
        title="DeployLens",
        version=__version__,
        lifespan=lifespan,
        description="Local Kubernetes snapshot analysis. No cluster credentials required.",
    )
    allowed_hosts = os.getenv("DEPLOYLENS_ALLOWED_HOSTS", "localhost,127.0.0.1,[::1],testserver")
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=allowed_hosts.split(","))
    app.add_middleware(RequestBoundary)

    @app.middleware("http")
    async def response_headers(request: Request, call_next):
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Cache-Control"] = "no-store"
        # Swagger UI uses its own CDN; the app dashboard has no third-party resources.
        if not request.url.path.startswith(("/docs", "/redoc")):
            response.headers["Content-Security-Policy"] = (
                "default-src 'self'; script-src 'self'; style-src 'self'; "
                "img-src 'self' data:; connect-src 'self'; object-src 'none'; "
                "base-uri 'none'; frame-ancestors 'none'; form-action 'self'"
            )
        return response

    @app.exception_handler(RequestValidationError)
    async def validation_error(request, exc):
        # Default Pydantic errors include raw input; never echo uploaded credentials.
        errors = [
            {"location": list(error["loc"]), "message": error["msg"]} for error in exc.errors()
        ]
        return JSONResponse({"detail": errors}, status_code=422)

    @app.exception_handler(InputError)
    async def bad_input(request, exc):
        return JSONResponse({"detail": str(exc)}, status_code=422)

    def lookup(request: Request, incident_id: UUID):
        incident = request.app.state.store.get(str(incident_id))
        if incident is None:
            raise HTTPException(404, "Incident not found.")
        return incident

    @app.get("/", include_in_schema=False)
    def dashboard():
        return FileResponse(ROOT / "static" / "index.html")

    @app.get("/healthz")
    def health():
        return {"status": "ok", "version": __version__}

    @app.get("/api/samples")
    def samples():
        return [
            {"id": path.stem, "title": data["title"], "description": data["description"]}
            for path in sorted((ROOT / "samples").glob("*.json"))
            for data in [json.loads(path.read_text())]
        ]

    @app.get("/api/samples/{sample_id}", response_model=IncidentRequest)
    def sample(sample_id: str):
        paths = {path.stem: path for path in (ROOT / "samples").glob("*.json")}
        if sample_id not in paths:
            raise HTTPException(404, "Sample not found.")
        data = json.loads(paths[sample_id].read_text())
        return IncidentRequest(title=data["title"], files=data["files"])

    @app.post("/api/incidents", response_model=Incident, status_code=201)
    def create_incident(payload: IncidentRequest, request: Request):
        incident = analyze(payload)
        request.app.state.store.save(incident)
        return incident

    @app.get("/api/incidents")
    def history(request: Request):
        return request.app.state.store.list()

    @app.get("/api/incidents/{incident_id}", response_model=Incident)
    def get_incident(incident_id: UUID, request: Request):
        return lookup(request, incident_id)

    @app.delete("/api/incidents/{incident_id}", status_code=204)
    def delete_incident(incident_id: UUID, request: Request):
        if not request.app.state.store.delete(str(incident_id)):
            raise HTTPException(404, "Incident not found.")
        return Response(status_code=204)

    @app.get("/api/incidents/{incident_id}/report.md")
    def export_markdown(incident_id: UUID, request: Request):
        return Response(
            markdown(lookup(request, incident_id)),
            media_type="text/markdown",
            headers={"Content-Disposition": f'attachment; filename="deploylens-{incident_id}.md"'},
        )

    @app.get("/api/incidents/{incident_id}/report.json")
    def export_json(incident_id: UUID, request: Request):
        return Response(
            lookup(request, incident_id).model_dump_json(indent=2),
            media_type="application/json",
            headers={
                "Content-Disposition": f'attachment; filename="deploylens-{incident_id}.json"'
            },
        )

    app.mount("/static", StaticFiles(directory=ROOT / "static"), name="static")
    return app


app = create_app()
