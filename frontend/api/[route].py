"""Serve /api/health, /api/analyze and /api/report on the Vite deployment."""

import os

os.environ.setdefault("OCR_ENGINE", "tesseract")

from app.main import app

__all__ = ["app"]
