from typing import Any

import pytest

from app.core.ocr import Token
from app.core.parser import ParsedStats, parse_stats
from app.core.validators import ensure_sufficient
from app.schemas.analysis import AppError

DEFAULT_CONFIDENCE = 0.9
CHAR_WIDTH = 12.0
TOKEN_HEIGHT = 24.0
ROW_GAP = 60.0
LABEL_X = 100.0
VALUE_X = 360.0
HISTORY_Y = 700.0
TILE_COLUMNS = 3
TILE_STEP_X = 220.0
TILE_STEP_Y = 140.0
TILE_LABEL_WIDTH = 140.0
TILE_VALUE_WIDTH = 80.0
TILE_VALUE_OFFSET_X = 30.0
TILE_VALUE_OFFSET_Y = 40.0

EXAMPLE_PAIRS: list[tuple[str, str]] = [
    ("Matches", "284"),
    ("K/D Ratio", "12.6"),
    ("Headshot %", "78.4%"),
    ("Wins", "112"),
    ("Top 10", "215"),
    ("Damage", "2573"),
]

KD_HISTORY: list[float] = [2.5, 3.1, 3.4, 3.3, 4.0, 5.2, 12.6]
STAT_NAMES = ("matches", "kd_ratio", "headshot_pct", "wins", "top10", "damage")


def make_token(
    text: str,
    x: float,
    y: float,
    width: float | None = None,
    confidence: float = DEFAULT_CONFIDENCE,
) -> Token:
    span = width if width is not None else max(len(text), 1) * CHAR_WIDTH
    return Token(
        text=text,
        confidence=confidence,
        x1=x,
        y1=y,
        x2=x + span,
        y2=y + TOKEN_HEIGHT,
    )


def inline_tokens(
    pairs: list[tuple[str, str]], confidence: float = DEFAULT_CONFIDENCE
) -> list[Token]:
    tokens: list[Token] = []
    for index, (label, value) in enumerate(pairs):
        y = 100.0 + index * ROW_GAP
        tokens.append(make_token(label, LABEL_X, y, confidence=confidence))
        tokens.append(make_token(value, VALUE_X, y, confidence=confidence))
    return tokens


def stacked_tokens(pairs: list[tuple[str, str]]) -> list[Token]:
    tokens: list[Token] = []
    for index, (label, value) in enumerate(pairs):
        row, column = divmod(index, TILE_COLUMNS)
        x = LABEL_X + column * TILE_STEP_X
        y = 100.0 + row * TILE_STEP_Y
        tokens.append(make_token(label, x, y, width=TILE_LABEL_WIDTH))
        tokens.append(
            make_token(
                value,
                x + TILE_VALUE_OFFSET_X,
                y + TILE_VALUE_OFFSET_Y,
                width=TILE_VALUE_WIDTH,
            )
        )
    return tokens


def history_tokens(header: str, values: list[float], vertical: bool = False) -> list[Token]:
    tokens = [make_token(header, LABEL_X, HISTORY_Y, width=200.0)]
    for index, value in enumerate(values):
        if vertical:
            x = LABEL_X
            y = HISTORY_Y + 50.0 + index * 36.0
        else:
            x = LABEL_X + index * 90.0
            y = HISTORY_Y + 50.0
        tokens.append(make_token(str(value), x, y, width=50.0))
    return tokens


def with_pair(
    index: int, label: str | None = None, value: str | None = None
) -> list[tuple[str, str]]:
    pairs = list(EXAMPLE_PAIRS)
    current_label, current_value = pairs[index]
    pairs[index] = (label or current_label, value or current_value)
    return pairs


@pytest.mark.parametrize("label", ["F/D Ratio", "F/D", "F D", "FD Ratio", "FZD Ratio", "FYD Ratio"])
def test_bgmi_finishes_ratio(label: str) -> None:
    parsed = parse_stats(stacked_tokens(with_pair(1, label=label)))
    assert parsed.kd_ratio == pytest.approx(12.6)
    assert parsed.ratio_label == "F/D"


def test_fd_takes_precedence_if_both_ratios_are_shown() -> None:
    parsed = parse_stats(inline_tokens([("F/D Ratio", "5.6"), ("K/D Ratio", "6.7")]))
    assert parsed.ratio_label == "F/D"
    assert parsed.kd_ratio == 5.6


def test_easyocr_condensed_top_ten_header():
    assert_example(parse_stats(stacked_tokens(with_pair(4, label="Top I0"))))


@pytest.mark.parametrize("finishes, expected", [("225", 3.75), ("226", None)])
def test_lost_fd_decimal_requires_independent_confirmation(finishes: str, expected: float | None) -> None:
    parsed = parse_stats(stacked_tokens([
        ("Matches", "60"), ("Finishes", finishes), ("F/D Ratio", "375"),
    ]))
    assert parsed.kd_ratio == expected
    assert parsed.ratio_label == "F/D"


