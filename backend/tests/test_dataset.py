from __future__ import annotations

import hashlib
import re
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from app.data import generate_dataset as gd
from app.ml.train import TrainingDataError, prepare_frame, screening_metrics

LABELS = list(gd.LABELS)
OPTIONAL = list(gd.OPTIONAL)
EXPECTED_COLUMNS = ["player_id", "profile", "matches", "kd_ratio", "headshot_pct", "wins", "top10", "damage", "aimbot", "recoil_script", "wallhack"]
LEGIT_PROFILES = {"casual", "average", "skilled", "elite"}


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def run(args: list[str]) -> int:
    return gd.main(args)


def generate_file(path: Path, rows: int = 600, seed: int = 42, mode: str = "average", extra: list[str] | None = None) -> int:
    return run(["--rows", str(rows), "--seed", str(seed), "--damage-mode", mode, "--out", str(path)] + (extra or []))


@pytest.fixture(scope="module")
def train_csv(tmp_path_factory: pytest.TempPathFactory) -> Path:
    path = tmp_path_factory.mktemp("dataset") / "train.csv"
    assert generate_file(path, rows=3000) == 0
    return path


@pytest.fixture(scope="module")
def frame(train_csv: Path) -> pd.DataFrame:
    return pd.read_csv(train_csv)


@pytest.fixture(scope="module")
def raw_text(train_csv: Path) -> str:
    return train_csv.read_text(encoding="utf-8")


def none_mask(df: pd.DataFrame) -> pd.Series:
    return df[LABELS].sum(axis=1) == 0


def test_schema(frame: pd.DataFrame, raw_text: str) -> None:
    assert list(frame.columns) == EXPECTED_COLUMNS
    assert len(frame) == 3000
    assert frame["player_id"].is_unique
    assert frame["player_id"].str.match(r"^P\d{6}$").all()
    assert not frame.duplicated(subset=list(gd.REQUIRED)).any()
    assert "nan" not in raw_text.lower()
    assert "\r" not in raw_text


def test_core_columns_never_blank(frame: pd.DataFrame) -> None:
    assert frame[["matches", "kd_ratio", "headshot_pct"] + LABELS].notna().all().all()


def test_ranges(frame: pd.DataFrame) -> None:
    assert frame["matches"].between(20, 200000).all()
    assert frame["kd_ratio"].between(0, 100).all()
    assert frame["headshot_pct"].between(0, 100).all()
    assert frame["headshot_pct"].max() > 1.0
    assert frame["wins"].dropna().ge(0).all()
    assert (frame["wins"].dropna() <= frame.loc[frame["wins"].notna(), "matches"]).all()
    assert (frame["top10"].dropna() <= frame.loc[frame["top10"].notna(), "matches"]).all()
    assert frame["damage"].dropna().between(0, 5000).all()
    for name in LABELS:
        assert set(frame[name].unique()) <= {0, 1}


def test_decimals_and_integers(raw_text: str) -> None:
    rows = [line.split(",") for line in raw_text.strip().split("\n")[1:]]
    for row in rows:
        assert re.fullmatch(r"\d+", row[2])
        assert re.fullmatch(r"\d+\.\d{2}", row[3])
        assert re.fullmatch(r"\d+\.\d", row[4])
        for cell in row[5:8]:
            assert cell == "" or re.fullmatch(r"\d+", cell)
        for cell in row[8:]:
            assert cell in ("0", "1")


def test_consistency(frame: pd.DataFrame) -> None:
    both = frame.dropna(subset=["wins", "top10"])
    assert (both["wins"] <= both["top10"]).all()
    assert (frame["wins"].dropna() == frame["wins"].dropna().round()).all()


def test_blank_rates(frame: pd.DataFrame) -> None:
    for name in OPTIONAL:
        assert 0.04 <= frame[name].isna().mean() <= 0.10


def test_determinism(tmp_path: Path) -> None:
    first = tmp_path / "a.csv"
    second = tmp_path / "b.csv"
    other = tmp_path / "c.csv"
    assert generate_file(first) == 0
    assert generate_file(second) == 0
    assert generate_file(other, seed=7) == 0
    assert sha256(first) == sha256(second)
    assert sha256(first) != sha256(other)


def test_invariant_matches_at_least_20(frame: pd.DataFrame) -> None:
    assert (frame["matches"] >= 20).all()


