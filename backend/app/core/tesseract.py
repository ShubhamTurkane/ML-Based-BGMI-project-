"""English OCR for smaller deployments. The trained classifier is shared with EasyOCR."""

import re
from pathlib import Path
from typing import Any, Literal

import numpy as np
from PIL import Image, ImageFilter, ImageOps, ImageStat
from tesserocr import PSM, RIL, PyTessBaseAPI

DATA_DIR = Path(__file__).with_name("tessdata")


def read_stat_tile(
    image: Image.Image, kind: Literal["rate", "average", "count"], *, votes: int = 2
) -> tuple[str, float] | None:
    """Require agreement on the printed digits and punctuation across crop variants."""
    gray = image.convert("L")
    if ImageStat.Stat(gray).mean[0] < 128:
        gray = ImageOps.invert(gray)
    gray = ImageOps.autocontrast(gray)
    patterns = {"rate": r"\d{1,3}\.\d%", "average": r"\d{1,4}\.\d", "count": r"\d{1,7}"}
    whitelist = {"rate": "0123456789.%", "average": "0123456789.", "count": "0123456789"}
    readings: dict[str, list[float]] = {}
    with PyTessBaseAPI(path=str(DATA_DIR), lang="eng", psm=PSM.SINGLE_LINE) as api:
        api.SetVariable("tessedit_char_whitelist", whitelist[kind])
        # Smaller sharpened crops preserve faint decimal points. The larger
        # unsharpened versions help separate narrow 1s, 7s and 4s.
        last_size = (60, 1.5, None) if kind == "average" else (48, 1.8, None)
        variants = [(32, 1.5, "sharpen"), (32, 1.25, "sharpen"), (48, 1.5, None), last_size]
        # Extra passes for full-resolution phone captures. Wide crops separate
        # touching digits, while a square crop keeps a faint decimal visible.
        extra = {
            "count": [(48, 2, None), (56, 1.6, None), (60, 1.5, None)],
            "rate": [(48, 2, None), (64, 2, None), (32, 1.8, "binary"), (64, 1.8, "binary")],
            "average": [(48, 1, None), (40, 1.5, None), (56, 1.6, None), (40, 1.25, None),
                        (40, 1.5, "binary"), (64, 1.8, "binary")],
        }
        for index, (height, stretch, transform) in enumerate(variants + extra[kind]):
            if index == len(variants) and any(len(scores) >= votes for scores in readings.values()):
                break
            width = max(1, round(gray.width * stretch * height / gray.height))
            tile = gray.resize((width, height), Image.Resampling.BICUBIC)
            if transform == "binary":
                tile = tile.point(lambda pixel: 255 if pixel > 150 else 0)
            elif transform == "sharpen":
                tile = tile.filter(ImageFilter.UnsharpMask(radius=2, percent=170))
            api.SetImage(tile)
            text = api.GetUTF8Text().strip()
            confidence = api.MeanTextConf() / 100
            if confidence < 0.7 or not re.fullmatch(patterns[kind], text):
                continue
            if kind == "rate" and float(text[:-1]) > 100:
                continue
            readings.setdefault(text, []).append(confidence)
    winners = [text for text, scores in readings.items() if len(scores) >= votes]
    if len(winners) != 1:
        return None
    text = winners[0]
    return text, max(readings[text])


def read_tile(image: Image.Image, *, decimal: bool, digits: int | None = None) -> tuple[str, float] | None:
    """Re-read one cropped number. Widen the game's narrow display digits."""
    gray = image.convert("L")
    if ImageStat.Stat(gray).mean[0] < 128:
        gray = ImageOps.invert(gray)
    wide = gray.resize((round(gray.width * 1.5), gray.height), Image.Resampling.BICUBIC)
    with PyTessBaseAPI(path=str(DATA_DIR), lang="eng", psm=PSM.SINGLE_LINE) as api:
        api.SetVariable("tessedit_char_whitelist", "0123456789." if decimal else "0123456789")
        variants = [wide, gray]
        if digits and wide.height < 100:
            variants.append(gray.resize((round(gray.width * 156 / gray.height), 104)))
        for variant in variants:
            api.SetImage(variant)
            text = api.GetUTF8Text().strip()
            confidence = api.MeanTextConf() / 100
            pattern = r"\d{1,3}\.\d{1,2}" if decimal else r"\d{1,7}"
            if confidence >= 0.7 and re.fullmatch(pattern, text) and (not digits or len(text) == digits):
                return text, confidence
    return None


def read_count(image: Image.Image, digits: int) -> tuple[str, float] | None:
    return read_tile(image, decimal=False, digits=digits)


class TesseractReader:
    def __init__(self) -> None:
        # Validate the bundled weights at warmup. Each scan owns its own native
        # context so that learning and image buffers never leak across users.
        with self._context():
            pass

    @staticmethod
    def _context() -> PyTessBaseAPI:
        return PyTessBaseAPI(path=str(DATA_DIR), lang="eng", psm=PSM.SPARSE_TEXT)

    def readtext(self, array: np.ndarray, **kwargs: Any) -> list[tuple]:
        gray = Image.fromarray(array).convert("L")
        if ImageStat.Stat(gray).mean[0] < 128:
            gray = ImageOps.invert(gray)
        with self._context() as api:
            api.SetImage(gray)
            api.Recognize()
            iterator = api.GetIterator()
            words = []
            while iterator and not iterator.Empty(RIL.WORD):
                text = iterator.GetUTF8Text(RIL.WORD).strip()
                confidence = iterator.Confidence(RIL.WORD) / 100
                x1, y1, x2, y2 = iterator.BoundingBox(RIL.WORD)
                box = [(x1, y1), (x2, y1), (x2, y2), (x1, y2)]
                words.append((box, text, confidence))
                if not iterator.Next(RIL.WORD):
                    break
            return words
