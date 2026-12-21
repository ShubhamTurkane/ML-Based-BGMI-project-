"""Serve the health, analyze, review and report routes on the Vite deployment."""

import os

os.environ.setdefault("OCR_ENGINE", "tesseract")

from app.main import app

__all__ = ["app"]