def test_invariant_no_headshot_above_20_with_all_zero(frame: pd.DataFrame) -> None:
    assert not ((frame["headshot_pct"] > 20) & none_mask(frame)).any()


def test_invariant_no_kd_40_plus_with_all_zero(frame: pd.DataFrame) -> None:
    assert not ((frame["kd_ratio"] >= 40) & none_mask(frame)).any()


def test_invariant_legit_rows_within_limits(frame: pd.DataFrame) -> None:
    legit = frame[none_mask(frame)]
    assert len(legit) > 0
    assert (legit["headshot_pct"] <= 20.0).all()
    assert (legit["kd_ratio"] <= 20).all()


def test_invariant_undecided_zone_is_empty(frame: pd.DataFrame) -> None:
    zone = (frame["kd_ratio"] >= 20) & (frame["kd_ratio"] < 40) & (frame["headshot_pct"] <= 20.0)
    assert not zone.any()


def test_invariant_headshot_above_20_means_aimbot(frame: pd.DataFrame) -> None:
    assert (frame.loc[frame["headshot_pct"] > 20, "aimbot"] == 1).all()


def test_every_cheater_has_a_label_and_every_legit_has_none(frame: pd.DataFrame) -> None:
    is_legit_profile = frame["profile"].isin(LEGIT_PROFILES)
    assert (none_mask(frame) == is_legit_profile).all()


def test_rule_r2_low_kd_high_headshot_cheaters_exist(frame: pd.DataFrame) -> None:
    low_kd_cheat = (frame["kd_ratio"] < 5) & (frame["headshot_pct"] > 20) & (frame["aimbot"] == 1)
    assert low_kd_cheat.sum() >= 100
    high_kd_legit = (frame["kd_ratio"] >= 15) & (frame["headshot_pct"] <= 20) & none_mask(frame)
    assert high_kd_legit.sum() >= 10


def test_rule_r3_extreme_kd_is_cheater_at_low_headshot(frame: pd.DataFrame) -> None:
    extreme = frame[frame["kd_ratio"] >= 40]
    assert len(extreme) > 0
    assert (extreme[LABELS].sum(axis=1) >= 1).all()
    assert (extreme["headshot_pct"] <= 20).any()


def test_prevalence_bounds(frame: pd.DataFrame) -> None:
    for name in LABELS:
        assert abs(frame[name].mean() - gd.CONFIG["targets"][name]) <= gd.CONFIG["target_tolerance"]
        assert frame[name].sum() >= 2
        assert (frame[name] == 0).sum() >= 2


def test_archetype_shares(frame: pd.DataFrame) -> None:
    counts = frame["profile"].value_counts()
    for name, spec in gd.CONFIG["archetypes"].items():
        assert abs(counts[name] - spec["share"] * 3000) <= 1


def test_legit_headshot_bands(frame: pd.DataFrame) -> None:
    legit = frame[none_mask(frame)]["headshot_pct"]
    low = (legit <= 13.0).mean()
    mid = ((legit >= 14.0) & (legit <= 18.0)).mean()
    high = ((legit >= 19.0) & (legit <= 20.0)).mean()
    assert 0.66 <= low <= 0.78
    assert 0.20 <= mid <= 0.30
    assert 0.01 <= high <= 0.06
    assert low + mid + high == pytest.approx(1.0)


def test_damage_total_mode(tmp_path: Path) -> None:
    path = tmp_path / "total.csv"
    assert generate_file(path, mode="total") == 0
    df = pd.read_csv(path)
    present = df.dropna(subset=["damage"])
    assert (present["damage"] <= present["matches"] * 5000).all()
    assert (present["damage"] / present["matches"]).between(0, 5000).all()
    assert (present["damage"] > 5000).any()


def test_check_accepts_clean_file(train_csv: Path) -> None:
    assert run(["--damage-mode", "average", "--check", str(train_csv)]) == 0


