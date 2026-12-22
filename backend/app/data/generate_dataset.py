from __future__ import annotations

import argparse
import csv
import hashlib
import math
import sys
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from app.config import get_settings

BACKEND_DIR = Path(__file__).resolve().parents[2]

CORE = ("matches", "kd_ratio", "headshot_pct")
OPTIONAL = ("wins", "top10", "damage")
LABELS = ("aimbot", "recoil_script", "wallhack")
AUDIT = ("player_id", "profile")
REQUIRED = CORE + OPTIONAL + LABELS
COLUMNS = AUDIT + REQUIRED

CONFIG: dict[str, Any] = {
    "default_rows": 3000,
    "default_out": "app/data/processed/train.csv",
    "min_rows": 100,
    "matches_min": 20,
    "matches_max": 200000,
    "damage_avg_max": 5000,
    "missing_rate": 0.07,
    "edge_rows": 100,
    "edge_matches_max": 19,
    "kd_floor": 0.05,
    "kd_max": 100.0,
    "kd_legit_cap": 19.99,
    "kd_zone_low": 20.0,
    "kd_zone_high": 40.0,
    "hs_legit_max": 20.0,
    "small_sample_max": 60,
    "small_sample_widen": 1.8,
    "hs_kd_mix": 0.2,
    "damage_noise_sigma": 0.03,
    "targets": {"aimbot": 0.26, "recoil_script": 0.14, "wallhack": 0.14},
    "target_tolerance": 0.04,
    "copula_order": ["kd", "damage", "top10", "win"],
    "copula_corr": [
        [1.0, 0.7, 0.6, 0.5],
        [0.7, 1.0, 0.5, 0.4],
        [0.6, 0.5, 1.0, 0.8],
        [0.5, 0.4, 0.8, 1.0],
    ],
    "legit_hs_bands": [
        {"lo": 0.0, "hi": 13.0, "p": 0.72, "a": 1.3, "b": 3.0},
        {"lo": 14.0, "hi": 18.0, "p": 0.25, "a": 1.3, "b": 3.0},
        {"lo": 19.0, "hi": 20.0, "p": 0.03, "a": 1.2, "b": 2.5},
    ],
    "cheater_matches": {"median": 250, "sigma": 1.0},
    "follow": {
        "kd_ref": 50.0,
        "frac_cap": 1.2,
        "damage_base": 150.0,
        "damage_span": 1000.0,
        "damage_u": [0.75, 0.5],
        "top10_base": 0.12,
        "top10_span": 0.60,
        "top10_u": [0.8, 0.4],
        "top10_cap": 0.95,
        "win_base": 0.02,
        "win_span": 0.30,
        "win_u": [0.7, 0.6],
        "win_ratio_cap": 0.95,
    },
    "components": {
        "aimbot": {
            "kd_mix": [[0.35, 1.5, 5.0], [0.35, 5.0, 15.0], [0.20, 15.0, 25.0], [0.10, 25.0, 50.0]],
            "hs_mix": [[0.30, 21.0, 25.0], [0.45, 26.0, 40.0], [0.15, 41.0, 50.0], [0.10, 51.0, 70.0]],
            "hs_shape": [1.3, 2.0],
            "damage": None,
            "top10": None,
            "win": None,
        },
        "recoil_script": {
            "kd_mix": [[1.0, 4.0, 15.0]],
            "hs_mix": [[1.0, 12.0, 20.0]],
            "hs_shape": [2.0, 1.6],
            "damage": [900.0, 1500.0],
            "top10": None,
            "win": None,
        },
        "wallhack": {
            "kd_mix": [[1.0, 5.0, 19.0]],
            "hs_mix": [[1.0, 8.0, 20.0]],
            "hs_shape": [1.6, 1.6],
            "damage": None,
            "top10": [0.55, 0.90],
            "win": [0.20, 0.50],
        },
        "kd_extreme": {
            "kd_mix": [[0.9, 40.0, 50.0], [0.1, 50.0, 55.0]],
            "hs_mix": [[0.5, 5.0, 20.0], [0.5, 21.0, 50.0]],
            "hs_shape": [1.3, 1.6],
        },
    },
    "archetypes": {
        "casual": {
            "share": 0.20,
            "group": "legit",
            "matches": {"median": 150, "sigma": 0.8},
            "kd": [0.4, 1.6],
            "damage": [150.0, 350.0],
            "win": [0.01, 0.05],
            "top10": [0.08, 0.25],
        },
        "average": {
            "share": 0.24,
            "group": "legit",
            "matches": {"median": 400, "sigma": 0.8},
            "kd": [1.2, 3.0],
            "damage": [300.0, 550.0],
            "win": [0.03, 0.10],
            "top10": [0.20, 0.40],
        },
        "skilled": {
            "share": 0.12,
            "group": "legit",
            "matches": {"median": 900, "sigma": 0.7},
            "kd": [3.0, 10.0],
            "damage": [500.0, 850.0],
            "win": [0.08, 0.22],
            "top10": [0.30, 0.60],
        },
        "elite": {
            "share": 0.04,
            "group": "legit",
            "matches": {"range": [1000, 20000]},
            "kd": [10.0, 20.0],
            "damage": [700.0, 1100.0],
            "win": [0.12, 0.32],
            "top10": [0.40, 0.70],
        },
        "aimbot_only": {
            "share": 0.12,
            "group": "cheat",
            "labels": {"aimbot": 1.0, "recoil_script": 0.0, "wallhack": 0.0},
        },
        "kd_extreme": {
            "share": 0.04,
            "group": "cheat",
            "labels": {"aimbot": 1.0, "recoil_script": 0.4, "wallhack": 0.25},
            "kd_override": "kd_extreme",
        },
        "recoil_script_only": {
            "share": 0.06,
            "group": "cheat",
            "labels": {"aimbot": 0.0, "recoil_script": 1.0, "wallhack": 0.0},
        },
        "wallhack_only": {
            "share": 0.06,
            "group": "cheat",
            "labels": {"aimbot": 0.0, "recoil_script": 0.0, "wallhack": 1.0},
        },
        "aimbot_recoil": {
            "share": 0.04,
            "group": "cheat",
            "labels": {"aimbot": 1.0, "recoil_script": 1.0, "wallhack": 0.0},
        },
        "aimbot_wallhack": {
            "share": 0.04,
            "group": "cheat",
            "labels": {"aimbot": 1.0, "recoil_script": 0.0, "wallhack": 1.0},
        },
        "recoil_wallhack": {
            "share": 0.02,
            "group": "cheat",
            "labels": {"aimbot": 0.0, "recoil_script": 1.0, "wallhack": 1.0},
        },
        "all_three": {
            "share": 0.02,
            "group": "cheat",
            "labels": {"aimbot": 1.0, "recoil_script": 1.0, "wallhack": 1.0},
        },
    },
}


