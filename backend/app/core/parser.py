import math
import re
from dataclasses import dataclass, field
from difflib import SequenceMatcher

from app.config import get_settings
from app.core.features import safe_ratio
from app.core.ocr import AVERAGE_DAMAGE_HEADERS, Token, join_stat_headers
from app.core.validators import MAX_AVERAGE_DAMAGE
from app.schemas.analysis import RatioLabel

FUZZY_RATIO = 0.85
SAME_ROW_OVERLAP_RATIO = 0.5
RIGHT_TOLERANCE = 2.0
BELOW_GAP_FACTOR = 3.0
VALUE_RADIUS_FACTOR = 4.0
ALIGNMENT_TOLERANCE_FACTOR = 0.6
HISTORY_MIN_VALUES = 7
FIELD_ORDER = ("matches", "kd_ratio", "headshot_pct", "accuracy_pct", "most_finishes",
               "avg_assists", "wins", "top10", "damage")
# OCR can read the slash in the condensed BGMI font as I, 1, Y or Z.
FD_LABEL = re.compile(r"^f\s*[/\\.|iyz1]?\s*d\.?(?:\s*ratio)?$")

LABEL_SYNONYMS: dict[str, tuple[str, ...]] = {
    "accuracy_pct": ("accuracy", "accuracy %", "accuracy rate", "accuracy percentage", "acc %"),
    "avg_assists": ("avg assists", "avg. assists", "average assists", "assists per match", "avg assist"),
    "most_finishes": ("most finishes", "most eliminations", "most kills", "highest finishes",
                      "max finishes", "most finishes in a match", "most eliminations in a match"),
    "matches": (
        "matches",
        "matches played",
        "total matches",
        "match played",
        "games played",
        "total games",
        "games",
        "match",
    ),
    "kd_ratio": (
        "k/d",
        "kd",
        "k/d ratio",
        "kd ratio",
        "kid",
        "kid ratio",
        "kill death",
        "kill/death",
        "kill death ratio",
        "kill/death ratio",
        "k/d avg",
        "kills/deaths",
    ),
    "headshot_pct": (
        "headshot %",
        "headshot rate",
        "headshot",
        "headshots",
        "headshot percentage",
        "hs %",
        "hs rate",
    ),
    "wins": (
        "wins",
        "win",
        "total wins",
        "chicken dinner",
        "chicken dinners",
        "dinners",
    ),
    "top10": (
        "top 10",
        "top10",
        "top id",
        "top 10s",
        "top tens",
        "top 10 finishes",
    ),
    "damage": (
        "damage",
        "avg damage",
        "average damage",
        "damage dealt",
        "avg. damage",
        "avg dmg",
        "dmg",
        "damage per match",
        "damage/match",
    ),
}

LABEL_PATTERNS: dict[str, tuple[re.Pattern[str], ...]] = {
    "accuracy_pct": (re.compile(r"^accuracy\s*%?$"),),
    "avg_assists": (),
    "most_finishes": (),
    "matches": (
        re.compile(r"^(total\s+)?match(es)?(\s+played)?$"),
        re.compile(r"^(total\s+)?games?(\s+played)?$"),
    ),
    "kd_ratio": (
        re.compile(r"^k\s*[/\\.|iz1]?\s*d\.?(\s*ratio)?$"),
        FD_LABEL,
        re.compile(r"^kills?\s*[./-]\s*deaths?(\s+ratio)?$"),
        re.compile(r"^k/d\s+avg$"),
    ),
    "headshot_pct": (re.compile(r"^head\s*-?\s*shots?(\s+(%|rate|percentage))?$"),),
    "wins": (
        re.compile(r"^(chicken\s+)?dinners?$"),
        re.compile(r"^(total\s+)?wins?$"),
    ),
    "top10": (
        re.compile(r"^top[\s-]*[1il][0o]s?$"),
        re.compile(r"^top\s+ten(s)?$"),
    ),
    "damage": (
        re.compile(r"^(avg\.?|average)?\s*damage(\s+(dealt|per\s*match|per\s*game))?$"),
        re.compile(r"^(avg\.?|average)?\s*dmg$"),
    ),
}

