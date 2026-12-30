import re
import threading
from collections.abc import Callable
from dataclasses import dataclass, replace
from typing import Any

import numpy as np
from PIL import Image, ImageFilter, ImageOps

from app.config import get_settings
from app.schemas.analysis import AppError

MIN_TOKEN_CONFIDENCE = 0.3
MERGE_IOU_THRESHOLD = 0.6
ROW_TOLERANCE_FACTOR = 0.6
PREPROCESS_SCALE = 1.5
RATE_HEADERS = {"headshot rate", "headshot %", "accuracy", "accuracy %"}
AVERAGE_DAMAGE_HEADERS = {"avg damage", "avg. damage", "average damage"}
COUNT_HEADERS = {"eliminations", "finishes", "total assists", "top 10", "top id", "top10",
                 "top i0", "matches played", "matches", "wins", "most eliminations", "most finishes"}
FD_HEADERS = {"f/d", "f/d ratio"}
READTEXT_THREAD_NAME = "ocr-readtext"
OCR_FAILED_MESSAGE = "Text recognition failed on the uploaded screenshot."


@dataclass(frozen=True)
class Token:
    text: str
    confidence: float
    x1: float
    y1: float
    x2: float
    y2: float

    @property
    def cx(self) -> float:
        return (self.x1 + self.x2) / 2.0

    @property
    def cy(self) -> float:
        return (self.y1 + self.y2) / 2.0

    @property
    def height(self) -> float:
        return max(self.y2 - self.y1, 0.0)


class OCREngine:
    def __init__(self) -> None:
        settings = get_settings()
        self._reader: Any | None = None
        self._build_lock = threading.Lock()
        self._read_semaphore = threading.BoundedSemaphore(max(1, settings.ocr_concurrency))

    def is_ready(self) -> bool:
        return self._reader is not None

    def ensure_reader(self) -> Any:
        reader = self._reader
        if reader is not None:
            return reader
        with self._build_lock:
            if self._reader is None:
                self._reader = build_reader()
            return self._reader

    def read(self, image: Image.Image) -> list[Any]:
        reader = self.ensure_reader()
        array = np.asarray(image.convert("RGB"))
        outcome: dict[str, Any] = {}

        def worker() -> None:
            with self._read_semaphore:
                try:
                    outcome["results"] = reader.readtext(array, detail=1, paragraph=False)
                except Exception as exc:
                    outcome["error"] = exc

        thread = threading.Thread(target=worker, name=READTEXT_THREAD_NAME, daemon=True)
        thread.start()
        thread.join()
        error = outcome.get("error")
        if error is not None:
            raise error
        results = outcome.get("results")
        return list(results) if results is not None else []


_engine: OCREngine | None = None
_engine_lock = threading.Lock()


def get_engine() -> OCREngine:
    global _engine
    with _engine_lock:
        if _engine is None:
            _engine = OCREngine()
        return _engine


def is_ocr_ready() -> bool:
    return get_engine().is_ready()


def warmup_ocr() -> None:
    get_engine().ensure_reader()


def build_reader() -> Any:
    settings = get_settings()
    if settings.ocr_engine == "tesseract":
        from app.core.tesseract import TesseractReader

        return TesseractReader()

    import easyocr

    model_directory = settings.easyocr_model_dir.strip() or None
    return easyocr.Reader(
        lang_list=language_codes(settings.ocr_langs),
        gpu=settings.ocr_gpu,
        model_storage_directory=model_directory,
        verbose=False,
    )


def language_codes(raw: str) -> list[str]:
    codes = [code.strip() for code in raw.split(",") if code.strip()]
    return codes or ["en"]


