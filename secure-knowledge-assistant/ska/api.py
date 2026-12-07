"""REST API: POST /ask with API-key authentication."""
from __future__ import annotations

from fastapi import Depends, FastAPI, HTTPException, Request
from pydantic import BaseModel, Field

from .agent import Agent
from .auth import Principal, extract_key
from .service import KnowledgeService


class AskRequest(BaseModel):
    question: str = Field(min_length=1, max_length=1000)


class Citation(BaseModel):
    doc_id: str
    title: str
    section: str
    version: str = ""
    date: str = ""
    section_id: str = ""
    chapter: str | None = None


class AskResponse(BaseModel):
    answer: str
    found: bool
    citations: list[Citation]


def create_app(service: KnowledgeService | None = None) -> FastAPI:
    svc = service or KnowledgeService()
    agent = Agent(svc)
    app = FastAPI(title="Secure Knowledge Assistant", version="1.0")

    def auth(request: Request) -> Principal:
        p = svc.authenticate(extract_key(request.headers))
        if p is None:
            svc.log_unauthorized("ask")
            raise HTTPException(status_code=401, detail="Invalid or missing API key",
                                headers={"WWW-Authenticate": "Bearer"})
        return p

    @app.post("/ask", response_model=AskResponse)
    def ask(body: AskRequest, principal: Principal = Depends(auth)) -> AskResponse:
        result = agent.ask(principal, body.question)
        svc.audit.record(tool="ask", query=body.question, principal=principal, results=len(result["citations"]),
                         outcome="ok" if result["found"] else "not_found")
        return AskResponse(answer=result["answer"], found=result["found"], citations=result["citations"])

    @app.get("/health")
    def health() -> dict:
        return {"status": "ok"}

    app.state.service = svc
    app.state.agent = agent
    return app


def app_factory() -> FastAPI:   # uvicorn --factory ska.api:app_factory
    return create_app()
