import argparse
import json
import math
import os
import platform
import sys
import tempfile
from collections.abc import Callable
from datetime import datetime, timezone
from importlib import metadata as importlib_metadata
from pathlib import Path
from typing import Any, get_args

import joblib
import numpy as np
import pandas as pd
from sklearn.base import clone
from sklearn.metrics import f1_score, precision_score, recall_score, roc_auc_score
from sklearn.model_selection import KFold, StratifiedKFold, train_test_split
from sklearn.pipeline import Pipeline

from app.config import get_settings
from app.core.rules import MIN_MATCHES, hard_rules
from app.schemas.analysis import GameMode
from app.data.generate_dataset import COLUMNS, CONTEXT, SKILLED, context_path
from app.core.features import FEATURE_NAMES, build_features
from app.ml.model import (
    CHEAT_TYPES,
    METADATA_FILENAME,
    MODEL_FILENAME,
    build_pipeline,
    positive_probabilities,
)

BACKEND_DIR = Path(__file__).resolve().parents[2]
DEFAULT_DATA = "app/data/processed/train.csv"
DEFAULT_OUT_DIR = "app/ml/artifacts"
MIN_ROWS = 100
MIN_CLASS_COUNT = 2
CORE_COLUMNS = ["matches", "kd_ratio", "headshot_pct"]
OPTIONAL_COLUMNS = ["wins", "top10", "damage", "accuracy_pct", "avg_assists", "most_finishes", "ar_play"]
STAT_COLUMNS = CORE_COLUMNS + OPTIONAL_COLUMNS
COUNT_COLUMNS = {"matches", "wins", "top10"}
METRIC_NAMES = ["precision", "recall", "f1", "roc_auc"]
LABEL_ALIASES = {"true": 1, "false": 0, "yes": 1, "no": 0}
MAX_MATCHES = 200000
MAX_AVERAGE_DAMAGE = 5000.0
EXIT_FAILURE = 1
EXIT_DATA_ERROR = 2


class TrainingDataError(Exception):
    pass


def resolve_path(value: str) -> Path:
    path = Path(value).expanduser()
    return path if path.is_absolute() else BACKEND_DIR / path


def _test_fraction(value: str) -> float:
    number = float(value)
    if not 0.0 < number <= 0.5:
        raise argparse.ArgumentTypeError("must be greater than 0 and at most 0.5")
    return number


def _int_at_least(minimum: int) -> Callable[[str], int]:
    def parse(value: str) -> int:
        number = int(value)
        if number < minimum:
            raise argparse.ArgumentTypeError(f"must be at least {minimum}")
        return number

    return parse


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="python -m app.ml.train",
        description="Train the CheatCheck-BGMI multi-label model",
    )
    parser.add_argument("--data", default=DEFAULT_DATA)
    parser.add_argument("--out-dir", default=DEFAULT_OUT_DIR)
    parser.add_argument("--test-size", type=_test_fraction, default=0.2)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--n-estimators", type=_int_at_least(10), default=180)
    parser.add_argument("--cv-folds", type=_int_at_least(2), default=5)
    return parser.parse_args(argv)


def load_frame(path: Path) -> pd.DataFrame:
    if path.resolve().name.lower() in {"real_test.csv", "edge_cases.csv"}:
        raise TrainingDataError("Evaluation files are never training inputs")
    if not path.is_file():
        raise TrainingDataError(
            f"Training data not found at {path}. Build the dataset, save it there, or pass --data."
        )
    try:
        frame = pd.read_csv(path)
    except (pd.errors.EmptyDataError, pd.errors.ParserError, UnicodeDecodeError, OSError) as error:
        raise TrainingDataError(f"Could not read {path}: {error}") from error
    if tuple(frame.columns) != COLUMNS:
        raise TrainingDataError("Expected the original train.csv header in order")
    context = context_path(path)
    if not context.is_file():
        raise TrainingDataError(f"Missing companion file {context}")
    try:
        extra = pd.read_csv(context)
    except (pd.errors.EmptyDataError, pd.errors.ParserError, UnicodeDecodeError, OSError) as error:
        raise TrainingDataError(f"Could not read {context}: {error}") from error
    if tuple(extra.columns) != ("player_id", *CONTEXT, "damage_mode"):
        raise TrainingDataError("Wrong context columns")
    for part in (frame, extra):
        ids = part["player_id"].astype("string")
        if ids.isna().any() or ids.duplicated().any() or not ids.str.fullmatch(r"S[0-9]{6,}").all():
            raise TrainingDataError("Expected unique synthetic player IDs")
    if set(frame.player_id) != set(extra.player_id):
        raise TrainingDataError("Context IDs do not match the training set")
    return frame.merge(extra, on="player_id", validate="one_to_one")