def check_config() -> None:
    total = sum(spec["share"] for spec in CONFIG["archetypes"].values())
    if abs(total - 1.0) > 1e-9:
        raise ValueError(f"archetype shares sum to {total}, expected 1.0")
    corr = np.array(CONFIG["copula_corr"], dtype=float)
    if not np.allclose(corr, corr.T) or np.linalg.eigvalsh(corr).min() <= 0:
        raise ValueError("copula correlation matrix is not positive definite")


def allocate(rows: int, shares: dict[str, float]) -> dict[str, int]:
    names = list(shares)
    raw = np.array([shares[name] * rows for name in names], dtype=float)
    base = np.floor(raw).astype(int)
    remainder = rows - int(base.sum())
    order = np.argsort(-(raw - base), kind="stable")
    for i in order[:remainder]:
        base[i] += 1
    return {name: int(count) for name, count in zip(names, base)}


def phi(z: np.ndarray) -> np.ndarray:
    erf = np.vectorize(math.erf)
    return 0.5 * (1.0 + erf(z / math.sqrt(2.0)))


def copula_uniforms(rng: np.random.Generator, n: int) -> np.ndarray:
    chol = np.linalg.cholesky(np.array(CONFIG["copula_corr"], dtype=float))
    return np.clip(phi(rng.standard_normal((n, chol.shape[0])) @ chol.T), 1e-6, 1.0 - 1e-6)


def lin(bounds: list[float], u: np.ndarray) -> np.ndarray:
    return bounds[0] + (bounds[1] - bounds[0]) * u


def widen_factor(matches: np.ndarray) -> np.ndarray:
    low = CONFIG["matches_min"]
    high = CONFIG["small_sample_max"]
    t = np.clip((high - matches) / (high - low), 0.0, 1.0)
    return 1.0 + (CONFIG["small_sample_widen"] - 1.0) * t


def draw_matches(rng: np.random.Generator, spec: dict[str, Any], n: int) -> np.ndarray:
    if "range" in spec:
        low, high = spec["range"]
        values = np.exp(rng.uniform(math.log(low), math.log(high), n))
    else:
        values = rng.lognormal(math.log(spec["median"]), spec["sigma"], n)
    return np.clip(np.rint(values), CONFIG["matches_min"], CONFIG["matches_max"]).astype(np.int64)


def kd_from_mix(rng: np.random.Generator, mix: list[list[float]], u: np.ndarray, widen: np.ndarray) -> np.ndarray:
    probs = np.array([m[0] for m in mix], dtype=float)
    idx = rng.choice(len(mix), size=len(u), p=probs / probs.sum())
    lo = np.array([m[1] for m in mix], dtype=float)[idx]
    hi = np.array([m[2] for m in mix], dtype=float)[idx]
    center = np.sqrt(lo * hi)
    return center * ((lo * (hi / lo) ** u) / center) ** widen


