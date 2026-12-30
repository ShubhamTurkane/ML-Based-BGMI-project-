"""Exercise the production OCR path with a synthetic, fully known stats screen."""

import io
from pathlib import Path
from unittest.mock import MagicMock

import pytest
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
    monkeypatch.setattr(tesseract, "read_count", lambda crop, digits: ("60", 0.96))
    fixed = ocr.retry_ambiguous_counts(image, tokens)
    assert [t.text for t in fixed] == ["Matches", "60", "oO"]
    assert fixed[1].confidence == 0.96


def test_split_english_summary_row_recovers_ambiguous_numbers(monkeypatch):
    from app.core import tesseract
    from app.core.parser import parse_stats

    headers = [("Matches", 10, 65), ("Played", 70, 111), ("Wins", 218, 254),
               ("Top", 391, 410), ("10", 412, 426), ("Eliminations", 554, 626),
               ("F/D", 740, 763), ("Ratio", 767, 803)]
    tokens = [ocr.Token(name, 0.95, left, 10, right, 26) for name, left, right in headers]
    tokens.extend([ocr.Token(text, 0.65, left, 40, right, 75)
                   for text, left, right in [("q2", 43, 80), ("10", 220, 250), ("73", 390, 430),
                                             ("B71", 565, 615), ("71.28", 738, 803)]])
    monkeypatch.setattr(tesseract, "read_count", lambda crop, digits: ({2: "92", 3: "671"}[digits], 0.9))
    monkeypatch.setattr(tesseract, "read_tile", lambda crop, decimal: ("7.29", 0.9))
    fixed = ocr.retry_ambiguous_counts(Image.new("RGB", (860, 120)), ocr.join_stat_headers(tokens))
    parsed = parse_stats(ocr.join_top10_labels(fixed))
    assert (parsed.matches, parsed.kd_ratio, parsed.wins, parsed.top10) == (92, 7.29, 10, 73)
    assert parsed.ratio_label == "F/D"


def test_reread_bgmi_rates_damage_and_eliminations(monkeypatch):
    from app.core import tesseract
    from app.core.parser import parse_stats

    # The first read missed two dots and turned a 7 into a 1. The apparent
    # 4144 eliminations would invalidate both 320 matches and 14.82 F/D.
    tokens = [
        ocr.Token("Matches Played", .96, 10, 10, 110, 26),
        ocr.Token("Eliminations", .95, 150, 10, 240, 26),
        ocr.Token("F/0", .39, 280, 10, 302, 26),
        ocr.Token("Ratio", .91, 306, 10, 348, 26),
        ocr.Token("320", .92, 40, 36, 80, 70),
        ocr.Token("4144", .70, 160, 36, 230, 70),
        ocr.Token("14.82", .96, 280, 36, 347, 70),
        ocr.Token("Headshot Rate", .91, 10, 100, 108, 116),
        ocr.Token("AVE", .87, 150, 100, 178, 116),
        ocr.Token("Damage", .97, 182, 100, 236, 116),
        ocr.Token("Accuracy", .95, 280, 100, 348, 116),
        ocr.Token("126%", .76, 35, 124, 82, 140),
        ocr.Token("24578", .93, 166, 124, 220, 140),
        ocr.Token("112%", .93, 290, 124, 334, 140),
    ]
    # Replay just the native reader's responses, keeping the real vote,
    # alignment, decimal and F/D checks in the test.
    api = MagicMock()
    api.__enter__.return_value = api
    api.MeanTextConf.return_value = 91
    api.GetUTF8Text.side_effect = [
        "444", "4144", "4744", "4744",
        "12.6%", "12.6%", "126%", "12.6%",
        "2457.8", "24578", "2457.8", "24578",
        "17.2%", "17.2%", "17.2%", "17.2%",
    ]
    monkeypatch.setattr(tesseract, "PyTessBaseAPI", lambda **kwargs: api)
    image = Image.new("RGB", (360, 160))
    fixed = ocr.retry_ambiguous_counts(image, ocr.join_stat_headers(tokens))
    parsed = parse_stats(fixed)
    assert (parsed.matches, parsed.kd_ratio, parsed.ratio_label) == (320, 14.82, "F/D")
    assert (parsed.headshot_pct, parsed.damage, parsed.accuracy_pct) == (12.6, 2457.8, 17.2)
    assert not parsed.uncertain


@pytest.mark.parametrize("readings, expected", [
    (["44.5%", "445%", "44.5%", "445%"], 44.5),
    (["44.5%", "445%", "", "445%"], None),
    (["44.5%", "44.5%", "14.5%", "14.5%"], None),
])
def test_missing_headshot_decimal_requires_agreeing_reads(monkeypatch, readings, expected):
    from app.core import tesseract
    from app.core.parser import parse_stats

    api = MagicMock()
    api.__enter__.return_value = api
    api.MeanTextConf.return_value = 90
    responses = iter(readings)
    api.GetUTF8Text.side_effect = lambda: next(responses, "")
    monkeypatch.setattr(tesseract, "PyTessBaseAPI", lambda **kwargs: api)
    tokens = [ocr.Token("Headshot Rate", .95, 10, 10, 110, 26),
              ocr.Token("445%", .64, 38, 34, 82, 50),
              ocr.Token("Headshots", .96, 150, 10, 220, 26),
              ocr.Token("1991", .89, 170, 34, 200, 50)]
    parsed = parse_stats(ocr.retry_ambiguous_counts(Image.new("RGB", (240, 60)), tokens))
    if expected is None:
        assert "headshot_pct" in parsed.uncertain
    else:
        assert not parsed.uncertain and parsed.headshot_pct == expected


