"""FastAPI application."""

from fastapi import FastAPI
from pydantic import BaseModel

from briefklar.config import APP_NAME

app = FastAPI(title=APP_NAME)


class HealthResponse(BaseModel):
    status: str
    app: str


@app.get("/health")
def health() -> HealthResponse:
    return HealthResponse(status="ok", app=APP_NAME)
