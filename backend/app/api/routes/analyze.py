from typing import Annotated

from fastapi import APIRouter, File, Form, UploadFile

from app.schemas.analysis import AnalysisResponse
from app.services.analysis_service import run_analysis

router = APIRouter()


@router.post("/analyze", response_model=AnalysisResponse)
async def analyze(
    file: Annotated[UploadFile, File()],
    game_mode: Annotated[str, Form()] = "Squad",
    region: Annotated[str, Form()] = "Asia",
    perspective: Annotated[str, Form()] = "Classic (TPP)",
) -> AnalysisResponse:
    return await run_analysis(file, game_mode, region, perspective)