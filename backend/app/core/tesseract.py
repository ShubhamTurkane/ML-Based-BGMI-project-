"""English OCR for smaller deployments. The trained classifier is shared with EasyOCR."""

from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image, ImageOps, ImageStat
from tesserocr import PSM, RIL, PyTessBaseAPI

DATA_DIR = Path(__file__).with_name("tessdata")


def read_count(image: Image.Image) -> tuple[str, float] | None:
    """Use digit-only recognition for a single ambiguous count, never a ratio."""
    gray = image.convert("L")
    if ImageStat.Stat(gray).mean[0] < 128:
        gray = ImageOps.invert(gray)
    with PyTessBaseAPI(path=str(DATA_DIR), lang="eng", psm=PSM.SINGLE_LINE) as api:
        api.SetVariable("tessedit_char_whitelist", "0123456789")
        api.SetImage(gray)
        text = api.GetUTF8Text().strip()
        confidence = api.MeanTextConf() / 100
        if text.isdigit() and confidence >= 0.7:
            return text, confidence
    return None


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