def _coerce_label(series: pd.Series) -> pd.Series:
    if series.dtype == bool:
        return series.astype(float)
    numeric = pd.to_numeric(series, errors="coerce")
    text = series.astype(str).str.strip().str.lower().map(LABEL_ALIASES)
    return numeric.where(numeric.notna(), text).astype(float)


def _nullify(data: pd.DataFrame, column: str, mask: pd.Series) -> int:
    count = int(mask.sum())
    if count:
        data.loc[mask, column] = np.nan
    return count


def prepare_frame(frame: pd.DataFrame, damage_mode: str) -> tuple[pd.DataFrame, int, int]:
    if "damage_mode" in frame and not frame.damage_mode.eq(damage_mode).all():
        raise TrainingDataError("Configured damage mode differs from generated data")
    data = pd.DataFrame(index=frame.index)
    if not set(CONTEXT).issubset(frame) or not frame.game_mode.isin(get_args(GameMode)).all():
        raise TrainingDataError("Missing or invalid player context")
    data["game_mode"] = frame.game_mode
    data["skilled"] = frame.profile.isin(SKILLED)
    for column in STAT_COLUMNS:
        if column in frame.columns:
            data[column] = pd.to_numeric(frame[column], errors="coerce")
            malformed = frame[column].notna() & ~np.isfinite(data[column])
            if malformed.any():
                raise TrainingDataError(f"Non-numeric or infinite value in {column}")
        else:
            data[column] = np.nan
    data = data.replace([np.inf, -np.inf], np.nan)
    for label in CHEAT_TYPES:
        data[label] = _coerce_label(frame[label])
        invalid = data[label].isna() | ~data[label].isin([0.0, 1.0])
        if invalid.any():
            raise TrainingDataError(f"Label column '{label}' must contain only 0 and 1")

    core_valid = (
        data["matches"].between(MIN_MATCHES, MAX_MATCHES)
        & data["matches"].mod(1).eq(0)
        & data["kd_ratio"].between(0, 100)
        & data["headshot_pct"].between(0, 100)
    )
    dropped = int((~core_valid).sum())
    data = data[core_valid].copy()
    if "player_id" in frame:
        ids = frame.loc[data.index, "player_id"].astype("string").str.strip()
        if ids.isna().any() or ids.eq("").any() or ids.duplicated().any():
            raise TrainingDataError("Use one row per player with a unique, nonempty player_id")

    if not (data.accuracy_pct.between(0, 100) & data.most_finishes.between(0, 10000)
            & data.most_finishes.mod(1).eq(0) & data.ar_play.isin([0, 1])
            & (data.avg_assists.isna() | data.avg_assists.between(0, 100))).all():
        raise TrainingDataError("Invalid accuracy, assists, finishes or AR context")
    if any(hard_rules(row) for row in data.to_dict("records")):
        raise TrainingDataError("Hard-rule cases must stay outside training")
    nullified = 0
    for field in ("wins", "top10"):
        count = data[field]
        invalid = count.notna() & (~count.between(0, data["matches"]) | count.mod(1).ne(0))
        nullified += _nullify(data, field, invalid)
    if damage_mode == "average":
        damage_bad = data["damage"].notna() & ~data["damage"].between(0, MAX_AVERAGE_DAMAGE)
    else:
        damage_bad = data["damage"].notna() & (
            (data["damage"] < 0) | (data["damage"] > data["matches"] * MAX_AVERAGE_DAMAGE)
        )
    nullified += _nullify(data, "damage", damage_bad)
    if (data["wins"] > data["top10"]).any():
        raise TrainingDataError("Wins cannot exceed top10. Review the source data.")
    if data.duplicated(subset=STAT_COLUMNS).any():
        raise TrainingDataError("Duplicate stats or conflicting labels would leak across the split")
    return data.reset_index(drop=True), dropped, nullified


def _stats_from_record(record: dict[str, Any]) -> dict[str, float | int | None]:
    stats: dict[str, float | int | None] = {}
    for column in STAT_COLUMNS:
        value = record.get(column)
        if value is None or (isinstance(value, float) and math.isnan(value)):
            stats[column] = None
        elif column in COUNT_COLUMNS:
            stats[column] = int(round(float(value)))
        else:
            stats[column] = float(value)
    return stats


