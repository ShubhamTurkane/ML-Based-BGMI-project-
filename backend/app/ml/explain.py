"""Rank observed stats with SHAP when available, and state the actual values."""
import logging
import threading
from collections.abc import Sequence
from importlib.util import find_spec
from typing import Any

import numpy as np

from app.core.features import FEATURE_NAMES
from app.ml.model import CHEAT_TYPES, CheatModel

logger = logging.getLogger(__name__)
_EXPLAINERS: dict[tuple[int, int], tuple[Any, Any]] = {}
_EXPLAINER_LOCK = threading.Lock()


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


def highlights(stats, ratio_label, values):
    points = {}
    if stats["headshot_pct"] >= 25:
        points["headshot_pct"] = f"{stats['headshot_pct']:g}% headshot rate"
    if (stats.get("accuracy_pct") or 0) >= 25:
        points["accuracy_pct"] = f"{stats['accuracy_pct']:g}% accuracy"
    if stats["kd_ratio"] >= 10:
        points["ratio"] = f"{stats['kd_ratio']:g} {ratio_label}"
    if values["win_rate"] >= .50:
        points["win_rate"] = f"{values['win_rate']:.1%} win rate"
    return points


def rate_context(rate):
    if rate < 15:
        return "This fits spray-heavy play."
    if rate < 20:
        return "This fits typical Classic play."
    if rate < 25:
        return "Skilled rifle players can reach this range."
    return "Weapon choice can affect this rate."


def explain(model, features, stats, top_type, score, threshold, highlights):
    v = features.values
    # Always distinguish the actual decision from contextual observations.
    label = top_type.replace("_", " ")
    decision = "reaches" if score >= threshold else "falls below"
    reasons = [{"key": "model", "icon": "bolt",
                "text": f"The highest category score ({score}%) {decision} the {threshold}% cutoff."}]
    observations = {
        "headshot_pct": f"Headshot rate is {v['headshot_pct']:g}% across {stats['matches']:g} matches. {rate_context(v['headshot_pct'])}",
        "log_matches": f"The screenshot covers {stats['matches']} matches.",
    }
    if stats.get("accuracy_pct") is not None:
        observations["accuracy_pct"] = f"Accuracy is {v['accuracy_pct']:g}%."
    if stats.get("wins") is not None:
        observations["win_rate"] = f"{stats['wins']} wins in {stats['matches']} matches ({v['win_rate']:.1%})."
    if stats.get("top10") is not None:
        observations["top10_rate"] = f"Top 10 rate is {v['top10_rate']:.1%}."
    if stats.get("damage") is not None:
        observations["damage_per_match"] = f"Average damage is {v['damage_per_match']:,.1f} per match."
    ratio = stats["kd_ratio"]
    if v["low_support"]:
        observations["low_support"] = f"Squad F/D is {ratio:g} with {stats['avg_assists']:g} assists per match."
    if v["high_fd_wins"]:
        observations["high_fd_wins"] = f"F/D of {ratio:g} accompanies a {v['win_rate']:.1%} win rate."
    if v["ar_outlier"]:
        observations["ar_outlier"] = "Reported sustained AR play has headshots or accuracy above 25%."
    contributions = {}
    if find_spec("shap") is not None:
        try:
            contributions = _shap_contributions(model, features.vector, top_type)
        except Exception:
            logger.warning("SHAP unavailable. Showing observed stats.", exc_info=True)
    if highlights:
        reasons.append({"key": "standout", "icon": "trend",
                        "text": "Standout stats include " + ", ".join(highlights.values()) + "."})
    # Prefer explicit interactions. Never describe an imputed baseline as measured.
    order = sorted(observations, key=lambda k: (k in {"low_support", "high_fd_wins", "ar_outlier"},
                                               abs(contributions.get(k, 0))), reverse=True)
    for key in order:
        if key in highlights and abs(contributions.get(key, 0)) < .005:
            continue
        text = observations[key]
        if abs(contributions.get(key, 0)) >= .005:
            direction = "raised" if contributions[key] > 0 else "lowered"
            text += f" This {direction} the {label} score." if score >= threshold else f" This {direction} the top score."
        reasons.append({"key": key, "icon": "crosshair", "text": text})
    return reasons[:4]
