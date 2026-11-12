import math
from dataclasses import dataclass

NORMAL = {
    "headshot_pct": 10.0,
    "reaction_ms": 210.0,
    "recoil_pct": 60.0,
    "kd_ratio": 2.0,
    "damage_per_match": 450.0,
}
SCALE = {
    "headshot_pct": 5.0,
    "kd_ratio": 1.2,
    "damage_per_match": 180.0,
}
FEATURE_NAMES = [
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
DEFAULT_WIN_RATE = 0.05
DEFAULT_TOP10_RATE = 0.25
REACTION_MIN_MS = 50.0
REACTION_MAX_MS = 400.0
REACTION_RANGE_MS = 150.0
REACTION_MS_BASE = 300.0
RECOIL_MIN_PCT = 0.0
RECOIL_MAX_PCT = 100.0
RECOIL_RANGE_PCT = 40.0
KD_SPIKE_FULL = 15.0
DAMAGE_MATCH_FULL = 3000.0

DISPLAY_LABELS: dict[str, str] = {
    "headshot_rate": "Headshot Rate",
    "reaction_time": "Reaction Time",
    "recoil_control": "Recoil Control",
    "kd_spike": "K/D Spike",
    "damage_match": "Damage/Match",
}


@dataclass(frozen=True)
class FeatureResult:
    values: dict[str, float]
    vector: list[float]
    imputed: list[str]


def build_features(parsed_or_row: dict[str, float | None], damage_mode: str) -> FeatureResult:
    matches = finite_or_none(parsed_or_row.get("matches"))
    kd_ratio = finite_or_none(parsed_or_row.get("kd_ratio"))
    headshot_pct = finite_or_none(parsed_or_row.get("headshot_pct"))
    wins = finite_or_none(parsed_or_row.get("wins"))
    top10 = finite_or_none(parsed_or_row.get("top10"))
    damage = finite_or_none(parsed_or_row.get("damage"))
    imputed: list[str] = []

    if kd_ratio is None:
        kd_ratio = NORMAL["kd_ratio"]
        imputed.append("kd_ratio")
    if headshot_pct is None:
        headshot_pct = NORMAL["headshot_pct"]
        imputed.append("headshot_pct")

    damage_per_match = resolve_damage_per_match(damage, matches, damage_mode)
    if damage_per_match is None:
        damage_per_match = NORMAL["damage_per_match"]
        imputed.append("damage")

    win_rate = safe_ratio(wins, matches)
    if win_rate is None:
        win_rate = DEFAULT_WIN_RATE
        imputed.append("wins")

    top10_rate = safe_ratio(top10, matches)
    if top10_rate is None:
        top10_rate = DEFAULT_TOP10_RATE
        imputed.append("top10")

    headshot_z = z_score(headshot_pct, NORMAL["headshot_pct"], SCALE["headshot_pct"])
    kd_z = z_score(kd_ratio, NORMAL["kd_ratio"], SCALE["kd_ratio"])
    damage_z = z_score(damage_per_match, NORMAL["damage_per_match"], SCALE["damage_per_match"])
    values: dict[str, float] = {
        "kd_ratio": kd_ratio,
        "headshot_pct": headshot_pct,
        "win_rate": win_rate,
        "top10_rate": top10_rate,
        "damage_per_match": damage_per_match,
        "estimated_reaction_ms": estimated_reaction_ms(headshot_z, kd_z),
        "recoil_control_pct": recoil_control_pct(headshot_z, damage_z, kd_z),
        "headshot_z": headshot_z,
        "kd_z": kd_z,
        "damage_z": damage_z,
        "log_matches": log_matches(matches),
    }
    vector = [values[name] for name in FEATURE_NAMES]
    return FeatureResult(values=values, vector=vector, imputed=imputed)


def resolve_damage_per_match(
    damage: float | None,
    matches: float | None,
    damage_mode: str,
) -> float | None:
    if damage_mode == "average":
        return damage
    return safe_ratio(damage, matches)


def safe_ratio(numerator: float | None, denominator: float | None) -> float | None:
    if numerator is None or denominator is None:
        return None
    if not math.isfinite(denominator) or denominator <= 0.0:
        return None
    result = numerator / denominator
    if not math.isfinite(result):
        return None
    return result


def z_score(value: float, normal: float, scale: float) -> float:
    if scale <= 0.0:
        return 0.0
    return (value - normal) / scale


def estimated_reaction_ms(headshot_z: float, kd_z: float) -> float:
    combined = 0.6 * headshot_z + 0.4 * kd_z
    raw = NORMAL["reaction_ms"] - REACTION_RANGE_MS * math.tanh(0.25 * combined)
    return clip(raw, REACTION_MIN_MS, REACTION_MAX_MS)


def recoil_control_pct(headshot_z: float, damage_z: float, kd_z: float) -> float:
    combined = 0.5 * headshot_z + 0.3 * damage_z + 0.2 * kd_z
    raw = NORMAL["recoil_pct"] + RECOIL_RANGE_PCT * math.tanh(0.25 * combined)
    return clip(raw, RECOIL_MIN_PCT, RECOIL_MAX_PCT)


def log_matches(matches: float | None) -> float:
    if matches is None or not math.isfinite(matches) or matches <= 0.0:
        return 0.0
    return math.log10(matches)


def finite_or_none(value: float | None) -> float | None:
    if value is None:
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(number):
        return None
    return number


def clip(value: float, minimum: float, maximum: float) -> float:
    return min(max(value, minimum), maximum)


def to_radar(values: dict[str, float]) -> list[dict[str, str | int]]:
    headshot_pct = values.get("headshot_pct", NORMAL["headshot_pct"])
    reaction_ms = values.get("estimated_reaction_ms", NORMAL["reaction_ms"])
    recoil_pct = values.get("recoil_control_pct", NORMAL["recoil_pct"])
    kd_ratio = values.get("kd_ratio", NORMAL["kd_ratio"])
    damage_per_match = values.get("damage_per_match", NORMAL["damage_per_match"])
    return [
        radar_point("headshot_rate", clip(headshot_pct, 0.0, 100.0)),
        radar_point("reaction_time", clip(100.0 * (1.0 - reaction_ms / REACTION_MS_BASE), 0.0, 100.0)),
        radar_point("recoil_control", clip(recoil_pct, 0.0, 100.0)),
        radar_point("kd_spike", clip(kd_ratio / KD_SPIKE_FULL * 100.0, 0.0, 100.0)),
        radar_point("damage_match", clip(damage_per_match / DAMAGE_MATCH_FULL * 100.0, 0.0, 100.0)),
    ]


def radar_point(key: str, value: float) -> dict[str, str | int]:
    return {"key": key, "label": DISPLAY_LABELS[key], "value": int(round(value))}


def to_comparison(values: dict[str, float]) -> list[dict[str, str | float | bool]]:
    headshot_pct = values.get("headshot_pct", NORMAL["headshot_pct"])
    reaction_ms = values.get("estimated_reaction_ms", NORMAL["reaction_ms"])
    recoil_pct = values.get("recoil_control_pct", NORMAL["recoil_pct"])
    return [
        {
            "key": "headshot_rate",
            "label": DISPLAY_LABELS["headshot_rate"],
            "value": headshot_pct,
            "unit": "%",
            "normal": NORMAL["headshot_pct"],
            "fill": clip(headshot_pct / 100.0, 0.0, 1.0),
            "estimated": False,
        },
        {
            "key": "reaction_time",
            "label": DISPLAY_LABELS["reaction_time"],
            "value": reaction_ms,
            "unit": "ms",
            "normal": NORMAL["reaction_ms"],
            "fill": clip(reaction_ms / REACTION_MS_BASE, 0.0, 1.0),
            "estimated": True,
        },
        {
            "key": "recoil_control",
            "label": DISPLAY_LABELS["recoil_control"],
            "value": recoil_pct,
            "unit": "%",
            "normal": NORMAL["recoil_pct"],
            "fill": clip(recoil_pct / 100.0, 0.0, 1.0),
            "estimated": True,
        },
    ]


def is_low_sample(matches: float | None, minimum: int) -> bool:
    if matches is None or not math.isfinite(matches):
        return True
    return matches < float(minimum)