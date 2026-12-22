import logging
import math
import time
import uuid
from datetime import datetime, timezone
from typing import Any

from fastapi import UploadFile
from starlette.concurrency import run_in_threadpool

from app.config import Settings, get_settings
from app.core.features import build_features, is_low_sample, to_comparison, to_radar
from app.core.ocr import Token, extract_tokens_two_pass
from app.core.parser import ParsedStats, parse_stats
from app.core.validators import ensure_sufficient, validate_stats, validate_upload
from app.ml.explain import explain
from app.ml.model import CHEAT_TYPES, load_model
from app.schemas.analysis import AnalysisResponse, AppError, RatioLabel, ReviewRequest

logger = logging.getLogger(__name__)

StatsDict = dict[str, float | int | None]

READ_CHUNK_BYTES = 64 * 1024
BYTES_PER_MB = 1024 * 1024
KD_TREND_DAYS = 7
MAX_FILENAME_CHARS = 120
MAX_REASONS = 3
DEFAULT_FILENAME = "screenshot"
DEFAULT_GAME_MODE = "Squad"
DEFAULT_REGION = "Asia"
DEFAULT_PERSPECTIVE = "Classic (TPP)"
CORE_FIELDS = ("matches", "kd_ratio", "headshot_pct")

GAME_MODES: dict[str, str] = {"solo": "Solo", "duo": "Duo", "squad": "Squad"}

REGIONS: dict[str, str] = {
    "asia": "Asia",
    "europe": "Europe",
    "north america": "North America",
    "south america": "South America",
    "middle east": "Middle East",
}

PERSPECTIVES: dict[str, str] = {
    "classic (tpp)": "Classic (TPP)",
    "classic tpp": "Classic (TPP)",
    "tpp": "Classic (TPP)",
    "classic (fpp)": "Classic (FPP)",
    "classic fpp": "Classic (FPP)",
    "fpp": "Classic (FPP)",
}

VERDICT_TITLES: dict[str, str] = {
    "cheat": "SUSPECTED CHEAT",
    "suspicious": "SUSPICIOUS ACTIVITY",
    "clean": "NO CHEAT DETECTED",
}


def _normalize_choice(
    value: str | None, options: dict[str, str], default: str, field: str
) -> str:
    if value is None:
        return default
    key = " ".join(str(value).replace("_", " ").replace("-", " ").casefold().split())
    choice = options.get(key)
    if choice is None:
        allowed = ", ".join(sorted(set(options.values())))
        raise AppError(
            code="invalid_request",
            message=f"Unsupported {field}. Allowed values: {allowed}.",
            status_code=422,
        )
    return choice


def _safe_filename(name: str | None) -> str:
    cleaned = "".join(ch for ch in str(name or "") if ch.isprintable())
    cleaned = cleaned.replace("\\", "/").rsplit("/", 1)[-1].strip()
    if not cleaned:
        return DEFAULT_FILENAME
    return cleaned[:MAX_FILENAME_CHARS]


def _finite(value: Any) -> float | None:
    if value is None or isinstance(value, bool):
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) else None


def _as_int(value: Any) -> int | None:
    number = _finite(value)
    return None if number is None else int(round(number))


def _as_float(value: Any, digits: int = 2) -> float | None:
    number = _finite(value)
    return None if number is None else round(number, digits)


def _to_percent(value: Any) -> int:
    number = _finite(value)
    if number is None:
        return 0
    return int(min(max(math.floor(number + 0.5), 0), 100))


def _confidence_fraction(value: Any) -> float:
    number = _finite(value)
    if number is None:
        return 0.0
    return round(min(max(number, 0.0), 1.0), 2)


def _too_large(max_bytes: int) -> AppError:
    return AppError(
        code="file_too_large",
        message=f"The file is larger than the {max_bytes / BYTES_PER_MB:g} MB limit.",
        status_code=413,
    )


async def _read_capped(file: UploadFile, max_bytes: int) -> bytes:
    declared = file.size
    if declared is not None and declared > max_bytes:
        raise _too_large(max_bytes)
    chunks: list[bytes] = []
    total = 0
    try:
        while True:
            chunk = await file.read(READ_CHUNK_BYTES)
            if not chunk:
                break
            total += len(chunk)
            if total > max_bytes:
                raise _too_large(max_bytes)
            chunks.append(chunk)
    except (OSError, RuntimeError) as error:
        raise AppError(
            code="invalid_request",
            message="The uploaded file could not be read.",
            status_code=422,
        ) from error
    return b"".join(chunks)


