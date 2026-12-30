import copy
import io
import re
from collections.abc import Callable, Iterator
from datetime import datetime
from pathlib import Path
from typing import Any

import httpx
import numpy as np
import pytest
from fastapi.testclient import TestClient
from PIL import Image

from app.config import get_settings
from app.core.ocr import Token
from app.main import create_app
from app.ml.model import reset_model_cache
from app.schemas.analysis import AppError

Extractor = Callable[[Image.Image, Callable[[list[Token]], bool]], list[Token]]

CONFIDENCE = 0.9
CHAR_WIDTH = 12.0
TOKEN_HEIGHT = 24.0
ROW_GAP = 60.0
LABEL_X = 100.0
VALUE_X = 360.0
HISTORY_Y = 700.0
MEGABYTE = 1024 * 1024
PNG_MAGIC = b"\x89PNG\r\n\x1a\n"
JPEG_MAGIC = b"\xff\xd8\xff"

TOP_LEVEL_KEYS = {
    "analysis_id",
    "created_at",
    "scan_time_seconds",
    "filename",
    "meta",
    "stats",
    "radar",
    "comparison",
    "kd_trend",
    "probabilities",
    "verdict",
    "reasons",
}
META_KEYS = {
    "game_mode",
    "region",
    "perspective",
    "model_source",
    "low_sample",
    "imputed_fields",
    "ocr_mean_confidence",
    "reviewed",
    "ratio_label",
}
STATS_KEYS = {"avg_assists", "most_finishes", "accuracy_pct", "ar_play", "matches", "kd_ratio", "headshot_pct", "wins", "top10", "damage"}
RADAR_KEYS = ["headshot_rate", "accuracy", "win_rate", "top10_rate", "damage_match"]
COMPARISON_KEYS = ["headshot_pct", "accuracy_pct"]
COMPARISON_ITEM_KEYS = {"key", "label", "value", "unit", "normal", "fill", "estimated"}
VERDICT_KEYS = {"message", "level", "label", "title", "confidence"}
REASON_KEYS = {"key", "icon", "text"}
ICONS = {"crosshair", "bolt", "trend"}
CHEAT_KEYS = {"aimbot", "recoil_script", "wallhack"}

FORM_FIELDS = {"game_mode": "Squad", "region": "Asia", "perspective": "Classic (TPP)"}

EXAMPLE_ROWS: list[tuple[str, str | None]] = [
    ("Matches", "284"),
    ("K/D Ratio", "12.6"),
    ("Headshot %", "78.4%"),
    ("Wins", "112"),
    ("Top 10", "215"),
    ("Damage", "2573"),
]

TYPICAL_ROWS: list[tuple[str, str | None]] = [
    ("Matches", "300"),
    ("K/D Ratio", "2.0"),
    ("Headshot %", "25.0%"),
    ("Wins", "15"),
    ("Top 10", "75"),
    ("Damage", "450"),
    ("Accuracy", "15.0%"),
    ("Avg Assists", "1.5"),
    ("Most Eliminations", "11"),
]

LOW_SAMPLE_ROWS: list[tuple[str, str | None]] = [
    ("Matches", "10"),
    ("K/D Ratio", "12.6"),
    ("Headshot %", "78.4%"),
    ("Wins", "4"),
    ("Top 10", "6"),
    ("Damage", "2573"),
]

KD_HISTORY: list[float] = [2.5, 3.1, 3.4, 3.3, 4.0, 5.2, 12.6]


def make_token(text: str, x: float, y: float, width: float | None = None) -> Token:
    span = width if width is not None else max(len(text), 1) * CHAR_WIDTH
    return Token(
        text=text,
        confidence=CONFIDENCE,
        x1=x,
        y1=y,
        x2=x + span,
        y2=y + TOKEN_HEIGHT,
    )


def stats_tokens(rows: list[tuple[str, str | None]]) -> list[Token]:
    tokens: list[Token] = []
    y = 100.0
    for label, value in rows:
        if value is None:
            continue
        tokens.append(make_token(label, LABEL_X, y))
        tokens.append(make_token(value, VALUE_X, y))
        y += ROW_GAP
    return tokens


def history_tokens(values: list[float]) -> list[Token]:
    tokens = [make_token("Last 7 Days", LABEL_X, HISTORY_Y, width=200.0)]
    for index, value in enumerate(values):
        tokens.append(make_token(str(value), LABEL_X + index * 90.0, HISTORY_Y + 50.0, width=50.0))
    return tokens


def without(rows: list[tuple[str, str | None]], label: str) -> list[tuple[str, str | None]]:
    return [row for row in rows if row[0] != label]


