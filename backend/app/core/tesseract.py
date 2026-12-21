"""English OCR for smaller deployments. The trained classifier is shared with EasyOCR."""

from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image, ImageOps, ImageStat
from tesserocr import PSM, RIL, PyTessBaseAPI

DATA_DIR = Path(__file__).with_name("tessdata")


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
                # Keep the 10 in "Top 10" out of the parser's numeric candidates.
                if words and words[-1][1].lower() == "top" and text in {"10", "10s"}:
                    previous, _, previous_confidence = words[-1]
                    if 0 <= x1 - previous[1][0] < 2 * (y2 - y1) and previous[0][1] < y2 and previous[2][1] > y1:
                        words.pop()
                        x1, y1 = previous[0][0], min(previous[0][1], y1)
                        y2 = max(previous[2][1], y2)
                        text = "Top 10"
                        confidence = min(confidence, previous_confidence)
                box = [(x1, y1), (x2, y1), (x2, y2), (x1, y2)]
                words.append((box, text, confidence))
                if not iterator.Next(RIL.WORD):
                    break
            return words