def hs_from_mix(rng: np.random.Generator, mix: list[list[float]], shape: list[float], n: int) -> np.ndarray:
    probs = np.array([m[0] for m in mix], dtype=float)
    idx = rng.choice(len(mix), size=n, p=probs / probs.sum())
    lo = np.array([m[1] for m in mix], dtype=float)[idx]
    hi = np.array([m[2] for m in mix], dtype=float)[idx]
    return lo + (hi - lo) * rng.beta(shape[0], shape[1], n)


def legit_headshot(rng: np.random.Generator, u_kd: np.ndarray) -> np.ndarray:
    bands = CONFIG["legit_hs_bands"]
    probs = np.array([b["p"] for b in bands], dtype=float)
    idx = rng.choice(len(bands), size=len(u_kd), p=probs / probs.sum())
    lo = np.array([b["lo"] for b in bands])[idx]
    hi = np.array([b["hi"] for b in bands])[idx]
    a = np.array([b["a"] for b in bands])[idx]
    b = np.array([b["b"] for b in bands])[idx]
    mix = CONFIG["hs_kd_mix"]
    frac = (1.0 - mix) * rng.beta(a, b) + mix * u_kd
    hs = np.round(lo + (hi - lo) * frac, 1)
    return np.clip(hs, 0.0, CONFIG["hs_legit_max"])


