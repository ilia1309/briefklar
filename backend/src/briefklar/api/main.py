"""FastAPI application: POST /analyze and helpers for the web app."""

import asyncio
import time
import uuid
from collections.abc import Awaitable, Callable
from enum import StrEnum
from typing import Annotated

import structlog
from fastapi import Depends, FastAPI, File, Form, Request, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, Response
from pydantic import BaseModel
from slowapi import Limiter
from slowapi.errors import RateLimitExceeded
from slowapi.util import get_remote_address

from briefklar.analyze import Origin, analyze_letter
from briefklar.config import APP_NAME, SUPPORTED_LANGUAGES, Settings, get_settings
from briefklar.export import ReplyExport, to_docx, to_pdf
from briefklar.ingest import IngestError, load_letter
from briefklar.llm import LLMBackend, LLMError, OllamaBackend
from briefklar.log_config import setup_logging
from briefklar.models import LetterAnalysis
from briefklar.templates import (
    TEMPLATES,
    DraftResult,
    Template,
    TemplateInputError,
    prepare_draft,
    write_draft,
)

settings = get_settings()
setup_logging(settings.log_level)
log = structlog.get_logger()

app = FastAPI(title=f"{APP_NAME} API", version="0.1.0")
app.add_middleware(
    CORSMiddleware, allow_origins=settings.cors_origins, allow_methods=["GET", "POST"]
)
limiter = Limiter(key_func=get_remote_address)
app.state.limiter = limiter

# Ollama works on one request at a time; more would only slow every request down.
_model_slot = asyncio.Semaphore(1)


class Mode(StrEnum):
    QUALITY = "quality"
    FAST = "fast"


class ApiError(Exception):
    def __init__(self, status: int, code: str, message: str) -> None:
        self.status, self.code, self.message = status, code, message


class ErrorBody(BaseModel):
    code: str
    message: str


class ErrorResponse(BaseModel):
    error: ErrorBody


class HealthResponse(BaseModel):
    status: str
    app: str


class LanguageOut(BaseModel):
    code: str
    name: str


def _error(status: int, code: str, message: str) -> JSONResponse:
    body = ErrorResponse(error=ErrorBody(code=code, message=message))
    return JSONResponse(status_code=status, content=body.model_dump())


@app.exception_handler(ApiError)
async def handle_api_error(_: Request, exc: ApiError) -> JSONResponse:
    log.info("request_failed", code=exc.code, status=exc.status)
    return _error(exc.status, exc.code, exc.message)


@app.exception_handler(RequestValidationError)
async def handle_validation_error(_: Request, exc: RequestValidationError) -> JSONResponse:
    fields = ", ".join(".".join(str(p) for p in e["loc"][1:]) for e in exc.errors())
    return _error(422, "invalid_request", f"Missing or invalid fields: {fields}")


@app.exception_handler(RateLimitExceeded)
async def handle_rate_limit(_: Request, exc: RateLimitExceeded) -> JSONResponse:
    return _error(429, "rate_limited", f"Too many requests ({exc.detail}). Try again later.")


@app.middleware("http")
async def request_context(
    request: Request, call_next: Callable[[Request], Awaitable[Response]]
) -> Response:
    request_id = uuid.uuid4().hex[:12]
    structlog.contextvars.bind_contextvars(request_id=request_id)
    started = time.perf_counter()
    try:
        response = await call_next(request)
    finally:
        structlog.contextvars.unbind_contextvars("request_id")
    response.headers["X-Request-ID"] = request_id
    log.info(
        "request",
        request_id=request_id,
        method=request.method,
        path=request.url.path,
        status=response.status_code,
        ms=round((time.perf_counter() - started) * 1000),
    )
    return response


async def _run_model[T](settings: Settings, func: Callable[..., T], *args: object) -> T:
    """Wait for the model slot, run the blocking call in a thread, map errors to API errors."""
    try:
        await asyncio.wait_for(_model_slot.acquire(), timeout=settings.queue_timeout_s)
    except TimeoutError as exc:
        raise ApiError(503, "busy", "The model is busy. Please try again in a minute.") from exc
    try:
        return await run_in_threadpool(func, *args)
    except LLMError as exc:
        raise ApiError(502, "model_error", str(exc)) from exc
    finally:
        _model_slot.release()


