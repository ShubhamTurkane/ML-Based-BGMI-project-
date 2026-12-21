"""Exercise the production OCR path with a synthetic, fully known stats screen."""

import io
from pathlib import Path

import reportlab
from fastapi.testclient import TestClient
from PIL import Image, ImageDraw, ImageFont

from app.config import get_settings
from app.core import ocr
from app.main import create_app
from app.ml.model import reset_model_cache


def test_split_top10_label_is_joined_in_reading_order():
    top = ocr.Token("Top", 0.97, 67, 330, 140, 375)
    ten = ocr.Token("10", 0.98, 139, 335, 180, 373)
    value = ocr.Token("72", 0.88, 515, 335, 560, 373)
    ordered = ocr.sort_reading_order([ten, value, top])
    assert [t.text for t in ocr.join_top10_labels(ordered)] == ["Top 10", "72"]
    assert ocr.join_top10_labels([top, ocr.Token("10", 0.9, 515, 335, 560, 373)])[0] == top
    played = ocr.Token("Played", 0.9, 5, 343, 60, 380)
    labels = ocr.join_top10_labels([ten, played, top, value])
    assert [t.text for t in labels] == ["Played", "Top 10", "72"]


def test_only_ambiguous_counts_under_headers_are_retried(monkeypatch):
    from app.core import tesseract

    image = Image.new("RGB", (600, 300))
    tokens = [ocr.Token("Matches", 0.95, 60, 50, 180, 84),
              ocr.Token("oO", 0.2, 86, 123, 150, 176),
              ocr.Token("oO", 0.9, 486, 123, 550, 176)]
    monkeypatch.setattr(tesseract, "read_count", lambda crop: ("60", 0.96))
    fixed = ocr.retry_ambiguous_counts(image, tokens)
    assert [t.text for t in fixed] == ["Matches", "60", "oO"]
    assert fixed[1].confidence == 0.96


def test_serverless_scan_and_pdf(monkeypatch):
    monkeypatch.setenv("OCR_ENGINE", "tesseract")
    monkeypatch.setenv("WARMUP_OCR", "false")
    monkeypatch.setattr(ocr, "_engine", None)
    get_settings.cache_clear()
    reset_model_cache()
    try:
        image = Image.new("RGB", (860, 520), (26, 35, 53))
        draw = ImageDraw.Draw(image)
        font = ImageFont.truetype(str(Path(reportlab.__file__).parent / "fonts" / "VeraBd.ttf"), 34)
        rows = [("Matches", "284"), ("K/D Ratio", "2.64"), ("Headshot %", "12.5%"),
                ("Wins", "14"), ("Top 10", "72"), ("Damage", "485")]
        for i, (name, value) in enumerate(rows):
            draw.text((70, 40 + i * 74), name, font=font, fill="white")
            draw.text((520, 40 + i * 74), value, font=font, fill="white")
        data = io.BytesIO()
        image.save(data, format="WEBP")
        with TestClient(create_app()) as client:
            response = client.post("/api/analyze", files={"file": ("stats.webp", data.getvalue(), "image/webp")})
            assert response.status_code == 200
            result = response.json()
            assert result["stats"] == dict(matches=284, kd_ratio=2.64, headshot_pct=12.5,
                                           wins=14, top10=72, damage=485)
            assert result["meta"]["model_source"] == "trained"
            assert client.get("/api/health").json()["ocr_ready"]
            assert client.post("/api/report", json=result).content.startswith(b"%PDF")
    finally:
        reset_model_cache()
        get_settings.cache_clear()
