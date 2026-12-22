"""Community thresholds, applied before feature extraction or model loading."""
from collections.abc import Mapping

MIN_MATCHES = 20


def hard_rules(stats: Mapping, ratio_label: str = "F/D") -> dict[str, str]:
    matches = stats.get("matches")
    if matches is None or matches < MIN_MATCHES:
        return {}
    hits = {}
    accuracy = stats.get("accuracy_pct")
    headshots = stats.get("headshot_pct")
    ratio = stats.get("kd_ratio")
    peak = stats.get("most_finishes")
    if matches >= 25 and accuracy is not None and accuracy >= 30:
        hits["accuracy_pct"] = f"{accuracy:g}% accuracy over {matches} matches meets the 30% rule for 25+ matches."
    if matches > 50 and headshots is not None and headshots >= 40:
        hits["headshot_pct"] = f"Headshot rate of {headshots:g}% across {matches} matches meets the 40% rule for 51+ matches."
    if ratio_label == "F/D" and ratio is not None and ratio >= 35:
        hits["kd_ratio"] = f"F/D of {ratio:g} meets the threshold of 35."
    if peak is not None and peak >= 80:
        hits["most_finishes"] = f"The single-match record of {peak:g} finishes meets the threshold of 80."
    return hits
