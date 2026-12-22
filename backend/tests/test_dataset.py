import numpy as np
import pandas as pd
import pytest

from app.core.features import FEATURE_NAMES
from app.core.rules import hard_rules
from app.data import generate_dataset as gen
from app.ml import train


@pytest.fixture(scope="module")
def frame():
    return gen.generate()


def test_exact_schema_seed_and_context(tmp_path, frame):
    path = tmp_path / "train.csv"
    assert gen.main(["--out", str(path)]) == 0
    assert tuple(pd.read_csv(path).columns) == (
        "player_id", "profile", "matches", "kd_ratio", "headshot_pct", "wins", "top10",
        "damage", "aimbot", "recoil_script", "wallhack")
    assert len(frame) == 3000 and frame.player_id.is_unique
    loaded = train.load_frame(path).drop(columns="damage_mode")
    pd.testing.assert_frame_equal(loaded, frame, check_dtype=False)
    for filename in ("train.csv", "train_context.csv", "edge_cases.csv"):
        assert (tmp_path / filename).read_bytes() == (gen.resolve_path(gen.DEFAULT_OUT).parent / filename).read_bytes()
    assert gen.main(["--check", str(path)]) == 0


def test_no_hard_rules_plausible_counts_and_independent_overlap(frame):
    assert frame.matches.ge(20).all()
    assert not any(hard_rules(row) for row in frame.to_dict("records"))
    assert not ((frame.wins > frame.top10) | (frame.top10 > frame.matches) | (frame.wins > frame.matches)).any()
    assert frame.most_finishes.ge(frame.kd_ratio).all()
    assert frame.damage.between(0, 5000).sum() == frame.damage.count()
    assert frame.kd_ratio.corr(frame.damage) > .6
    for name in gen.OPTIONAL + ("avg_assists",):
        assert .035 < frame[name].isna().mean() < .11
    labels = frame[list(gen.LABELS)]
    assert labels.isin([0, 1]).all().all() and labels.sum(axis=1).max() == 3
    assert labels.mean().between(.1, .3).all()
    clean = labels.sum(axis=1) == 0
    standouts = (frame.headshot_pct >= 25) | (frame.accuracy_pct >= 25) | (frame.kd_ratio >= 10)
    assert (standouts & clean & frame.profile.isin(gen.SKILLED)).sum() >= 150
    for group in (clean, ~clean):
        assert set(frame[group].profile) == set(gen.STYLES)
        assert (group & frame.headshot_pct.between(25, 29.99)).sum() > 30
        assert (group & frame.kd_ratio.between(10, 20)).sum() > 30
    assert (clean & frame.headshot_pct.gt(20)).any()
    assert (clean & frame.kd_ratio.gt(20)).any()


@pytest.mark.parametrize("mode", ["average", "total"])
def test_feature_dry_run_no_label_or_profile_leakage(frame, mode):
    raw = frame.copy()
    if mode == "total":
        raw.damage *= raw.matches
    data, dropped, cleared = train.prepare_frame(raw, mode)
    x, y, skipped = train.build_matrix(data, mode)
    assert skipped == dropped == cleared == 0
    assert x.shape == (3000, len(FEATURE_NAMES)) and np.isfinite(x).all()
    assert np.array_equal(y, frame[list(gen.LABELS)].values)
    changed = data.copy()
    changed["skilled"] = ~changed.skilled
    changed[list(gen.LABELS)] = 1 - changed[list(gen.LABELS)]
    assert np.array_equal(x, train.build_matrix(changed, mode)[0])


@pytest.mark.parametrize("key,value", [
    ("kd_ratio", 35), ("accuracy_pct", 100), ("most_finishes", 80),
    ("aimbot", 2), ("wallhack", np.nan), ("ar_play", 3),
    ("damage", "unreadable"), ("avg_assists", np.inf),
    ("most_finishes", 4.5), ("avg_assists", -1), ("game_mode", "Invalid"),
])
def test_trainer_rejects_contamination(frame, key, value):
    raw = frame.head(20).copy()
    raw[key] = value
    with pytest.raises(train.TrainingDataError):
        train.prepare_frame(raw, "average")


def test_trainer_rejects_duplicates_and_clears_bad_counts(frame):
    bad = frame.head(30).copy().astype({"wins": "float64", "matches": "float64"})
    bad.loc[0, "matches"] = 19
    bad.loc[1, "matches"] = 24.2
    bad.loc[2, "wins"] = .5
    data, dropped, cleared = train.prepare_frame(bad, "average")
    assert len(data) == 28 and dropped == 2 and cleared == 1
    for extra in (frame.head(1), frame.head(1).assign(player_id="S100010")):
        with pytest.raises(train.TrainingDataError):
            train.prepare_frame(pd.concat([frame.head(30), extra], ignore_index=True), "average")


def test_held_out_files_never_loaded_or_overwritten(tmp_path):
    args = ["--out", str(tmp_path / "train.csv"), "--rows", "300"]
    assert gen.main(args) == 0
    template = tmp_path / "real_test.csv"
    assert pd.read_csv(template).empty
    template.write_text("private example")
    assert gen.main(args) == 0 and template.read_text() == "private example"
    for name in ("real_test.csv", "edge_cases.csv"):
        with pytest.raises(train.TrainingDataError, match="never"):
            train.load_frame(tmp_path / name)
    context = tmp_path / "train_context.csv"
    ctx = pd.read_csv(context)
    ctx.iloc[1:].to_csv(context, index=False)
    with pytest.raises(train.TrainingDataError, match="IDs"):
        train.load_frame(tmp_path / "train.csv")
    ctx.assign(player_id="S000001").to_csv(context, index=False)
    with pytest.raises(train.TrainingDataError, match="unique"):
        train.load_frame(tmp_path / "train.csv")


def test_corrupt_header_and_single_class_are_rejected(tmp_path):
    path = tmp_path / "train.csv"
    path.write_text("player_id,profile,profile\n1,a,a\n")
    with pytest.raises(train.TrainingDataError):
        train.load_frame(path)
    with pytest.raises(train.TrainingDataError):
        train.validate_dataset(np.zeros((300, 9)), np.zeros((300, 3)))


def test_served_rounding_and_fpr_are_per_player(monkeypatch):
    monkeypatch.setattr(train.get_settings(), "cheat_threshold", 70)
    truth = np.array([[0,0,0], [0,0,0], [0,0,0], [1,1,0]])
    scores = np.array([[.695,.80,0], [.694,0,0], [0,0,.72], [.9,.9,0]])
    results = train.screening_metrics(truth, scores, np.array([True, True, False, True]))
    assert results["skilled_clean"] == {"players": 2, "false_positives": 1, "false_positive_rate": .5}
    assert results["all_clean"]["false_positives"] == 2
    assert results["cheat"]["precision"] == pytest.approx(1/3)
    assert train.evaluate(truth, scores)["aimbot"]["precision"] == .5
