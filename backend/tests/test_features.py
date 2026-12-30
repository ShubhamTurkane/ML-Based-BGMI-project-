import math
from typing import Any

import pytest

from app.core.features import (
    FEATURE_NAMES,
    NORMAL,
    safe_ratio,
    build_features,
    is_low_sample,
    to_comparison,
    to_radar,
)

NAN = float("nan")
INF = float("inf")

EXPECTED_FEATURE_NAMES = [
    "headshot_pct", "accuracy_pct", "win_rate", "top10_rate", "damage_per_match", "log_matches",
    "low_support", "high_fd_wins", "ar_outlier",
]

RADAR_KEYS = ["headshot_rate", "accuracy", "win_rate", "top10_rate", "damage_match"]
COMPARISON_KEYS = ["headshot_pct", "accuracy_pct"]
COMPARISON_ITEM_KEYS = {"key", "label", "value", "unit", "normal", "fill", "estimated"}

EXAMPLE: dict[str, Any] = {
    "matches": 284,
    "accuracy_pct": 23.5,
    "kd_ratio": 12.6,
    "headshot_pct": 78.4,
    "wins": 112,
    "top10": 215,
    "damage": 2573,
}

BASELINE: dict[str, Any] = {
    "matches": 300,
    "kd_ratio": 2.0,
    "headshot_pct": 10.0,
    "wins": 15,
    "top10": 75,
    "damage": 450,
}

EXTREME_HIGH: dict[str, Any] = {
    "matches": 200000,
    "kd_ratio": 100,
    "headshot_pct": 100,
    "wins": 200000,
    "top10": 200000,
    "damage": 5000,
}

EXTREME_LOW: dict[str, Any] = {
    "matches": 1,
    "kd_ratio": 0,
    "headshot_pct": 0,
    "wins": 0,
    "top10": 0,
    "damage": 0,
}

CORE_ONLY: dict[str, Any] = {"matches": 284, "kd_ratio": 12.6, "headshot_pct": 78.4}

RANGE_CASES = [
    pytest.param(EXAMPLE, id="example"),
    pytest.param(BASELINE, id="baseline"),
    pytest.param(EXTREME_HIGH, id="extreme-high"),
    pytest.param(EXTREME_LOW, id="extreme-low"),
]

DEGENERATE_CASES = [
    pytest.param(
        {"matches": 0, "kd_ratio": 12.6, "headshot_pct": 78.4, "wins": 0, "top10": 0, "damage": 2573},
        id="zero-matches",
    ),
    pytest.param(
        {"matches": 0, "kd_ratio": 0, "headshot_pct": 0, "wins": 5, "top10": 5, "damage": 0},
        id="zero-matches-with-counts",
    ),
    pytest.param(
        {
            "matches": NAN,
            "kd_ratio": NAN,
            "headshot_pct": NAN,
            "wins": NAN,
            "top10": NAN,
            "damage": NAN,
        },
        id="all-nan",
    ),
    pytest.param(
        {
            "matches": 284,
            "kd_ratio": 12.6,
            "headshot_pct": 78.4,
            "wins": NAN,
            "top10": NAN,
            "damage": NAN,
        },
        id="nan-optionals",
    ),
    pytest.param(
        {
            "matches": 284,
            "kd_ratio": INF,
            "headshot_pct": INF,
            "wins": INF,
            "top10": INF,
            "damage": INF,
        },
        id="infinite",
    ),
    pytest.param(
        {
            "matches": 284,
            "kd_ratio": 12.6,
            "headshot_pct": 78.4,
            "wins": None,
            "top10": None,
            "damage": None,
        },
        id="none-optionals",
    ),
]


def assert_all_finite(numbers: list[float]) -> None:
    assert all(isinstance(number, (int, float)) for number in numbers)
    assert all(math.isfinite(number) for number in numbers)


def test_feature_names_keep_their_contract_order() -> None:
    assert list(FEATURE_NAMES) == EXPECTED_FEATURE_NAMES


def test_vector_matches_feature_names_in_order() -> None:
    result = build_features(dict(EXAMPLE), "average")
    assert len(result.vector) == len(FEATURE_NAMES) == 9
    assert set(result.values) == set(FEATURE_NAMES)
    assert result.vector == [result.values[name] for name in FEATURE_NAMES]


def test_example_values_are_computed_correctly() -> None:
    values = build_features(dict(EXAMPLE), "average").values
    assert values["accuracy_pct"] == pytest.approx(23.5)
    assert values["headshot_pct"] == pytest.approx(78.4)
    assert values["win_rate"] == pytest.approx(112 / 284)
    assert values["top10_rate"] == pytest.approx(215 / 284)
    assert values["damage_per_match"] == pytest.approx(2573)
    assert values["log_matches"] > 0


