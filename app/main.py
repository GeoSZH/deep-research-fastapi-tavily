from contextlib import asynccontextmanager
import json
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from app.config import get_settings
from app.models import ResearchRequest, ResearchResponse
from app.services.research_agent import ResearchAgent


BASE_DIR = Path(__file__).resolve().parent
templates = Jinja2Templates(directory=str(BASE_DIR / "templates"))


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    app.state.settings = settings
    app.state.agent = ResearchAgent(settings)
    yield


app = FastAPI(title="Deep Research", lifespan=lifespan)
app.mount("/static", StaticFiles(directory=str(BASE_DIR / "static")), name="static")


@app.get("/", response_class=HTMLResponse)
async def index(request: Request) -> HTMLResponse:
    return templates.TemplateResponse(
        "index.html",
        {"request": request, "app_name": get_settings().app_name},
    )


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/api/research", response_model=ResearchResponse)
async def research(request: ResearchRequest, http_request: Request) -> ResearchResponse:
    agent: ResearchAgent = http_request.app.state.agent
    try:
        return await agent.run(request.question)
    except Exception as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@app.post("/api/research/stream")
async def research_stream(request: ResearchRequest, http_request: Request) -> StreamingResponse:
    agent: ResearchAgent = http_request.app.state.agent

    async def event_stream():
        try:
            async for event in agent.stream(request.question):
                yield json.dumps(event.model_dump(), ensure_ascii=False) + "\n"
        except Exception as exc:
            yield json.dumps(
                {
                    "event": "error",
                    "data": {"message": str(exc)},
                },
                ensure_ascii=False,
            ) + "\n"

    return StreamingResponse(
        event_stream(),
        media_type="application/x-ndjson",
        headers={"Cache-Control": "no-cache"},
    )


def run() -> None:
    import uvicorn

    uvicorn.run("app.main:app", host="0.0.0.0", port=8000, reload=True)
