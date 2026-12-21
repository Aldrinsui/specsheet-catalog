"""Pydantic v2 data contracts shared across extraction, normalization, export, and tests.

No LLM/AI libraries are imported here. All downstream modules exchange these typed records.
"""

from __future__ import annotations

from enum import Enum
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, model_validator


class ProductType(str, Enum):
    MODULE = "module"
    DEV_KIT = "dev_kit"
    CARRIER_SYSTEM = "carrier_system"
    UNKNOWN = "unknown"


class LifecycleStatus(str, Enum):
    ACTIVE = "Active"
    EOL = "EOL"
    UNKNOWN = "Unknown"


class ExtractionStatus(str, Enum):
    OK = "OK"
    PARTIAL = "PARTIAL"
    NEEDS_REVIEW = "NEEDS_REVIEW"
    FAILED = "FAILED"


class Confidence(str, Enum):
    HIGH = "high"
    REVIEW = "review"


class AiTopsBasis(str, Enum):
    SPARSE = "sparse"
    DENSE = "dense"
    UNKNOWN = "unknown"


class RawRow(BaseModel):
    """Single row extracted directly from a datasheet table (cached in staging/raw/<sha256>.json)."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    datasheet_filename: str = Field(..., min_length=1)
    page_number: int = Field(..., ge=1)
    section: str = Field(default="", description="Spec type column or table header section.")
    raw_label: str = Field(..., min_length=1)
    raw_value: str = Field(default="")
    extraction_method: str = Field(default="structured_table")


class ValueRecord(BaseModel):
    """Provenance record for the Sources sheet: one row per extracted attribute value."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    product_id: str = Field(..., min_length=1)
    field: str = Field(..., min_length=1, description="Canonical field name or extra_specs:<label>.")
    raw_label: str = Field(..., min_length=1)
    raw_value: str = Field(default="")
    normalized_value: str = Field(default="", description="Stringified normalized value for Excel.")
    unit: str = Field(default="")
    datasheet_filename: str = Field(..., min_length=1)
    page_number: int = Field(..., ge=1)
    extraction_method: str = Field(default="structured_table")
    confidence: Confidence = Field(default=Confidence.HIGH)


