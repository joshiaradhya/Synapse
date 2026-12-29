from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy import text
import re
from backend.app.database import get_db
from fastapi import Depends
from sqlalchemy.orm import Session
import logging
import time
import uuid
from backend.app.observability import configure_logging, log_event, normalize_request_id, request_id_var
from backend.app.routers import (
    activity,
    ai,
    auth,
    goals,
    knowledge,
    learning,
    memory,
    mcp,
    notifications,
    profile,
    research,
    studio,
    tasks,
    workspace_ext,
)

app = FastAPI(
    title="Synapse API",
    description="Personal Intelligence and Execution System",
    version="0.1.0"
)
configure_logging()
logger = logging.getLogger("synapse.request")


def _is_durable_execution_path(path: str) -> bool:
    return bool(re.fullmatch(
        r"/automations/(?:executions|\d+/executions(?:/\d+(?:/(?:attempts|cancel|retry))?)?)",
        path,
    ))


@app.middleware("http")
async def request_context_middleware(request: Request, call_next):
    request_id = normalize_request_id(request.headers.get("x-request-id")) or uuid.uuid4().hex
    token = request_id_var.set(request_id)
    started = time.perf_counter()
    try:
        response = await call_next(request)
        route = getattr(request.scope.get("route"), "path", "unmatched")
        log_event(logger, logging.INFO, "http_request", method=request.method, route=route,
                  status_code=response.status_code, duration_ms=round((time.perf_counter() - started) * 1000, 2))
        response.headers["X-Request-ID"] = request_id
        return response
    finally:
        request_id_var.reset(token)


@app.exception_handler(RequestValidationError)
async def validation_error_handler(request: Request, exc: RequestValidationError):
    if _is_durable_execution_path(request.url.path):
        return JSONResponse(
            status_code=422,
            content={"error_category": "invalid_request", "detail": "The execution request is invalid."},
        )
    # Omit rejected input values; validation locations/messages remain useful to clients.
    details = [
        {"loc": list(error.get("loc", ())), "msg": error.get("msg", "Invalid value"), "type": error.get("type", "value_error")}
        for error in exc.errors()
    ]
    return JSONResponse(status_code=422, content={"detail": details})


@app.exception_handler(HTTPException)
async def expected_http_error_handler(request: Request, exc: HTTPException):
    if _is_durable_execution_path(request.url.path):
        categories = {
            401: ("authentication_required", "Authentication is required."),
            403: ("csrf_failed", "Request verification failed."),
            404: ("automation_unavailable", "The automation is unavailable."),
            409: ("execution_conflict", "The execution request conflicts with current state."),
            422: ("invalid_request", "The execution request is invalid."),
            503: ("service_unavailable", "The service is temporarily unavailable."),
        }
        category, detail = categories.get(
            exc.status_code, ("internal_error", "The request could not be completed.")
        )
        return JSONResponse(status_code=exc.status_code, content={"error_category": category, "detail": detail}, headers=exc.headers)
    return JSONResponse(status_code=exc.status_code, content={"detail": exc.detail}, headers=exc.headers)


@app.exception_handler(Exception)
async def unexpected_error_handler(request: Request, exc: Exception):
    log_event(logging.getLogger("synapse.errors"), logging.ERROR, "unhandled_exception",
              method=request.method, route=getattr(request.scope.get("route"), "path", "unmatched"),
              status_code=500, error_category=type(exc).__name__)
    if _is_durable_execution_path(request.url.path):
        return JSONResponse(
            status_code=500,
            content={"error_category": "internal_error", "detail": "The request could not be completed."},
        )
    return JSONResponse(status_code=500, content={"detail": "Internal server error"})

app.include_router(auth.router)
app.include_router(memory.router)
app.include_router(mcp.router)
app.include_router(ai.router)
app.include_router(knowledge.router)
app.include_router(goals.router)
app.include_router(tasks.router)
app.include_router(activity.router)
app.include_router(studio.router)
app.include_router(research.router)
app.include_router(learning.router)
app.include_router(workspace_ext.integrations_router)
app.include_router(workspace_ext.automations_router)
app.include_router(workspace_ext.settings_router)
app.include_router(notifications.router)
app.include_router(profile.router)

@app.get("/")
def welcome():
    return {
        "message": "Welcome to Synapse"
    }

@app.get("/health/live", tags=["System"])
@app.get("/health", tags=["System"])
def health_live():
    return {
        "status": "healthy",
        "service": "synapse-api"
    }


@app.get("/health/ready", tags=["System"])
def health_ready(db: Session = Depends(get_db)):
    try:
        db.execute(text("SELECT 1"))
        return {"status": "ready", "service": "synapse-api", "database": "reachable"}
    except SQLAlchemyError:
        db.rollback()
        log_event(logging.getLogger("synapse.database"), logging.ERROR, "database_readiness_failed",
                  method="GET", route="/health/ready", status_code=503,
                  error_category="SQLAlchemyError")
        raise HTTPException(status_code=503, detail="Service temporarily unavailable")

@app.get("/about")
def about():
    return {
        "name": "Synapse",
        "purpose": "Personal Intelligence System"
    }
