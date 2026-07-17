"""Pydantic models for price-pulse data."""
from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator


class CoinPrice(BaseModel):
    """Current market data for a single cryptocurrency."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    symbol: str
    name: str
    current_price: Optional[Decimal] = Decimal("0")
    market_cap: Optional[Decimal] = Decimal("0")
    total_volume: Optional[Decimal] = Decimal("0")
    price_change_24h: Optional[Decimal] = Decimal("0")
    last_updated: datetime
    currency: str = "usd"

    @field_validator("current_price", "market_cap", "total_volume", "price_change_24h", mode="before")
    @classmethod
    def _coerce_none_to_decimal(cls, v: Optional[object]) -> Decimal:
        if v is None:
            return Decimal("0")
        return Decimal(str(v))


class PricePoint(BaseModel):
    """A single price history point."""

    model_config = ConfigDict(from_attributes=True)

    coin_id: str
    currency: str
    timestamp: datetime
    price: Decimal

    @field_validator("price", mode="before")
    @classmethod
    def _price_to_decimal(cls, v: object) -> Decimal:
        return Decimal(str(v))


class PriceAlert(BaseModel):
    """Price alert rule."""

    model_config = ConfigDict(from_attributes=True)

    id: Optional[int] = None
    coin_id: str
    currency: str = "usd"
    target_price: Decimal
    direction: str = Field(..., pattern="^(above|below)$")
    active: bool = True
    created_at: Optional[datetime] = None

    @field_validator("target_price", mode="before")
    @classmethod
    def _target_to_decimal(cls, v: object) -> Decimal:
        return Decimal(str(v))


class ProductListing(BaseModel):
    """Generic scraped product listing."""

    model_config = ConfigDict(from_attributes=True)

    source: str
    title: Optional[str] = None
    price: Optional[Decimal] = None
    currency: Optional[str] = None
    url: Optional[str] = None
    rating: Optional[str] = None
    scraped_at: datetime = Field(default_factory=datetime.utcnow)

    @field_validator("price", mode="before")
    @classmethod
    def _price_to_decimal(cls, v: Optional[object]) -> Optional[Decimal]:
        if v is None:
            return None
        return Decimal(str(v))