@pytest.mark.parametrize("matches,fd", [("92", "71.28"), ("972", "7.29"), ("92", "1.28")])
def test_inconsistent_elimination_tiles_require_review(matches, fd):
    parsed = parse_stats(stacked_tokens([
        ("Matches Played", matches), ("Eliminations", "671"), ("F/D Ratio", fd),
        ("Headshot Rate", "15.8%"), ("Wins", "10"), ("Top 10", "73"),
    ]))
    assert parsed.matches is None and parsed.kd_ratio is None
    assert parsed.ratio_label == "F/D"
    assert (parsed.headshot_pct, parsed.wins, parsed.top10) == (15.8, 10, 73)


def test_do_not_substitute_highest_damage_or_headshot_count_for_missing_stats() -> None:
    parsed = parse_stats([
        make_token("Damage", 275, 200), make_token("Match", 300, 227),
        make_token("2375", 300, 265), make_token("Headshots", 600, 205),
        make_token("31", 610, 245), make_token("Top 10", 900, 205),
        make_token("80.0%", 915, 245),
    ])
    assert parsed.matches is None
    assert parsed.headshot_pct is None
    assert parsed.top10 is None


def assert_example(parsed: ParsedStats) -> None:
    assert parsed.matches == 284
    assert parsed.kd_ratio == pytest.approx(12.6)
    assert parsed.headshot_pct == pytest.approx(78.4)
    assert parsed.wins == 112
    assert parsed.top10 == 215
    assert parsed.damage == 2573


def stats_of(parsed: ParsedStats) -> dict[str, Any]:
    return {name: getattr(parsed, name) for name in STAT_NAMES}


def test_inline_layout_reads_every_field() -> None:
    parsed = parse_stats(inline_tokens(EXAMPLE_PAIRS))
    assert_example(parsed)
    assert parsed.kd_history is None


def test_stacked_tile_layout_reads_every_field() -> None:
    parsed = parse_stats(stacked_tokens(EXAMPLE_PAIRS))
    assert_example(parsed)
    assert parsed.kd_history is None


@pytest.mark.parametrize(
    "text, expected",
    [
        pytest.param("1Z.6", 12.6, id="z-for-two"),
        pytest.param("O.5", 0.5, id="letter-o-for-zero"),
        pytest.param("l2.6", 12.6, id="lowercase-l-for-one"),
        pytest.param("12,6", 12.6, id="comma-decimal"),
    ],
)
def test_ocr_confusions_in_kd_ratio(text: str, expected: float) -> None:
    parsed = parse_stats(inline_tokens(with_pair(1, value=text)))
    assert parsed.kd_ratio == pytest.approx(expected)
    assert parsed.matches == 284


@pytest.mark.parametrize("text", ["2,573", "2573", "2 573"])
def test_thousands_separators_in_damage(text: str) -> None:
    parsed = parse_stats(inline_tokens(with_pair(5, value=text)))
    assert parsed.damage == 2573


@pytest.mark.parametrize(
    "text",
    [
        pytest.param("78.4%", id="percent-sign"),
        pytest.param("0.784", id="fraction"),
        pytest.param("784", id="lost-decimal"),
        pytest.param("78.4", id="plain"),
    ],
)
def test_headshot_formats_normalise_to_percent(text: str) -> None:
    parsed = parse_stats(inline_tokens(with_pair(2, value=text)))
    assert parsed.headshot_pct == pytest.approx(78.4)


@pytest.mark.parametrize("text", ["7840", "1500"])
def test_headshot_beyond_recovery_is_missing(text: str) -> None:
    parsed = parse_stats(inline_tokens(with_pair(2, value=text)))
    assert parsed.headshot_pct is None
    assert parsed.matches == 284


@pytest.mark.parametrize(
    "index, typo",
    [
        pytest.param(0, "Matchs", id="matches"),
        pytest.param(1, "K/D Ratlo", id="kd-ratio"),
        pytest.param(2, "Headshpt %", id="headshot"),
        pytest.param(5, "Damge", id="damage"),
    ],
)
def test_fuzzy_label_typos_are_recovered(index: int, typo: str) -> None:
    parsed = parse_stats(inline_tokens(with_pair(index, label=typo)))
    assert_example(parsed)


def test_value_token_is_consumed_by_only_one_field() -> None:
    tokens = [
        make_token("Wins", LABEL_X, 100.0),
        make_token("Damage", 260.0, 100.0),
        make_token("112", 460.0, 100.0),
    ]
    parsed = parse_stats(tokens)
    assigned = [value for value in (parsed.wins, parsed.damage) if value is not None]
    assert assigned == [112]


def test_missing_required_field_is_reported() -> None:
    pairs = [pair for index, pair in enumerate(EXAMPLE_PAIRS) if index != 2]
    parsed = parse_stats(inline_tokens(pairs))
    assert parsed.matches == 284
    assert parsed.kd_ratio == pytest.approx(12.6)
    assert parsed.headshot_pct is None
    with pytest.raises(AppError) as raised:
        ensure_sufficient({**stats_of(parsed), "accuracy_pct": 17, "avg_assists": 1.8, "most_finishes": 30})
    assert raised.value.code == "insufficient_stats"
    assert raised.value.status_code == 422
    assert list(raised.value.missing_fields or []) == ["headshot_pct"]