def build_matrix(data: pd.DataFrame, damage_mode: str) -> tuple[np.ndarray, np.ndarray, int]:
    vectors: list[list[float]] = []
    targets: list[list[int]] = []
    skipped = 0
    for record in data.to_dict("records"):
        try:
            result = build_features(_stats_from_record(record), damage_mode, record["game_mode"])
        except (ValueError, KeyError, TypeError, ArithmeticError):
            skipped += 1
            continue
        vector = [float(item) for item in result.vector]
        if len(vector) != len(FEATURE_NAMES) or not all(math.isfinite(item) for item in vector):
            skipped += 1
            continue
        vectors.append(vector)
        targets.append([int(record[label]) for label in CHEAT_TYPES])
    if not vectors:
        raise TrainingDataError("No usable rows remained after feature extraction")
    return np.asarray(vectors, dtype=float), np.asarray(targets, dtype=int), skipped


def validate_dataset(features: np.ndarray, targets: np.ndarray) -> None:
    if features.shape[0] < MIN_ROWS:
        raise TrainingDataError(
            f"Only {features.shape[0]} usable rows found; at least {MIN_ROWS} are required"
        )
    for index, label in enumerate(CHEAT_TYPES):
        positives = int(targets[:, index].sum())
        negatives = int(targets.shape[0] - positives)
        if positives == 0 or negatives == 0:
            raise TrainingDataError(f"Label column '{label}' is constant; both classes are required")
        if min(positives, negatives) < MIN_CLASS_COUNT:
            raise TrainingDataError(
                f"Label column '{label}' needs at least {MIN_CLASS_COUNT} examples of each class"
            )


def combined_key(targets: np.ndarray) -> np.ndarray:
    weights = 1 << np.arange(targets.shape[1])
    return targets @ weights


def _smallest_stratum(key: np.ndarray) -> int:
    counts = np.bincount(key)
    return int(counts[counts > 0].min())


def split_data(
    features: np.ndarray, targets: np.ndarray, test_size: float, seed: int
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray, bool]:
    key = combined_key(targets)
    if _smallest_stratum(key) >= 2:
        try:
            x_train, x_test, y_train, y_test = train_test_split(
                features, targets, test_size=test_size, random_state=seed, stratify=key
            )
            return x_train, x_test, y_train, y_test, True
        except ValueError:
            pass
    x_train, x_test, y_train, y_test = train_test_split(
        features, targets, test_size=test_size, random_state=seed
    )
    return x_train, x_test, y_train, y_test, False


def ensure_trainable(targets: np.ndarray) -> None:
    for index, label in enumerate(CHEAT_TYPES):
        if np.unique(targets[:, index]).size < 2:
            raise TrainingDataError(
                f"Label '{label}' has a single class in the training split; add more labelled rows"
            )


def evaluate(truth: np.ndarray, scores: np.ndarray) -> dict[str, dict[str, Any]]:
    metrics: dict[str, dict[str, Any]] = {}
    for index, label in enumerate(CHEAT_TYPES):
        actual = truth[:, index]
        score = scores[:, index]
        predicted = (served_scores(score) >= get_settings().cheat_threshold).astype(int)
        auc = None
        if np.unique(actual).size == 2:
            auc = float(roc_auc_score(actual, score))
        metrics[label] = {
            "precision": float(precision_score(actual, predicted, zero_division=0)),
            "recall": float(recall_score(actual, predicted, zero_division=0)),
            "f1": float(f1_score(actual, predicted, zero_division=0)),
            "roc_auc": auc,
            "positives": int(actual.sum()),
            "samples": int(actual.shape[0]),
        }
    return metrics


def served_scores(scores):
    return np.floor(np.round(scores * 100, 2) + .5)


def screening_metrics(truth, scores, skilled):
    """Compute one decision per player, regardless of how many labels fired."""
    actual = truth.astype(bool).any(axis=1)
    threshold = get_settings().cheat_threshold
    top = scores.max(axis=1)
    flagged = served_scores(top) >= threshold
    clean = ~actual
    subgroup = clean & skilled
    metrics = {}
    for name, target, decision, score in (("cheat", actual, flagged, top), ("clean", clean, ~flagged, 1-top)):
        metrics[name] = {
            "positives": int(target.sum()),
            "precision": float(precision_score(target, decision, zero_division=0)),
            "recall": float(recall_score(target, decision, zero_division=0)),
            "roc_auc": float(roc_auc_score(target, score)) if clean.any() and actual.any() else None,
        }
    for name, mask in (("all_clean", clean), ("skilled_clean", subgroup)):
        metrics[name] = {"players": int(mask.sum()), "false_positives": int(flagged[mask].sum()),
                         "false_positive_rate": float(flagged[mask].mean()) if mask.any() else None}
    metrics["threshold"] = threshold
    return metrics


