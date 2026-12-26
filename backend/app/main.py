from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy import text
from backend.app.database import get_db
from fastapi import Depends
from sqlalchemy.orm import Session
from backend.app.routers import (
    activity,
    auth,
    goals,
    knowledge,
    learning,
    memory,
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


@app.exception_handler(RequestValidationError)
async def validation_error_handler(request: Request, exc: RequestValidationError):
    # Omit rejected input values; validation locations/messages remain useful to clients.
    details = [
        {"loc": list(error.get("loc", ())), "msg": error.get("msg", "Invalid value"), "type": error.get("type", "value_error")}
        for error in exc.errors()
    ]
    return JSONResponse(status_code=422, content={"detail": details})


@app.exception_handler(Exception)
async def unexpected_error_handler(request: Request, exc: Exception):
    return JSONResponse(status_code=500, content={"detail": "Internal server error"})

app.include_router(auth.router)
app.include_router(memory.router)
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
        raise HTTPException(status_code=503, detail="Service temporarily unavailable")

@app.get("/about")
def about():
    return {
        "name": "Synapse",
        "purpose": "Personal Intelligence System"
    }