def noise_image(width: int = 360, height: int = 240, seed: int = 7) -> Image.Image:
    generator = np.random.default_rng(seed)
    pixels = generator.integers(0, 256, size=(height, width, 3), dtype=np.uint8)
    return Image.fromarray(pixels)


def solid_image(color: tuple[int, int, int], width: int = 400, height: int = 300) -> Image.Image:
    return Image.new("RGB", (width, height), color)


def encode(image: Image.Image, image_format: str) -> bytes:
    buffer = io.BytesIO()
    image.save(buffer, format=image_format)
    return buffer.getvalue()


def use_extractor(monkeypatch: pytest.MonkeyPatch, extractor: Extractor) -> None:
    monkeypatch.setattr("app.core.ocr.extract_tokens_two_pass", extractor)
    monkeypatch.setattr("app.services.analysis_service.extract_tokens_two_pass", extractor)


def use_tokens(monkeypatch: pytest.MonkeyPatch, tokens: list[Token]) -> None:
    def extractor(
        image: Image.Image, required_present: Callable[[list[Token]], bool]
    ) -> list[Token]:
        return list(tokens)

    use_extractor(monkeypatch, extractor)


def post_analyze(
    client: TestClient,
    data: bytes,
    filename: str = "player_stats.png",
    content_type: str = "image/png",
    fields: dict[str, str] | None = None,
) -> httpx.Response:
    return client.post(
        "/api/analyze",
        files={"file": (filename, data, content_type)},
        data=fields or {},
    )


def error_detail(response: httpx.Response) -> dict[str, Any]:
    body = response.json()
    assert set(body) == {"detail"}
    detail = body["detail"]
    assert isinstance(detail["code"], str)
    assert isinstance(detail["message"], str) and detail["message"]
    return detail


def assert_contract_shape(body: dict[str, Any]) -> None:
    assert set(body) == TOP_LEVEL_KEYS
    assert re.fullmatch(r"[0-9a-f]{12}", body["analysis_id"])
    datetime.fromisoformat(body["created_at"].replace("Z", "+00:00"))
    assert isinstance(body["scan_time_seconds"], (int, float))
    assert body["scan_time_seconds"] >= 0
    assert isinstance(body["filename"], str)
    assert set(body["meta"]) == META_KEYS
    assert set(body["stats"]) == STATS_KEYS

    trained = body["meta"]["model_source"] == "trained"
    assert [item["key"] for item in body["radar"]] == (RADAR_KEYS if trained else [])
    for item in body["radar"]:
        assert set(item) == {"key", "label", "value"}
        assert 0 <= item["value"] <= 100

    assert [item["key"] for item in body["comparison"]] == (
        [key for key in COMPARISON_KEYS if body["stats"][key] is not None] if trained else [])
    for item in body["comparison"]:
        assert set(item) == COMPARISON_ITEM_KEYS
        assert item["unit"] in {"%", "ms"}
        assert 0 <= item["fill"] <= 1
        assert isinstance(item["estimated"], bool)

    assert set(body["verdict"]) == VERDICT_KEYS
    assert body["verdict"]["level"] in {"cheat", "clean", "insufficient"}
    assert body["verdict"]["message"]
    if trained:
        assert set(body["probabilities"]) == CHEAT_KEYS
        assert all(0 <= score <= 100 for score in body["probabilities"].values())
        assert 0 <= body["verdict"]["confidence"] <= 100
    else:
        assert body["probabilities"] is body["verdict"]["confidence"] is None
    assert 1 <= len(body["reasons"]) <= 4
    for reason in body["reasons"]:
        assert set(reason) == REASON_KEYS
        assert reason["icon"] in ICONS