def aggregate(folds: list[dict[str, dict[str, Any]]]) -> dict[str, dict[str, Any]]:
    summary: dict[str, dict[str, Any]] = {}
    for label in CHEAT_TYPES:
        summary[label] = {}
        for metric in METRIC_NAMES:
            values = [fold[label][metric] for fold in folds if fold[label][metric] is not None]
            if values:
                summary[label][metric] = {
                    "mean": float(np.mean(values)),
                    "std": float(np.std(values)),
                }
            else:
                summary[label][metric] = None
    return summary


def cross_validate(
    pipeline: Pipeline, features: np.ndarray, targets: np.ndarray, folds: int, seed: int
) -> tuple[dict[str, dict[str, Any]] | None, int]:
    minority = min(
        min(int(column.sum()), int(column.shape[0] - column.sum())) for column in targets.T
    )
    splits_count = min(folds, minority)
    if splits_count < 2:
        return None, 0
    key = combined_key(targets)
    if _smallest_stratum(key) >= splits_count:
        splitter = StratifiedKFold(n_splits=splits_count, shuffle=True, random_state=seed)
        splits = list(splitter.split(features, key))
    else:
        splitter = KFold(n_splits=splits_count, shuffle=True, random_state=seed)
        splits = list(splitter.split(features))
    results: list[dict[str, dict[str, Any]]] = []
    for train_index, valid_index in splits:
        fold_targets = targets[train_index]
        if any(np.unique(column).size < 2 for column in fold_targets.T):
            continue
        fold_model = clone(pipeline).fit(features[train_index], fold_targets)
        scores = positive_probabilities(fold_model, features[valid_index])
        results.append(evaluate(targets[valid_index], scores))
    if not results:
        return None, 0
    return aggregate(results), len(results)


