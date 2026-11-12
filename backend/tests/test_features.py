import math
from typing import Any

import pytest

from app.core.features import (
    FEATURE_NAMES,
    NORMAL,
    SCALE,
    build_features,
    is_low_sample,
    to_comparison,
    to_radar,
)

NAN = float("nan")
INF = float("inf")

EXPECTED_FEATURE_NAMES = [
    "kd_ratio",
    "headshot_pct",
    "win_rate",
    "top10_rate",
    "damage_per_match",
    "estimated_reaction_ms",
    "recoil_control_pct",
    "headshot_z",
    "kd_z",
    "damage_z",
    "log_matches",
]

RADAR_KEYS = ["headshot_rate", "reaction_time", "recoil_control", "kd_spike", "damage_match"]
COMPARISON_KEYS = ["headshot_rate", "reaction_time", "recoil_control"]
COMPARISON_ITEM_KEYS = {"key", "label", "value", "unit", "normal", "fill", "estimated"}

EXAMPLE: dict[str, Any] = {
    "matches": 284,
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
    assert len(result.vector) == len(FEATURE_NAMES) == 11
    assert set(result.values) == set(FEATURE_NAMES)
    assert result.vector == [result.values[name] for name in FEATURE_NAMES]


def test_example_values_are_computed_correctly() -> None:
    values = build_features(dict(EXAMPLE), "average").values
    assert values["kd_ratio"] == pytest.approx(12.6)
    assert values["headshot_pct"] == pytest.approx(78.4)
    assert values["win_rate"] == pytest.approx(112 / 284)
    assert values["top10_rate"] == pytest.approx(215 / 284)
    assert values["damage_per_match"] == pytest.approx(2573)
    assert values["headshot_z"] == pytest.approx((78.4 - NORMAL["headshot_pct"]) / SCALE["headshot_pct"])
    assert values["kd_z"] == pytest.approx((12.6 - NORMAL["kd_ratio"]) / SCALE["kd_ratio"])
    assert values["damage_z"] == pytest.approx(
        (2573 - NORMAL["damage_per_match"]) / SCALE["damage_per_match"]
    )
    assert values["log_matches"] > 0


def test_total_damage_mode_divides_by_matches() -> None:
    values = build_features(dict(EXAMPLE), "total").values
    assert values["damage_per_match"] == pytest.approx(2573 / 284)
    assert values["damage_z"] == pytest.approx(
        (2573 / 284 - NORMAL["damage_per_match"]) / SCALE["damage_per_match"]
    )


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
    assert set(result.imputed) == {"wins", "top10", "damage"}
    assert len(result.imputed) == 3
    assert result.values["win_rate"] == pytest.approx(0.05)
    assert result.values["top10_rate"] == pytest.approx(0.25)
    assert result.values["damage_per_match"] == pytest.approx(NORMAL["damage_per_match"])
    assert result.values["damage_z"] == pytest.approx(0.0)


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


def test_reaction_and_recoil_sit_at_baseline_for_normal_stats() -> None:
    values = build_features(dict(BASELINE), "average").values
    assert values["estimated_reaction_ms"] == pytest.approx(NORMAL["reaction_ms"], abs=1.0)
    assert values["recoil_control_pct"] == pytest.approx(NORMAL["recoil_pct"], abs=1.0)


@pytest.mark.parametrize("row", RANGE_CASES)
def test_reaction_and_recoil_stay_in_range(row: dict[str, Any]) -> None:
    values = build_features(dict(row), "average").values
    assert 50.0 <= values["estimated_reaction_ms"] <= 400.0
    assert 0.0 <= values["recoil_control_pct"] <= 100.0


def test_stronger_stats_mean_faster_reaction_and_tighter_recoil() -> None:
    strong = build_features(dict(EXAMPLE), "average").values
    normal = build_features(dict(BASELINE), "average").values
    assert strong["estimated_reaction_ms"] < normal["estimated_reaction_ms"]
    assert strong["recoil_control_pct"] > normal["recoil_control_pct"]


def test_radar_follows_contract_order_and_keys() -> None:
    radar = to_radar(build_features(dict(EXAMPLE), "average").values)
    assert [item["key"] for item in radar] == RADAR_KEYS
    for item in radar:
        assert set(item) == {"key", "label", "value"}
        assert isinstance(item["label"], str) and item["label"]
        assert isinstance(item["value"], int) and not isinstance(item["value"], bool)


def test_radar_values_for_example_stats() -> None:
    radar = {item["key"]: item["value"] for item in to_radar(build_features(dict(EXAMPLE), "average").values)}
    assert radar["headshot_rate"] == 78
    assert radar["kd_spike"] == 84
    assert radar["damage_match"] == 86


@pytest.mark.parametrize("row", RANGE_CASES)
def test_radar_values_stay_within_bounds(row: dict[str, Any]) -> None:
    radar = to_radar(build_features(dict(row), "average").values)
    assert [item["key"] for item in radar] == RADAR_KEYS
    assert all(0 <= item["value"] <= 100 for item in radar)


def test_comparison_follows_contract() -> None:
    values = build_features(dict(EXAMPLE), "average").values
    comparison = to_comparison(values)
    assert [item["key"] for item in comparison] == COMPARISON_KEYS
    assert all(set(item) == COMPARISON_ITEM_KEYS for item in comparison)
    headshot, reaction, recoil = comparison

    assert headshot["unit"] == "%"
    assert headshot["estimated"] is False
    assert headshot["normal"] == pytest.approx(NORMAL["headshot_pct"])
    assert headshot["value"] == pytest.approx(values["headshot_pct"], abs=0.1)
    assert headshot["fill"] == pytest.approx(values["headshot_pct"] / 100, abs=0.01)

    assert reaction["unit"] == "ms"
    assert reaction["estimated"] is True
    assert reaction["normal"] == pytest.approx(NORMAL["reaction_ms"])
    assert reaction["value"] == pytest.approx(values["estimated_reaction_ms"], abs=1.0)
    assert reaction["fill"] == pytest.approx(
        min(values["estimated_reaction_ms"] / 300, 1.0), abs=0.01
    )

    assert recoil["unit"] == "%"
    assert recoil["estimated"] is True
    assert recoil["normal"] == pytest.approx(NORMAL["recoil_pct"])
    assert recoil["value"] == pytest.approx(values["recoil_control_pct"], abs=1.0)
    assert recoil["fill"] == pytest.approx(values["recoil_control_pct"] / 100, abs=0.01)


@pytest.mark.parametrize("row", RANGE_CASES)
def test_comparison_fills_stay_within_bounds(row: dict[str, Any]) -> None:
    comparison = to_comparison(build_features(dict(row), "average").values)
    assert all(0.0 <= item["fill"] <= 1.0 for item in comparison)


def test_low_sample_flag() -> None:
    assert is_low_sample(0, 30) is True
    assert is_low_sample(5, 30) is True
    assert is_low_sample(284, 30) is False