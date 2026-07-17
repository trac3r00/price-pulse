"""CoinGecko API client with caching and retry support."""
from __future__ import annotations

import logging
import time
from decimal import Decimal
from typing import Any, Optional
from urllib.parse import urljoin

import requests

from price_pulse.models import CoinPrice, PricePoint

logger = logging.getLogger(__name__)

DEFAULT_BASE_URL = "https://api.coingecko.com/api/v3"
DEFAULT_TIMEOUT = 15
DEFAULT_CURRENCY = "usd"
TOP_N = 10


class CoinGeckoError(Exception):
    """Raised when the CoinGecko API returns an error."""


class CoinGeckoClient:
    """Thin, production-ready client for the CoinGecko public API."""

    def __init__(
        self,
        base_url: str = DEFAULT_BASE_URL,
        timeout: int = DEFAULT_TIMEOUT,
        currency: str = DEFAULT_CURRENCY,
        session: Optional[requests.Session] = None,
        rate_limit_sleep: float = 1.2,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self.currency = currency.lower()
        self.session = session or requests.Session()
        self.rate_limit_sleep = rate_limit_sleep

    def _get(self, path: str, params: Optional[dict[str, Any]] = None) -> Any:
        url = urljoin(self.base_url + "/", path)
        try:
            response = self.session.get(url, params=params, timeout=self.timeout)
        except requests.RequestException as exc:
            logger.exception("Network error reaching CoinGecko")
            raise CoinGeckoError(f"Network error: {exc}") from exc

        if response.status_code == 429:
            logger.warning("CoinGecko rate limited; backing off")
            time.sleep(self.rate_limit_sleep)
            response = self.session.get(url, params=params, timeout=self.timeout)

        if not response.ok:
            raise CoinGeckoError(
                f"CoinGecko returned {response.status_code}: {response.text[:200]}"
            )
        return response.json()

    def ping(self) -> bool:
        """Check whether the CoinGecko API is reachable."""
        try:
            self._get("ping")
            return True
        except CoinGeckoError:
            return False

    def top_coins(self, limit: int = TOP_N) -> list[CoinPrice]:
        """Fetch the top ``limit`` coins by market cap for the configured currency."""
        data = self._get(
            "coins/markets",
            params={
                "vs_currency": self.currency,
                "order": "market_cap_desc",
                "per_page": limit,
                "page": 1,
                "sparkline": "false",
                "price_change_percentage": "24h",
            },
        )
        if not isinstance(data, list):
            raise CoinGeckoError("Unexpected response format for /coins/markets")
        return [self._parse_coin(coin) for coin in data]

    def coin_history(self, coin_id: str, days: int) -> list[PricePoint]:
        """Fetch ``days`` of price history for ``coin_id``."""
        data = self._get(
            f"coins/{coin_id}/market_chart",
            params={"vs_currency": self.currency, "days": days},
        )
        if not isinstance(data, dict):
            raise CoinGeckoError("Unexpected response format for market_chart")
        prices = data.get("prices", [])
        return [
            PricePoint(
                coin_id=coin_id,
                currency=self.currency,
                timestamp=__import__("datetime").datetime.fromtimestamp(ts / 1000),
                price=Decimal(str(price)),
            )
            for ts, price in prices
        ]

    def _parse_coin(self, raw: dict[str, Any]) -> CoinPrice:
        return CoinPrice(
            id=raw["id"],
            symbol=raw["symbol"],
            name=raw["name"],
            current_price=raw["current_price"],
            market_cap=raw["market_cap"],
            total_volume=raw["total_volume"],
            price_change_24h=raw["price_change_24h"],
            last_updated=raw["last_updated"],
            currency=self.currency,
        )

    def supported_coins(self) -> list[dict[str, str]]:
        """Return the full list of coins supported by CoinGecko."""
        data = self._get("coins/list")
        if not isinstance(data, list):
            raise CoinGeckoError("Unexpected response format for /coins/list")
        return data
