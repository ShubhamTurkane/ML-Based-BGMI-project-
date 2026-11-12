import re

from fastapi import APIRouter, Response
from starlette.concurrency import run_in_threadpool

from app.schemas.analysis import AnalysisResponse
from app.services.report_service import build_report_pdf

router = APIRouter()

MAX_ID_CHARS = 32
FALLBACK_ID = "report"
NON_ALPHANUMERIC = re.compile(r"[^A-Za-z0-9]")


def _safe_id(value: str) -> str:
    cleaned = NON_ALPHANUMERIC.sub("", str(value))[:MAX_ID_CHARS]
    return cleaned or FALLBACK_ID


@router.post(
    "/report",
    response_class=Response,
    responses={200: {"content": {"application/pdf": {}}}},
)
async def report(analysis: AnalysisResponse) -> Response:
    pdf = await run_in_threadpool(build_report_pdf, analysis)
    filename = f"cheatcheck-report-{_safe_id(analysis.analysis_id)}.pdf"
    return Response(
        content=pdf,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )