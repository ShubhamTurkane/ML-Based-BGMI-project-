"""Simulate overlapping Classic profiles. Labels describe scenarios, never verified bans."""
import argparse
import math
from pathlib import Path

import numpy as np
import pandas as pd

from app.config import get_settings
from app.core.rules import MIN_MATCHES, hard_rules

BACKEND_DIR = Path(__file__).resolve().parents[2]
DEFAULT_OUT = "app/data/processed/train.csv"
CORE = ("matches", "kd_ratio", "headshot_pct")
OPTIONAL = ("wins", "top10", "damage")
LABELS = ("aimbot", "recoil_script", "wallhack")
COLUMNS = ("player_id", "profile") + CORE + OPTIONAL + LABELS
CONTEXT = ("accuracy_pct", "avg_assists", "most_finishes", "game_mode", "ar_play")
SKILLED = ("rusher", "creator", "expert")
# Relative share, F/D, headshots, accuracy, typical match count, sustained AR share
STYLES = {
    "casual":  (12, 1.8, 13, 13, 70, .35),
    "classic": (27, 4.0, 18, 15, 130, .50),
    "rusher":  (20, 6.8, 17.5, 12.5, 190, .75),
    "sniper":  (16, 4.5, 23.5, 23, 110, .05),
    "creator": (19, 8.4, 19, 20, 300, .55),
    "expert":  (6, 13, 24, 22, 240, .60),
}
# Draw the scenario BEFORE the observed stats. No cutoff creates a cheat label.
SCENARIOS = [(0, 0, 0), (1, 0, 0), (0, 1, 0), (0, 0, 1), (1, 1, 0),
             (1, 0, 1), (0, 1, 1), (1, 1, 1)]
SHARES = [.60, .10, .09, .09, .04, .035, .035, .01]


def draw_player(rng, damage_mode):
    weights = np.array([v[0] for v in STYLES.values()])
    style = rng.choice(list(STYLES), p=weights / weights.sum())
    _, base_fd, base_hs, base_acc, volume, ar_share = STYLES[style]
    mode = rng.choice(["Squad", "Duo", "Solo"], p=[.7, .2, .1])
    ar = rng.random() < ar_share
    aim, recoil, wall = SCENARIOS[rng.choice(len(SCENARIOS), p=SHARES)]
    skill, pace, precision, teamwork = rng.normal(size=4)
    matches = max(MIN_MATCHES, round(volume * math.exp(.77 * rng.normal() + .14 * skill)))
    noise = math.sqrt(1 + 28 / matches)
    strength = rng.uniform(.35, 1.45)
    boost = strength * (aim * 2.7 + recoil * 3.2 + wall * 4.6)
    fd = base_fd * math.exp(.19 * skill + .15 * pace * noise) + boost
    if style == "expert" and rng.random() < .12:
        fd *= 1.7
    finishes = round(fd * matches)
    fd = round(finishes / matches, 2)
    hs = (base_hs + 1.4 * skill + 2.1 * precision - .5 * pace
          + strength * (aim * 10 + recoil * 1.1) + rng.normal(0, 2.1 * noise))
    acc = (base_acc + skill + 1.6 * precision - .8 * pace
           + strength * (recoil * 8 + aim * 1.5) + rng.normal(0, 1.8 * noise))
    peak = min(finishes, math.ceil(fd + math.sqrt(fd * math.log(matches)) * rng.uniform(1.2, 3.4)))
    placement = .035 * fd + .04 * skill + .055 * teamwork - .035 * pace + .12 * wall * strength
    top10 = rng.binomial(matches, np.clip(.31 + placement + .13 * (style == "sniper"), .04, .98))
    wins = rng.binomial(top10, np.clip(.10 + .65 * placement + wall * .23 * strength, .02, .97))
    support = (.5 + .20 * fd) * math.exp(.35 * teamwork - .12 * pace)
    if rng.random() < .045 + .25 * wall + .13 * aim:
        support *= .09
    assists = {"Solo": 0, "Duo": .6, "Squad": 1}[mode] * support
    damage = (145 * fd + 95 * assists + 110 + 85 * (style == "sniper")) * math.exp(.16 * rng.normal())
    row = dict(profile=style, matches=matches, kd_ratio=fd, headshot_pct=round(max(0, hs), 2),
               accuracy_pct=round(max(0, acc), 2), avg_assists=round(assists, 2),
               most_finishes=peak, game_mode=mode, ar_play=int(ar), wins=wins, top10=top10,
               damage=round(damage * (matches if damage_mode == "total" else 1), 1),
               aimbot=aim, recoil_script=recoil, wallhack=wall)
    if hard_rules(row) or damage > 5000:
        return None
    # Missing tiles are independent of the scenario and always masked AFTER filtering.
    for key in OPTIONAL + ("avg_assists",):
        if rng.random() < .07:
            row[key] = None
    return row