def _core_fields_present(tokens: list[Token]) -> bool:
    try:
        parsed = parse_stats(tokens)
    except Exception:
        return False
    stats = {field: getattr(parsed, field) for field in CORE_FIELDS}
    return not validate_stats(stats) and all(value is not None for value in stats.values())


def _scan(
    data: bytes, filename: str, content_type: str, max_bytes: int
) -> tuple[StatsDict, ParsedStats]:
    image = validate_upload(filename, content_type, data, max_bytes)
    try:
        tokens = extract_tokens_two_pass(image, _core_fields_present)
    finally:
        image.close()
    parsed = parse_stats(tokens)
    stats: StatsDict = {
        "matches": _as_int(parsed.matches),
        "kd_ratio": _as_float(parsed.kd_ratio),
        "headshot_pct": _as_float(parsed.headshot_pct),
        "wins": _as_int(parsed.wins),
        "top10": _as_int(parsed.top10),
        "damage": _as_float(parsed.damage),
    }
    # A missing optional tile is fine. A contradictory reading deserves a check
    # before replacing it with a typical value that may change the result.
    present = [key for key in ("wins", "top10", "damage") if stats[key] is not None]
    warnings = validate_stats(stats)
    if warnings:
        logger.info("Stats warnings: %s", warnings)
    invalid = tuple(key for key in present if stats[key] is None)
    ensure_sufficient(stats, parsed.ratio_label, invalid_optional=invalid)
    return stats, parsed


def _build_kd_trend(history: list[float] | None) -> list[dict[str, Any]] | None:
    if history is None or len(history) != KD_TREND_DAYS:
        return None
    values = [_finite(item) for item in history]
    if any(item is None or item < 0 for item in values):
        return None
    return [
        {"day": f"D{index}", "kd": round(float(item), 2)}
        for index, item in enumerate(values, start=1)
    ]


def _build_verdict(
    probabilities: dict[str, int], cheat_threshold: float, suspicious_threshold: float
) -> dict[str, Any]:
    top_type = max(CHEAT_TYPES, key=lambda name: probabilities[name])
    top_score = probabilities[top_type]
    if top_score >= cheat_threshold:
        level = "cheat"
    elif top_score >= suspicious_threshold:
        level = "suspicious"
    else:
        level = "clean"
    if level == "clean":
        label = "NONE"
        confidence = 100 - top_score
    else:
        label = top_type.replace("_", " ").upper()
        confidence = top_score
    return {
        "level": level,
        "label": label,
        "title": VERDICT_TITLES[level],
        "confidence": confidence,
    }


INSUFFICIENT_TITLE = "NEED MORE DATA"


def _insufficient(
    features: Any, model_source: str, reason: str, message: str
) -> dict[str, Any]:
    return {
        "model_source": model_source,
        "low_sample": reason == "low_sample",
        "imputed_fields": list(features.imputed),
        "probabilities": {name: 0 for name in CHEAT_TYPES},
        "verdict": {
            "level": "insufficient",
            "label": "NONE",
            "title": INSUFFICIENT_TITLE,
            "confidence": 0,
        },
        "reasons": [{"key": reason, "icon": "trend", "text": message}],
        "radar": to_radar(features.values),
        "comparison": to_comparison(features.values),
    }