HISTORY_HEADER_PATTERN = re.compile(r"last\s*7\s*days|7\s*days|recent")
COMMA_THOUSANDS_PATTERN = re.compile(r"^\d{1,3}(,\d{3})+(\.\d+)?$")
DOT_THOUSANDS_PATTERN = re.compile(r"^\d{1,3}(\.\d{3}){2,}$")
SPACE_THOUSANDS_PATTERN = re.compile(r"^\d{1,3}( \d{3})+$")
COMMA_DECIMAL_PATTERN = re.compile(r"^\d+,\d{1,2}$")
NON_NUMERIC_PATTERN = re.compile(r"[^0-9.,+\- ]")
DIGIT_FIXES = str.maketrans(
    {"o": "0", "O": "0", "l": "1", "I": "1", "s": "5", "S": "5", "b": "8", "B": "8", "z": "2", "Z": "2"}
)


@dataclass
class ParsedStats:
    matches: float | None = None
    kd_ratio: float | None = None
    headshot_pct: float | None = None
    wins: float | None = None
    top10: float | None = None
    damage: float | None = None
    accuracy_pct: float | None = None
    avg_assists: float | None = None
    most_finishes: float | None = None
    uncertain: list[str] = field(default_factory=list)
    kd_history: list[float] | None = None
    mean_confidence: float = 0.0
    ratio_label: RatioLabel = "K/D"


@dataclass(frozen=True)
class NumberValue:
    value: float
    is_percent: bool
    has_decimal: bool
    clean: bool


def parse_stats(tokens: list[Token]) -> ParsedStats:
    tokens = join_stat_headers(tokens)
    parsed = ParsedStats()
    consumed: set[int] = set()
    used_confidences: list[float] = []
    for field_name in FIELD_ORDER:
        match_field_exact(parsed, tokens, field_name, consumed, used_confidences)
    for field_name in FIELD_ORDER:
        if get_field_value(parsed, field_name) is None:
            match_field_fuzzy(parsed, tokens, field_name, consumed, used_confidences)
    def count_for(names):
        for i, t in enumerate(tokens):
            if normalize_label(t.text) in names:
                choices = [c for c in numeric_candidates(tokens, consumed | {i})
                           if not c[2].is_percent and c[2].value.is_integer() and c[2].value >= 0]
                pos = aligned_position(choices, t)
                if pos is not None:
                    return choices[pos][2].value
        return None

    if parsed.kd_ratio is None and parsed.ratio_label == "K/D":
        # A zero denominator leaves K/D unknown. Deaths never define F/D.
        parsed.kd_ratio = safe_ratio(count_for({"kills", "total kills"}), count_for({"deaths", "total deaths"}))
    verify_average_damage(parsed, tokens)
    if parsed.matches and any("assists" in t.text.lower() for t in tokens):
        total = count_for({"total assists"})
        if total is not None:
            average = round(total / parsed.matches, 1)
            observed = parsed.avg_assists
            if observed is None or (observed >= 10 and observed == round(average * 10)):
                parsed.avg_assists = average
            elif abs(observed - average) > .1:
                parsed.avg_assists = None
                parsed.uncertain.append("avg_assists")
    elif not parsed.matches and parsed.avg_assists is not None and parsed.avg_assists >= 10:
        # Without a denominator, a dropped dot (2.4 -> 24) cannot be checked.
        if parsed.avg_assists.is_integer() and any(normalize_label(t.text) == "total assists" for t in tokens):
            parsed.avg_assists = None
            parsed.uncertain.append("avg_assists")
    parsed.kd_history = extract_kd_history(tokens, consumed)
    parsed.mean_confidence = average_confidence(used_confidences)
    return parsed


def verify_average_damage(parsed: ParsedStats, tokens: list[Token]) -> None:
    """Use only the labeled season total, never the single-match maximum."""
    if not parsed.matches or parsed.damage is None or get_settings().damage_field_mode != "average":
        return
    totals = [t for t in tokens if normalize_label(t.text) == "total damage"]
    averages = [t for t in tokens if normalize_label(t.text) in AVERAGE_DAMAGE_HEADERS]
    if len(totals) != 1 or len(averages) != 1:
        return
    values = numeric_candidates(tokens, set())
    total = nearest_below_in_span(values, totals[0])
    average = nearest_below_in_span(values, averages[0])
    if total is None or average is None:
        return
    _, total_token, amount = values[total]
    _, average_token, observed = values[average]
    if (amount.is_percent or not amount.has_decimal or amount.value < 0
            or observed.value != parsed.damage or observed.is_percent):
        return
    expected = amount.value / parsed.matches
    if expected > MAX_AVERAGE_DAMAGE:
        return
    tolerance = 0.05 + 1e-9  # BGMI displays averages to one decimal place.
    if (parsed.damage > MAX_AVERAGE_DAMAGE and average_token.text.isdecimal()
            and abs(expected - parsed.damage / 10) <= tolerance):
        parsed.damage /= 10
    elif total_token.confidence >= 0.8 and observed.has_decimal and abs(expected - parsed.damage) > tolerance:
        parsed.damage = None
        parsed.uncertain.append("damage")


def get_field_value(parsed: ParsedStats, field_name: str) -> float | None:
    return getattr(parsed, field_name)


def match_field_exact(
    parsed: ParsedStats,
    tokens: list[Token],
    field_name: str,
    consumed: set[int],
    used_confidences: list[float],
) -> None:
    label_indices = [
        index
        for index, token in enumerate(tokens)
        if index not in consumed and is_exact_label(token, field_name)
    ]
    if field_name == "matches":
        # A standalone "Match" can be the last word of "Highest Damage in a Match".
        plural = [i for i in label_indices if normalize_label(tokens[i].text) != "match"]
        label_indices = plural or [
            i for i in label_indices
            if not any("damage" in t.text.casefold() and within_horizontal_span(t, tokens[i])
                       and 0 < tokens[i].cy - t.cy < 2 * tokens[i].height for t in tokens)
        ]
    if field_name == "kd_ratio":
        label_indices.sort(key=lambda i: not bool(FD_LABEL.fullmatch(normalize_label(tokens[i].text))))
        if label_indices and FD_LABEL.fullmatch(normalize_label(tokens[label_indices[0]].text)):
            parsed.ratio_label = "F/D"
    if field_name == "damage":
        averages = [i for i in label_indices if normalize_label(tokens[i].text) in AVERAGE_DAMAGE_HEADERS]
        label_indices = averages or [i for i in label_indices if not any(
            normalize_label(t.text) == "highest" and same_row(t, tokens[i])
            and 0 <= tokens[i].x1 - t.x2 <= t.height for t in tokens
        )]
    associate_value(parsed, tokens, field_name, label_indices, consumed, used_confidences)


def match_field_fuzzy(
    parsed: ParsedStats,
    tokens: list[Token],
    field_name: str,
    consumed: set[int],
    used_confidences: list[float],
) -> None:
    best_index: int | None = None
    best_ratio = 0.0
    for index, token in enumerate(tokens):
        if index in consumed or not has_letter(token.text) or is_exact_label(token, field_name):
            continue
        ratio = label_similarity(token, field_name)
        if ratio >= FUZZY_RATIO and ratio > best_ratio:
            best_ratio = ratio
            best_index = index
    if best_index is not None:
        associate_value(parsed, tokens, field_name, [best_index], consumed, used_confidences)


def is_exact_label(token: Token, field_name: str) -> bool:
    if not has_letter(token.text):
        return False
    normalized = normalize_label(token.text)
    if not normalized:
        return False
    if normalized in LABEL_SYNONYMS[field_name]:
        return True
    return any(pattern.match(normalized) for pattern in LABEL_PATTERNS[field_name])


def label_similarity(token: Token, field_name: str) -> float:
    normalized = normalize_label(token.text)
    if not normalized:
        return 0.0
    synonyms = LABEL_SYNONYMS[field_name]
    return max(SequenceMatcher(None, normalized, synonym).ratio() for synonym in synonyms)


def verify_fd_value(
    tokens: list[Token],
    label: Token,
    matches: float | None,
    candidates: list[tuple[int, Token, NumberValue]],
) -> list[tuple[int, Token, NumberValue]] | None:
    """Check only aligned summary tiles. None signals a conflict requiring review."""
    if not matches or matches < 1:
        return candidates
    # Older screens use Finishes. Never use Most Eliminations in a different row.
    finishes = [
        t for t in tokens
        if normalize_label(t.text) in {"finishes", "eliminations"} and same_row(t, label)
    ]
    if len(finishes) != 1:
        return candidates
    counts = [c for c in candidates if not c[2].has_decimal and c[2].value >= 0]
    position = nearest_below_in_span(counts, finishes[0])
    ratio_position = nearest_below_in_span(candidates, label)
    if position is None or ratio_position is None:
        return candidates
    _, count_token, count = counts[position]
    index, ratio_token, ratio = candidates[ratio_position]
    if not same_row(count_token, ratio_token) or count_token == ratio_token:
        return candidates
    actual = count.value / matches
    # Respect the precision shown, including a legitimate integer ratio.
    precision = len(re.split(r"[.,]", ratio_token.text)[-1]) if ratio.has_decimal else 2
    if abs(actual - ratio.value) <= 0.5 * 10 ** -precision + 1e-9:
        return candidates
    expected = f"{actual:.2f}"
    if ratio.has_decimal or ratio_token.text != expected.replace(".", ""):
        return None
    restored = list(candidates)
    restored[ratio_position] = (index, ratio_token, NumberValue(float(expected), False, True, True))
    return restored


