import json
import logging
import math
import threading
from collections.abc import Sequence
from pathlib import Path
from typing import Any, Literal

import joblib
import numpy as np
from sklearn.ensemble import RandomForestClassifier
from sklearn.multioutput import MultiOutputClassifier
from sklearn.pipeline import Pipeline

from app.config import get_settings
from app.core.features import FEATURE_NAMES, NORMAL

logger = logging.getLogger(__name__)

ModelSource = Literal["trained", "heuristic"]

CHEAT_TYPES: list[str] = ["aimbot", "recoil_script", "wallhack"]
MODEL_FILENAME = "model.joblib"
METADATA_FILENAME = "metadata.json"
BACKEND_DIR = Path(__file__).resolve().parents[2]
LOW_SAMPLE_FACTOR = 0.7
BASE_WIN_RATE = 0.05
BASE_TOP10_RATE = 0.25

HEURISTIC_BIAS: dict[str, float] = {
    "aimbot": -3.4,
    "recoil_script": -3.2,
    "wallhack": -4.6,
}


def _finite(value: Any, default: float = 0.0) -> float:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return default
    return number if math.isfinite(number) else default


def _bound(value: float) -> float:
    return round(min(max(_finite(value), 0.0), 100.0), 2)


def _unit(value: float, low: float, high: float) -> float:
    return min(max((value - low) / (high - low), 0.0), 1.0)


def _sigmoid(value: float) -> float:
    if value >= 0.0:
        return 1.0 / (1.0 + math.exp(-value))
    exponent = math.exp(value)
    return exponent / (1.0 + exponent)


def _value(features: dict[str, float], name: str, default: float = 0.0) -> float:
    return _finite(features.get(name, default), default)


def vector_to_features(vector: Sequence[float]) -> dict[str, float]:
    if len(vector) != len(FEATURE_NAMES):
        raise ValueError(
            f"Expected {len(FEATURE_NAMES)} features but received {len(vector)}"
        )
    return {name: _finite(item) for name, item in zip(FEATURE_NAMES, vector)}


def heuristic_terms(features: dict[str, float], cheat_type: str) -> dict[str, float]:
    if cheat_type == "aimbot":
        return {
            "headshot_z": 2.8 * _unit(_value(features, "headshot_z"), 0.0, 6.0),
            "kd_z": 1.2 * _unit(_value(features, "kd_z"), 0.0, 8.0),
            "estimated_reaction_ms": 1.4
            * _unit(
                _value(features, "estimated_reaction_ms", NORMAL["reaction_ms"]),
                NORMAL["reaction_ms"],
                70.0,
            ),
        }
    if cheat_type == "recoil_script":
        return {
            "recoil_control_pct": 1.9
            * _unit(
                _value(features, "recoil_control_pct", NORMAL["recoil_pct"]),
                NORMAL["recoil_pct"],
                100.0,
            ),
            "damage_z": 0.8 * _unit(_value(features, "damage_z"), 0.0, 6.0),
        }
    if cheat_type == "wallhack":
        return {
            "top10_rate": 1.2
            * _unit(_value(features, "top10_rate", BASE_TOP10_RATE), BASE_TOP10_RATE, 0.75),
            "win_rate": 1.0
            * _unit(_value(features, "win_rate", BASE_WIN_RATE), BASE_WIN_RATE, 0.40),
            "kd_z": 0.8 * _unit(_value(features, "kd_z"), 0.0, 8.0),
        }
    raise ValueError(f"Unknown cheat type: {cheat_type}")


def heuristic_proba(features: dict[str, float]) -> dict[str, float]:
    probabilities: dict[str, float] = {}
    for cheat_type in CHEAT_TYPES:
        logit = HEURISTIC_BIAS[cheat_type] + sum(heuristic_terms(features, cheat_type).values())
        probabilities[cheat_type] = _bound(_sigmoid(logit) * 100.0)
    return probabilities