def get_llm_factory(
    settings: Annotated[Settings, Depends(get_settings)],
) -> Callable[[Mode], LLMBackend]:
    """Dependency: builds the backend for a mode. Tests override this with a fake."""

    def build(mode: Mode) -> LLMBackend:
        model = settings.fast_model_name if mode is Mode.FAST else settings.model_name
        return OllamaBackend.from_settings(settings, model)

    return build


@app.get("/health")
def health() -> HealthResponse:
    return HealthResponse(status="ok", app=APP_NAME)


@app.get("/languages")
def languages() -> list[LanguageOut]:
    return [
        LanguageOut(code=code, name=lang.display_name) for code, lang in SUPPORTED_LANGUAGES.items()
    ]


@app.post(
    "/analyze",
    responses={code: {"model": ErrorResponse} for code in (400, 413, 422, 429, 502, 503)},
)
@limiter.limit(settings.rate_limit)
async def analyze(
    request: Request,  # read by the rate limiter
    files: Annotated[list[UploadFile], File(description="One PDF, or one photo per page")],
    settings: Annotated[Settings, Depends(get_settings)],
    llm_for: Annotated[Callable[[Mode], LLMBackend], Depends(get_llm_factory)],
    lang: Annotated[str, Form()] = "en",
    mode: Annotated[Mode, Form()] = Mode.QUALITY,
    origin: Annotated[Origin, Form()] = Origin.GERMANY,
) -> LetterAnalysis:
    if lang not in SUPPORTED_LANGUAGES:
        raise ApiError(
            422, "unsupported_language", f"Choose one of: {', '.join(SUPPORTED_LANGUAGES)}"
        )

    limit = settings.max_upload_mb * 1024 * 1024
    contents, total = [], 0
    for upload in files:
        data = await upload.read(limit + 1)  # kept in memory only, never written to disk
        total += len(data)
        if total > limit:
            raise ApiError(
                413, "file_too_large", f"Upload is larger than {settings.max_upload_mb} MB."
            )
        contents.append(data)

    try:
        letter = load_letter(contents, max_pages=settings.max_pages)
    except IngestError as exc:
        raise ApiError(400, "invalid_file", str(exc)) from exc

    result = await _run_model(settings, analyze_letter, letter, lang, llm_for(mode), None, origin)

    meta = result.meta
    log.info(
        "analyzed",
        model=meta.model,
        pages=meta.page_count,
        lang=lang,
        origin=origin,
        latency_s=meta.latency_s,
        input_tokens=meta.input_tokens,
        output_tokens=meta.output_tokens,
        dropped_dates=meta.dropped_dates,
    )
    return result


class DraftRequest(BaseModel):
    values: dict[str, str]
    lang: str = "en"
    mode: Mode = Mode.QUALITY


class ExportFormat(StrEnum):
    DOCX = "docx"
    PDF = "pdf"


EXPORT_TYPES = {
    ExportFormat.DOCX: "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    ExportFormat.PDF: "application/pdf",
}


@app.get("/templates")
def templates() -> list[Template]:
    return list(TEMPLATES.values())


@app.post(
    "/templates/{template_id}/draft",
    responses={code: {"model": ErrorResponse} for code in (404, 422, 429, 502, 503)},
)
@limiter.limit(settings.rate_limit)
async def draft(
    request: Request,  # read by the rate limiter
    template_id: str,
    body: DraftRequest,
    settings: Annotated[Settings, Depends(get_settings)],
    llm_for: Annotated[Callable[[Mode], LLMBackend], Depends(get_llm_factory)],
) -> DraftResult:
    if template_id not in TEMPLATES:
        raise ApiError(404, "unknown_template", f"Unknown template '{template_id}'.")
    try:
        prompt = prepare_draft(template_id, body.values, body.lang)
    except TemplateInputError as exc:
        raise ApiError(422, "invalid_request", str(exc)) from exc
    result = await _run_model(settings, write_draft, prompt, body.lang, llm_for(body.mode))
    log.info("drafted", template=template_id, lang=body.lang)
    return result


@app.post(
    "/reply/export",
    response_class=Response,
    responses={
        200: {"content": {t: {} for t in EXPORT_TYPES.values()}},
        422: {"model": ErrorResponse},
    },
)
def export_reply(reply: ReplyExport, format: ExportFormat = ExportFormat.DOCX) -> Response:
    data = to_docx(reply) if format is ExportFormat.DOCX else to_pdf(reply)
    return Response(
        data,
        media_type=EXPORT_TYPES[format],
        headers={"Content-Disposition": f'attachment; filename="antwort.{format}"'},
    )