def valid_analysis_payload() -> dict[str, Any]:
    return {
        "analysis_id": "a1b2c3d4e5f6",
        "created_at": "2026-11-04T10:00:00Z",
        "scan_time_seconds": 2.3,
        "filename": "player_stats.png",
        "meta": {
            "game_mode": "Squad",
            "region": "Asia",
            "perspective": "Classic (TPP)",
            "model_source": "trained",
            "low_sample": False,
            "imputed_fields": [],
            "ocr_mean_confidence": 0.91,
        },
        "stats": {
            "matches": 284,
            "kd_ratio": 12.6,
            "headshot_pct": 78.4,
            "wins": 112,
            "top10": 215,
            "damage": 2573,
        },
        "radar": [
            {"key": "headshot_rate", "label": "Headshot Rate", "value": 78},
            {"key": "reaction_time", "label": "Reaction Time", "value": 69},
            {"key": "recoil_control", "label": "Recoil Control", "value": 95},
            {"key": "kd_spike", "label": "K/D Spike", "value": 84},
            {"key": "damage_match", "label": "Damage/Match", "value": 86},
        ],
        "comparison": [
            {
                "key": "headshot_rate",
                "label": "Headshot Rate",
                "value": 76.8,
                "unit": "%",
                "normal": 25,
                "fill": 0.768,
                "estimated": False,
            },
            {
                "key": "reaction_time",
                "label": "Reaction Time",
                "value": 94,
                "unit": "ms",
                "normal": 210,
                "fill": 0.313,
                "estimated": True,
            },
            {
                "key": "recoil_control",
                "label": "Recoil Control",
                "value": 95,
                "unit": "%",
                "normal": 60,
                "fill": 0.95,
                "estimated": True,
            },
        ],
        "kd_trend": [
            {"day": f"D{index}", "kd": value} for index, value in enumerate(KD_HISTORY, start=1)
        ],
        "probabilities": {"aimbot": 84, "recoil_script": 38, "wallhack": 9},
        "verdict": {
            "message": "Please play fair.",
            "level": "cheat",
            "label": "AIMBOT",
            "title": "SUSPECTED CHEAT",
            "confidence": 84,
        },
        "reasons": [
            {"key": "headshot", "icon": "crosshair", "text": "Headshot rate far above normal."},
            {"key": "reaction", "icon": "bolt", "text": "Inhuman reaction time."},
            {"key": "kd_jump", "icon": "trend", "text": "Sudden K/D jump in 2 days."},
        ],
    }


@pytest.fixture(autouse=True)
def block_real_ocr(monkeypatch: pytest.MonkeyPatch) -> None:
    def refuse(image: Image.Image, required_present: Callable[[list[Token]], bool]) -> list[Token]:
        raise AssertionError("The OCR engine must be patched in API tests")

    use_extractor(monkeypatch, refuse)


