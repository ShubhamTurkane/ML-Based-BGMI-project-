import io
import math

from PIL import Image, ImageOps, ImageStat, UnidentifiedImageError
from pillow_heif import register_heif_opener

from app.config import get_settings
from app.core.rules import MIN_MATCHES, hard_rules
from app.schemas.analysis import AppError, RatioLabel

register_heif_opener()
Image.init()
# Only self-contained raster decoders. Never invoke external document renderers.
RASTER_FORMATS = tuple(
    name for name in Image.OPEN
    if name not in {"EPS", "WMF", "MPEG", "BUFR", "GRIB", "HDF5", "IPTC"}
)
MIN_WIDTH = 300
MIN_HEIGHT = 200
MAX_WIDTH = 8000
MAX_HEIGHT = 8000
BLANK_STD_THRESHOLD = 8.0
MAX_AVERAGE_DAMAGE = 5000.0
REQUIRED_FIELDS = ("matches", "kd_ratio", "headshot_pct", "wins", "top10", "damage",
                   "accuracy_pct", "avg_assists", "most_finishes")

FIELD_RANGES: dict[str, tuple[float, float]] = {
    "kd_ratio": (0.0, 100.0),
    "headshot_pct": (0.0, 100.0),
    "matches": (0.0, 200000.0),
    "accuracy_pct": (0.0, 100.0),
    "avg_assists": (0.0, 100.0),
    "most_finishes": (0.0, 10000.0),
}


def validate_upload(
    filename: str | None,
    content_type: str | None,
    data: bytes,
    max_bytes: int,
) -> Image.Image:
    if not data:
        raise AppError(code="invalid_image", message="Uploaded file is empty.", status_code=400)
    if len(data) > max_bytes:
        raise AppError(
            code="file_too_large",
            message=f"Uploaded file is larger than the {max_bytes / (1024 * 1024):g} MB limit.",
            status_code=413,
        )
    # Camera apps and clipboard uploads can supply a generic MIME type or no suffix.
    # Validate the bytes themselves, regardless of the client-supplied metadata.
    image = decode_image(data)
    try:
        check_dimensions(image)
        check_not_blank(image)
    except Exception:
        image.close()
        raise
    return image


def decode_image(data: bytes) -> Image.Image:
    try:
        # Decode only the initial frame/page. Check the upper bound before loading pixels.
        with Image.open(io.BytesIO(data), formats=RASTER_FORMATS) as source:
            if source.width > MAX_WIDTH or source.height > MAX_HEIGHT:
                check_dimensions(source)
            ImageOps.exif_transpose(source, in_place=True)
            if source.has_transparency_data:
                rgba = source.convert("RGBA")
                background = Image.new("RGB", source.size, "white")
                background.paste(rgba, mask=rgba.getchannel("A"))
                return background
            return source.convert("RGB")
    except UnidentifiedImageError as exc:
        if not data.startswith((b"\x89PNG\r\n\x1a\n", b"\xff\xd8\xff", b"GIF87a", b"GIF89a")):
            raise AppError(
                code="invalid_file_type",
                message="Unrecognized image format. Choose a raster image or export it as PNG.",
                status_code=415,
            ) from exc
        raise AppError(code="invalid_image", message="Image data is damaged.", status_code=400) from exc
    except AppError:
        raise
    except Exception as exc:
        raise AppError(
            code="invalid_image",
            message="Uploaded file is not a readable image.",
            status_code=400,
        ) from exc


def check_dimensions(image: Image.Image) -> None:
    too_small = image.width < MIN_WIDTH or image.height < MIN_HEIGHT
    too_large = image.width > MAX_WIDTH or image.height > MAX_HEIGHT
    if too_small or too_large:
        raise AppError(
            code="invalid_image",
            message=(
                f"Image must be between {MIN_WIDTH}x{MIN_HEIGHT} and {MAX_WIDTH}x{MAX_HEIGHT} pixels."
            ),
            status_code=400,
        )


def check_not_blank(image: Image.Image) -> None:
    gray = image.convert("L")
    stddev = ImageStat.Stat(gray).stddev[0]
    # Palette and monochrome screenshots can contain readable two-colour text.
    if stddev < BLANK_STD_THRESHOLD:
        raise AppError(
            code="blank_image",
            message="Screenshot appears to be blank or uniform.",
            status_code=400,
        )


def validate_stats(stats: dict[str, float | None]) -> list[str]:
    warnings: list[str] = []
    for field_name, (minimum, maximum) in FIELD_RANGES.items():
        warnings.extend(check_range(stats, field_name, minimum, maximum))
    for key in ("wins", "top10"):
        warnings.extend(check_range(stats, key, 0, FIELD_RANGES["matches"][1]))
        warnings.extend(check_not_greater(stats, key, "matches"))
    if stats.get("wins") is not None and stats.get("top10") is not None and stats["wins"] > stats["top10"]:
        stats["wins"] = stats["top10"] = None
        warnings.append("Wins cannot exceed Top 10")
    maximum = MAX_AVERAGE_DAMAGE
    if get_settings().damage_field_mode == "total":
        maximum *= stats.get("matches") or FIELD_RANGES["matches"][1]
    warnings.extend(check_range(stats, "damage", 0.0, maximum))
    return warnings


def check_range(
    stats: dict[str, float | None],
    field_name: str,
    minimum: float,
    maximum: float,
) -> list[str]:
    value = stats.get(field_name)
    if value is None:
        return []
    if math.isfinite(value) and minimum <= value <= maximum:
        return []
    stats[field_name] = None
    return [f"{field_name} value {value} is outside the plausible range and was ignored"]


def check_not_greater(
    stats: dict[str, float | None],
    field_name: str,
    reference_field: str,
) -> list[str]:
    value = stats.get(field_name)
    limit = stats.get(reference_field)
    if value is None or limit is None:
        return []
    if math.isfinite(value) and math.isfinite(limit) and value <= limit:
        return []
    stats[field_name] = None
    return [f"{field_name} is not consistent with {reference_field} and was ignored"]


def ensure_sufficient(
    stats: dict[str, float | None], ratio_label: RatioLabel = "K/D",
) -> None:
    # Low samples and confirmed rule hits bypass the model entirely.
    if stats.get("matches") is not None and (stats["matches"] < MIN_MATCHES or hard_rules(stats, ratio_label)):
        return
    missing = [field_name for field_name in REQUIRED_FIELDS if stats.get(field_name) is None]
    if missing:
        raise AppError(
            code="insufficient_stats",
            message="Some stats could not be verified. Check the highlighted values.",
            status_code=422,
            missing_fields=missing,
            partial_stats={key: value for key, value in stats.items() if value is not None},
            ratio_label=ratio_label,
        )
