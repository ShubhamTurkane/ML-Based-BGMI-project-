import threading
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

import numpy as np
from PIL import Image, ImageFilter, ImageOps

from app.config import get_settings
from app.schemas.analysis import AppError

MIN_TOKEN_CONFIDENCE = 0.3
MERGE_IOU_THRESHOLD = 0.6
ROW_TOLERANCE_FACTOR = 0.6
PREPROCESS_SCALE = 1.5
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
    tokens = build_tokens(raw_results, factor)
    return join_top10_labels(sort_reading_order(tokens))


def join_top10_labels(tokens: list[Token]) -> list[Token]:
    """Keep the 10 in a split 'Top 10' label out of the parser's numeric candidates."""
    joined: list[Token] = []
    for token in tokens:
        if joined and joined[-1].text.casefold() == "top" and token.text.casefold() in {"10", "10s"}:
            previous = joined[-1]
            height = max(previous.height, token.height)
            gap = token.x1 - previous.x2
            if abs(previous.cy - token.cy) <= height * 0.5 and -height * 0.5 <= gap < height * 2:
                joined[-1] = Token(
                    "Top 10", min(previous.confidence, token.confidence),
                    previous.x1, min(previous.y1, token.y1), token.x2, max(previous.y2, token.y2),
                )
                continue
        joined.append(token)
    return joined


def extract_tokens_two_pass(
    image: Image.Image,
    required_present: Callable[[list[Token]], bool],
) -> list[Token]:
    first_pass = extract_tokens(image)
    if required_present(first_pass):
        return first_pass
    preprocessed, scale = preprocess(image, get_settings().ocr_max_side)
    second_pass = extract_tokens(preprocessed)
    if not second_pass:
        return first_pass
    rescaled = [rescale_token(token, 1.0 / scale) for token in second_pass]
    return merge_tokens(first_pass, rescaled)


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


def build_tokens(raw_results: list[Any], factor: float) -> list[Token]:
    tokens: list[Token] = []
    for raw_result in raw_results:
        if not isinstance(raw_result, (list, tuple)) or len(raw_result) < 3:
            continue
        text = str(raw_result[1]).strip()
        try:
            confidence = float(raw_result[2])
        except (TypeError, ValueError):
            continue
        if not text or confidence < MIN_TOKEN_CONFIDENCE or not has_alphanumeric(text):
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