def extract_tokens(image: Image.Image) -> list[Token]:
    engine = get_engine()
    scaled, factor = downscale(image, get_settings().ocr_max_side)
    try:
        raw_results = engine.read(scaled)
    except Exception as exc:
        raise AppError(code="ocr_failed", message=OCR_FAILED_MESSAGE, status_code=422) from exc
    # Keep low-confidence boxes only for the digit-only retry. They must pass
    # the original confidence threshold before entering the parser.
    tokens = build_tokens(raw_results, factor, min_confidence=0.0)
    corrected = retry_ambiguous_counts(image, join_stat_headers(tokens))
    accepted = [t for t in corrected if t.confidence >= MIN_TOKEN_CONFIDENCE]
    return join_top10_labels(sort_reading_order(accepted))


def join_stat_headers(tokens: list[Token]) -> list[Token]:
    """Keep the full column width when the OCR splits a centered header."""
    aliases = {"f/o": "F/D", "f/0": "F/D", "fyd ratio": "F/D Ratio", "fzd ratio": "F/D Ratio",
               "ave": "AVG", "tatal": "Total",
               "mast": "Most", "etiminations": "Eliminations", "eliminatians": "Eliminations"}
    tokens = [replace(t, text=aliases[t.text.casefold()]) if t.text.casefold() in aliases else t for t in tokens]
    suffixes = {"matches": "played", "f/d": "ratio", "k/d": "ratio", "headshot": "rate",
                "most": "eliminations finishes kills", "avg": "assists damage",
                "avg.": "assists damage", "average": "assists damage", "total": "assists damage"}
    joined = list(tokens)
    consumed = set()
    for i, first in enumerate(tokens):
        suffix = suffixes.get(first.text.casefold())
        # A clear second word can disambiguate a faint "Headshot" or "F/D".
        minimum = {"headshot": 0.2, "f/d": 0.15}.get(first.text.casefold(), MIN_TOKEN_CONFIDENCE)
        if not suffix or first.confidence < minimum:
            continue
        for j, last in enumerate(tokens):
            if (j in consumed or last.text.casefold() not in suffix.split()
                    or last.confidence < (0.7 if first.confidence < MIN_TOKEN_CONFIDENCE else MIN_TOKEN_CONFIDENCE)):
                continue
            height = max(first.height, last.height)
            inline = abs(first.cy - last.cy) <= height / 2 and -height / 2 <= last.x1 - first.x2 < height
            stacked = (first.text.casefold() in {"most", "avg", "avg.", "average", "total"}
                       and abs(first.cx - last.cx) <= height and 0 < last.cy - first.cy < height * 1.6)
            if inline or stacked:
                joined[i] = Token(
                    f"{first.text} {last.text}", (first.confidence + last.confidence) / 2,
                    min(first.x1, last.x1), min(first.y1, last.y1), max(first.x2, last.x2), max(first.y2, last.y2),
                )
                consumed.add(j)
                break
    return [token for i, token in enumerate(joined) if i not in consumed]


def join_top10_labels(tokens: list[Token]) -> list[Token]:
    """Combine by position even when a two-line header disrupts reading order."""
    replacements = {}
    consumed = set()
    for i, top in enumerate(tokens):
        if top.text.casefold() != "top":
            continue
        for j, ten in enumerate(tokens):
            if j in consumed or ten.text.casefold() not in {"10", "10s", "id", "1o", "i0", "(0"}:
                continue
            height = max(top.height, ten.height)
            if abs(top.cy - ten.cy) <= height * 0.5 and -height * 0.5 <= ten.x1 - top.x2 < height * 2:
                replacements[i] = Token(
                    "Top 10", min(top.confidence, ten.confidence),
                    top.x1, min(top.y1, ten.y1), ten.x2, max(top.y2, ten.y2),
                )
                consumed.add(j)
                break
    return [replacements.get(i, token) for i, token in enumerate(tokens) if i not in consumed]


def tile_header(word: Token, headers: list[Token]) -> str | None:
    """Use the closest label above the value, allowing for EasyOCR's padding."""
    above = [h for h in headers if h.x1 <= word.cx <= h.x2
             and -min(word.height, h.height) * 0.25 <= word.y1 - h.y2 <= 3 * h.height]
    if not above:
        return None
    above.sort(key=lambda h: h.y2, reverse=True)
    if len(above) > 1 and above[1].y2 >= above[0].y1:
        return None
    return above[0].text.casefold()


def fd_matches_summary(word: Token, tokens: list[Token], headers: list[Token]) -> bool | None:
    """Protect a corroborated F/D from a worse crop read, even at low confidence."""
    counts = {}
    for token in tokens:
        if not re.fullmatch(r"\d{1,7}", token.text) or abs(token.cy - word.cy) > word.height / 2:
            continue
        name = tile_header(token, headers)
        if name in {"matches", "matches played", "eliminations", "finishes"}:
            key = "matches" if name.startswith("matches") else "finishes"
            if key in counts:
                return None
            counts[key] = int(token.text)
    if not counts.get("matches") or "finishes" not in counts:
        return None
    actual = counts["finishes"] / counts["matches"]
    return abs(actual - float(word.text.replace(",", "."))) <= 0.005 + 1e-9


def retry_ambiguous_counts(image: Image.Image, tokens: list[Token]) -> list[Token]:
    """Limit numeric retries to the corresponding stats tiles at original resolution."""
    labels = FD_HEADERS | RATE_HEADERS | AVERAGE_DAMAGE_HEADERS | COUNT_HEADERS
    headers = [
        t for t in join_top10_labels(tokens)
        if t.confidence >= MIN_TOKEN_CONFIDENCE and t.text.casefold() in labels
    ]
    if not headers:
        return tokens
    corrected = list(tokens)
    retries = 0
    for i, word in enumerate(tokens):
        if retries >= 10:
            break
        if not 1 <= word.x2 - word.x1 <= 8 * word.height or word.height < 1 or len(word.text) > 9:
            continue
        label = tile_header(word, headers)
        if not label:
            continue
        kind = None
        votes = 2
        digits = word.text.lstrip("'\u2018\u2019\ufffd")
        if label in RATE_HEADERS:
            if re.fullmatch(r"\d{1,3}[.,]\d{1,2}%", word.text):
                if word.confidence >= 0.86:
                    continue
                votes = 3  # Stronger evidence to change an already plausible rate.
            kind = "rate"
        elif label in AVERAGE_DAMAGE_HEADERS:
            digits = digits.translate(str.maketrans("SsOoIlL", "5500111"))
            if get_settings().damage_field_mode != "average":
                continue
            if not digits.isdigit():
                if word.confidence >= 0.7 or not re.fullmatch(r"\d{1,4}\.\d", digits):
                    continue
                votes = 3
            kind = "average"
        elif label in FD_HEADERS:
            if re.fullmatch(r"\d{1,2}[.,]\d{2}", word.text):
                verified = fd_matches_summary(word, corrected, headers)
                if verified or (verified is None and word.confidence >= 0.8):
                    continue
            if not re.fullmatch(r"[0-9OoDdILlSsZzqQbBa{.,]{1,7}", word.text):
                continue
        else:
            # A whole group of tightly spaced digits can collapse to letters
            # or a shorter number. The first read cannot tell us its length.
            if digits.isdigit() and word.confidence >= 0.8:
                if word.confidence >= 0.9 or label not in {"top 10", "wins"}:
                    continue
                votes = 3
            if not re.fullmatch(r"[a-zA-Z0-9&{\]]{1,7}", digits):
                continue
            kind = "count"
        # EasyOCR already pads its bounding boxes. Tesseract fits the ink tightly.
        pad = round(word.height * 0.225) if get_settings().ocr_engine == "tesseract" else 0
        margin = round(word.height * 0.4) if pad and kind == "average" and "." in digits else pad
        box = (round(word.x1) - margin, round(word.y1) - pad,
               round(word.x2) + margin, round(word.y2) + margin)
        retries += 1
        try:
            from app.core.tesseract import read_count, read_stat_tile, read_tile

            with image.crop(box) as crop:
                if label in FD_HEADERS:
                    result = read_tile(crop, decimal=True)
                else:
                    result = read_stat_tile(crop, kind, votes=votes)
                    if result and kind == "average" and digits.isdigit() and result[0].replace(".", "") != digits:
                        continue
                    if result and kind == "rate" and votes == 3 and result[1] < 0.9:
                        continue
                    if result and kind == "count" and digits.isdigit() and result[1] < word.confidence:
                        continue
                    if not result and kind == "count" and re.fullmatch(r"[0-9OoDdIlSsZzqQbBa{]+", digits):
                        if not digits.isdigit() or word.confidence < MIN_TOKEN_CONFIDENCE:
                            result = read_count(crop, len(digits))
        except (ImportError, RuntimeError, OSError, ValueError):
            # A secondary reader failure should not discard the primary scan.
            break
        if result:
            corrected[i] = replace(word, text=result[0], confidence=result[1])
    return corrected


