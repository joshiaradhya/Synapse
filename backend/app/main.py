from fastapi import FastAPI
from backend.app.routers import activity, auth, goals, knowledge, memory, studio, tasks

app = FastAPI(
    title="Synapse API",
    description="Personal Intelligence and Execution System",
    version="0.1.0"
)

app.include_router(auth.router)
app.include_router(memory.router)
app.include_router(knowledge.router)
app.include_router(goals.router)
app.include_router(tasks.router)
app.include_router(activity.router)
app.include_router(studio.router)

@app.get("/")
def welcome():
    return {
        "message": "Welcome to Synapse"
    }

@app.get("/health", tags=["System"])
def health_check():
    return {
        "status": "healthy",
        "service": "synapse-api"
    }

@app.get("/about")
def about():
    return {
        "name": "Synapse",
        "purpose": "Personal Intelligence System"
    }