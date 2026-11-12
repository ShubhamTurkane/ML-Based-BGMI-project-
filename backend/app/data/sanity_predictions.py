from app.config import get_settings
from app.core.features import build_features
from app.ml.model import CHEAT_TYPES, load_model


def player(kd: float, headshot: float, damage: int, win_rate: float = 0.05, top10_rate: float = 0.25) -> dict[str, float | int]:
    matches = 300
    return {
        "matches": matches,
        "kd_ratio": kd,
        "headshot_pct": headshot,
        "wins": round(matches * win_rate),
        "top10": round(matches * top10_rate),
        "damage": damage,
    }


CASES = [
    ("kd 3, headshot 12", player(3.0, 12.0, 350), "clean"),
    ("kd 3, headshot 24", player(3.0, 24.0, 400), "aimbot"),
    ("kd 16, headshot 18", player(16.0, 18.0, 800, 0.15, 0.45), "clean"),
    ("kd 16, headshot 28", player(16.0, 28.0, 800, 0.15, 0.45), "aimbot"),
    ("kd 45, headshot 12", player(45.0, 12.0, 900), "aimbot"),
    ("kd 2.5, headshot 19.5", player(2.5, 19.5, 450), "clean"),
    ("kd 2.5, headshot 21.5", player(2.5, 21.5, 450), "aimbot"),
    ("kd 8, headshot 15, top10 80%, wins 35%", player(8.0, 15.0, 650, 0.35, 0.80), "wallhack"),
]


def level(top_score: float, cheat_threshold: float, suspicious_threshold: float) -> str:
    if top_score >= cheat_threshold:
        return "cheat"
    if top_score >= suspicious_threshold:
        return "suspicious"
    return "clean"


def passed(expect: str, top_type: str, verdict: str) -> bool:
    if expect == "clean":
        return verdict == "clean"
    if expect == "aimbot":
        return verdict == "cheat" and top_type == "aimbot"
    return verdict != "clean" and top_type == expect


def main() -> int:
    settings = get_settings()
    model = load_model()
    print(f"model source: {model.source}")
    total = 0
    for name, stats, expect in CASES:
        features = build_features(stats, str(settings.damage_field_mode))
        scores = model.predict_proba(features.vector)
        top_type = max(CHEAT_TYPES, key=lambda item: scores[item])
        verdict = level(scores[top_type], float(settings.cheat_threshold), float(settings.suspicious_threshold))
        ok = passed(expect, top_type, verdict)
        total += int(ok)
        shown = ", ".join(f"{item} {scores[item]:.0f}" for item in CHEAT_TYPES)
        print(f"{'PASS' if ok else 'FAIL'}  {name:<42} {shown}  -> {verdict} ({top_type})")
    print(f"{total}/{len(CASES)} passed")
    return 0 if total == len(CASES) else 1


if __name__ == "__main__":
    raise SystemExit(main())