def preserve_decimals(tokens: list[Token], other: list[Token]) -> list[Token]:
    """Sharpening can erase a dot. Require the same box, digits and stat type."""
    labels = RATE_HEADERS | AVERAGE_DAMAGE_HEADERS
    headers = [t for t in tokens if t.text.casefold() in labels]
    other_headers = [t for t in other if t.text.casefold() in labels]
    decimals = [t for t in other if t.confidence >= 0.7 and re.fullmatch(r"\d{1,4}\.\d%?", t.text)]
    result = list(tokens)
    for i, word in enumerate(tokens):
        if not re.fullmatch(r"\d{2,5}%?", word.text):
            continue
        label = tile_header(word, headers)
        if word.text.endswith("%"):
            if label not in RATE_HEADERS or int(word.text[:-1]) <= 100:
                continue
        elif label not in AVERAGE_DAMAGE_HEADERS or get_settings().damage_field_mode != "average":
            continue
        for candidate in decimals:
            if (candidate.text.replace(".", "") == word.text and iou(word, candidate) >= MERGE_IOU_THRESHOLD
                    and tile_header(candidate, other_headers) == label):
                result[i] = candidate
                break
    return result


def extract_tokens_two_pass(
    image: Image.Image,
    required_present: Callable[[list[Token]], bool],
) -> list[Token]:
    first_pass = extract_tokens(image)
    if required_present(first_pass):
        return first_pass
    preprocessed, scale = preprocess(image, get_settings().ocr_max_side)
    try:
        second_pass = extract_tokens(preprocessed)
    except AppError as error:
        if error.code == "ocr_failed" and first_pass:
            return first_pass
        raise
    finally:
        preprocessed.close()
    if not second_pass:
        return first_pass
    rescaled = [rescale_token(token, 1.0 / scale) for token in second_pass]
    rescaled = preserve_decimals(rescaled, first_pass)
    if required_present(rescaled):
        return rescaled
    return merge_tokens(preserve_decimals(first_pass, rescaled), rescaled)


def downscale(image: Image.Image, max_side: int) -> tuple[Image.Image, float]:
    longest = max(image.width, image.height)
    if longest <= max_side or longest == 0:
        return image, 1.0
    factor = max_side / float(longest)
    width = max(1, int(round(image.width * factor)))
    height = max(1, int(round(image.height * factor)))
    return image.resize((width, height), Image.Resampling.LANCZOS), factor


def preprocess(image: Image.Image, max_side: int) -> tuple[Image.Image, float]:
    gray = ImageOps.autocontrast(image.convert("L"))
    longest = max(gray.width, gray.height)
    scale = min(PREPROCESS_SCALE, max_side / float(longest)) if longest > 0 else 1.0
    if scale > 1.0:
        width = max(1, int(round(gray.width * scale)))
        height = max(1, int(round(gray.height * scale)))
        gray = gray.resize((width, height), Image.Resampling.LANCZOS)
    else:
        scale = 1.0
    return gray.filter(ImageFilter.SHARPEN), scale


