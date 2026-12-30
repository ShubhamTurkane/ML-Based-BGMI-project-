import math
from dataclasses import dataclass

# F/D enters the forest only in combination with a second observed signal.
FEATURE_NAMES = [
    "headshot_pct", "accuracy_pct", "win_rate", "top10_rate", "damage_per_match",
    "log_matches", "low_support", "high_fd_wins", "ar_outlier",
]
NORMAL = {"headshot_pct": 18.0, "accuracy_pct": 15.0, "damage": 700.0,
          "win_rate": 0.12, "top10_rate": 0.45}


@dataclass(frozen=True)
class FeatureResult:
    values: dict[str, float]
    vector: list[float]
    imputed: list[str]


def finite_or_none(value):
    if value is None or isinstance(value, bool):
        return None
    try:
        number = float(value)
    except (ValueError, TypeError, OverflowError):
        return None
    return number if math.isfinite(number) else None


def safe_ratio(numerator, denominator) -> float | None:
    a, b = finite_or_none(numerator), finite_or_none(denominator)
    if a is None or b is None or b <= 0:
        return None
    return finite_or_none(a / b)


def build_features(parsed_or_row: dict, damage_mode: str, game_mode: str = "Squad",
                   ratio_label: str = "F/D") -> FeatureResult:
    row = parsed_or_row
    matches = finite_or_none(row.get("matches")) or 0
    fd = finite_or_none(row.get("kd_ratio")) if ratio_label == "F/D" else None
    assists = finite_or_none(row.get("avg_assists"))
    win_rate = safe_ratio(row.get("wins"), matches)
    damage = finite_or_none(row.get("damage"))
    if damage_mode == "total":
        damage = safe_ratio(damage, matches)
    imputed = []

    def observed(key, value, baseline=None):
        if value is not None:
            return value
        imputed.append(key)
        return NORMAL[baseline or key]

    hs = observed("headshot_pct", finite_or_none(row.get("headshot_pct")))
    acc = observed("accuracy_pct", finite_or_none(row.get("accuracy_pct")))
    values = {
        "headshot_pct": hs,
        "accuracy_pct": acc,
        "win_rate": observed("wins", win_rate, "win_rate"),
        "top10_rate": observed("top10", safe_ratio(row.get("top10"), matches), "top10_rate"),
        "damage_per_match": observed("damage", damage),
        "log_matches": math.log10(max(1, matches)),
        "low_support": float(game_mode in {"Squad", "Ultimate Royale (Ranked)"} and fd is not None and fd >= 10
                             and assists is not None and assists <= 0.5),
        "high_fd_wins": float(fd is not None and fd >= 12 and win_rate is not None and win_rate >= 0.5),
        "ar_outlier": float(row.get("ar_play") == 1 and max(hs, acc) > 25),
    }
    return FeatureResult(values, [values[k] for k in FEATURE_NAMES], imputed)


def to_radar(values):
    axes = [
        ("headshot_rate", "Headshots", values["headshot_pct"]),
        ("accuracy", "Accuracy", values["accuracy_pct"]),
        ("win_rate", "Wins", values["win_rate"] * 100),
        ("top10_rate", "Top 10", values["top10_rate"] * 100),
        ("damage_match", "Damage", values["damage_per_match"] / 30),
    ]
    return [{"key": key, "label": label, "value": round(min(100, max(0, value)))}
            for key, label, value in axes]


def to_comparison(values, imputed=()):
    return [
        {"key": key, "label": label, "value": values[key], "unit": "%",
         "normal": NORMAL[key], "fill": min(1, max(0, values[key] / 100)), "estimated": False}
        for key, label in (("headshot_pct", "Headshot rate"), ("accuracy_pct", "Accuracy"))
        if key not in imputed
    ]


def is_low_sample(matches, minimum: int) -> bool:
    number = finite_or_none(matches)
    return number is None or number < minimum