class ProductRecord(BaseModel):
    """Normalized Catalog row: one row per product (module, dev kit, or partner system).

    Raw companion columns are intentionally restricted to power, AI TOPS, temperature,
    and dimensions so Catalog stays readable; every field's raw string lives in Sources.
    """

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    # Identity
    product_id: str = Field(..., min_length=1, description="Stable slug used as join key.")
    product_name: str = Field(..., min_length=1)
    manufacturer: str = Field(default="")
    product_type: ProductType = Field(default=ProductType.UNKNOWN)
    product_line: str = Field(default="")
    lifecycle_status: LifecycleStatus = Field(default=LifecycleStatus.UNKNOWN)

    # Compute (core, filterable)
    ai_tops_int8_base: float | None = Field(default=None, ge=0)
    ai_tops_int8_super: float | None = Field(default=None, ge=0)
    ai_tops_basis: AiTopsBasis = Field(default=AiTopsBasis.UNKNOWN)
    ai_fp4_tflops: float | None = Field(default=None, ge=0)
    fp32_tflops: float | None = Field(default=None, ge=0)
    ai_tops_raw: str = Field(default="")
    cpu_cores: int | None = Field(default=None, ge=1)
    gpu_cuda_cores: int | None = Field(default=None, ge=1)
    tensor_cores: int | None = Field(default=None, ge=0)
    gpu_architecture: str = Field(default="")

    # Memory and storage
    memory_gb: float | None = Field(default=None, ge=0)
    memory_type: str = Field(default="")
    memory_bw_gbps: float | None = Field(default=None, ge=0)
    memory_bw_super_gbps: float | None = Field(default=None, ge=0)
    storage_gb: float | None = Field(default=None, ge=0)

    # Power
    power_min_w: float | None = Field(default=None, ge=0)
    power_max_w: float | None = Field(default=None, ge=0)
    power_super_min_w: float | None = Field(default=None, ge=0)
    power_super_max_w: float | None = Field(default=None, ge=0)
    power_raw: str = Field(default="")
    poe_budget_w: float | None = Field(default=None, ge=0)
    power_input_v_min: float | None = Field(default=None, ge=0)
    power_input_v_max: float | None = Field(default=None, ge=0)

    # Thermal (TTP is a Thermal Transfer Plate reference; NEVER merge with junction_max_c)
    temp_op_min_c: float | None = Field(default=None)
    temp_op_max_c: float | None = Field(default=None)
    temp_op_raw: str = Field(default="")
    junction_max_c: float | None = Field(default=None)
    ttp_max_c: float | None = Field(default=None, description="Thermal Transfer Plate max temp (separate from Tj).")

    # I/O
    ethernet_ports: int | None = Field(default=None, ge=0)
    ethernet_max_speed: str = Field(default="")
    poe_ports: int | None = Field(default=None, ge=0)
    poe_standard: str = Field(default="")
    usb_ports: int | None = Field(default=None, ge=0)
    can_ports: int | None = Field(default=None, ge=0)
    serial_ports: int | None = Field(default=None, ge=0)
    digital_io_channels: int | None = Field(default=None, ge=0)
    m2_slots: int | None = Field(default=None, ge=0)
    mpcie_slots: int | None = Field(default=None, ge=0)
    hdmi: bool | None = Field(default=None)
    displayport: bool | None = Field(default=None)
    mipi_camera_inputs: int | None = Field(default=None, ge=0)
    gmsl_camera_inputs: int | None = Field(default=None, ge=0)
    wifi_bt: str = Field(default="")
    cellular: str = Field(default="")

    # Mechanical & environmental
    form_factor: str = Field(default="")
    length_mm: float | None = Field(default=None, ge=0)
    width_mm: float | None = Field(default=None, ge=0)
    height_mm: float | None = Field(default=None, ge=0)
    dimensions_raw: str = Field(default="")
    weight_g: float | None = Field(default=None, ge=0)
    ip_rating: str = Field(default="")
    humidity_rating: str = Field(default="")
    cooling: str = Field(default="")

    # Software & ecosystem
    jetpack_version: str = Field(default="")
    certifications: str = Field(default="")
    compatible_modules: list[str] = Field(
        default_factory=list,
        description="Joinable product_id slugs for partner carrier/system products.",
    )

    # Traceability, long tail & QA status
    extra_specs_json: str = Field(default="{}", description="Compact JSON object of rare attributes.")
    source_pages: str = Field(default="", description="Compact summary, e.g. 'p1: spec table'.")
    datasheet_filename: str = Field(..., min_length=1)
    extraction_status: ExtractionStatus = Field(default=ExtractionStatus.PARTIAL)
    validation_notes: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def _check_ordered_ranges(self) -> ProductRecord:
        if self.power_min_w is not None and self.power_max_w is not None:
            if self.power_min_w > self.power_max_w:
                raise ValueError(
                    f"power_min_w ({self.power_min_w}) exceeds power_max_w ({self.power_max_w})"
                )
        if self.temp_op_min_c is not None and self.temp_op_max_c is not None:
            if self.temp_op_min_c >= self.temp_op_max_c:
                raise ValueError(
                    f"temp_op_min_c ({self.temp_op_min_c}) must be less than temp_op_max_c ({self.temp_op_max_c})"
                )
        return self

    def to_excel_row(self) -> dict[str, Any]:
        """Serialize for xlsxwriter export with stable flat values."""
        data = self.model_dump(mode="json")
        data["compatible_modules"] = ", ".join(self.compatible_modules)
        data["validation_notes"] = "; ".join(self.validation_notes)
        return data


class AuditRecord(BaseModel):
    """Per-PDF audit log entry for the Audit sheet and per-PDF reconciliation invariant."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    datasheet_filename: str = Field(..., min_length=1)
    sha256: str = Field(..., min_length=1)
    page_count: int = Field(default=0, ge=0)
    product_ids: list[str] = Field(
        default_factory=list,
        description="One or more product_id values yielded by this PDF (empty only when FAILED).",
    )
    status: ExtractionStatus
    cache_hit: bool = Field(default=False)
    extraction_method: str = Field(default="structured_table")
    raw_rows_count: int = Field(default=0, ge=0)
    mapped_fields_count: int = Field(default=0, ge=0)
    unmapped_labels_count: int = Field(default=0, ge=0)
    missing_core_fields: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    error_message: str = Field(default="")

    @model_validator(mode="after")
    def _check_reconciliation_contract(self) -> AuditRecord:
        if self.status != ExtractionStatus.FAILED and not self.product_ids:
            raise ValueError(
                f"Non-FAILED AuditRecord for {self.datasheet_filename} must map to at least one product_id."
            )
        return self