def json_safe(value: Any) -> Any:
    if isinstance(value, dict):
        return {str(key): json_safe(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [json_safe(item) for item in value]
    if isinstance(value, np.generic):
        value = value.item()
    if isinstance(value, float):
        return value if math.isfinite(value) else None
    return value


def library_versions() -> dict[str, str]:
    versions = {"python": platform.python_version()}
    for name in ["scikit-learn", "numpy", "pandas", "joblib", "shap"]:
        try:
            versions[name] = importlib_metadata.version(name)
        except importlib_metadata.PackageNotFoundError:
            versions[name] = "unknown"
    return versions


def atomic_write(path: Path, writer: Callable[[Path], None]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    handle, temp_name = tempfile.mkstemp(dir=path.parent, prefix=f"{path.name}.", suffix=".tmp")
    os.close(handle)
    temp_path = Path(temp_name)
    try:
        writer(temp_path)
        os.replace(temp_path, path)
    finally:
        temp_path.unlink(missing_ok=True)


def save_artifacts(pipeline: Pipeline, metadata: dict[str, Any], out_dir: Path) -> tuple[Path, Path]:
    model_path = out_dir / MODEL_FILENAME
    metadata_path = out_dir / METADATA_FILENAME
    payload = json.dumps(json_safe(metadata), indent=2, allow_nan=False)
    atomic_write(model_path, lambda target: joblib.dump(pipeline, target, compress=3))
    atomic_write(metadata_path, lambda target: target.write_text(payload, encoding="utf-8"))
    return model_path, metadata_path


def format_metric(value: float | None) -> str:
    return "n/a" if value is None else f"{value:.3f}"


def print_metric_table(title: str, metrics: dict[str, dict[str, float | None]]) -> None:
    print(title)
    print(f"{'label':<16}{'precision':>11}{'recall':>9}{'f1':>9}{'roc_auc':>10}")
    for label in CHEAT_TYPES:
        row = metrics[label]
        print(
            f"{label:<16}"
            f"{format_metric(row['precision']):>11}"
            f"{format_metric(row['recall']):>9}"
            f"{format_metric(row['f1']):>9}"
            f"{format_metric(row['roc_auc']):>10}"
        )


def cv_means(summary: dict[str, dict[str, Any]]) -> dict[str, dict[str, float | None]]:
    return {
        label: {
            metric: (entry["mean"] if entry is not None else None)
            for metric, entry in summary[label].items()
        }
        for label in CHEAT_TYPES
    }


def print_summary(
    rows: int,
    dropped: int,
    nullified: int,
    skipped: int,
    train_rows: int,
    test_rows: int,
    stratified: bool,
    holdout: dict[str, dict[str, Any]],
    cv_summary: dict[str, dict[str, Any]] | None,
    cv_used: int,
    model_path: Path,
    metadata_path: Path,
    damage_mode: str,
) -> None:
    print(f"rows used: {rows} (dropped {dropped}, skipped {skipped}, optional values cleared {nullified})")
    print(f"damage mode: {damage_mode}")
    print(f"split: {train_rows} train / {test_rows} test, stratified={stratified}")
    print_metric_table("holdout metrics", holdout)
    if cv_summary is None:
        print("cross-validation skipped: not enough examples of the rarest class")
    else:
        print_metric_table(f"cross-validation means over {cv_used} folds", cv_means(cv_summary))
    print(f"final model fitted on all {rows} rows")
    print(f"saved model: {model_path}")
    print(f"saved metadata: {metadata_path}")


def run(args: argparse.Namespace) -> int:
    data_path = resolve_path(args.data)
    out_dir = resolve_path(args.out_dir)
    damage_mode = str(get_settings().damage_field_mode)

    frame = load_frame(data_path)
    data, dropped, nullified = prepare_frame(frame, damage_mode)
    features, targets, skipped = build_matrix(data, damage_mode)
    validate_dataset(features, targets)

    if skipped or dropped or nullified:
        raise TrainingDataError("Review invalid training rows before fitting")
    train_ids, test_ids, y_train, y_test, stratified = split_data(
        np.arange(len(features)), targets, args.test_size, args.seed
    )
    x_train, x_test = features[train_ids], features[test_ids]
    skilled = data.skilled.to_numpy()[test_ids]
    ensure_trainable(y_train)

    holdout_model = build_pipeline(args.n_estimators, args.seed).fit(x_train, y_train)
    scores = positive_probabilities(holdout_model, x_test)
    holdout = evaluate(y_test, scores)
    screening = screening_metrics(y_test, scores, skilled)
    # Automated scans have no confirmed sustained AR context. Measure that path separately.
    screenshot = x_test.copy()
    screenshot[:, FEATURE_NAMES.index("ar_outlier")] = 0
    automatic = screening_metrics(y_test, positive_probabilities(holdout_model, screenshot), skilled)
    print("Without confirmed AR context:", automatic)
    print("Holdout screening:", screening)
    warnings = [name for name, m in {**holdout, "overall": screening["cheat"]}.items()
                if m["roc_auc"] is not None and m["roc_auc"] >= .98]
    if warnings:
        print("WARNING: near-perfect synthetic separation. Check for leakage:", warnings)
    cv_summary, cv_used = cross_validate(
        build_pipeline(args.n_estimators, args.seed), x_train, y_train, args.cv_folds, args.seed
    )

    final_model = build_pipeline(args.n_estimators, args.seed).fit(features, targets)

    metadata = {
        "feature_names": list(FEATURE_NAMES),
        "cheat_types": list(CHEAT_TYPES),
        "trained_at": datetime.now(timezone.utc).isoformat(),
        "rows": int(features.shape[0]),
        "data_source": "synthetic community scenarios",
        "high_auc_warning": warnings,
        "rows_dropped": dropped,
        "rows_skipped": skipped,
        "optional_values_cleared": nullified,
        "train_rows": int(x_train.shape[0]),
        "test_rows": int(x_test.shape[0]),
        "stratified_split": stratified,
        "seed": args.seed,
        "n_estimators": args.n_estimators,
        "test_size": args.test_size,
        "cv_folds_requested": args.cv_folds,
        "cv_folds_used": cv_used,
        "damage_mode": damage_mode,
        "fit_scope": "all_rows",
        "label_prevalence": {
            label: float(targets[:, index].mean()) for index, label in enumerate(CHEAT_TYPES)
        },
        "metrics": {"holdout": holdout, "screening": screening,
                    "automatic_scan": automatic, "cross_validation": cv_summary},
        "versions": library_versions(),
    }
    model_path, metadata_path = save_artifacts(final_model, metadata, out_dir)

    print_summary(
        int(features.shape[0]),
        dropped,
        nullified,
        skipped,
        int(x_train.shape[0]),
        int(x_test.shape[0]),
        stratified,
        holdout,
        cv_summary,
        cv_used,
        model_path,
        metadata_path,
        damage_mode,
    )
    return 0


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    try:
        return run(args)
    except TrainingDataError as error:
        print(f"error: {error}", file=sys.stderr)
        return EXIT_DATA_ERROR
    except OSError as error:
        print(f"error: could not read or write files: {error}", file=sys.stderr)
        return EXIT_FAILURE


if __name__ == "__main__":
    raise SystemExit(main())
