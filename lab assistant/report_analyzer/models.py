import math
from dataclasses import dataclass

import lab_config
from pydantic import BaseModel, Field, model_validator


class LabResultInput(BaseModel):
    test_name: str = Field(min_length=1, max_length=120)
    value: str | float
    unit: str | None = Field(default=None, max_length=40)
    printed_name: str | None = Field(default=None, max_length=120)
    printed_value: str | None = Field(default=None, max_length=500)
    printed_unit: str | None = Field(default=None, max_length=40)
    unit_unclear: bool = False
    unit_note: str | None = Field(default=None, max_length=500)
    method: str | None = Field(default=None, max_length=80)
    section: str | None = Field(default=None, max_length=120)
    reference_low: float | None = None
    reference_high: float | None = None
    reference_range: str | None = Field(default=None, max_length=2000)
    source_flag: str | None = None

    @model_validator(mode="after")
    def validate_reference_range(self):
        if (
            self.source_flag is not None
            and self.source_flag not in lab_config.SOURCE_FLAGS
        ):
            raise ValueError("source_flag is not configured")
        if isinstance(self.value, str) and not self.value.strip():
            raise ValueError("value must not be empty")
        if isinstance(self.value, float) and not math.isfinite(self.value):
            raise ValueError("value must be a finite number")
        if (
            self.reference_low is not None
            and self.reference_high is not None
            and self.reference_low > self.reference_high
        ):
            raise ValueError("reference_low must not exceed reference_high")
        if any(
            bound is not None and not math.isfinite(bound)
            for bound in (self.reference_low, self.reference_high)
        ):
            raise ValueError("reference bounds must be finite numbers")
        return self

class StructuredLabResult(BaseModel):
    test_name: str = Field(min_length=1, max_length=120)
    value: str | int | float | None = None
    unit: str | None = Field(default=None, max_length=40)
    printed_name: str | None = Field(default=None, max_length=120)
    printed_value: str | None = Field(default=None, max_length=500)
    printed_unit: str | None = Field(default=None, max_length=40)
    unit_unclear: bool = False
    unit_note: str | None = Field(default=None, max_length=500)
    method: str | None = Field(default=None, max_length=80)
    section: str | None = Field(default=None, max_length=120)
    reference_range: str | None = Field(default=None, max_length=2000)
    flag: str = lab_config.SOURCE_FLAGS[0]

    @model_validator(mode="after")
    def validate_value(self):
        if self.flag not in lab_config.SOURCE_FLAGS:
            raise ValueError("flag is not configured")
        if isinstance(self.value, str) and len(self.value) > 500:
            raise ValueError("value must not exceed 500 characters")
        if isinstance(self.value, float) and not math.isfinite(self.value):
            raise ValueError("value must be a finite number")
        return self

class UnclearLabValue(BaseModel):
    test_name: str = Field(min_length=1, max_length=120)
    value: str | None = Field(default=None, max_length=500)
    original: str | None = Field(default=None, max_length=500)
    corrected: str | None = Field(default=None, max_length=500)
    reason: str = Field(min_length=1, max_length=500)

class StructuredLabReport(BaseModel):
    report_type: str | None = Field(default=None, max_length=120)
    results: list[StructuredLabResult] = Field(default_factory=list, max_length=200)
    unclear_values: list[UnclearLabValue] = Field(default_factory=list, max_length=200)
    no_result_tests: list[str] = Field(default_factory=list, max_length=200)

@dataclass(frozen=True)
class ParsedReferenceRange:
    low: float | None
    high: float | None
    display: str
    low_inclusive: bool = True
    high_inclusive: bool = True