def generate(rows=3000, seed=42, damage_mode="average"):
    rng = np.random.default_rng(seed)
    players = []
    while len(players) < rows:
        row = draw_player(rng, damage_mode)
        if row is not None:
            players.append(dict(player_id=f"S{len(players)+1:06}", **row))
    frame = pd.DataFrame(players)
    for key in ("wins", "top10"):
        frame[key] = frame[key].astype("Int64")
    return frame[list(COLUMNS + CONTEXT)]


def generate_edge_cases():
    rows = []

    def add(matches, **overrides):
        row = dict(matches=matches, kd_ratio=4, headshot_pct=18, accuracy_pct=15,
                   most_finishes=14, avg_assists=1.4, game_mode="Squad", ar_play=0)
        row.update(overrides)
        hits = hard_rules(row)
        expected = "insufficient" if matches < MIN_MATCHES else "rule" if hits else "model"
        rows.append(dict(player_id=f"E{len(rows)+1:03}", **row, ratio_label="F/D",
                         expected=expected, rule_keys="|".join(hits)))

    for count in range(21):
        add(count)
        add(count, kd_ratio=35, accuracy_pct=30, headshot_pct=40, most_finishes=80)
    for field, limit, minimum, delta in (
        ("accuracy_pct", 30, 25, .01), ("headshot_pct", 40, 51, .01),
        ("kd_ratio", 35, 20, .01), ("most_finishes", 80, 20, 1),
    ):
        for count in (minimum - 1, minimum, minimum + 1):
            for val in (limit - delta, limit, limit + delta):
                add(count, **{field: val})
    for field, thresholds in (("headshot_pct", [15, 20, 25]), ("accuracy_pct", [25]),
                              ("kd_ratio", [2, 3, 5, 7, 10, 12])):
        for threshold in thresholds:
            for delta in (-.01, 0, .01):
                add(100, **{field: threshold + delta})
    add(51, kd_ratio=35, accuracy_pct=30, headshot_pct=40, most_finishes=80)
    return pd.DataFrame(rows)


def resolve_path(value):
    path = Path(value)
    return path if path.is_absolute() else BACKEND_DIR / path


def context_path(path):
    return path.with_name(path.stem + "_context.csv")


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument("--rows", type=int, default=3000)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--out", default=DEFAULT_OUT)
    parser.add_argument("--edge-cases-out")
    parser.add_argument("--damage-mode", choices=["average", "total"])
    parser.add_argument("--check")
    args = parser.parse_args(argv)
    from app.ml.train import TrainingDataError, build_matrix, load_frame, prepare_frame, validate_dataset

    mode = args.damage_mode or get_settings().damage_field_mode
    path = resolve_path(args.check or args.out)
    edge = resolve_path(args.edge_cases_out) if args.edge_cases_out else path.with_name("edge_cases.csv")
    template = path.with_name("real_test.csv")
    context = context_path(path)
    if len({p.resolve() for p in (path, context, edge, template)}) != 4:
        parser.error("Use separate files for training, context, edge cases and real profiles.")
    try:
        frame = load_frame(path) if args.check else generate(args.rows, args.seed, mode)
        data, dropped, cleared = prepare_frame(frame, mode)
        x, y, skipped = build_matrix(data, mode)
        if dropped or cleared or skipped:
            raise TrainingDataError("Invalid stats detected. Check the source data.")
        validate_dataset(x, y)
    except (OSError, TrainingDataError, ValueError) as exc:
        print(f"Invalid training data: {exc}")
        return 2
    print(f"Validated {len(frame)} synthetic rows in {mode} damage mode")
    if not args.check:
        path.parent.mkdir(parents=True, exist_ok=True)
        edge.parent.mkdir(parents=True, exist_ok=True)
        frame[list(COLUMNS)].to_csv(path, index=False)
        frame[["player_id", *CONTEXT]].assign(damage_mode=mode).to_csv(context, index=False)
        generate_edge_cases().to_csv(edge, index=False)
        if not template.exists():
            pd.DataFrame(columns=[*COLUMNS, *CONTEXT, "ratio_label", "notes"]).to_csv(template, index=False, mode="x")
        print(f"Training files: {path}, {context}\nTest-only files: {edge}, {template}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