def associate_value(
    parsed: ParsedStats,
    tokens: list[Token],
    field_name: str,
    label_indices: list[int],
    consumed: set[int],
    used_confidences: list[float],
) -> None:
    for label_index in label_indices:
        label = tokens[label_index]
        candidates = numeric_candidates(tokens, consumed | {label_index})
        if field_name in {"matches", "wins", "top10", "kd_ratio", "most_finishes", "avg_assists", "damage"}:
            candidates = [c for c in candidates if not c[2].is_percent]
        if field_name in {"matches", "wins", "top10", "most_finishes"}:
            candidates = [c for c in candidates if c[2].value.is_integer()]
        if field_name == "kd_ratio":
            if FD_LABEL.fullmatch(normalize_label(label.text)):
                verified = verify_fd_value(tokens, label, parsed.matches, candidates)
                if verified is None:
                    # Either count could be wrong. Avoid offering a misleading prefill.
                    parsed.matches = None
                    return
                candidates = verified
            candidates = [c for c in candidates if 0 <= c[2].value <= 100]
        if field_name == "headshot_pct" and normalize_label(label.text) == "headshots":
            # The separate Headshots tile is a count, not the Headshot Rate.
            candidates = [c for c in candidates if c[2].is_percent]
        if field_name in {"accuracy_pct", "most_finishes", "avg_assists", "headshot_pct", "kd_ratio"}:
            position = aligned_position(candidates, label)
        else:
            position = find_value_position(candidates, label)
        if position is None:
            continue
        value_index, value_token, number = candidates[position]
        consumed.add(label_index)
        consumed.add(value_index)
        used_confidences.append(label.confidence)
        used_confidences.append(value_token.confidence)
        assign_value(parsed, field_name, number)
        if field_name in {"accuracy_pct", "headshot_pct"} and number.value > 100:
            # Preserve a possible decimal repair for review only, never fire a rule from it.
            parsed.uncertain.append(field_name)
        if field_name == "kd_ratio":
            parsed.ratio_label = "F/D" if FD_LABEL.fullmatch(normalize_label(label.text)) else "K/D"
        return


def numeric_candidates(
    tokens: list[Token],
    excluded: set[int],
) -> list[tuple[int, Token, NumberValue]]:
    candidates: list[tuple[int, Token, NumberValue]] = []
    for index, token in enumerate(tokens):
        if index in excluded:
            continue
        number = parse_number(token.text)
        if number is None or not number.clean:
            continue
        candidates.append((index, token, number))
    return candidates


def aligned_position(candidates, label):
    # Avoid borrowing a count from a neighbouring tile when the local value is absent.
    pos = nearest_right_same_row(candidates, label)
    if pos is not None and candidates[pos][1].x1 - label.x2 <= max(label.height * 14, 200):
        return pos
    return nearest_below_in_span(candidates, label)


def find_value_position(
    candidates: list[tuple[int, Token, NumberValue]],
    label: Token,
) -> int | None:
    position = nearest_right_same_row(candidates, label)
    if position is not None:
        return position
    position = nearest_below_in_span(candidates, label)
    if position is not None:
        return position
    return nearest_within_radius(candidates, label)


def nearest_right_same_row(
    candidates: list[tuple[int, Token, NumberValue]],
    label: Token,
) -> int | None:
    best_position: int | None = None
    best_gap: float | None = None
    for position, (_index, token, _number) in enumerate(candidates):
        if not same_row(label, token):
            continue
        if token.x1 < label.x2 - RIGHT_TOLERANCE:
            continue
        gap = token.x1 - label.x2
        if best_gap is None or gap < best_gap:
            best_position = position
            best_gap = gap
    return best_position