def mutate(df: pd.DataFrame, kind: str) -> pd.DataFrame:
    df = df.copy()
    legit = df.index[none_mask(df)][0]
    cheat = df.index[df["profile"] == "aimbot_only"][0]
    both = df.index[df["wins"].notna() & df["top10"].notna()][0]
    if kind == "wins_above_top10":
        df.loc[both, "top10"] = 5
        df.loc[both, "wins"] = 6
        df.loc[both, "matches"] = 500
    elif kind == "top10_above_matches":
        df.loc[both, "top10"] = df.loc[both, "matches"] + 1
    elif kind == "matches_below_20":
        df.loc[legit, "matches"] = 19
    elif kind == "headshot_above_20_all_zero":
        df.loc[legit, "headshot_pct"] = 20.1
    elif kind == "kd_40_all_zero":
        df.loc[legit, "kd_ratio"] = 40.0
    elif kind == "kd_above_20_all_zero":
        df.loc[legit, "kd_ratio"] = 25.0
    elif kind == "undecided_zone":
        df.loc[cheat, "headshot_pct"] = 15.0
        df.loc[cheat, "kd_ratio"] = 30.0
    elif kind == "headshot_above_20_no_aimbot":
        df.loc[cheat, "aimbot"] = 0
        df.loc[cheat, "wallhack"] = 1
    elif kind == "label_not_binary":
        df.loc[legit, "aimbot"] = 2
    elif kind == "kd_out_of_range":
        df.loc[legit, "kd_ratio"] = 101.0
    elif kind == "headshot_as_fraction":
        df["headshot_pct"] = (df["headshot_pct"] / 100).round(3)
    elif kind == "duplicate_row":
        df.loc[legit + 1] = df.loc[legit].copy()
        df.loc[legit + 1, "player_id"] = "P999999"
    elif kind == "duplicate_player_id":
        df.loc[legit + 1, "player_id"] = df.loc[legit, "player_id"]
    return df


CORRUPTIONS = [
    ("wins_above_top10", "wins greater than top10"),
    ("top10_above_matches", "top10: not an integer"),
    ("matches_below_20", "R4"),
    ("headshot_above_20_all_zero", "R1: headshot_pct above 20 with all labels 0"),
    ("kd_40_all_zero", "R3"),
    ("kd_above_20_all_zero", "kd_ratio above 20"),
    ("undecided_zone", "R5"),
    ("headshot_above_20_no_aimbot", "without aimbot=1"),
    ("label_not_binary", "aimbot: not 0 or 1"),
    ("kd_out_of_range", "kd_ratio: outside 0..100"),
    ("duplicate_row", "duplicate rows"),
    ("duplicate_player_id", "player_id"),
]


