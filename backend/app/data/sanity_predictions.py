"""Replay the separate boundary fixtures through the live decision function."""
import csv
from pathlib import Path

from app.config import get_settings
from app.services.analysis_service import _score


def main():
    path = Path(__file__).parent / "processed" / "edge_cases.csv"
    sources = {"model": "trained", "rule": "rule", "insufficient": "none"}
    count = 0
    with path.open(encoding="utf8", newline="") as stream:
        for row in csv.DictReader(stream):
            stats = {key: float(row[key]) for key in ("kd_ratio", "headshot_pct", "accuracy_pct", "avg_assists")}
            stats.update(matches=int(row["matches"]), most_finishes=int(row["most_finishes"]),
                         ar_play=bool(int(row["ar_play"])))
            # These boundary fixtures vary only rule inputs. Keep the remaining
            # required model inputs fixed across cases.
            stats.update(wins=0, top10=0, damage=700)
            result = _score(stats, row["game_mode"], row["ratio_label"], get_settings())
            expected = row["expected"]
            if result["model_source"] != sources[expected] or not result["reasons"]:
                raise ValueError(f"Wrong decision path for {row['player_id']}")
            if expected == "rule" and [r["key"] for r in result["reasons"]] != row["rule_keys"].split("|"):
                raise ValueError(f"Wrong rules for {row['player_id']}")
            if expected != "model" and result["probabilities"] is not None:
                raise ValueError(f"Unexpected model scores for {row['player_id']}")
            count += 1
    print(f"Checked {count} boundary cases.")


if __name__ == "__main__":
    main()