def nearest_below_in_span(
    candidates: list[tuple[int, Token, NumberValue]],
    label: Token,
) -> int | None:
    best_position: int | None = None
    best_gap: float | None = None
    max_gap = max(label.height, 1.0) * BELOW_GAP_FACTOR
    for position, (_index, token, _number) in enumerate(candidates):
        # EasyOCR padding may overlap the header and value by a few pixels.
        tolerance = max(RIGHT_TOLERANCE, min(label.height, token.height) * 0.25)
        if token.y1 < label.y2 - tolerance:
            continue
        gap = token.y1 - label.y2
        if gap > max_gap:
            continue
        if not within_horizontal_span(token, label):
            continue
        if best_gap is None or gap < best_gap:
            best_position = position
            best_gap = gap
    return best_position


def nearest_within_radius(
    candidates: list[tuple[int, Token, NumberValue]],
    label: Token,
) -> int | None:
    radius = max(label.height, 1.0) * VALUE_RADIUS_FACTOR
    best_position: int | None = None
    best_distance: float | None = None
    for position, (_index, token, _number) in enumerate(candidates):
        distance = math.hypot(token.cx - label.cx, token.cy - label.cy)
        if distance > radius:
            continue
        if best_distance is None or distance < best_distance:
            best_position = position
            best_distance = distance
    return best_position


def same_row(first: Token, second: Token) -> bool:
    overlap = min(first.y2, second.y2) - max(first.y1, second.y1)
    if overlap <= 0.0:
        return False
    smaller_height = min(first.height, second.height)
    if smaller_height <= 0.0:
        return False
    return overlap >= smaller_height * SAME_ROW_OVERLAP_RATIO


def within_horizontal_span(token: Token, label: Token) -> bool:
    if label.x1 <= token.cx <= label.x2:
        return True
    overlap = min(token.x2, label.x2) - max(token.x1, label.x1)
    return overlap > 0.0


def assign_value(parsed: ParsedStats, field_name: str, number: NumberValue) -> None:
    value: float | None = number.value
    if field_name in {"headshot_pct", "accuracy_pct"}:
        value = correct_percentage(number)
    setattr(parsed, field_name, value)


def correct_percentage(number: NumberValue) -> float | None:
    value = number.value
    if not math.isfinite(value):
        return None
    if not number.is_percent and number.has_decimal and 0.0 <= value <= 1.0:
        return round(value * 100.0, 8)
    if 100.0 < value <= 1000.0:
        return value / 10.0
    if 0.0 <= value <= 100.0:
        return value
    return None


def extract_kd_history(tokens: list[Token], consumed: set[int]) -> list[float] | None:
    header_index = find_history_header(tokens)
    if header_index is None:
        return None
    header = tokens[header_index]
    candidates = history_candidates(tokens, consumed)
    if len(candidates) < HISTORY_MIN_VALUES:
        return None
    row_values = consistent_history_row(header, candidates)
    if row_values is not None:
        return row_values
    return consistent_history_column(header, candidates)


def find_history_header(tokens: list[Token]) -> int | None:
    for index, token in enumerate(tokens):
        if HISTORY_HEADER_PATTERN.search(normalize_label(token.text)):
            return index
    return None


def history_candidates(tokens: list[Token], consumed: set[int]) -> list[tuple[int, Token, NumberValue]]:
    candidates: list[tuple[int, Token, NumberValue]] = []
    for index, token in enumerate(tokens):
        if index in consumed:
            continue
        number = parse_number(token.text)
        if number is None or not number.clean:
            continue
        candidates.append((index, token, number))
    return candidates


def consistent_history_row(
    header: Token,
    candidates: list[tuple[int, Token, NumberValue]],
) -> list[float] | None:
    tolerance = alignment_tolerance(candidates)
    rows = group_into_rows(candidates, tolerance)
    best_row: list[tuple[int, Token, NumberValue]] | None = None
    best_distance: float | None = None
    for row in rows:
        row_cy = row[0][1].cy
        if row_cy < header.cy - tolerance:
            continue
        if len(row) < HISTORY_MIN_VALUES:
            continue
        distance = abs(row_cy - header.cy)
        if best_distance is None or distance < best_distance:
            best_row = row
            best_distance = distance
    if best_row is None:
        return None
    ordered = sorted(best_row, key=lambda entry: entry[1].x1)
    return [entry[2].value for entry in ordered]