def build_tokens(
    raw_results: list[Any], factor: float, min_confidence: float = MIN_TOKEN_CONFIDENCE
) -> list[Token]:
    tokens: list[Token] = []
    for raw_result in raw_results:
        if not isinstance(raw_result, (list, tuple)) or len(raw_result) < 3:
            continue
        text = str(raw_result[1]).strip()
        try:
            confidence = float(raw_result[2])
        except (TypeError, ValueError):
            continue
        if not text or confidence < min_confidence or not has_alphanumeric(text):
            continue
        token = polygon_token(raw_result[0], text, confidence, factor)
        if token is not None:
            tokens.append(token)
    return tokens


def polygon_token(box: Any, text: str, confidence: float, factor: float) -> Token | None:
    try:
        points = [(float(point[0]), float(point[1])) for point in box]
    except (TypeError, ValueError, IndexError):
        return None
    if len(points) < 4:
        return None
    xs = [point[0] for point in points]
    ys = [point[1] for point in points]
    x1, x2 = min(xs), max(xs)
    y1, y2 = min(ys), max(ys)
    if x2 <= x1 or y2 <= y1:
        return None
    if factor != 1.0:
        x1, x2 = x1 / factor, x2 / factor
        y1, y2 = y1 / factor, y2 / factor
    return Token(text=text, confidence=confidence, x1=x1, y1=y1, x2=x2, y2=y2)


def sort_reading_order(tokens: list[Token]) -> list[Token]:
    if len(tokens) < 2:
        return list(tokens)
    tolerance = row_tolerance(tokens)
    ordered = sorted(tokens, key=lambda token: (token.cy, token.x1))
    rows: list[list[Token]] = []
    current_row: list[Token] = []
    anchor_cy = ordered[0].cy
    for token in ordered:
        if current_row and abs(token.cy - anchor_cy) > tolerance:
            rows.append(current_row)
            current_row = []
            anchor_cy = token.cy
        current_row.append(token)
    if current_row:
        rows.append(current_row)
    sorted_tokens: list[Token] = []
    for row in rows:
        sorted_tokens.extend(sorted(row, key=lambda token: token.x1))
    return sorted_tokens


def row_tolerance(tokens: list[Token]) -> float:
    heights = sorted(token.height for token in tokens)
    median_height = heights[len(heights) // 2]
    return max(median_height * ROW_TOLERANCE_FACTOR, 1.0)


def has_alphanumeric(text: str) -> bool:
    return any(character.isalnum() for character in text)


def merge_tokens(primary: list[Token], secondary: list[Token]) -> list[Token]:
    merged = list(primary)
    for candidate in secondary:
        if not is_duplicate(candidate, merged):
            merged.append(candidate)
    return sort_reading_order(merged)


def is_duplicate(candidate: Token, existing: list[Token]) -> bool:
    return any(iou(candidate, token) >= MERGE_IOU_THRESHOLD for token in existing)


def iou(first: Token, second: Token) -> float:
    ix1 = max(first.x1, second.x1)
    iy1 = max(first.y1, second.y1)
    ix2 = min(first.x2, second.x2)
    iy2 = min(first.y2, second.y2)
    if ix2 <= ix1 or iy2 <= iy1:
        return 0.0
    intersection = (ix2 - ix1) * (iy2 - iy1)
    area_first = max(first.x2 - first.x1, 0.0) * max(first.y2 - first.y1, 0.0)
    area_second = max(second.x2 - second.x1, 0.0) * max(second.y2 - second.y1, 0.0)
    union = area_first + area_second - intersection
    if union <= 0.0:
        return 0.0
    return intersection / union


def rescale_token(token: Token, factor: float) -> Token:
    if factor == 1.0:
        return token
    return Token(
        text=token.text,
        confidence=token.confidence,
        x1=token.x1 * factor,
        y1=token.y1 * factor,
        x2=token.x2 * factor,
        y2=token.y2 * factor,
    )
