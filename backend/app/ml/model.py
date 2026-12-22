import json
import logging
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
from app.core.features import FEATURE_NAMES

logger = logging.getLogger(__name__)

ModelSource = Literal["trained", "unavailable"]

CHEAT_TYPES: list[str] = ["aimbot", "recoil_script", "wallhack"]
MODEL_FILENAME = "model.joblib"
METADATA_FILENAME = "metadata.json"
BACKEND_DIR = Path(__file__).resolve().parents[2]


def build_pipeline(n_estimators: int = 300, seed: int = 42) -> Pipeline:
    forest = RandomForestClassifier(
        n_estimators=n_estimators,
        min_samples_leaf=6,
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
        return "trained" if self.pipeline is not None else "unavailable"

    def predict_proba(self, vector: Sequence[float]) -> dict[str, float]:
        if self.pipeline is None:
            raise RuntimeError("No compatible trained model")
        matrix = positive_probabilities(self.pipeline, np.asarray([vector], dtype=float))
        if not np.isfinite(matrix).all() or np.any((matrix < 0) | (matrix > 1)):
            raise ValueError("Invalid model scores")
        return {name: round(float(score) * 100, 2) for name, score in zip(CHEAT_TYPES, matrix[0])}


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
        if (metadata.get("feature_names") != FEATURE_NAMES or metadata.get("cheat_types") != CHEAT_TYPES
                or metadata.get("damage_mode") != get_settings().damage_field_mode):
            logger.warning(
                "Model feature names do not match the current feature set"
            )
            return CheatModel()
        pipeline = joblib.load(model_path)
        return CheatModel(pipeline=pipeline, metadata=metadata)
    except Exception:
        logger.warning("Could not load trained model", exc_info=True)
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