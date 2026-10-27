"""Datové modely výstupů. Gemini výstup se jimi validuje."""
from __future__ import annotations

from typing import Literal, Optional

from pydantic import BaseModel, Field

SizeClass = Literal["micro", "small", "medium", "large"]


class CompanyProfile(BaseModel):
    name: str
    ico: Optional[str] = None
    country: str = "CZ"
    employees: Optional[int] = None
    annual_turnover_eur: Optional[float] = None
    balance_sheet_eur: Optional[float] = None
    sector: Optional[str] = None
    subsector: Optional[str] = None
    nace: Optional[str] = None
    is_public_admin: bool = False
    provides_services_to_state: bool = False
    is_kii_operator: Optional[bool] = None
    processes_personal_data: Optional[bool] = None
    accepts_card_payments: Optional[bool] = None
    notes: str = ""
    size_class: Optional[SizeClass] = None
    sources: list[str] = Field(default_factory=list)
    unverified_fields: list[str] = Field(default_factory=list)


class Asset(BaseModel):
    id: str
    name: str
    type: Literal[
        "server", "workstation", "network_device", "iot", "ot", "service",
        "application", "data", "cloud", "process", "other",
    ] = "other"
    host_refs: list[str] = Field(default_factory=list)
    business_function: str = ""
    criticality: int = Field(3, ge=1, le=5)
    data_classification: str = ""
    evidence: list[str] = Field(default_factory=list)
    confidence: Literal["high", "medium", "low"] = "medium"


class Risk(BaseModel):
    id: str
    asset_ids: list[str]
    threat: str
    vulnerability: str
    likelihood: int = Field(ge=1, le=5)
    impact: int = Field(ge=1, le=5)
    score: int = 0
    rationale: str = ""
    evidence: list[str] = Field(default_factory=list)
    related_requirements: list[str] = Field(default_factory=list)


class Measure(BaseModel):
    id: str
    law_id: str
    requirement_ref: str = Field(description="Ustanovení / článek, nebo 'ověřit'")
    title: str
    description: str
    status: Literal["met", "partial", "missing", "unknown"]
    evidence: list[str] = Field(default_factory=list)
    mitigates_risk_ids: list[str] = Field(default_factory=list)


class TodoItem(BaseModel):
    id: str
    title: str
    description: str
    priority: Literal["P1", "P2", "P3", "P4"]
    effort: Literal["S", "M", "L"]
    owner_role: str = ""
    measure_ids: list[str] = Field(default_factory=list)
    risk_ids: list[str] = Field(default_factory=list)
    law_refs: list[str] = Field(default_factory=list)
    acceptance_criteria: list[str] = Field(default_factory=list)


def validate_list(items: list[dict], model: type[BaseModel]) -> tuple[list[dict], list[str]]:
    ok, errors = [], []
    for i, it in enumerate(items):
        try:
            ok.append(model.model_validate(it).model_dump())
        except Exception as e:  # noqa: BLE001
            errors.append(f"[{i}] {str(e)[:200]}")
    return ok, errors