def test_second_pass_preserves_verified_damage_only_for_same_digits_and_box(monkeypatch):
    image = Image.new("RGB", (500, 200))
    header = ocr.Token("AVG Damage", .92, 10, 10, 110, 26)
    value = ocr.Token("1447.5", .95, 35, 34, 85, 50)
    first = [header, value]
    second = [header, ocr.Token("14475", .96, 36, 34, 85, 50), ocr.Token("14", .93, 180, 34, 200, 50)]
    monkeypatch.setattr(ocr, "extract_tokens", lambda im: first if im is image else second)
    monkeypatch.setattr(ocr, "preprocess", lambda im, side: (im.copy(), 1.0))
    result = ocr.extract_tokens_two_pass(image, lambda tokens: len(tokens) == 3)
    assert [t.text for t in result] == ["AVG Damage", "1447.5", "14"]
    for wrong in [ocr.Token("1447.9", .95, 35, 34, 85, 50), ocr.Token("1447.5", .95, 190, 34, 240, 50)]:
        assert ocr.preserve_decimals(second, [header, wrong]) == second


def test_failed_second_pass_preserves_partial_stats(monkeypatch):
    from app.schemas.analysis import AppError

    tokens = [ocr.Token("Matches", 0.95, 60, 50, 180, 84)]
    original = Image.new("RGB", (600, 300))

    def read(image):
        if image is original:
            return tokens
        raise AppError("ocr_failed", "Reader failed", 422)

    monkeypatch.setattr(ocr, "extract_tokens", read)
    assert ocr.extract_tokens_two_pass(original, lambda _: False) == tokens


def test_summary_can_recover_more_digits_than_the_original_token(monkeypatch):
    from app.core import tesseract
    from app.core.parser import parse_stats

    tokens = [
        ocr.Token("Matches Played", .97, 0, 10, 105, 26),
        ocr.Token("Wins", .97, 130, 10, 174, 26),
        ocr.Token("Top 10", .97, 220, 10, 270, 26),
        ocr.Token("Eliminations", .93, 319, 10, 409, 26),
        ocr.Token("F/D Ratio", .94, 450, 10, 512, 26),
        ocr.Token("bd", 0, 30, 34, 80, 66), ocr.Token("227", .98, 126, 34, 175, 66),
        ocr.Token("a2", .44, 220, 34, 270, 66), ocr.Token("6209", .58, 325, 34, 404, 66),
        ocr.Token("11.02", .74, 448, 34, 514, 66),
    ]
    numbers = iter(["568", "525", "6259"])
    monkeypatch.setattr(tesseract, "read_stat_tile", lambda *a, **kw: (next(numbers), .96))
    monkeypatch.setattr(tesseract, "read_tile", lambda *a, **kw: ("11.82", .99))
    fixed = ocr.retry_ambiguous_counts(Image.new("RGB", (540, 80)), tokens)
    parsed = parse_stats(fixed)
    assert (parsed.matches, parsed.wins, parsed.top10, parsed.kd_ratio) == (568, 227, 525, 11.02)


def test_misread_fd_label_and_wrong_digit_count_need_corroboration(monkeypatch):
    from app.core import tesseract
    from app.core.parser import parse_stats

    tokens = [
        ocr.Token("Matches Played", .98, 0, 10, 105, 26),
        ocr.Token("Eliminations", .93, 130, 10, 220, 26),
        ocr.Token("FYD Ratio", .55, 260, 10, 350, 26),
        ocr.Token("438", .97, 30, 34, 80, 66),
        ocr.Token("241", .61, 140, 34, 210, 66),
        ocr.Token("21.0", .94, 264, 34, 342, 66),
    ]
    monkeypatch.setattr(tesseract, "read_stat_tile", lambda *a, **kw: ("9241", .88))
    monkeypatch.setattr(tesseract, "read_tile", lambda *a, **kw: ("21.10", .95))
    fixed = ocr.retry_ambiguous_counts(Image.new("RGB", (360, 80)), ocr.join_stat_headers(tokens))
    parsed = parse_stats(fixed)
    assert (parsed.matches, parsed.kd_ratio, parsed.ratio_label) == (438, 21.10, "F/D")


def test_serverless_scan_and_pdf(monkeypatch):
    monkeypatch.setenv("OCR_ENGINE", "tesseract")
    monkeypatch.setenv("WARMUP_OCR", "false")
    monkeypatch.setattr(ocr, "_engine", None)
    get_settings.cache_clear()
    reset_model_cache()
    try:
        image = Image.new("RGB", (860, 740), (26, 35, 53))
        draw = ImageDraw.Draw(image)
        font = ImageFont.truetype(str(Path(reportlab.__file__).parent / "fonts" / "VeraBd.ttf"), 34)
        rows = [("Matches", "284"), ("K/D Ratio", "2.64"), ("Headshot %", "12.5%"),
                ("Wins", "14"), ("Top 10", "72"), ("Damage", "485"),
                ("Accuracy", "14.5%"), ("Avg Assists", "1.5"), ("Most Eliminations", "12")]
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
                                           wins=14, top10=72, damage=485, ar_play=False,
                                           accuracy_pct=14.5, most_finishes=12, avg_assists=1.5)
            assert result["meta"]["model_source"] == "trained"
            assert client.get("/api/health").json()["ocr_ready"]
            assert client.post("/api/report", json=result).content.startswith(b"%PDF")
    finally:
        reset_model_cache()
        get_settings.cache_clear()