def _score(
    stats: StatsDict, kd_trend: list[dict[str, Any]] | None, settings: Settings
) -> dict[str, Any]:
    features = build_features(dict(stats), str(settings.damage_field_mode))
    model = load_model()
    matches = int(stats["matches"] or 0)
    minimum = int(settings.min_matches_for_confidence)
    if is_low_sample(matches, minimum):
        return _insufficient(
            features, model.source, "low_sample",
            f"Only {matches} matches found. At least {minimum} are needed for a reliable check.",
        )
    for field, maximum in model.metadata.get("training_maxima", {}).items():
        if field in ("kd_ratio", "headshot_pct") and features.values[field] > maximum:
            label = "ratio" if field == "kd_ratio" else "headshot rate"
            return _insufficient(
                features, model.source, "training_gap",
                f"The {label} exceeds the highest value in the training data ({maximum:g}). "
                "Check the screenshot and decimal point. No verdict was issued.",
            )
    if (
        model.metadata.get("kd_20_to_40_low_headshot_rows") == 0
        and 20 <= features.values["kd_ratio"] < 40
        and features.values["headshot_pct"] <= 20
    ):
        return _insufficient(
            features, model.source, "training_gap",
            "The training data has no examples in this K/D and headshot range. No verdict was issued.",
        )
    raw = model.predict_proba(features.vector)
    probabilities = {name: _to_percent(raw.get(name, 0.0)) for name in CHEAT_TYPES}
    verdict = _build_verdict(
        probabilities,
        float(settings.cheat_threshold),
        float(settings.suspicious_threshold),
    )
    reasons = explain(
        model,
        features.vector,
        features.values,
        {name: float(score) for name, score in probabilities.items()},
        kd_trend,
    )
    return {
        "model_source": model.source,
        "low_sample": False,
        "imputed_fields": list(features.imputed),
        "probabilities": probabilities,
        "verdict": verdict,
        "reasons": list(reasons)[:MAX_REASONS],
        "radar": to_radar(features.values),
        "comparison": to_comparison(features.values),
    }


def _created_at() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


async def run_analysis(
    file: UploadFile,
    game_mode: str | None,
    region: str | None,
    perspective: str | None,
) -> AnalysisResponse:
    started = time.perf_counter()
    settings = get_settings()
    mode = _normalize_choice(game_mode, GAME_MODES, DEFAULT_GAME_MODE, "game_mode")
    area = _normalize_choice(region, REGIONS, DEFAULT_REGION, "region")
    view = _normalize_choice(perspective, PERSPECTIVES, DEFAULT_PERSPECTIVE, "perspective")

    max_bytes = int(settings.max_upload_mb * BYTES_PER_MB)
    filename = _safe_filename(file.filename)
    content_type = file.content_type or ""
    try:
        data = await _read_capped(file, max_bytes)
    finally:
        await file.close()

    stats, parsed = await run_in_threadpool(
        _scan, data, filename, content_type, max_bytes
    )
    return await _finish_analysis(
        stats, started, filename, mode, area, view, parsed.ratio_label, parsed
    )


async def run_review(request: ReviewRequest) -> AnalysisResponse:
    started = time.perf_counter()
    stats = request.stats.model_dump()
    if validate_stats(stats):
        raise AppError(
            code="invalid_request",
            message="Wins cannot exceed Top 10 or matches. Check the Top 10 count and damage too.",
            status_code=422,
        )
    return await _finish_analysis(
        stats, started, _safe_filename(request.filename), request.game_mode,
        request.region, request.perspective, request.ratio_label,
    )


async def _finish_analysis(
    stats: StatsDict, started: float, filename: str, mode: str, area: str, view: str,
    ratio_label: RatioLabel, parsed: ParsedStats | None = None,
) -> AnalysisResponse:
    kd_trend = _build_kd_trend(parsed.kd_history) if parsed else None
    scored = await run_in_threadpool(_score, stats, kd_trend, get_settings())
    scan_time = round(time.perf_counter() - started, 1)

    return AnalysisResponse.model_validate(
        {
            "analysis_id": uuid.uuid4().hex[:12],
            "created_at": _created_at(),
            "scan_time_seconds": scan_time,
            "filename": filename,
            "meta": {
                "game_mode": mode,
                "region": area,
                "perspective": view,
                "model_source": scored["model_source"],
                "low_sample": scored["low_sample"],
                "imputed_fields": scored["imputed_fields"],
                "ocr_mean_confidence": _confidence_fraction(parsed.mean_confidence) if parsed else None,
                "ratio_label": ratio_label,
                "reviewed": parsed is None,
            },
            "stats": stats,
            "radar": scored["radar"],
            "comparison": scored["comparison"],
            "kd_trend": kd_trend,
            "probabilities": scored["probabilities"],
            "verdict": scored["verdict"],
            "reasons": scored["reasons"],
        }
    )
