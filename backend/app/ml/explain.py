import logging
import math
import threading
from importlib.util import find_spec
from collections.abc import Callable, Mapping, Sequence
from typing import Any

import numpy as np

from app.config import get_settings
from app.core.features import FEATURE_NAMES
from app.ml.model import CHEAT_TYPES, CheatModel, heuristic_terms, vector_to_features

logger = logging.getLogger(__name__)

MAX_REASONS = 3
MIN_CONTRIBUTION_TRAINED = 0.02
MIN_CONTRIBUTION_HEURISTIC = 0.15
JUMP_MIN_POINTS = 3
JUMP_MIN_RATIO = 1.6
JUMP_MIN_RISE = 1.0

CLEAN_REASON: dict[str, str] = {
    "key": "normal",
    "icon": "crosshair",
    "text": "Stats are within normal ranges.",
}

FEATURE_TO_REASON: dict[str, str] = {
    "headshot_pct": "headshot",
    "headshot_z": "headshot",
    "estimated_reaction_ms": "reaction",
    "kd_ratio": "kd",
    "kd_z": "kd",
    "recoil_control_pct": "recoil",
    "damage_z": "damage",
    "damage_per_match": "damage",
    "top10_rate": "placement",
    "win_rate": "placement",
}

REASON_CONTENT: dict[str, tuple[str, str]] = {
    "headshot": ("crosshair", "Headshot rate far above normal."),
    "reaction": ("bolt", "Short estimated reaction time based on K/D and headshots."),
    "kd": ("trend", "K/D ratio far above normal."),
    "recoil": ("crosshair", "High estimated recoil control based on aggregate stats."),
    "damage": ("bolt", "Damage output far above normal."),
    "placement": ("trend", "Placement consistency far above normal."),
    "kd_jump": ("trend", "Sudden K/D jump in 2 days."),
}


def _num(values: Mapping[str, float], name: str, default: float) -> float:
    try:
        number = float(values.get(name, default))
    except (TypeError, ValueError):
        return default
    return number if math.isfinite(number) else default


GATES: dict[str, Callable[[Mapping[str, float]], bool]] = {
    "headshot": lambda v: _num(v, "headshot_z", 0.0) >= 1.5,
    "reaction": lambda v: _num(v, "estimated_reaction_ms", 210.0) <= 150.0,
    "kd": lambda v: _num(v, "kd_z", 0.0) >= 1.5,
    "recoil": lambda v: _num(v, "recoil_control_pct", 60.0) >= 80.0,
    "damage": lambda v: _num(v, "damage_z", 0.0) >= 1.5,
    "placement": lambda v: _num(v, "top10_rate", 0.25) >= 0.5
    or _num(v, "win_rate", 0.05) >= 0.2,
}

_EXPLAINERS: dict[tuple[int, int], tuple[Any, Any]] = {}
_EXPLAINER_LOCK = threading.Lock()


def _reason(key: str) -> dict[str, str]:
    icon, text = REASON_CONTENT[key]
    return {"key": key, "icon": icon, "text": text}


def _top_type(probs: Mapping[str, float]) -> tuple[str | None, float]:
    best_type: str | None = None
    best_score = -1.0
    for cheat_type in CHEAT_TYPES:
        try:
            score = float(probs.get(cheat_type, 0.0))
        except (TypeError, ValueError):
            continue
        if math.isfinite(score) and score > best_score:
            best_type = cheat_type
            best_score = score
    return best_type, max(best_score, 0.0)


def _get_explainer(model: CheatModel, index: int) -> Any:
    estimator = model.estimators[index]
    key = (id(model), index)
    with _EXPLAINER_LOCK:
        cached = _EXPLAINERS.get(key)
        if cached is not None and cached[0] is estimator:
            return cached[1]
    import shap

    explainer = shap.TreeExplainer(estimator)
    with _EXPLAINER_LOCK:
        _EXPLAINERS[key] = (estimator, explainer)
    return explainer