def test_total_damage_mode_divides_by_matches() -> None:
    values = build_features(dict(EXAMPLE), "total").values
    assert values["damage_per_match"] == pytest.approx(2573 / 284)


def test_complete_stats_need_no_imputation() -> None:
    assert build_features(dict(EXAMPLE), "average").imputed == []


@pytest.mark.parametrize(
    "row",
    [
        pytest.param({**CORE_ONLY, "wins": None, "top10": None, "damage": None}, id="none-values"),
        pytest.param(dict(CORE_ONLY), id="absent-keys"),
    ],
)
def test_missing_optional_stats_are_imputed_and_listed(row: dict[str, Any]) -> None:
    result = build_features(row, "average")
    assert set(result.imputed) == {"wins", "top10", "damage", "accuracy_pct"}
    assert len(result.imputed) == 4
    assert result.values["win_rate"] == pytest.approx(0.12)
    assert result.values["top10_rate"] == pytest.approx(0.45)
    assert result.values["damage_per_match"] == pytest.approx(NORMAL["damage"])
    assert result.values["accuracy_pct"] == NORMAL["accuracy_pct"]


@pytest.mark.parametrize("missing", ["wins", "top10", "damage"])
def test_only_the_missing_field_is_listed(missing: str) -> None:
    row = dict(EXAMPLE)
    row[missing] = None
    assert build_features(row, "average").imputed == [missing]


@pytest.mark.parametrize("mode", ["average", "total"])
@pytest.mark.parametrize("row", DEGENERATE_CASES)
def test_degenerate_inputs_never_raise_or_return_nan(row: dict[str, Any], mode: str) -> None:
    result = build_features(dict(row), mode)
    assert len(result.vector) == len(FEATURE_NAMES)
    assert_all_finite(result.vector)
    assert_all_finite(list(result.values.values()))


@pytest.mark.parametrize("row", RANGE_CASES)
def test_radar_comparison(row):
    features = build_features(row, "average")
    radar = to_radar(features.values)
    assert [p["key"] for p in radar] == RADAR_KEYS
    assert all(0 <= p["value"] <= 100 for p in radar)
    comparison = to_comparison(features.values, features.imputed)
    assert [p["key"] for p in comparison] == [k for k in COMPARISON_KEYS if k in row]
    for item in comparison:
        assert set(item) == COMPARISON_ITEM_KEYS
        assert 0 <= item["fill"] <= 1 and not item["estimated"]


def test_warning_signals_require_context_and_never_use_kd_as_fd():
    row = dict(matches=100, kd_ratio=12, wins=50, headshot_pct=25.01, avg_assists=.5, ar_play=True)
    values = build_features(row, "average").values
    assert values["high_fd_wins"] == values["low_support"] == values["ar_outlier"] == 1
    assert not build_features(row, "average", "Duo").values["low_support"]
    assert not build_features(dict(row, avg_assists=None), "average").values["low_support"]
    assert not build_features(dict(row, ar_play=False), "average").values["ar_outlier"]
    assert not build_features(dict(row, headshot_pct=25), "average").values["ar_outlier"]
    assert not build_features(dict(row, wins=49), "average").values["high_fd_wins"]
    kd = build_features(row, "average", "Squad", "K/D").values
    assert kd["low_support"] == kd["high_fd_wins"] == 0


def test_high_fd_alone_cannot_change_the_model_vector():
    assert build_features(dict(BASELINE, kd_ratio=34.99), "average").vector == build_features(BASELINE, "average").vector
    assert safe_ratio(15, 0) is None
    assert safe_ratio(0, 0) is None


def test_low_sample_flag() -> None:
    assert is_low_sample(0, 30) is True
    assert is_low_sample(5, 30) is True
    assert is_low_sample(284, 30) is False


def test_ultimate_royale_uses_squad_signals_without_an_extra_penalty():
    stats = dict(matches=588, kd_ratio=2.73, headshot_pct=22.3, accuracy_pct=7.6, top10=354,
                 wins=269, avg_assists=1.9, damage=501.6, most_finishes=12)
    for ratio, assists in [(2.73, 1.9), (13, 0.1)]:
        stats.update(kd_ratio=ratio, avg_assists=assists)
        ranked = build_features(stats, "average", "Ultimate Royale (Ranked)")
        assert ranked.vector == build_features(stats, "average", "Squad").vector
        assert ranked.values["low_support"] == (assists <= 0.5)
