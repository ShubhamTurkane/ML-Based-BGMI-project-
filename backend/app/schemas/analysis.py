import re
from datetime import datetime, timezone
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

GameMode = Literal["Solo", "Duo", "Squad", "Ultimate Royale (Ranked)"]
Region = Literal["Asia", "Europe", "North America", "South America", "Middle East"]
Perspective = Literal["Classic (TPP)", "Classic (FPP)"]
RatioLabel = Literal["K/D", "F/D"]
ModelSource = Literal["trained", "rule", "none", "unavailable"]
VerdictLevel = Literal["cheat", "clean", "insufficient"]
VerdictLabel = Literal["AIMBOT", "RECOIL SCRIPT", "WALLHACK", "NONE", "HARD RULE"]
VerdictTitle = Literal["SUSPECTED CHEAT", "CHEATER", "NO CHEAT DETECTED", "NEED MORE DATA"]
ReasonIcon = Literal["crosshair", "bolt", "trend"]
ComparisonUnit = Literal["%", "ms"]
ErrorCode = Literal[
    "invalid_file_type",
    "file_too_large",
    "invalid_image",
    "blank_image",
    "ocr_failed",
    "insufficient_stats",
    "invalid_request",
    "rate_limited",
    "internal_error",
]

ANALYSIS_ID_PATTERN = re.compile(r"^[0-9a-f]{12}$")


class AppError(Exception):
    def __init__(
        self,
        code: ErrorCode,
        message: str,
        status_code: int,
        missing_fields: list[str] | None = None,
        headers: dict[str, str] | None = None,
        partial_stats: dict[str, float | int | None] | None = None,
        ratio_label: RatioLabel | None = None,
    ) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.status_code = status_code
        self.missing_fields = missing_fields
        self.headers = headers
        self.partial_stats = partial_stats
        self.ratio_label = ratio_label


class Meta(BaseModel):
    model_config = ConfigDict(extra="forbid")

    game_mode: GameMode
    region: Region
    perspective: Perspective
    model_source: ModelSource
    low_sample: bool
    imputed_fields: list[str] = Field(default_factory=list)
    ocr_mean_confidence: float | None
    ratio_label: RatioLabel = "K/D"
    reviewed: bool = False

    @field_validator("ocr_mean_confidence", mode="after")
    @classmethod
    def clamp_confidence_ratio(cls, value: float | None) -> float | None:
        return None if value is None else min(1.0, max(0.0, value))


class Stats(BaseModel):
    model_config = ConfigDict(extra="forbid")

    matches: int
    kd_ratio: float | None = None
    headshot_pct: float | None = None
    accuracy_pct: float | None = None
    avg_assists: float | None = None
    most_finishes: int | None = None
    ar_play: bool = False
    wins: int | None = None
    top10: int | None = None
    damage: float | None = None


class ReviewedStats(Stats):
    model_config = ConfigDict(strict=True, allow_inf_nan=False)

    matches: int = Field(ge=0, le=200000)
    kd_ratio: float | None = Field(default=None, ge=0, le=100)
    headshot_pct: float | None = Field(default=None, ge=0, le=100)
    accuracy_pct: float | None = Field(default=None, ge=0, le=100)
    avg_assists: float | None = Field(default=None, ge=0, le=100)
    most_finishes: int | None = Field(default=None, ge=0, le=10000)
    wins: int | None = Field(default=None, ge=0)
    top10: int | None = Field(default=None, ge=0)
    damage: float | None = Field(default=None, ge=0)


class ReviewRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    previous_message: str = Field(default="", max_length=250)
    stats: ReviewedStats
    percentage_unit: Literal["auto", "percent", "fraction"] = "auto"
    ratio_label: RatioLabel
    filename: str = Field(default="screenshot", max_length=255)
    game_mode: GameMode = "Squad"
    region: Region = "Asia"
    perspective: Perspective = "Classic (TPP)"


class RadarPoint(BaseModel):
    model_config = ConfigDict(extra="forbid")

    key: str
    label: str
    value: int

    @field_validator("value", mode="after")
    @classmethod
    def clamp_value(cls, value: int) -> int:
        return min(100, max(0, value))


class ComparisonItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    key: str
    label: str
    value: float
    unit: ComparisonUnit
    normal: float
    fill: float
    estimated: bool

    @field_validator("fill", mode="after")
    @classmethod
    def clamp_fill(cls, value: float) -> float:
        return min(1.0, max(0.0, value))


class KDPoint(BaseModel):
    model_config = ConfigDict(extra="forbid")

    day: str
    kd: float


class Probabilities(BaseModel):
    model_config = ConfigDict(extra="forbid")

    aimbot: int
    recoil_script: int
    wallhack: int

    @field_validator("aimbot", "recoil_script", "wallhack", mode="after")
    @classmethod
    def clamp_probability(cls, value: int) -> int:
        return min(100, max(0, value))


class Verdict(BaseModel):
    model_config = ConfigDict(extra="forbid")

    level: VerdictLevel
    label: VerdictLabel
    title: VerdictTitle
    confidence: int | None = Field(ge=0, le=100)
    message: str = Field(min_length=1, max_length=250)


class Reason(BaseModel):
    model_config = ConfigDict(extra="forbid")

    key: str
    icon: ReasonIcon
    text: str


class AnalysisResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    analysis_id: str
    created_at: datetime
    scan_time_seconds: float
    filename: str
    meta: Meta
    stats: Stats
    radar: list[RadarPoint]
    comparison: list[ComparisonItem]
    kd_trend: list[KDPoint] | None = None
    probabilities: Probabilities | None
    verdict: Verdict
    reasons: list[Reason] = Field(default_factory=list)

    @field_validator("analysis_id")
    @classmethod
    def validate_analysis_id(cls, value: str) -> str:
        if not ANALYSIS_ID_PATTERN.fullmatch(value):
            raise ValueError("analysis_id must be 12 lowercase hex characters")
        return value

    @field_validator("created_at")
    @classmethod
    def ensure_utc(cls, value: datetime) -> datetime:
        if value.tzinfo is None:
            return value.replace(tzinfo=timezone.utc)
        return value.astimezone(timezone.utc)

    @field_validator("scan_time_seconds", mode="after")
    @classmethod
    def clamp_scan_time(cls, value: float) -> float:
        return min(3600.0, max(0.0, value))

    @field_validator("reasons", mode="after")
    @classmethod
    def cap_reasons(cls, value: list[Reason]) -> list[Reason]:
        return value[:4]


class ErrorDetail(BaseModel):
    model_config = ConfigDict(extra="forbid")

    code: ErrorCode
    message: str
    missing_fields: list[str] | None = None
    partial_stats: dict[str, float | int | None] | None = None
    ratio_label: RatioLabel | None = None


class ErrorResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    detail: ErrorDetail