def consistent_history_column(
    header: Token,
    candidates: list[tuple[int, Token, NumberValue]],
) -> list[float] | None:
    tolerance = alignment_tolerance(candidates)
    columns = group_into_columns(candidates, tolerance)
    best_column: list[tuple[int, Token, NumberValue]] | None = None
    best_distance: float | None = None
    for column in columns:
        column_cx = column[0][1].cx
        if column_cx < header.x1 - tolerance or column_cx > header.x2 + tolerance:
            continue
        below = [entry for entry in column if entry[1].cy > header.cy]
        if len(below) < HISTORY_MIN_VALUES:
            continue
        distance = abs(column_cx - header.cx)
        if best_distance is None or distance < best_distance:
            best_column = below
            best_distance = distance
    if best_column is None:
        return None
    ordered = sorted(best_column, key=lambda entry: entry[1].y1)
    return [entry[2].value for entry in ordered]


def group_into_rows(
    candidates: list[tuple[int, Token, NumberValue]],
    tolerance: float,
) -> list[list[tuple[int, Token, NumberValue]]]:
    ordered = sorted(candidates, key=lambda entry: entry[1].cy)
    rows: list[list[tuple[int, Token, NumberValue]]] = []
    current_row: list[tuple[int, Token, NumberValue]] = []
    anchor_cy: float | None = None
    for entry in ordered:
        token = entry[1]
        if current_row and anchor_cy is not None and abs(token.cy - anchor_cy) > tolerance:
            rows.append(current_row)
            current_row = []
            anchor_cy = token.cy
        if anchor_cy is None:
            anchor_cy = token.cy
        current_row.append(entry)
    if current_row:
        rows.append(current_row)
    return rows


def group_into_columns(
    candidates: list[tuple[int, Token, NumberValue]],
    tolerance: float,
) -> list[list[tuple[int, Token, NumberValue]]]:
    ordered = sorted(candidates, key=lambda entry: entry[1].cx)
    columns: list[list[tuple[int, Token, NumberValue]]] = []
    current_column: list[tuple[int, Token, NumberValue]] = []
    anchor_cx: float | None = None
    for entry in ordered:
        token = entry[1]
        if current_column and anchor_cx is not None and abs(token.cx - anchor_cx) > tolerance:
            columns.append(current_column)
            current_column = []
            anchor_cx = token.cx
        if anchor_cx is None:
            anchor_cx = token.cx
        current_column.append(entry)
    if current_column:
        columns.append(current_column)
    return columns


def alignment_tolerance(candidates: list[tuple[int, Token, NumberValue]]) -> float:
    if not candidates:
        return 1.0
    heights = sorted(entry[1].height for entry in candidates)
    median_height = heights[len(heights) // 2]
    return max(median_height * ALIGNMENT_TOLERANCE_FACTOR, 1.0)


def average_confidence(confidences: list[float]) -> float:
    if not confidences:
        return 0.0
    return sum(confidences) / len(confidences)


def parse_number(raw: str) -> NumberValue | None:
    text = raw.strip().rstrip(".,;:")
    if not text or not has_digit(text):
        return None
    is_percent = text.endswith("%")
    if is_percent:
        text = text[:-1].strip()
    fixed = text.translate(DIGIT_FIXES)
    cleaned = NON_NUMERIC_PATTERN.sub("", fixed).strip()
    if not cleaned:
        return None
    clean = cleaned == fixed.strip()
    normalized = normalize_separators(cleaned)
    if not normalized:
        return None
    has_decimal = "." in normalized
    try:
        value = float(normalized)
    except ValueError:
        return None
    if not math.isfinite(value):
        return None
    return NumberValue(value=value, is_percent=is_percent, has_decimal=has_decimal, clean=clean)


def normalize_separators(text: str) -> str:
    if COMMA_THOUSANDS_PATTERN.match(text):
        return text.replace(",", "")
    if DOT_THOUSANDS_PATTERN.match(text):
        return text.replace(".", "")
    if SPACE_THOUSANDS_PATTERN.match(text):
        return text.replace(" ", "")
    if COMMA_DECIMAL_PATTERN.match(text):
        return text.replace(",", ".")
    return text


def normalize_label(raw: str) -> str:
    lowered = raw.strip().lower()
    collapsed = re.sub(r"\s+", " ", lowered)
    return collapsed.strip(" :;.,-_–—")


def has_digit(text: str) -> bool:
    return any(character.isdigit() for character in text)


def has_letter(text: str) -> bool:
    return any(character.isalpha() for character in text)
