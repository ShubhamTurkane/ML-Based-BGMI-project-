import logging
import math
import time
import uuid
from datetime import datetime, timezone
from typing import Any

from fastapi import UploadFile
from starlette.concurrency import run_in_threadpool

from app.config import Settings, get_settings
from app.core.features import build_features, to_comparison, to_radar
from app.core.ocr import Token, extract_tokens_two_pass
from app.core.parser import ParsedStats, parse_stats
from app.core.rules import MIN_MATCHES, hard_rules
from app.core.validators import ensure_sufficient, validate_stats, validate_upload
from app.ml.explain import explain, highlights
from app.services.verdict_messages import verdict_message
from app.ml.model import CHEAT_TYPES, load_model
from app.schemas.analysis import AnalysisResponse, AppError, RatioLabel, ReviewRequest

logger = logging.getLogger(__name__)

StatsDict = dict[str, float | int | None]

READ_CHUNK_BYTES = 64 * 1024
BYTES_PER_MB = 1024 * 1024
KD_TREND_DAYS = 7
MAX_FILENAME_CHARS = 120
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
    return not parsed.uncertain and not validate_stats(stats) and all(value is not None for value in stats.values())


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
        "kd_ratio": parsed.kd_ratio,
        "headshot_pct": parsed.headshot_pct,
        "wins": _as_int(parsed.wins),
        "top10": _as_int(parsed.top10),
        "damage": _as_float(parsed.damage),
        "most_finishes": _as_int(parsed.most_finishes),
        "avg_assists": _as_float(parsed.avg_assists),
        "accuracy_pct": parsed.accuracy_pct,
    }
    # A missing optional tile is fine. A contradictory reading deserves a check
    # before replacing it with a typical value that may change the result.
    present = [key for key in stats if key not in CORE_FIELDS and stats[key] is not None]
    for key in parsed.uncertain:
        stats[key] = None
    warnings = validate_stats(stats)
    if warnings:
        logger.info("Stats warnings: %s", warnings)
    invalid = tuple(key for key in stats if key not in CORE_FIELDS and stats[key] is None
                    and (key in present or key in parsed.uncertain))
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


def _score(stats: StatsDict, mode: str, ratio_label: RatioLabel, settings: Settings,
           previous: str = "") -> dict[str, Any]:
    matches = int(stats["matches"])
    if matches < MIN_MATCHES:
        return _unscored(True, {"low_sample": f"Found {matches} matches. At least {MIN_MATCHES} are required."}, previous)
    hits = hard_rules(stats, ratio_label)
    if hits:
        return _unscored(False, hits, previous)

    ensure_sufficient(stats, ratio_label)
    features = build_features(stats, settings.damage_field_mode, mode, ratio_label)
    try:
        model = load_model()
        raw = model.predict_proba(features.vector)
        probabilities = {name: _to_percent(raw[name]) for name in CHEAT_TYPES}
    except Exception as error:
        logger.exception("Scoring failed")
        raise AppError(code="internal_error", status_code=503,
                       message="The trained model is unavailable. Please try again later.") from error
    top_type = max(probabilities, key=probabilities.get)
    score = probabilities[top_type]
    cheat = score >= settings.cheat_threshold
    points = highlights(stats, ratio_label, features.values)
    if not cheat and not points and score >= settings.suspicious_threshold:
        # The previous amber band is a clean result. Name a strong observed stat if present.
        if stats["headshot_pct"] >= 20:
            points["headshot_pct"] = f"{stats['headshot_pct']:g}% headshot rate"
        elif stats["kd_ratio"] >= 7:
            points["ratio"] = f"{stats['kd_ratio']:g} {ratio_label}"
        elif (stats.get("accuracy_pct") or 0) >= 20:
            points["accuracy_pct"] = f"{stats['accuracy_pct']:g}% accuracy"
    case = "cheat" if cheat else "standout" if points else "clean"
    message = verdict_message(case, next(iter(points.values()), ""), previous)
    return {
        "model_source": "trained", "low_sample": False, "imputed_fields": features.imputed,
        "probabilities": probabilities,
        "verdict": {
            "level": "cheat" if cheat else "clean",
            "label": top_type.replace("_", " ").upper() if cheat else "NONE",
            "title": "SUSPECTED CHEAT" if cheat else "NO CHEAT DETECTED",
            "confidence": score if cheat else 100 - score,
            "message": message,
        },
        "reasons": explain(model, features, stats, top_type, score, settings.cheat_threshold, points),
        "radar": to_radar(features.values),
        "comparison": to_comparison(features.values, features.imputed),
    }


def _unscored(low: bool, reasons: dict[str, str], previous: str) -> dict[str, Any]:
    return {
        "model_source": "none" if low else "rule", "low_sample": low,
        "imputed_fields": [], "probabilities": None, "radar": [], "comparison": [],
        "verdict": {
            "level": "insufficient" if low else "cheat",
            "title": "NEED MORE DATA" if low else "CHEATER",
            "label": "NONE" if low else "HARD RULE",
            "confidence": None,
            "message": verdict_message("insufficient" if low else "cheat", previous=previous),
        },
        "reasons": [{"key": key, "icon": "trend" if low else "bolt", "text": text}
                    for key, text in reasons.items()],
    }


def _created_at() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


async def run_analysis(
    file: UploadFile,
    game_mode: str | None,
    region: str | None,
    perspective: str | None,
    previous_message: str = "",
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
        stats, started, filename, mode, area, view, parsed.ratio_label, parsed, previous_message
    )


async def run_review(request: ReviewRequest) -> AnalysisResponse:
    started = time.perf_counter()
    stats = request.stats.model_dump()
    for key in ("accuracy_pct", "headshot_pct"):
        value = stats.get(key)
        if value is None:
            continue
        if request.percentage_unit == "fraction" or (request.percentage_unit == "auto" and 0 < value < 1):
            stats[key] = round(value * 100, 8)
    if validate_stats(stats):
        raise AppError(
            code="invalid_request",
            message="Check percentage units, damage and counts. Wins cannot exceed Top 10 or matches.",
            status_code=422,
        )
    return await _finish_analysis(
        stats, started, _safe_filename(request.filename), request.game_mode,
        request.region, request.perspective, request.ratio_label, previous=request.previous_message,
    )


async def _finish_analysis(
    stats: StatsDict, started: float, filename: str, mode: str, area: str, view: str,
    ratio_label: RatioLabel, parsed: ParsedStats | None = None, previous: str = "",
) -> AnalysisResponse:
    kd_trend = _build_kd_trend(parsed.kd_history) if parsed else None
    scored = await run_in_threadpool(_score, stats, mode, ratio_label, get_settings(), previous)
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