@pytest.mark.parametrize(
    "tokens",
    [
        pytest.param([], id="empty"),
        pytest.param(
            [make_token("Season 12", LABEL_X, 100.0), make_token("PLAY", 400.0, 100.0)],
            id="unrelated-text",
        ),
    ],
)
def test_nothing_recognisable_yields_empty_result(tokens: list[Token]) -> None:
    parsed = parse_stats(tokens)
    assert all(value is None for value in stats_of(parsed).values())
    assert parsed.kd_history is None


@pytest.mark.parametrize("header", ["Last 7 Days", "LAST 7 DAYS", "7 Days", "Recent"])
def test_kd_history_is_read_from_a_row_under_its_header(header: str) -> None:
    tokens = inline_tokens(EXAMPLE_PAIRS) + history_tokens(header, KD_HISTORY)
    parsed = parse_stats(tokens)
    assert parsed.kd_history == pytest.approx(KD_HISTORY)
    assert_example(parsed)


def test_kd_history_is_read_from_a_column_under_its_header() -> None:
    tokens = inline_tokens(EXAMPLE_PAIRS) + history_tokens(
        "Last 7 Days", KD_HISTORY, vertical=True
    )
    parsed = parse_stats(tokens)
    assert parsed.kd_history == pytest.approx(KD_HISTORY)
    assert_example(parsed)


def test_kd_history_is_absent_without_a_header() -> None:
    tokens = inline_tokens(EXAMPLE_PAIRS) + history_tokens("Season Summary", KD_HISTORY)
    parsed = parse_stats(tokens)
    assert parsed.kd_history is None
    assert_example(parsed)


def test_kd_history_is_absent_when_values_are_missing() -> None:
    tokens = inline_tokens(EXAMPLE_PAIRS) + history_tokens("Last 7 Days", KD_HISTORY[:5])
    parsed = parse_stats(tokens)
    assert parsed.kd_history is None
    assert_example(parsed)


def test_kd_history_is_absent_when_no_history_tokens_exist() -> None:
    parsed = parse_stats(inline_tokens(EXAMPLE_PAIRS))
    assert parsed.kd_history is None


def test_mean_confidence_reflects_token_confidence() -> None:
    parsed = parse_stats(inline_tokens(EXAMPLE_PAIRS, confidence=0.8))
    assert parsed.mean_confidence == pytest.approx(0.8, abs=0.01)


@pytest.mark.parametrize("label", ["Most Finishes", "Most Eliminations", "Most Kills"])
def test_rule_fields_read_with_assist_cross_check(label):
    parsed = parse_stats(stacked_tokens([
        ("Matches", "92"), ("Accuracy", "0.30"), ("Headshot Rate", "0.4%"),
        ("Total Assists", "204"), ("AVG Assists", "22"), (label, "80")
    ]))
    assert parsed.accuracy_pct == 30 and parsed.headshot_pct == .4
    assert parsed.most_finishes == 80 and parsed.avg_assists == 2.2


def test_deaths_are_never_an_fd_denominator():
    for deaths, expected in [("0", None), ("2", 36)]:
        parsed = parse_stats(inline_tokens([("Kills", "72"), ("Deaths", deaths)]))
        assert parsed.kd_ratio == expected and parsed.ratio_label == "K/D"


def test_totals_do_not_become_single_match_records():
    parsed = parse_stats(inline_tokens([("Finishes", "804"), ("Assists", "100")]))
    assert parsed.avg_assists is parsed.most_finishes is None


def test_easyocr_overlapping_header_padding():
    tokens = [Token("Accuracy", .93, 2481, 525, 2625, 574),
              Token("15.8%", .63, 2503, 570, 2610, 622)]
    assert parse_stats(tokens).accuracy_pct == 15.8


@pytest.mark.parametrize("average,total,expected", [
    ("27314", "1324706.2", 2731.4),
    ("2731.4", "1324706.2", 2731.4),
    ("2731.4", "1320706.2", None),
    ("27314", "1320706.2", 27314),  # Remains outside the valid range for review.
])
def test_damage_cross_check_uses_only_a_corroborating_season_total(average, total, expected):
    parsed = parse_stats(stacked_tokens([
        ("Matches Played", "485"), ("AVG Damage", average), ("Total Damage", total),
    ]))
    assert parsed.damage == expected
    assert ("damage" in parsed.uncertain) == (expected is None)


def test_missing_match_count_does_not_prefill_an_unverified_assists_decimal():
    parsed = parse_stats(stacked_tokens([("Total Assists", "757"), ("AVG Assists", "24")]))
    assert parsed.avg_assists is None
    assert "avg_assists" in parsed.uncertain
