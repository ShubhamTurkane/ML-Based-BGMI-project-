import re
from unittest.mock import Mock

import pytest

from app.config import get_settings
from app.services import analysis_service as service
from app.services import verdict_messages as messages


@pytest.mark.parametrize("case", ["clean", "standout", "cheat", "insufficient"])
def test_rotation_is_varied_and_has_no_duplicate_words(case, monkeypatch):
    monkeypatch.setattr(messages, "_remaining", {})
    monkeypatch.setattr(messages, "_last", {})
    lines = [messages.verdict_message(case, "28% headshots") for _ in range(40)]
    assert len(set(lines[:10])) == 10
    assert all(a != b for a, b in zip(lines, lines[1:]))
    for line in lines:
        words = re.findall(r"[a-z]+(?:'[a-z]+)?", line.lower())
        assert len(words) == len(set(words)), line
        if case == "standout":
            assert "28% headshots" in line
        if case == "cheat":
            assert all(word in words for word in ["cheating", "why", "please", "stop"])
    messages._remaining[case] = [messages.MESSAGES[case][0]]
    previous = messages.MESSAGES[case][0].format(stat="28% headshots")
    assert messages.verdict_message(case, "28% headshots", previous) != previous


@pytest.mark.parametrize("matches,field,value,hit", [
    (24, "accuracy_pct", 30, False), (25, "accuracy_pct", 30, True),
    (25, "accuracy_pct", 29.99, False), (26, "accuracy_pct", 30.01, True),
    (50, "headshot_pct", 40, False), (51, "headshot_pct", 40, True),
    (51, "headshot_pct", 39.99, False), (52, "headshot_pct", 40.01, True),
    (20, "kd_ratio", 34.99, False), (20, "kd_ratio", 35, True),
    (20, "most_finishes", 79, False), (20, "most_finishes", 80, True),
    (51, "headshot_pct", 20.01, False),
])
def test_exact_cutoffs_bypass_model_only_when_met(matches, field, value, hit, monkeypatch):
    row = dict(matches=matches, kd_ratio=4, headshot_pct=18, wins=2, top10=7, damage=540,
               accuracy_pct=14, avg_assists=1.4, most_finishes=15)
    row[field] = value
    loader = Mock()
    loader.return_value.predict_proba.return_value = {"aimbot": 44, "wallhack": 55, "recoil_script": 9}
    monkeypatch.setattr(service, "load_model", loader)
    monkeypatch.setattr(service, "explain", lambda *_: [{"text": "model reason"}])
    result = service._score(row, "Squad", "F/D", get_settings())
    assert loader.call_count == int(not hit)
    if hit:
        assert result["probabilities"] is result["verdict"]["confidence"] is None
        assert result["verdict"]["level"] == "cheat" and result["reasons"][0]["key"] == field
    else:
        assert result["model_source"] == "trained" and result["verdict"]["level"] == "clean"


def test_ml_alone_decides_below_the_hard_rules(monkeypatch):
    model = Mock()
    model.predict_proba.return_value = {"aimbot": 20, "wallhack": 70, "recoil_script": 2}
    monkeypatch.setattr(service, "load_model", lambda: model)
    monkeypatch.setattr("app.ml.explain.find_spec", lambda _: None)
    stats = dict(matches=100, kd_ratio=36, headshot_pct=19, wins=12, top10=52, damage=1100,
                 accuracy_pct=17, avg_assists=0, most_finishes=24)
    result = service._score(stats, "Solo", "K/D", get_settings())
    assert result["model_source"] == "trained"
    assert result["verdict"]["label"] == "WALLHACK"
    assert result["verdict"]["level"] == "cheat"
    assert result["reasons"][0]["key"] == "model"
