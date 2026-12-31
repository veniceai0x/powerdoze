from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from .api import router
from .config import get_settings
from .db import Database
from .orchestrator import Orchestrator, OrchestratorError
from .scope import ScopeError


BASE_DIR = Path(__file__).resolve().parent.parent
WEB_DIR = BASE_DIR / "web"

settings = get_settings()
db = Database(settings.database_path)
db.init()
orchestrator = Orchestrator(db, settings)

app = FastAPI(title="Powerdoze", version="0.1.0")
app.state.orchestrator = orchestrator
app.include_router(router)
app.mount("/static", StaticFiles(directory=WEB_DIR), name="static")


@app.get("/", include_in_schema=False)
def index() -> FileResponse:
    return FileResponse(WEB_DIR / "index.html")


@app.exception_handler(ScopeError)
def scope_error_handler(request: Request, exc: ScopeError) -> JSONResponse:
    del request
    return JSONResponse(status_code=422, content={"detail": str(exc)})


@app.exception_handler(OrchestratorError)
def orchestrator_error_handler(request: Request, exc: OrchestratorError) -> JSONResponse:
    del request
    return JSONResponse(status_code=exc.status_code, content={"detail": str(exc)})
