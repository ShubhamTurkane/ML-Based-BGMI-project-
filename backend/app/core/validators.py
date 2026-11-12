import io
import math

from PIL import Image, ImageOps, ImageStat

from app.config import get_settings
from app.schemas.analysis import AppError

PNG_MAGIC = b"\x89PNG\r\n\x1a\n"
JPEG_MAGIC = b"\xff\xd8\xff"
MIN_WIDTH = 300
MIN_HEIGHT = 200
MAX_WIDTH = 8000
MAX_HEIGHT = 8000
BLANK_STD_THRESHOLD = 8.0
BLANK_DISTINCT_LEVELS = 8
MAX_AVERAGE_DAMAGE = 5000.0
REQUIRED_FIELDS = ("matches", "kd_ratio", "headshot_pct")

FIELD_RANGES: dict[str, tuple[float, float]] = {
    "kd_ratio": (0.0, 100.0),
    "headshot_pct": (0.0, 100.0),
    "matches": (1.0, 200000.0),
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
    detected = detect_format(data)
    if detected is None:
        raise AppError(
            code="invalid_file_type",
            message="Only PNG and JPEG screenshots are supported.",
            status_code=415,
        )
    declared = declared_format(filename, content_type)
    if declared is not None and declared != detected:
        raise AppError(
            code="invalid_file_type",
            message="File content does not match its declared type.",
            status_code=415,
        )
    image = decode_image(data)
    check_dimensions(image)
    check_not_blank(image)
    return image


def detect_format(data: bytes) -> str | None:
    if data.startswith(PNG_MAGIC):
        return "png"
    if data.startswith(JPEG_MAGIC):
        return "jpeg"
    return None


def declared_format(filename: str | None, content_type: str | None) -> str | None:
    from_filename = extension_format(filename)
    if from_filename is not None:
        return from_filename
    return content_type_format(content_type)


def extension_format(filename: str | None) -> str | None:
    if not filename or "." not in filename:
        return None
    suffix = filename.rsplit(".", 1)[-1].strip().lower()
    if suffix == "png":
        return "png"
    if suffix in ("jpg", "jpeg"):
        return "jpeg"
    return None


def content_type_format(content_type: str | None) -> str | None:
    if not content_type:
        return None
    media_type = content_type.split(";", 1)[0].strip().lower()
    if media_type == "image/png":
        return "png"
    if media_type in ("image/jpeg", "image/jpg", "image/pjpeg"):
        return "jpeg"
    return None


def decode_image(data: bytes) -> Image.Image:
    try:
        with Image.open(io.BytesIO(data)) as probe:
            probe.verify()
        with Image.open(io.BytesIO(data)) as source:
            oriented = ImageOps.exif_transpose(source)
            image = oriented.convert("RGB")
    except Exception as exc:
        raise AppError(
            code="invalid_image",
            message="Uploaded file is not a readable image.",
            status_code=400,
        ) from exc
    if image.width <= 0 or image.height <= 0:
        raise AppError(code="invalid_image", message="Uploaded image has no pixels.", status_code=400)
    return image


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
    distinct_levels = sum(1 for count in gray.histogram() if count > 0)
    if stddev < BLANK_STD_THRESHOLD or distinct_levels < BLANK_DISTINCT_LEVELS:
        raise AppError(
            code="blank_image",
            message="Screenshot appears to be blank or uniform.",
            status_code=400,
        )


def validate_stats(stats: dict[str, float | None]) -> list[str]:
    warnings: list[str] = []
    for field_name, (minimum, maximum) in FIELD_RANGES.items():
        warnings.extend(check_range(stats, field_name, minimum, maximum))
    warnings.extend(check_not_greater(stats, "wins", "matches"))
    warnings.extend(check_not_greater(stats, "top10", "matches"))
    if get_settings().damage_field_mode == "average":
        warnings.extend(check_range(stats, "damage", 0.0, MAX_AVERAGE_DAMAGE))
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


def ensure_sufficient(stats: dict[str, float | None]) -> None:
    missing = [field_name for field_name in REQUIRED_FIELDS if stats.get(field_name) is None]
    if missing:
        raise AppError(
            code="insufficient_stats",
            message="Required stats could not be read from the screenshot.",
            status_code=422,
            missing_fields=missing,
        )