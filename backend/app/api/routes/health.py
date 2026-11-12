from fastapi import APIRouter
from pydantic import BaseModel

from app.config import APP_VERSION
from app.core.ocr import is_ocr_ready
from app.ml.model import model_source
from app.schemas.analysis import ModelSource

router = APIRouter(tags=["health"])


class HealthStatus(BaseModel):
    status: str
    ocr_ready: bool
    model_source: ModelSource
    version: str


@router.get("/health")
def get_health() -> HealthStatus:
    return HealthStatus(
        status="ok",
        ocr_ready=is_ocr_ready(),
        model_source=model_source(),
        version=APP_VERSION,
    )