def _positive_row(raw: Any, class_index: int, feature_count: int) -> np.ndarray:
    if isinstance(raw, list):
        array = np.asarray(raw[min(class_index, len(raw) - 1)], dtype=float)
    else:
        array = np.asarray(raw, dtype=float)
        if array.ndim == 3:
            array = array[:, :, min(class_index, array.shape[2] - 1)]
    row = array.reshape(-1) if array.ndim == 1 else array[0]
    if row.shape[0] != feature_count:
        raise ValueError("Unexpected SHAP output shape")
    return np.nan_to_num(row, nan=0.0, posinf=0.0, neginf=0.0)


def _shap_contributions(
    model: CheatModel, vector: Sequence[float], cheat_type: str
) -> dict[str, float]:
    index = CHEAT_TYPES.index(cheat_type)
    estimator = model.estimators[index]
    classes = list(estimator.classes_)
    if 1 not in classes:
        raise ValueError("Estimator has no positive class")
    explainer = _get_explainer(model, index)
    matrix = np.asarray([[float(item) for item in vector]], dtype=float)
    raw = explainer.shap_values(matrix, check_additivity=False)
    row = _positive_row(raw, classes.index(1), len(FEATURE_NAMES))
    return {name: float(score) for name, score in zip(FEATURE_NAMES, row)}


def _contributions(
    model: CheatModel, vector: Sequence[float], cheat_type: str
) -> tuple[dict[str, float], float]:
    if model.source == "trained" and find_spec("shap") is not None:
        try:
            return _shap_contributions(model, vector, cheat_type), MIN_CONTRIBUTION_TRAINED
        except Exception:
            logger.warning("SHAP explanation failed; using z-score ranking", exc_info=True)
    return (
        heuristic_terms(vector_to_features(vector), cheat_type),
        MIN_CONTRIBUTION_HEURISTIC,
    )


def _reason_scores(
    model: CheatModel,
    vector: Sequence[float],
    values: Mapping[str, float],
    cheat_type: str,
) -> dict[str, float]:
    contributions, minimum = _contributions(model, vector, cheat_type)
    totals: dict[str, float] = {}
    for feature, contribution in contributions.items():
        key = FEATURE_TO_REASON.get(feature)
        if key is None:
            continue
        totals[key] = totals.get(key, 0.0) + contribution
    return {
        key: score
        for key, score in totals.items()
        if score >= minimum and GATES[key](values)
    }


def _kd_values(kd_trend: Sequence[Any] | None) -> list[float]:
    if not kd_trend:
        return []
    numbers: list[float] = []
    for item in kd_trend:
        if isinstance(item, Mapping):
            raw = item.get("kd")
        else:
            raw = getattr(item, "kd", item)
        try:
            number = float(raw)
        except (TypeError, ValueError):
            return []
        if not math.isfinite(number):
            return []
        numbers.append(number)
    return numbers


def _has_sharp_jump(kd_trend: Sequence[Any] | None) -> bool:
    numbers = _kd_values(kd_trend)
    if len(numbers) < JUMP_MIN_POINTS:
        return False
    base = max(numbers[-3], 0.1)
    latest = numbers[-1]
    return latest / base >= JUMP_MIN_RATIO and latest - numbers[-3] >= JUMP_MIN_RISE


def _explain(
    model: CheatModel,
    vector: Sequence[float],
    values: Mapping[str, float],
    probs: Mapping[str, float],
    kd_trend: Sequence[Any] | None,
) -> list[dict[str, str]]:
    cheat_type, top_score = _top_type(probs)
    if cheat_type is None or top_score < float(get_settings().suspicious_threshold):
        return [dict(CLEAN_REASON)]
    scores = _reason_scores(model, vector, values, cheat_type)
    if _has_sharp_jump(kd_trend):
        scores["kd_jump"] = max(scores.values()) * 0.95 if scores else 1.0
    ranked = sorted(scores.items(), key=lambda item: (-item[1], item[0]))[:MAX_REASONS]
    if not ranked:
        return [{"key": "review", "icon": "trend",
                 "text": "The model flagged this combination of stats. Check the extracted values."}]
    return [_reason(key) for key, _ in ranked]


def explain(
    model: CheatModel,
    vector: Sequence[float],
    values: Mapping[str, float],
    probs: Mapping[str, float],
    kd_trend: Sequence[Any] | None,
) -> list[dict[str, str]]:
    try:
        return _explain(model, vector, values, probs, kd_trend)
    except Exception:
        logger.exception("Explanation failed")
        return []