def follow_values(kd: np.ndarray, u: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    f = CONFIG["follow"]
    frac = np.minimum(np.log10(1.0 + kd) / math.log10(1.0 + f["kd_ref"]), f["frac_cap"])
    damage = (f["damage_base"] + f["damage_span"] * frac) * (f["damage_u"][0] + f["damage_u"][1] * u[:, 1])
    top10 = np.minimum(
        (f["top10_base"] + f["top10_span"] * frac) * (f["top10_u"][0] + f["top10_u"][1] * u[:, 2]),
        f["top10_cap"],
    )
    win = (f["win_base"] + f["win_span"] * frac) * (f["win_u"][0] + f["win_u"][1] * u[:, 3])
    return damage, top10, win


def draw_counts(
    rng: np.random.Generator, matches: np.ndarray, top10_rate: np.ndarray, win_rate: np.ndarray
) -> tuple[np.ndarray, np.ndarray]:
    top10_rate = np.clip(top10_rate, 0.0, 1.0)
    win_rate = np.clip(np.minimum(win_rate, CONFIG["follow"]["win_ratio_cap"] * top10_rate), 0.0, 1.0)
    small = matches <= CONFIG["small_sample_max"]
    top10_small = rng.binomial(matches, top10_rate)
    top10_large = np.rint(matches * top10_rate).astype(np.int64)
    top10 = np.where(small, top10_small, top10_large).astype(np.int64)
    top10 = np.minimum(top10, matches)
    cond = np.where(top10_rate > 0, np.minimum(win_rate / np.maximum(top10_rate, 1e-9), 1.0), 0.0)
    wins_small = rng.binomial(top10, cond)
    wins_large = np.rint(matches * win_rate).astype(np.int64)
    wins = np.where(small, wins_small, wins_large).astype(np.int64)
    wins = np.minimum(wins, top10)
    return wins, top10


def assemble(
    rng: np.random.Generator,
    profile: str,
    matches: np.ndarray,
    kd: np.ndarray,
    hs: np.ndarray,
    damage: np.ndarray,
    top10_rate: np.ndarray,
    win_rate: np.ndarray,
    labels: dict[str, np.ndarray],
) -> pd.DataFrame:
    n = len(matches)
    damage = damage * rng.lognormal(0.0, CONFIG["damage_noise_sigma"], n)
    damage = np.clip(np.rint(damage), 0, CONFIG["damage_avg_max"]).astype(np.int64)
    wins, top10 = draw_counts(rng, matches, top10_rate, win_rate)
    frame = pd.DataFrame(
        {
            "profile": profile,
            "matches": matches,
            "kd_ratio": kd,
            "headshot_pct": hs,
            "wins": wins.astype(float),
            "top10": top10.astype(float),
            "damage": damage.astype(float),
        }
    )
    for name in LABELS:
        frame[name] = labels[name].astype(np.int64)
    return frame


def sample_legit(rng: np.random.Generator, profile: str, spec: dict[str, Any], n: int) -> pd.DataFrame:
    matches = draw_matches(rng, spec["matches"], n)
    u = copula_uniforms(rng, n)
    widen = widen_factor(matches)
    lo, hi = spec["kd"]
    center = math.sqrt(lo * hi)
    kd = center * ((lo * (hi / lo) ** u[:, 0]) / center) ** widen
    kd = np.round(np.clip(kd, CONFIG["kd_floor"], CONFIG["kd_max"]), 2)
    cap = CONFIG["kd_legit_cap"]
    kd = np.round(np.where(kd > cap, cap - rng.uniform(0.0, 3.0, n), kd), 2)
    hs = legit_headshot(rng, u[:, 0])
    damage = lin(spec["damage"], u[:, 1])
    top10_rate = lin(spec["top10"], u[:, 2])
    win_rate = lin(spec["win"], u[:, 3])
    labels = {name: np.zeros(n, dtype=np.int64) for name in LABELS}
    return assemble(rng, profile, matches, kd, hs, damage, top10_rate, win_rate, labels)


def sample_cheat(rng: np.random.Generator, profile: str, spec: dict[str, Any], n: int) -> pd.DataFrame:
    comps = CONFIG["components"]
    matches = draw_matches(rng, CONFIG["cheater_matches"], n)
    u = copula_uniforms(rng, n)
    widen = widen_factor(matches)
    active = {name: rng.random(n) < p for name, p in spec["labels"].items() if p > 0}
    override = spec.get("kd_override")
    if override:
        ov = comps[override]
        kd = np.maximum(kd_from_mix(rng, ov["kd_mix"], u[:, 0], widen), CONFIG["kd_zone_high"])
        hs = hs_from_mix(rng, ov["hs_mix"], ov["hs_shape"], n)
        kd = np.round(np.clip(kd, CONFIG["kd_floor"], CONFIG["kd_max"]), 2)
        hs = np.round(hs, 1)
    else:
        log_sum = np.zeros(n)
        count = np.zeros(n)
        for name, mask in active.items():
            comp_kd = kd_from_mix(rng, comps[name]["kd_mix"], u[:, 0], widen)
            log_sum += np.where(mask, np.log(comp_kd), 0.0)
            count += mask
        kd = np.exp(log_sum / np.maximum(count, 1.0))
        kd = np.round(np.clip(kd, CONFIG["kd_floor"], CONFIG["kd_max"]), 2)
        aim = active.get("aimbot", np.zeros(n, dtype=bool))
        hs_other_sum = np.zeros(n)
        hs_other_cnt = np.zeros(n)
        for name, mask in active.items():
            if name == "aimbot":
                continue
            draw = hs_from_mix(rng, comps[name]["hs_mix"], comps[name]["hs_shape"], n)
            hs_other_sum += np.where(mask, draw, 0.0)
            hs_other_cnt += mask
        hs = hs_other_sum / np.maximum(hs_other_cnt, 1.0)
        if "aimbot" in active:
            hs_aim = hs_from_mix(rng, comps["aimbot"]["hs_mix"], comps["aimbot"]["hs_shape"], n)
            hs = np.where(aim, hs_aim, hs)
        hs = np.round(hs, 1)
        hs = np.where(aim, hs, np.minimum(hs, CONFIG["hs_legit_max"]))
        zone = (hs <= CONFIG["hs_legit_max"]) & (kd >= CONFIG["kd_zone_low"])
        kd = np.round(np.where(zone, CONFIG["kd_legit_cap"] - rng.uniform(0.0, 4.0, n), kd), 2)
    follow_damage, follow_top10, follow_win = follow_values(kd, u)
    damage_sum = np.zeros(n)
    top10_sum = np.zeros(n)
    win_sum = np.zeros(n)
    weight = np.zeros(n)
    for name, mask in active.items():
        comp = comps[name]
        w = mask.astype(float)
        damage_sum += w * (lin(comp["damage"], u[:, 1]) if comp["damage"] else follow_damage)
        top10_sum += w * (lin(comp["top10"], u[:, 2]) if comp["top10"] else follow_top10)
        win_sum += w * (lin(comp["win"], u[:, 3]) if comp["win"] else follow_win)
        weight += w
    weight = np.maximum(weight, 1.0)
    labels = {name: active[name].astype(np.int64) if name in active else np.zeros(n, dtype=np.int64) for name in LABELS}
    return assemble(
        rng, profile, matches, kd, hs, damage_sum / weight, top10_sum / weight, win_sum / weight, labels
    )


def dedupe_matches(frame: pd.DataFrame) -> pd.DataFrame:
    for _ in range(1000):
        dup = frame.duplicated(subset=list(REQUIRED))
        if not dup.any():
            break
        frame.loc[dup, "matches"] = np.minimum(frame.loc[dup, "matches"] + 1, CONFIG["matches_max"])
    return frame


def assign_ids(frame: pd.DataFrame, prefix: str) -> pd.DataFrame:
    frame = frame.copy()
    frame["player_id"] = [f"{prefix}{i:06d}" for i in range(1, len(frame) + 1)]
    return frame[list(COLUMNS)]


def generate(rows: int, seed: int, damage_mode: str, label_noise: float) -> pd.DataFrame:
    check_config()
    rng = np.random.default_rng(seed)
    shares = {name: spec["share"] for name, spec in CONFIG["archetypes"].items()}
    counts = allocate(rows, shares)
    frames = []
    for name, n in counts.items():
        if n == 0:
            continue
        spec = CONFIG["archetypes"][name]
        sampler = sample_legit if spec["group"] == "legit" else sample_cheat
        frames.append(sampler(rng, name, spec, n))
    frame = pd.concat(frames, ignore_index=True)
    frame = frame.iloc[rng.permutation(len(frame))].reset_index(drop=True)
    if damage_mode != "average":
        frame["damage"] = frame["damage"] * frame["matches"]
    for column in OPTIONAL:
        blank = rng.random(len(frame)) < CONFIG["missing_rate"]
        frame.loc[blank, column] = np.nan
    if label_noise > 0:
        flip = rng.random((len(frame), len(LABELS))) < label_noise
        current = frame[list(LABELS)].to_numpy()
        frame[list(LABELS)] = np.where(flip, 1 - current, current)
    frame = dedupe_matches(frame)
    return assign_ids(frame, "P")


def generate_edge_cases(seed: int, damage_mode: str) -> pd.DataFrame:
    n = CONFIG["edge_rows"]
    rng = np.random.default_rng([seed, 1])
    matches = rng.integers(1, CONFIG["edge_matches_max"] + 1, n).astype(np.int64)
    kd = np.round(np.clip(rng.lognormal(math.log(1.5), 0.9, n), 0.0, CONFIG["kd_legit_cap"]), 2)
    hs = np.round(rng.beta(1.5, 4.0, n) * CONFIG["hs_legit_max"], 1)
    top10 = rng.binomial(matches, rng.uniform(0.05, 0.5, n))
    wins = rng.binomial(top10, rng.uniform(0.0, 0.6, n))
    damage = np.rint(rng.uniform(100.0, 900.0, n)).astype(np.int64)
    if damage_mode != "average":
        damage = damage * matches
    frame = pd.DataFrame(
        {
            "profile": "insufficient_data",
            "matches": matches,
            "kd_ratio": kd,
            "headshot_pct": hs,
            "wins": wins.astype(float),
            "top10": top10.astype(float),
            "damage": damage.astype(float),
        }
    )
    for name in LABELS:
        frame[name] = 0
    for column in OPTIONAL:
        blank = rng.random(n) < CONFIG["missing_rate"]
        frame.loc[blank, column] = np.nan
    for _ in range(1000):
        dup = frame.duplicated(subset=list(REQUIRED))
        if not dup.any():
            break
        frame.loc[dup, "kd_ratio"] = np.round(frame.loc[dup, "kd_ratio"] + 0.01, 2)
    return assign_ids(frame, "E")


def format_frame(frame: pd.DataFrame) -> pd.DataFrame:
    out = pd.DataFrame(index=frame.index)
    out["player_id"] = frame["player_id"]
    out["profile"] = frame["profile"]
    out["matches"] = frame["matches"].map(lambda v: str(int(v)))
    out["kd_ratio"] = frame["kd_ratio"].map("{:.2f}".format)
    out["headshot_pct"] = frame["headshot_pct"].map("{:.1f}".format)
    # Reviewed screenshots can show fractional damage. Preserve it across CSV
    # round trips, while keeping the seeded simulator's integer format stable.
    for column in OPTIONAL:
        out[column] = frame[column].map(lambda v: "" if pd.isna(v) else str(v).removesuffix(".0"))
    for column in LABELS:
        out[column] = frame[column].map(lambda v: str(int(v)))
    return out[list(COLUMNS)]


def write_csv(frame: pd.DataFrame, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    format_frame(frame).to_csv(path, index=False, lineterminator="\n", encoding="utf-8")


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def resolve_path(value: str) -> Path:
    path = Path(value)
    return path if path.is_absolute() else BACKEND_DIR / path


def resolve_damage_mode(flag: str | None) -> str:
    value = flag if flag is not None else get_settings().damage_field_mode
    return "average" if value == "average" else "total"


def read_raw(path: Path) -> tuple[list[str], pd.DataFrame]:
    with open(path, newline="", encoding="utf-8-sig") as handle:
        header = next(csv.reader(handle), [])
    raw = pd.read_csv(path, dtype=str, keep_default_na=False, na_filter=False, encoding="utf-8-sig")
    return header, raw


def parse_frame(raw: pd.DataFrame, damage_mode: str, mode: str) -> tuple[pd.DataFrame, list[tuple[str, pd.Series]]]:
    rules: list[tuple[str, pd.Series]] = []

    def num(column: str, allow_blank: bool) -> pd.Series:
        text = raw[column].str.strip()
        blank = text == ""
        value = pd.to_numeric(text.where(~blank), errors="coerce")
        bad = ~blank & (value.isna() | np.isinf(value))
        if not allow_blank:
            bad = bad | blank
        kind = "non-numeric" if allow_blank else "blank or non-numeric"
        rules.append((f"{column}: {kind}", bad))
        return value.where(~bad).astype(float)

    def decimals(value: pd.Series, places: int) -> pd.Series:
        return value.notna() & ((value.round(places) - value).abs() > 1e-9)

    matches = num("matches", False)
    upper = CONFIG["matches_max"]
    rules.append(
        (f"matches: not an integer in 1..{upper}", matches.notna() & ((matches % 1 != 0) | (matches < 1) | (matches > upper)))
    )
    if mode == "edge":
        limit = CONFIG["edge_matches_max"]
        rules.append((f"matches: above {limit} in an edge-case file", matches > limit))
    else:
        rules.append(("R4: matches below 20", matches < CONFIG["matches_min"]))
    kd = num("kd_ratio", False)
    rules.append(("kd_ratio: outside 0..100", kd.notna() & ((kd < 0) | (kd > CONFIG["kd_max"]))))
    rules.append(("kd_ratio: more than 2 decimals", decimals(kd, 2)))
    hs = num("headshot_pct", False)
    rules.append(("headshot_pct: outside 0..100", hs.notna() & ((hs < 0) | (hs > 100))))
    rules.append(("headshot_pct: more than 1 decimal", decimals(hs, 1)))
    wins = num("wins", True)
    rules.append(("wins: not an integer in 0..matches", wins.notna() & ((wins % 1 != 0) | (wins < 0) | (wins > matches))))
    top10 = num("top10", True)
    rules.append(("top10: not an integer in 0..matches", top10.notna() & ((top10 % 1 != 0) | (top10 < 0) | (top10 > matches))))
    rules.append(("wins greater than top10", wins.notna() & top10.notna() & (wins > top10)))
    damage = num("damage", True)
    limit = CONFIG["damage_avg_max"]
    cap = limit if damage_mode == "average" else matches * limit
    rules.append(("damage: outside the configured range", damage.notna() & ((damage < 0) | (damage > cap))))
    typed = pd.DataFrame({"matches": matches, "kd_ratio": kd, "headshot_pct": hs, "wins": wins, "top10": top10, "damage": damage})
    for column in LABELS:
        value = num(column, False)
        rules.append((f"{column}: not 0 or 1", value.notna() & ~value.isin([0.0, 1.0])))
        typed[column] = value
    for column in AUDIT:
        if column in raw.columns:
            typed[column] = raw[column]
    if mode == "edge":
        none = (typed[list(LABELS)] == 0).all(axis=1)
        rules.append(("edge-case file: labels must all be 0", ~none))
    return typed, rules


def expert_rules(frame: pd.DataFrame) -> list[tuple[str, pd.Series]]:
    # These are assumptions of the simulator. Independently reviewed labels
    # must be able to contradict them, including skilled high-headshot players.
    kd, hs = frame["kd_ratio"], frame["headshot_pct"]
    none = (frame[list(LABELS)] == 0).all(axis=1)
    aim = frame["aimbot"] == 1
    rules = [
        ("R1: headshot_pct above 20 with all labels 0", (hs > 20.0) & none),
        ("R3: kd_ratio of 40 or more with all labels 0", (kd >= CONFIG["kd_zone_high"]) & none),
        ("all labels 0 with headshot_pct above 20 or kd_ratio above 20", none & ((hs > 20.0) | (kd > 20.0))),
        ("R5: kd_ratio from 20 to 40 with headshot_pct 20 or less", (kd >= CONFIG["kd_zone_low"]) & (kd < CONFIG["kd_zone_high"]) & (hs <= 20.0)),
        ("R1: headshot_pct above 20 without aimbot=1", (hs > 20.0) & ~aim),
    ]
    if "profile" in frame:
        return [(message, mask & frame["profile"].ne("real")) for message, mask in rules]
    return rules


def describe(message: str, mask: pd.Series) -> str:
    first = int(np.flatnonzero(mask.to_numpy())[0]) + 2
    return f"{message} ({int(mask.sum())} rows, first at CSV line {first})"


def check_file(
    path: Path, damage_mode: str, mode: str = "train", strict: bool = True
) -> tuple[list[str], list[str], pd.DataFrame | None]:
    errors: list[str] = []
    warnings: list[str] = []
    try:
        header, raw = read_raw(path)
    except pd.errors.EmptyDataError:
        return ["file is empty"], warnings, None
    duplicated = sorted({name for name in header if header.count(name) > 1})
    if duplicated:
        errors.append(f"duplicate columns: {', '.join(duplicated)}")
    missing = [name for name in REQUIRED if name not in header]
    if missing:
        errors.append(f"missing columns: {', '.join(missing)}")
    extra = [name for name in header if name not in COLUMNS]
    if extra:
        errors.append(f"unexpected columns: {', '.join(extra)}")
    if [name for name in header if name != name.lower()]:
        errors.append("header names must be lowercase")
    if duplicated or missing:
        return errors, warnings, None
    typed, rules = parse_frame(raw, damage_mode, mode)
    expert = expert_rules(typed) if mode == "train" else []
    errors += [describe(m, k) for m, k in rules if k.any()]
    bucket = errors if strict else warnings
    bucket += [describe(m, k) for m, k in expert if k.any()]
    dup = typed[list(CORE + OPTIONAL)].duplicated()
    if dup.any():
        errors.append(describe("duplicate rows or conflicting labels for identical stats", dup))
    if "player_id" in raw.columns:
        ids = raw["player_id"].str.strip()
        bad_ids = (ids == "") | ids.duplicated()
        if bad_ids.any():
            errors.append(describe("player_id: blank or not unique", bad_ids))
    if mode == "train":
        if len(raw) < CONFIG["min_rows"]:
            errors.append(f"fewer than {CONFIG['min_rows']} rows ({len(raw)})")
        labels = typed[list(LABELS)]
        if labels.notna().all().all():
            for name in LABELS:
                ones = int((labels[name] == 1).sum())
                zeros = int((labels[name] == 0).sum())
                if ones < 2 or zeros < 2:
                    errors.append(f"{name}: needs at least 2 examples of each class (1s={ones}, 0s={zeros})")
    return errors, warnings, typed


def load_feature_functions() -> tuple[Any, Any, str]:
    try:
        from app.core.features import build_features
        from app.ml.train import _stats_from_record
    except Exception as exc:
        return None, None, f"{type(exc).__name__}: {exc}"
    return build_features, _stats_from_record, ""


def feature_vector(value: Any) -> np.ndarray:
    if isinstance(value, dict):
        value = list(value.values())
    return np.asarray(value, dtype=float).ravel()


def dry_run(frame: pd.DataFrame, damage_mode: str | None = None) -> tuple[str, int, str]:
    build_features, stats_fn, reason = load_feature_functions()
    if build_features is None:
        return "skipped", 0, reason
    mode = damage_mode if damage_mode is not None else str(get_settings().damage_field_mode)
    failures = 0
    first = ""
    for record in frame[list(REQUIRED)].to_dict("records"):
        try:
            stats = stats_fn(record)
            vector = feature_vector(build_features(stats, mode).vector)
            if vector.size == 0 or not np.all(np.isfinite(vector)):
                raise ValueError("empty or non-finite feature vector")
        except Exception as exc:
            failures += 1
            if not first:
                first = f"{type(exc).__name__}: {exc}"
    return ("failed" if failures else "ok"), failures, first


def damage_per_match(frame: pd.DataFrame, damage_mode: str) -> pd.Series:
    return frame["damage"] if damage_mode == "average" else frame["damage"] / frame["matches"]


def print_report(frame: pd.DataFrame, damage_mode: str) -> None:
    n = len(frame)
    labels = frame[list(LABELS)].astype(int)
    print(f"rows: {n}")
    print("label prevalence (actual vs target):")
    for name in LABELS:
        actual = labels[name].mean()
        target = CONFIG["targets"][name]
        print(f"  {name:<14} {actual:.3f} vs {target:.2f} (diff {actual - target:+.3f})")
    if "profile" in frame.columns:
        print("rows per archetype:")
        for name, count in frame["profile"].value_counts().items():
            print(f"  {name:<20} {count}")
    print(f"multi-label rows: {int((labels.sum(axis=1) >= 2).sum())}")
    print("blank rate per optional column:")
    for name in OPTIONAL:
        print(f"  {name:<8} {frame[name].isna().mean():.3f}")
    legit = labels.sum(axis=1) == 0
    hs = frame["headshot_pct"]
    print("legit rows per headshot band:")
    print(f"  0-13   {int((legit & (hs <= 13.0)).sum())}")
    print(f"  14-18  {int((legit & (hs >= 14.0) & (hs <= 18.0)).sum())}")
    print(f"  19-20  {int((legit & (hs >= 19.0) & (hs <= 20.0)).sum())}")
    print(f"cheater rows with headshot_pct at or below 20: {int((~legit & (hs <= 20.0)).sum())}")
    print(f"cheater rows with kd_ratio below 5: {int((~legit & (frame['kd_ratio'] < 5.0)).sum())}")
    dpm = damage_per_match(frame, damage_mode)
    metrics = {"kd_ratio": frame["kd_ratio"], "headshot_pct": hs, "damage_per_match": dpm}
    print("per label mean / median (label=1 vs label=0):")
    for name in LABELS:
        for value in (1, 0):
            mask = labels[name] == value
            parts = [f"{key} {series[mask].mean():.2f}/{series[mask].median():.2f}" for key, series in metrics.items()]
            print(f"  {name:<14} label={value}  n={int(mask.sum()):<5} " + "  ".join(parts))


def report_check(path: Path, damage_mode: str, mode: str, strict: bool) -> int:
    errors, warnings, typed = check_file(path, damage_mode, mode, strict)
    if errors:
        print(f"VALIDATION FAILED for {path} ({len(errors)} problems):")
        for message in errors:
            print(f"  - {message}")
        return 2
    for message in warnings:
        print(f"WARNING (expert rule, label noise active): {message}")
    if typed is None:
        return 2
    if mode == "edge":
        print(f"edge-case file valid: {len(typed)} rows, matches 1..{CONFIG['edge_matches_max']}, all labels 0")
        return 0
    print_report(typed, damage_mode)
    status, failures, detail = dry_run(typed)
    if status == "skipped":
        print(f"build_features dry run: SKIPPED (could not import app.core.features / app.ml.train: {detail})")
    else:
        print(f"build_features dry run: {status.upper()}, failing or non-finite rows: {failures}")
        if failures:
            print(f"  first error: {detail}")
            return 2
    print(f"invariant violations: {len(warnings)}")
    print("VALIDATION PASSED")
    return 0


def merge_real(generated: pd.DataFrame, path: Path, damage_mode: str) -> pd.DataFrame:
    header, raw = read_raw(path)
    duplicated = sorted({name for name in header if header.count(name) > 1})
    missing = [name for name in REQUIRED if name not in header]
    if duplicated or missing:
        raise ValueError(f"merge file problems: duplicate={duplicated} missing={missing}")
    typed, rules = parse_frame(raw, damage_mode, "train")
    rules.append(("duplicate row", typed[list(REQUIRED)].duplicated()))
    bad = pd.Series(False, index=typed.index)
    for _, mask in rules:
        bad = bad | mask
    kept = typed.loc[~bad].copy()
    if "player_id" in kept:
        ids = kept["player_id"].str.strip()
        if (ids == "").any() or ids.duplicated().any():
            raise ValueError("Use one reviewed row per player and a unique, nonempty player_id")
    if kept.duplicated(subset=list(CORE + OPTIONAL)).any():
        raise ValueError("Conflicting labels for identical real stats. Review the source before merging.")
    print(f"merge: dropped {int(bad.sum())} of {len(raw)} real rows, kept {len(kept)}")
    for message, mask in rules:
        if mask.any():
            print(f"  - {message}: {int(mask.sum())}")
    kept["profile"] = "real"
    kept["player_id"] = [f"R{i:06d}" for i in range(1, len(kept) + 1)]
    kept = kept[list(COLUMNS)]
    combined = pd.concat([generated, kept], ignore_index=True)
    before = len(combined)
    combined = combined.drop_duplicates(subset=list(CORE + OPTIONAL), keep="last").reset_index(drop=True)
    if len(combined) != before:
        print(f"merge: replaced {before - len(combined)} simulated rows with reviewed rows")
    return combined


def run_generate(args: argparse.Namespace, damage_mode: str) -> int:
    if args.rows < 1:
        raise ValueError("--rows must be positive")
    if not 0.0 <= args.label_noise <= 0.5:
        raise ValueError("--label-noise must be between 0 and 0.5")
    frame = generate(args.rows, args.seed, damage_mode, args.label_noise)
    if args.merge:
        frame = merge_real(frame, resolve_path(args.merge), damage_mode)
    out = resolve_path(args.out)
    staging = out.with_name(out.name + ".tmp")
    write_csv(frame, staging)
    code = report_check(staging, damage_mode, "train", args.label_noise == 0.0)
    if code != 0:
        staging.unlink(missing_ok=True)
        print(f"not written: {out}")
        return code
    staging.replace(out)
    print(f"wrote {out}")
    print(f"sha256 {sha256_file(out)}")
    if args.edge_cases_out:
        edge_out = resolve_path(args.edge_cases_out)
        write_csv(generate_edge_cases(args.seed, damage_mode), edge_out)
        edge_code = report_check(edge_out, damage_mode, "edge", True)
        if edge_code != 0:
            edge_out.unlink(missing_ok=True)
            return edge_code
        print(f"wrote {edge_out} (testing only, never train on it)")
    return 0


def parse_args(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="python -m app.data.generate_dataset")
    parser.add_argument("--rows", type=int, default=CONFIG["default_rows"])
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--out", default=CONFIG["default_out"])
    parser.add_argument("--damage-mode", choices=["average", "total"], default=None)
    parser.add_argument("--label-noise", type=float, default=0.0)
    parser.add_argument("--merge", default=None)
    parser.add_argument("--check", default=None)
    parser.add_argument("--edge-cases-out", default=None)
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    try:
        damage_mode = resolve_damage_mode(args.damage_mode)
        if args.check:
            return report_check(resolve_path(args.check), damage_mode, "train", True)
        return run_generate(args, damage_mode)
    except FileNotFoundError as exc:
        print(f"error: file not found: {exc.filename}")
        return 1
    except ValueError as exc:
        print(f"error: {exc}")
        return 2


if __name__ == "__main__":
    sys.exit(main())