def build_pipeline(n_estimators: int = 300, seed: int = 42) -> Pipeline:
    forest = RandomForestClassifier(
        n_estimators=n_estimators,
        min_samples_leaf=2,
        class_weight="balanced_subsample",
        random_state=seed,
        n_jobs=-1,
    )
    return Pipeline([("classifier", MultiOutputClassifier(forest))])


def _final_estimators(pipeline: Pipeline) -> list[Any]:
    final_step = pipeline.steps[-1][1]
    estimators = getattr(final_step, "estimators_", None)
    if estimators is None or len(estimators) != len(CHEAT_TYPES):
        raise ValueError("Model must contain exactly one fitted estimator per cheat type")
    return list(estimators)


def positive_probabilities(pipeline: Pipeline, matrix: np.ndarray) -> np.ndarray:
    estimators = _final_estimators(pipeline)
    raw = pipeline.predict_proba(matrix)
    columns: list[np.ndarray] = []
    for probabilities, estimator in zip(raw, estimators):
        classes = list(estimator.classes_)
        if 1 in classes:
            columns.append(np.asarray(probabilities)[:, classes.index(1)])
        else:
            columns.append(np.zeros(np.asarray(probabilities).shape[0]))
    return np.column_stack(columns)


class CheatModel:
    def __init__(
        self,
        pipeline: Pipeline | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> None:
        self.pipeline = pipeline
        self.metadata: dict[str, Any] = metadata or {}
        self.estimators: list[Any] = (
            _final_estimators(pipeline) if pipeline is not None else []
        )

    @property
    def source(self) -> ModelSource:
        return "trained" if self.pipeline is not None else "heuristic"

    def predict_proba(self, vector: Sequence[float]) -> dict[str, float]:
        features = vector_to_features(vector)
        if self.pipeline is None:
            return heuristic_proba(features)
        try:
            clean = np.asarray([[features[name] for name in FEATURE_NAMES]], dtype=float)
            matrix = positive_probabilities(self.pipeline, clean)
            return {
                cheat_type: _bound(float(matrix[0, index]) * 100.0)
                for index, cheat_type in enumerate(CHEAT_TYPES)
            }
        except Exception:
            logger.warning("Trained model prediction failed; using heuristic", exc_info=True)
            return heuristic_proba(features)


def apply_sample_dampening(probs: dict[str, float], low_sample: bool) -> dict[str, float]:
    if not low_sample:
        return {name: _bound(score) for name, score in probs.items()}
    return {name: _bound(score * LOW_SAMPLE_FACTOR) for name, score in probs.items()}


def _resolve_model_path() -> Path:
    path = Path(get_settings().model_path).expanduser()
    return path if path.is_absolute() else BACKEND_DIR / path


def _read_metadata(path: Path) -> dict[str, Any]:
    if not path.is_file():
        raise FileNotFoundError(f"Missing model metadata at {path}")
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError("Model metadata must be a JSON object")
    return data


def _load_from_disk() -> CheatModel:
    model_path = _resolve_model_path()
    if not model_path.is_file():
        return CheatModel()
    try:
        metadata = _read_metadata(model_path.with_name(METADATA_FILENAME))
        if list(metadata.get("feature_names", [])) != list(FEATURE_NAMES):
            logger.warning(
                "Model feature names do not match the current feature set; using heuristic"
            )
            return CheatModel()
        pipeline = joblib.load(model_path)
        return CheatModel(pipeline=pipeline, metadata=metadata)
    except Exception:
        logger.warning("Could not load trained model; using heuristic", exc_info=True)
        return CheatModel()


_lock = threading.Lock()
_cached: CheatModel | None = None


def load_model() -> CheatModel:
    global _cached
    if _cached is not None:
        return _cached
    with _lock:
        if _cached is None:
            _cached = _load_from_disk()
        return _cached


def reset_model_cache() -> None:
    global _cached
    with _lock:
        _cached = None


def model_source() -> ModelSource:
    return load_model().source