@pytest.mark.parametrize("kind,message", CORRUPTIONS)
def test_check_rejects_corrupted_csv(kind: str, message: str, frame: pd.DataFrame, tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    bad = tmp_path / "bad.csv"
    gd.write_csv(mutate(frame, kind), bad)
    assert run(["--damage-mode", "average", "--check", str(bad)]) == 2
    assert message in capsys.readouterr().out


def test_check_rejects_missing_and_duplicate_columns(frame: pd.DataFrame, tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    missing = tmp_path / "missing.csv"
    frame.drop(columns=["damage"]).to_csv(missing, index=False)
    assert run(["--check", str(missing), "--damage-mode", "average"]) == 2
    assert "missing columns" in capsys.readouterr().out
    dup = tmp_path / "dup.csv"
    text = (tmp_path / "x.csv")
    gd.write_csv(frame, text)
    lines = text.read_text(encoding="utf-8").split("\n")
    lines[0] = lines[0].replace("wallhack", "aimbot")
    dup.write_text("\n".join(lines), encoding="utf-8")
    assert run(["--check", str(dup), "--damage-mode", "average"]) == 2
    assert "duplicate columns" in capsys.readouterr().out


def test_check_rejects_text_nan_and_non_numeric(frame: pd.DataFrame, tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    path = tmp_path / "nan.csv"
    gd.write_csv(frame, path)
    lines = path.read_text(encoding="utf-8").split("\n")
    cells = lines[1].split(",")
    cells[5] = "NaN"
    lines[1] = ",".join(cells)
    path.write_text("\n".join(lines), encoding="utf-8")
    assert run(["--check", str(path), "--damage-mode", "average"]) == 2
    assert "wins: non-numeric" in capsys.readouterr().out


def test_check_rejects_too_few_rows_and_single_class(frame: pd.DataFrame, tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    small = tmp_path / "small.csv"
    gd.write_csv(frame.head(50), small)
    assert run(["--check", str(small), "--damage-mode", "average"]) == 2
    assert "fewer than 100 rows" in capsys.readouterr().out
    one_class = tmp_path / "one.csv"
    legit_only = frame[none_mask(frame)].head(200)
    gd.write_csv(legit_only, one_class)
    assert run(["--check", str(one_class), "--damage-mode", "average"]) == 2
    assert "at least 2 examples" in capsys.readouterr().out


def test_generate_refuses_to_write_when_validation_fails(tmp_path: Path) -> None:
    out = tmp_path / "tiny.csv"
    assert generate_file(out, rows=50) == 2
    assert not out.exists()
    assert not (tmp_path / "tiny.csv.tmp").exists()


def test_edge_cases_file(tmp_path: Path) -> None:
    out = tmp_path / "train.csv"
    edge = tmp_path / "edge_cases.csv"
    assert generate_file(out, extra=["--edge-cases-out", str(edge)]) == 0
    df = pd.read_csv(edge)
    assert list(df.columns) == EXPECTED_COLUMNS
    assert len(df) == 100
    assert df["matches"].between(1, 19).all()
    assert (df[LABELS].sum(axis=1) == 0).all()
    assert (df["profile"] == "insufficient_data").all()
    assert df["player_id"].is_unique
    assert not set(df["player_id"]) & set(pd.read_csv(out)["player_id"])
    assert run(["--check", str(edge), "--damage-mode", "average"]) == 2


def test_edge_cases_deterministic_and_independent_of_train(tmp_path: Path) -> None:
    plain = tmp_path / "plain.csv"
    with_edge = tmp_path / "with_edge.csv"
    assert generate_file(plain) == 0
    assert generate_file(with_edge, extra=["--edge-cases-out", str(tmp_path / "e1.csv")]) == 0
    assert generate_file(tmp_path / "again.csv", extra=["--edge-cases-out", str(tmp_path / "e2.csv")]) == 0
    assert sha256(plain) == sha256(with_edge)
    assert sha256(tmp_path / "e1.csv") == sha256(tmp_path / "e2.csv")


def test_merge_keeps_only_valid_real_rows(frame: pd.DataFrame, tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    columns = list(gd.REQUIRED)
    good = {"matches": 300, "kd_ratio": 2.5, "headshot_pct": 9.5, "wins": 12, "top10": 80, "damage": 410, "aimbot": 0, "recoil_script": 0, "wallhack": 0}
    cheater = {"matches": 150, "kd_ratio": 3.0, "headshot_pct": 33.5, "wins": 5, "top10": 40, "damage": 520, "aimbot": 1, "recoil_script": 0, "wallhack": 0}
    blank_optional = {"matches": 90, "kd_ratio": 1.1, "headshot_pct": 4.0, "wins": None, "top10": None, "damage": None, "aimbot": 0, "recoil_script": 0, "wallhack": 0}
    counterexamples = [
        {**good, "headshot_pct": 25.0},
        {**good, "kd_ratio": 45.0},
        {**good, "kd_ratio": 30.0},
    ]
    bad_rows = [
        {**good, "matches": 12},
        {**good, "wins": 100, "top10": 50},
        {**good, "aimbot": 3},
        {**good, "kd_ratio": 2.555},
    ]
    real = pd.DataFrame([good, cheater, blank_optional, good] + counterexamples + bad_rows, columns=columns)
    real_path = tmp_path / "real.csv"
    real.to_csv(real_path, index=False)
    out = tmp_path / "merged.csv"
    assert generate_file(out, extra=["--merge", str(real_path)]) == 0
    printed = capsys.readouterr().out
    assert "dropped 5 of 11 real rows, kept 6" in printed
    merged = pd.read_csv(out)
    real_rows = merged[merged["profile"] == "real"]
    assert len(real_rows) == 6
    assert (real_rows.loc[real_rows.headshot_pct == 25.0, "aimbot"].tolist() == [0])
    assert real_rows["player_id"].str.startswith("R").all()
    assert len(merged) == 606
    assert run(["--check", str(out), "--damage-mode", "average"]) == 0


def test_label_noise_flips_labels_but_keeps_binary(tmp_path: Path) -> None:
    out = tmp_path / "noisy.csv"
    assert generate_file(out, extra=["--label-noise", "0.1"]) == 0
    df = pd.read_csv(out)
    for name in LABELS:
        assert set(df[name].unique()) <= {0, 1}
    assert (none_mask(df) != df["profile"].isin(LEGIT_PROFILES)).any()


def test_merge_prevents_leakage_and_keeps_reviewed_label(frame, tmp_path):
    path = tmp_path / "reviewed.csv"
    reviewed = frame.head(1).copy()
    reviewed["aimbot"] = 1 - reviewed["aimbot"]
    reviewed.to_csv(path, index=False)
    result = gd.merge_real(frame, path, "average")
    assert len(result) == len(frame)
    assert result.iloc[-1]["profile"] == "real"
    assert result.iloc[-1]["aimbot"] == reviewed.iloc[0]["aimbot"]
    pd.concat([reviewed, frame.head(1)]).drop(columns="player_id").to_csv(path, index=False)
    with pytest.raises(ValueError, match="Conflicting"):
        gd.merge_real(frame, path, "average")
    repeated = frame.head(2).copy()
    repeated["player_id"] = "same_player"
    repeated.to_csv(path, index=False)
    with pytest.raises(ValueError, match="player_id"):
        gd.merge_real(frame, path, "average")
    with pytest.raises(TrainingDataError, match="player_id"):
        prepare_frame(repeated, "average")


def test_trainer_filters_small_samples_and_blocks_duplicate_stats(frame, monkeypatch):
    monkeypatch.setattr("app.ml.train.get_settings", lambda: type("Settings", (), {"min_matches_for_confidence": 20})())
    rows = frame.head(2).copy()
    rows.loc[0, "matches"] = 19
    data, dropped, _ = prepare_frame(rows, "average")
    assert dropped == 1 and len(data) == 1
    duplicate = frame.iloc[[0, 0]].reset_index(drop=True).drop(columns="player_id")
    with pytest.raises(TrainingDataError, match="Duplicate stats"):
        prepare_frame(duplicate, "average")


def test_reviewed_fractional_damage_survives_merge_and_csv(frame, tmp_path):
    path = tmp_path / "reviewed.csv"
    frame.head(1).assign(damage=1331.8).to_csv(path, index=False)
    candidate = gd.merge_real(frame, path, "average")
    gd.write_csv(candidate, path)
    errors, _, checked = gd.check_file(path, "average")
    assert not errors
    assert checked[checked["profile"] == "real"]["damage"].tolist() == [1331.8]


def test_fractional_counts_are_never_rounded_into_training_data(frame):
    row = frame.head(1).assign(wins=1.5, top10=2.8)
    data, dropped, cleared = prepare_frame(row, "average")
    assert dropped == 0 and cleared == 2
    assert data[["wins", "top10"]].isna().all().all()


def test_holdout_counts_false_alerts_per_player_at_served_thresholds(monkeypatch):
    from app.config import Settings

    settings = Settings(cheat_threshold=70, suspicious_threshold=45)
    monkeypatch.setattr("app.ml.train.get_settings", lambda: settings)
    truth = np.array([[0, 0, 0], [0, 0, 0], [0, 0, 0], [1, 0, 1]])
    scores = np.array([[0.695, 0.9, 0.1], [0.445, 0, 0], [0.444, 0, 0], [0.695, 0, 0]])
    metrics = screening_metrics(truth, scores)
    assert metrics["cheat"]["false_positives"] == 1
    assert metrics["cheat"]["precision"] == 0.5
    assert metrics["cheat"]["false_negatives"] == 0
    assert metrics["cheat"]["recall"] == 1
    assert metrics["suspicious_or_higher"]["false_positive_rate"] == pytest.approx(2 / 3)


def test_label_noise_out_of_range_is_rejected(tmp_path: Path) -> None:
    assert generate_file(tmp_path / "x.csv", extra=["--label-noise", "0.9"]) == 2


def test_default_damage_mode_comes_from_settings(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    class Settings:
        damage_field_mode = "total"

    monkeypatch.setattr(gd, "get_settings", lambda: Settings())
    out = tmp_path / "from_settings.csv"
    assert run(["--rows", "600", "--out", str(out)]) == 0
    df = pd.read_csv(out).dropna(subset=["damage"])
    assert (df["damage"] > 5000).any()
    monkeypatch.setattr(gd, "get_settings", lambda: type("S", (), {"damage_field_mode": "average"})())
    out2 = tmp_path / "avg.csv"
    assert run(["--rows", "600", "--out", str(out2)]) == 0
    assert pd.read_csv(out2)["damage"].dropna().max() <= 5000


def test_build_features_dry_run_has_no_failures(frame: pd.DataFrame) -> None:
    build_features, _, reason = gd.load_feature_functions()
    if build_features is None:
        pytest.skip(reason)
    status, failures, detail = gd.dry_run(frame)
    assert (status, failures) == ("ok", 0), detail