@pytest.fixture
def make_client(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> Iterator[Callable[..., TestClient]]:
    def build(**overrides: str | int) -> TestClient:
        environment: dict[str, str | int] = {
            "WARMUP_OCR": "false",
            "RATE_LIMIT_PER_MINUTE": 1000,
            "MAX_UPLOAD_MB": 8,
            "MODEL_PATH": "app/ml/artifacts/model.joblib",
            "DAMAGE_FIELD_MODE": "average",
            "CHEAT_THRESHOLD": 70,
            "SUSPICIOUS_THRESHOLD": 45,
        }
        environment.update(overrides)
        for name, value in environment.items():
            monkeypatch.setenv(name, str(value))
        get_settings.cache_clear()
        reset_model_cache()
        return TestClient(create_app(), raise_server_exceptions=False)

    yield build
    get_settings.cache_clear()
    reset_model_cache()


@pytest.fixture
def client(make_client: Callable[..., TestClient]) -> TestClient:
    return make_client()


def test_health_reports_status(client: TestClient) -> None:
    response = client.get("/api/health")
    assert response.status_code == 200
    body = response.json()
    assert set(body) == {"status", "ocr_ready", "model_source", "version"}
    assert body["status"] == "ok"
    assert isinstance(body["ocr_ready"], bool)
    assert body["model_source"] == "trained"
    assert body["version"] == "1.0.0"


@pytest.mark.parametrize(
    "filename, content_type, image_format",
    [
        pytest.param("player_stats.png", "image/png", "PNG", id="png"),
        pytest.param("player_stats.jpg", "image/jpeg", "JPEG", id="jpeg"),
        pytest.param("player_stats.JPEG", "image/jpeg", "JPEG", id="jpeg-upper"),
        pytest.param("player_stats.webp", "image/webp", "WEBP", id="webp"),
        pytest.param("player_stats.bmp", "image/bmp", "BMP", id="bmp"),
        pytest.param("player_stats.gif", "image/gif", "GIF", id="gif"),
        pytest.param("player_stats.tif", "image/tiff", "TIFF", id="tiff"),
        pytest.param("player_stats.heic", "image/heic", "HEIF", id="heic"),
        pytest.param("player_stats.avif", "image/avif", "AVIF", id="avif"),
        pytest.param("screenshot", "application/octet-stream", "QOI", id="unknown-mime"),
        pytest.param(".png", "image/png", "WEBP", id="clipboard-wrong-extension"),
    ],
)
def test_example_stats_return_full_contract_response(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
    filename: str,
    content_type: str,
    image_format: str,
) -> None:
    use_tokens(monkeypatch, stats_tokens(EXAMPLE_ROWS))
    response = post_analyze(
        client, encode(noise_image(), image_format), filename, content_type, FORM_FIELDS
    )
    assert response.status_code == 200
    body = response.json()
    assert_contract_shape(body)

    assert body["filename"] == filename
    assert body["meta"]["game_mode"] == "Squad"
    assert body["meta"]["region"] == "Asia"
    assert body["meta"]["perspective"] == "Classic (TPP)"
    assert body["meta"]["model_source"] == "rule"
    assert body["meta"]["low_sample"] is False
    assert body["meta"]["imputed_fields"] == []
    assert body["meta"]["ocr_mean_confidence"] == pytest.approx(CONFIDENCE, abs=0.01)
    assert body["stats"] == {
        "matches": 284,
        "kd_ratio": 12.6,
        "headshot_pct": 78.4,
        "wins": 112,
        "top10": 215,
        "damage": 2573, "avg_assists": None, "accuracy_pct": None, "most_finishes": None, "ar_play": False,
    }
    assert body["kd_trend"] is None

    assert body["verdict"]["level"] == "cheat"
    assert body["verdict"]["label"] == "HARD RULE"
    assert [r["key"] for r in body["reasons"]] == ["headshot_pct"]


def test_typical_stats_return_clean_verdict(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    use_tokens(monkeypatch, stats_tokens(TYPICAL_ROWS))
    response = post_analyze(client, encode(noise_image(), "PNG"), fields=FORM_FIELDS)
    assert response.status_code == 200
    body = response.json()
    assert_contract_shape(body)
    top = max(body["probabilities"].values())
    assert top < 70
    assert body["verdict"]["level"] == "clean"
    assert body["verdict"]["confidence"] == 100 - top
    assert "25% headshot rate" in body["verdict"]["message"]
    assert body["reasons"][0]["key"] == "model"


def test_defaults_apply_when_options_are_omitted(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    use_tokens(monkeypatch, stats_tokens(EXAMPLE_ROWS))
    response = post_analyze(client, encode(noise_image(), "PNG"))
    assert response.status_code == 200
    meta = response.json()["meta"]
    assert meta["game_mode"] == "Squad"
    assert meta["region"] == "Asia"
    assert meta["perspective"] == "Classic (TPP)"


@pytest.mark.parametrize(
    "field, value, expected",
    [
        pytest.param("game_mode", "solo", "Solo", id="solo"),
        pytest.param("game_mode", "DUO", "Duo", id="duo"),
        pytest.param("game_mode", "ultimate royale (ranked)", "Ultimate Royale (Ranked)", id="ultimate"),
        pytest.param("region", "north america", "North America", id="north-america"),
        pytest.param("region", "Middle East", "Middle East", id="middle-east"),
        pytest.param("perspective", "fpp", "Classic (FPP)", id="fpp"),
    ],
)
def test_option_values_are_normalised(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
    field: str,
    value: str,
    expected: str,
) -> None:
    use_tokens(monkeypatch, stats_tokens(EXAMPLE_ROWS))
    response = post_analyze(client, encode(noise_image(), "PNG"), fields={field: value})
    assert response.status_code == 200
    assert response.json()["meta"][field] == expected


@pytest.mark.parametrize(
    "field, value",
    [
        pytest.param("game_mode", "Battle Royale", id="game-mode"),
        pytest.param("region", "Mars", id="region"),
        pytest.param("perspective", "Third Person Deluxe", id="perspective"),
    ],
)
def test_unknown_option_is_rejected(
    client: TestClient, monkeypatch: pytest.MonkeyPatch, field: str, value: str
) -> None:
    use_tokens(monkeypatch, stats_tokens(EXAMPLE_ROWS))
    response = post_analyze(client, encode(noise_image(), "PNG"), fields={field: value})
    assert response.status_code == 422
    assert error_detail(response)["code"] == "invalid_request"


def test_missing_file_is_rejected(client: TestClient) -> None:
    response = client.post("/api/analyze", data={"game_mode": "Squad"})
    assert response.status_code == 422
    assert error_detail(response)["code"] == "invalid_request"


@pytest.mark.parametrize(
    "filename, content_type, data",
    [
        pytest.param("notes.txt", "text/plain", b"just some plain text", id="text"),
        pytest.param("anim.gif", "image/gif", b"not a gif", id="fake-gif"),
        pytest.param("drawing.svg", "image/svg+xml", b"<svg></svg>", id="svg"),
        pytest.param("drawing.eps", "image/eps", b"%!PS-Adobe-3.0 EPSF-3.0", id="eps"),
        pytest.param("doc.pdf", "application/pdf", b"%PDF-1.4\n%%EOF\n", id="pdf"),
        pytest.param("disguised.png", "image/png", b"text pretending to be an image", id="disguised"),
    ],
)
def test_unsupported_file_type_is_rejected(
    client: TestClient, filename: str, content_type: str, data: bytes
) -> None:
    response = post_analyze(client, data, filename, content_type)
    assert response.status_code == 415
    assert error_detail(response)["code"] == "invalid_file_type"


def test_animated_gif_uses_first_frame(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    buffer = io.BytesIO()
    first = noise_image().quantize()
    first.save(buffer, format="GIF", save_all=True, append_images=[solid_image((0, 0, 0), 360, 240)])

    def extractor(image, required_present):
        assert image.mode == "RGB"
        assert image.tobytes() == first.convert("RGB").tobytes()
        return stats_tokens(EXAMPLE_ROWS)

    use_extractor(monkeypatch, extractor)
    response = post_analyze(client, buffer.getvalue(), "stats.gif", "image/gif")
    assert response.status_code == 200


def test_transparent_pixels_cannot_supply_stats(client: TestClient) -> None:
    image = noise_image()
    image.putalpha(0)
    response = post_analyze(client, encode(image, "PNG"))
    assert error_detail(response)["code"] == "blank_image"


def test_high_contrast_two_color_gif_is_not_blank(client, monkeypatch):
    use_tokens(monkeypatch, stats_tokens(EXAMPLE_ROWS))
    data = encode(noise_image().convert("1"), "GIF")
    assert post_analyze(client, data, "mono.gif", "image/gif").status_code == 200


def test_oversized_dimensions_rejected_before_pixel_load(client: TestClient) -> None:
    response = post_analyze(client, encode(solid_image((0, 0, 0), 8001, 200), "PNG"))
    assert error_detail(response)["code"] == "invalid_image"


def test_live_frontend_preflight_allowed(make_client: Callable[..., TestClient]) -> None:
    from app.config import Settings

    origin = "https://ml-based-bgmi-project.vercel.app"
    client = make_client(CORS_ORIGINS=",".join(Settings.model_fields["cors_origins"].default))
    response = client.options("/api/analyze", headers={
        "Origin": origin, "Access-Control-Request-Method": "POST",
    })
    assert response.headers["access-control-allow-origin"] == origin


def test_oversized_upload_is_rejected(make_client: Callable[..., TestClient]) -> None:
    client = make_client(MAX_UPLOAD_MB=1)
    data = PNG_MAGIC + bytes(2 * MEGABYTE)
    response = post_analyze(client, data, "huge.png", "image/png")
    assert response.status_code == 413
    assert error_detail(response)["code"] == "file_too_large"


@pytest.mark.parametrize(
    "filename, content_type, data",
    [
        pytest.param("broken.png", "image/png", PNG_MAGIC + b"not really png data" * 40, id="png"),
        pytest.param("broken.jpg", "image/jpeg", JPEG_MAGIC + b"not really jpeg data" * 40, id="jpeg"),
        pytest.param(
            "truncated.png",
            "image/png",
            encode(noise_image(), "PNG")[:200],
            id="truncated-png",
        ),
    ],
)
def test_corrupt_image_is_rejected(
    client: TestClient, filename: str, content_type: str, data: bytes
) -> None:
    response = post_analyze(client, data, filename, content_type)
    assert response.status_code == 400
    assert error_detail(response)["code"] == "invalid_image"


def test_undersized_image_is_rejected(client: TestClient) -> None:
    response = post_analyze(client, encode(noise_image(120, 80), "PNG"))
    assert response.status_code == 400
    assert error_detail(response)["code"] == "invalid_image"


@pytest.mark.parametrize(
    "color, image_format, filename, content_type",
    [
        pytest.param((0, 0, 0), "PNG", "black.png", "image/png", id="black-png"),
        pytest.param((128, 128, 128), "PNG", "gray.png", "image/png", id="gray-png"),
        pytest.param((255, 255, 255), "JPEG", "white.jpg", "image/jpeg", id="white-jpeg"),
    ],
)
def test_solid_colour_image_is_rejected_as_blank(
    client: TestClient,
    color: tuple[int, int, int],
    image_format: str,
    filename: str,
    content_type: str,
) -> None:
    response = post_analyze(client, encode(solid_image(color), image_format), filename, content_type)
    assert response.status_code == 400
    assert error_detail(response)["code"] == "blank_image"


def test_missing_headshot_reports_insufficient_stats(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    use_tokens(monkeypatch, stats_tokens(without(EXAMPLE_ROWS, "Headshot %")))
    response = post_analyze(client, encode(noise_image(), "PNG"))
    assert response.status_code == 422
    detail = error_detail(response)
    assert detail["code"] == "insufficient_stats"
    assert "headshot_pct" in detail["missing_fields"]


def test_missing_kd_reports_insufficient_stats(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    use_tokens(monkeypatch, stats_tokens(without(TYPICAL_ROWS, "K/D Ratio")))
    response = post_analyze(client, encode(noise_image(), "PNG"))
    assert response.status_code == 422
    detail = error_detail(response)
    assert detail["code"] == "insufficient_stats"
    assert "kd_ratio" in detail["missing_fields"]
    assert detail["partial_stats"]["matches"] == 300
    assert "kd_ratio" not in detail["partial_stats"]
    review = {"stats": {**detail["partial_stats"], "kd_ratio": 3.48}, "ratio_label": "F/D"}
    response = client.post("/api/review", json=review)
    assert response.status_code == 200
    result = response.json()
    assert_contract_shape(result)
    assert result["meta"]["reviewed"] is True
    assert result["meta"]["ocr_mean_confidence"] is None
    assert result["meta"]["ratio_label"] == "F/D"
    assert all(result["stats"][k] == v for k, v in review["stats"].items())
    assert client.post("/api/report", json=result).content.startswith(b"%PDF")


@pytest.mark.parametrize("bad", [
    {"matches": -1}, {"matches": 1.5}, {"most_finishes": 1.5}, {"avg_assists": -1}, {"accuracy_pct": 101}, {"wins": 81}, {"kd_ratio": -1}, {"wins": 10, "top10": 8},
    {"top10": 85}, {"headshot_pct": 101}, {"damage": -1}, {"matches": True},
])
def test_review_rejects_invalid_stats(client: TestClient, bad: dict) -> None:
    stats = {"matches": 80, "kd_ratio": 3.48, "headshot_pct": 0.5, **bad}
    response = client.post("/api/review", json={"stats": stats, "ratio_label": "K/D"})
    assert response.status_code == 422
    assert error_detail(response)["code"] == "invalid_request"


def test_fd_analysis_preserves_label_and_fractional_damage(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    use_tokens(monkeypatch, stats_tokens([
        ("Matches Played", "123"), ("F/D Ratio", "3.75"), ("Headshot Rate", "12.8%"),
        ("AVG Damage", "644.7"), ("Wins", "7"), ("Top 10", "39"),
        ("Accuracy", "15.2%"), ("Avg Assists", "1.1"), ("Most Eliminations", "14"),
    ]))
    response = post_analyze(client, encode(noise_image(), "PNG"))
    assert response.status_code == 200
    result = response.json()
    assert result["meta"]["ratio_label"] == "F/D"
    assert result["meta"]["reviewed"] is False
    assert result["stats"]["kd_ratio"] == 3.75
    assert result["stats"]["damage"] == 644.7


def test_no_readable_text_reports_every_missing_field(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    use_tokens(monkeypatch, [])
    response = post_analyze(client, encode(noise_image(), "PNG"))
    assert response.status_code == 422
    detail = error_detail(response)
    assert detail["code"] == "insufficient_stats"
    assert set(detail["missing_fields"]) == STATS_KEYS - {"ar_play"}


def test_conflicting_values_must_be_corrected_before_scoring(client, monkeypatch):
    rows = TYPICAL_ROWS[:3] + [("Wins", "10"), ("Top 10", "7"), ("Avg Damage", "13318")] + TYPICAL_ROWS[6:]
    use_tokens(monkeypatch, stats_tokens(rows))
    response = post_analyze(client, encode(noise_image(), "PNG"))
    assert response.status_code == 422
    detail = error_detail(response)
    assert detail["missing_fields"] == ["wins", "top10", "damage"]
    assert set(detail["partial_stats"]) == {"matches", "kd_ratio", "headshot_pct", "accuracy_pct", "avg_assists", "most_finishes"}
    reviewed = client.post("/api/review", json={"stats": detail["partial_stats"], "ratio_label": "K/D"})
    assert reviewed.status_code == 422
    assert error_detail(reviewed)["missing_fields"] == ["wins", "top10", "damage"]


@pytest.mark.parametrize("index,field", enumerate([
    "matches", "kd_ratio", "headshot_pct", "wins", "top10", "damage", "accuracy_pct", "avg_assists", "most_finishes"
]))
def test_each_missing_stat_requires_review_before_model_scoring(
    client: TestClient, monkeypatch: pytest.MonkeyPatch, index: int, field: str
) -> None:
    rows = TYPICAL_ROWS[:index] + TYPICAL_ROWS[index + 1:]
    use_tokens(monkeypatch, stats_tokens(rows))
    response = post_analyze(client, encode(noise_image(), "PNG"))
    assert response.status_code == 422
    detail = error_detail(response)
    assert detail["missing_fields"] == [field]
    assert set(detail["partial_stats"]) == STATS_KEYS - {"ar_play", field}
    payload = {"stats": detail["partial_stats"], "ratio_label": "F/D", "game_mode": "Ultimate Royale (Ranked)"}
    assert client.post("/api/review", json=payload).status_code == 422
    payload["stats"][field] = 300 if field == "matches" else 75 if field == "top10" else 0
    reviewed = client.post("/api/review", json=payload)
    assert reviewed.status_code == 200
    assert reviewed.json()["meta"]["imputed_fields"] == []
    assert reviewed.json()["meta"]["game_mode"] == "Ultimate Royale (Ranked)"


def test_low_sample_returns_need_more_data(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    use_tokens(monkeypatch, stats_tokens(LOW_SAMPLE_ROWS))
    response = post_analyze(client, encode(noise_image(), "PNG"))
    assert response.status_code == 200
    body = response.json()
    assert_contract_shape(body)
    assert body["meta"]["low_sample"] is True
    assert body["verdict"]["level"] == "insufficient"
    assert body["verdict"]["title"] == "NEED MORE DATA"
    assert body["verdict"]["label"] == "NONE"
    assert body["verdict"]["confidence"] is body["probabilities"] is None
    assert body["reasons"] and body["reasons"][0]["key"] == "low_sample"


def test_missing_model_cannot_fabricate_a_verdict(make_client, tmp_path):
    client = make_client(MODEL_PATH=str(tmp_path / "missing.joblib"))
    assert client.get("/api/health").json()["model_source"] == "unavailable"
    response = client.post("/api/review", json={"ratio_label": "F/D", "stats": {
        "matches": 70, "kd_ratio": 6, "headshot_pct": 17, "accuracy_pct": 14, "wins": 3,
        "top10": 30, "damage": 720, "avg_assists": 1.3, "most_finishes": 17}})
    assert response.status_code == 503
    assert error_detail(response)["code"] == "internal_error"


def test_seven_day_history_becomes_kd_trend(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    use_tokens(monkeypatch, stats_tokens(EXAMPLE_ROWS) + history_tokens(KD_HISTORY))
    response = post_analyze(client, encode(noise_image(), "PNG"))
    assert response.status_code == 200
    body = response.json()
    assert_contract_shape(body)
    assert [point["day"] for point in body["kd_trend"]] == [f"D{index}" for index in range(1, 8)]
    assert [point["kd"] for point in body["kd_trend"]] == pytest.approx(KD_HISTORY)
    assert [r["key"] for r in body["reasons"]] == ["headshot_pct"]


def test_ocr_failure_uses_error_contract(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    def failing(image: Image.Image, required_present: Callable[[list[Token]], bool]) -> list[Token]:
        raise AppError(code="ocr_failed", message="The text could not be read.", status_code=422)

    use_extractor(monkeypatch, failing)
    response = post_analyze(client, encode(noise_image(), "PNG"))
    assert response.status_code == 422
    assert error_detail(response)["code"] == "ocr_failed"


def test_unexpected_failure_never_leaks_internals(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    def exploding(image: Image.Image, required_present: Callable[[list[Token]], bool]) -> list[Token]:
        raise RuntimeError("secret internal detail")

    use_extractor(monkeypatch, exploding)
    response = post_analyze(client, encode(noise_image(), "PNG"))
    assert response.status_code == 500
    assert error_detail(response)["code"] == "internal_error"
    assert "secret internal detail" not in response.text


def test_report_for_analysis_response_returns_pdf(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    use_tokens(monkeypatch, stats_tokens(EXAMPLE_ROWS) + history_tokens(KD_HISTORY))
    analysis = post_analyze(client, encode(noise_image(), "PNG"), fields=FORM_FIELDS)
    assert analysis.status_code == 200
    payload = analysis.json()
    response = client.post("/api/report", json=payload)
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("application/pdf")
    assert response.headers["content-disposition"] == (
        f'attachment; filename="cheatcheck-report-{payload["analysis_id"]}.pdf"'
    )
    assert response.content.startswith(b"%PDF")
    assert response.content.rstrip().endswith(b"%%EOF")


def test_report_for_contract_payload_returns_pdf(client: TestClient) -> None:
    payload = valid_analysis_payload()
    response = client.post("/api/report", json=payload)
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("application/pdf")
    assert response.headers["content-disposition"] == (
        'attachment; filename="cheatcheck-report-a1b2c3d4e5f6.pdf"'
    )
    assert response.content.startswith(b"%PDF")


def test_report_handles_sparse_payload_and_hostile_filename(client: TestClient) -> None:
    payload = copy.deepcopy(valid_analysis_payload())
    payload["filename"] = '<b>&"quoted"</b>' + "x" * 150 + ".png"
    payload["stats"].update({"wins": None, "top10": None, "damage": None})
    payload["kd_trend"] = None
    payload["reasons"] = []
    payload["verdict"] = {
        "level": "clean",
        "label": "NONE",
        "title": "NO CHEAT DETECTED",
        "confidence": 96,
        "message": "Great work!",
    }
    payload["probabilities"] = {"aimbot": 4, "recoil_script": 4, "wallhack": 1}
    payload["meta"]["imputed_fields"] = ["wins", "top10", "damage"]
    payload["meta"]["low_sample"] = True
    response = client.post("/api/report", json=payload)
    assert response.status_code == 200
    assert response.content.startswith(b"%PDF")


def test_report_rejects_invalid_body(client: TestClient) -> None:
    response = client.post("/api/report", json={"unexpected": True})
    assert response.status_code == 422
    assert error_detail(response)["code"] == "invalid_request"


def test_rate_limit_returns_429_after_limit(make_client: Callable[..., TestClient]) -> None:
    limit = 3
    client = make_client(RATE_LIMIT_PER_MINUTE=limit)
    headers = {"X-Forwarded-For": "203.0.113.50"}
    responses = [client.post("/api/analyze", headers=headers) for _ in range(limit + 2)]
    codes = [response.status_code for response in responses]

    assert 429 not in codes[:limit]
    assert codes[limit] == 429
    assert codes[limit + 1] == 429

    blocked = responses[limit]
    assert error_detail(blocked)["code"] == "rate_limited"
    assert int(blocked.headers["retry-after"]) >= 1

    assert client.get("/api/health", headers=headers).status_code == 200
    other = client.post("/api/analyze", headers={"X-Forwarded-For": "203.0.113.51"})
    assert other.status_code != 429


@pytest.mark.parametrize("matches", [0, 1, 19, 20, 24, 25, 50, 51])
def test_review_priority_and_rule_pdf(client, matches, monkeypatch):
    def forbidden():
        raise AssertionError("Model must not load on a short circuit")
    monkeypatch.setattr("app.services.analysis_service.load_model", forbidden)
    stats = dict(matches=matches, kd_ratio=35, headshot_pct=.4, accuracy_pct=.3, most_finishes=80)
    response = client.post("/api/review", json={"stats": stats, "ratio_label": "F/D"})
    assert response.status_code == 200
    body = response.json()
    assert_contract_shape(body)
    assert body["stats"]["accuracy_pct"] == 30 and body["stats"]["headshot_pct"] == 40
    assert body["probabilities"] is None and body["verdict"]["confidence"] is None
    if matches < 20:
        assert body["verdict"]["title"] == "NEED MORE DATA"
        assert [r["key"] for r in body["reasons"]] == ["low_sample"]
    else:
        assert body["verdict"]["title"] == "CHEATER"
        expected = {"kd_ratio", "most_finishes"}
        if matches >= 25:
            expected.add("accuracy_pct")
        if matches > 50:
            expected.add("headshot_pct")
        assert {r["key"] for r in body["reasons"]} == expected
    assert client.post("/api/report", json=body).content.startswith(b"%PDF")


def test_missing_values_and_explicit_units(client):
    def review(stats):
        return client.post("/api/review", json={"stats": stats, "ratio_label": "F/D", "percentage_unit": "percent"})
    assert review({"matches": 12}).json()["meta"]["model_source"] == "none"
    assert review({"matches": 20, "most_finishes": 80}).json()["meta"]["model_source"] == "rule"
    assert review({"matches": 22}).status_code == 422
    result = review(dict(matches=66, kd_ratio=2, headshot_pct=.4, accuracy_pct=.3, wins=5, top10=20,
                         damage=420, avg_assists=1, most_finishes=10)).json()
    assert result["stats"]["headshot_pct"] == .4 and result["meta"]["model_source"] == "trained"


def test_ocr_rule_with_missing_core_and_lost_decimal_review(client, monkeypatch):
    use_tokens(monkeypatch, stats_tokens([("Matches", "25"), ("Accuracy", "0.3")]))
    response = post_analyze(client, encode(noise_image(), "PNG"))
    assert response.json()["meta"]["model_source"] == "rule"
    use_tokens(monkeypatch, stats_tokens(without(TYPICAL_ROWS, "Accuracy") + [("Accuracy", "300")]))
    failed = post_analyze(client, encode(noise_image(), "PNG"))
    assert failed.status_code == 422
    assert "accuracy_pct" in error_detail(failed)["missing_fields"]
