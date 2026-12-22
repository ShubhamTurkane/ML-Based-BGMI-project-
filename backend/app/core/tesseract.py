"""English OCR for smaller deployments. The trained classifier is shared with EasyOCR."""

import re
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image, ImageOps, ImageStat
from tesserocr import PSM, RIL, PyTessBaseAPI

DATA_DIR = Path(__file__).with_name("tessdata")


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
