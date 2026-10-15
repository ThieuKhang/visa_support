import os
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field, field_validator

if __package__:
    from .gemini import (
        GeminiConfigurationError,
        GeminiRequestError,
        generate_response,
    )
    from .rag import (
        KnowledgeBaseError,
        LanguageModelError,
        RAGConfigurationError,
        answer_question,
    )
else:
    from gemini import GeminiConfigurationError, GeminiRequestError, generate_response
    from rag import (
        KnowledgeBaseError,
        LanguageModelError,
        RAGConfigurationError,
        answer_question,
    )


class ChatContext(BaseModel):
    model_config = ConfigDict(extra="forbid")

    country_code: str = Field(min_length=2, max_length=2, pattern="^[A-Za-z]{2}$")


class ChatRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    question: str = Field(min_length=1, max_length=2000)
    context: ChatContext

    @field_validator("question")
    @classmethod
    def question_must_not_be_blank(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Question must not be blank.")
        return value


class Source(BaseModel):
    section: str
    url: str
    last_updated: str


class ChatResponse(BaseModel):
    answer: str
    sources: list[Source]
    disclaimer: str


class GeminiRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    prompt: str = Field(min_length=1, max_length=4000)

    @field_validator("prompt")
    @classmethod
    def prompt_must_not_be_blank(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Prompt must not be blank.")
        return value


class GeminiResponse(BaseModel):
    response: str


app = FastAPI(title="Verified Student Visa Assistant")

allowed_origins = [
    origin.strip()
    for origin in os.getenv(
        "CORS_ORIGINS",
        "http://localhost:5500,http://127.0.0.1:5500,"
        "http://localhost:8000,http://127.0.0.1:8000",
    ).split(",")
    if origin.strip()
]
app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins,
    allow_origin_regex=(
        r"https?://(localhost|127\.0\.0\.1|192\.168\.\d{1,3}\.\d{1,3})(:\d+)?$"
    ),
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type"],
)


@app.post("/chat", response_model=ChatResponse)
def chat(request: ChatRequest) -> dict[str, Any]:
    try:
        return answer_question(
            question=request.question,
            country_code=request.context.country_code.upper(),
        )
    except RAGConfigurationError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except KnowledgeBaseError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except LanguageModelError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@app.post("/gemini", response_model=GeminiResponse)
def gemini(request: GeminiRequest) -> GeminiResponse:
    try:
        return GeminiResponse(response=generate_response(request.prompt))
    except GeminiConfigurationError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except GeminiRequestError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


frontend_directory = Path(__file__).resolve().parent.parent / "frontend"
app.mount("/", StaticFiles(directory=frontend_directory, html=True), name="frontend")
