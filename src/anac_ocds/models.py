"""Lightweight pydantic models for OCDS release structure.

These document the expected API shape and provide basic validation.
Fields are optional throughout to handle partial ANAC responses gracefully.
"""

from __future__ import annotations

from pydantic import BaseModel, Field


class Identifier(BaseModel):
    scheme: str | None = None
    id: str | None = None
    legalName: str | None = None


class Party(BaseModel):
    id: str | None = None
    name: str | None = None
    # ANAC API returns roles as a string; OCDS standard uses list[str]
    roles: str | list[str] | None = None
    identifier: Identifier | None = None


class Amount(BaseModel):
    # ANAC API returns amount as a string; normalise.py converts to float
    amount: str | float | None = None
    currency: str | None = "EUR"


class Period(BaseModel):
    startDate: str | None = None
    endDate: str | None = None


class Classification(BaseModel):
    scheme: str | None = None
    id: str | None = None
    description: str | None = None


class Item(BaseModel):
    id: str | None = None
    classification: Classification | None = None
    description: str | None = None


class Tender(BaseModel):
    id: str | None = None  # CIG in Italian ANAC data
    title: str | None = None
    description: str | None = None
    procurementMethod: str | None = None
    procurementMethodDetails: str | None = None
    numberOfTenderers: int | None = None
    value: Amount | None = None
    items: list[Item] = Field(default_factory=list)
    tenderPeriod: Period | None = None


class Award(BaseModel):
    id: str | None = None
    date: str | None = None
    suppliers: list[Party] = Field(default_factory=list)
    value: Amount | None = None


class Contract(BaseModel):
    id: str | None = None
    awardID: str | None = None
    period: Period | None = None
    value: Amount | None = None


class Release(BaseModel):
    ocid: str | None = None
    id: str | None = None
    date: str | None = None
    tag: list[str] = Field(default_factory=list)
    parties: list[Party] = Field(default_factory=list)
    buyer: Party | None = None
    tender: Tender | None = None
    awards: list[Award] = Field(default_factory=list)
    contracts: list[Contract] = Field(default_factory=list)


class ReleasePage(BaseModel):
    """Paginated response wrapper (Spring Boot style)."""

    content: list[dict] = Field(default_factory=list)
    totalElements: int = 0
    totalPages: int = 0
    number: int = 0  # 0-indexed current page
    size: int = 0
    last: bool = True
