from typing import Annotated

from fastapi import APIRouter, File, Form, UploadFile

from app.schemas.analysis import AnalysisResponse, ReviewRequest
from app.services.analysis_service import run_analysis, run_review

router = APIRouter()


@router.post("/analyze", response_model=AnalysisResponse)
async def analyze(
    file: Annotated[UploadFile, File()],
    game_mode: Annotated[str, Form()] = "Squad",
    region: Annotated[str, Form()] = "Asia",
    previous_message: Annotated[str, Form(max_length=250)] = "",
    perspective: Annotated[str, Form()] = "Classic (TPP)",
) -> AnalysisResponse:
    return await run_analysis(file, game_mode, region, perspective, previous_message)


@router.post("/review", response_model=AnalysisResponse)
async def review(request: ReviewRequest) -> AnalysisResponse:
    return await run_review(request)
