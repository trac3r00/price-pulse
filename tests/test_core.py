"""Unit tests for price-pulse core logic."""
from __future__ import annotations

import os
import tempfile
from datetime import datetime
from decimal import Decimal

import pytest
import responses

from price_pulse.coingecko import CoinGeckoClient, CoinGeckoError
from price_pulse.database import Database
from price_pulse.models import CoinPrice, PriceAlert, ProductListing
from price_pulse.scraper import ProductScraper, ScraperError


@pytest.fixture
def temp_db() -> Database:
    with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as tmp:
        path = tmp.name
    db = Database(path)
    yield db
    os.unlink(path)


@pytest.fixture
def sample_coin() -> CoinPrice:
    return CoinPrice(
        id="bitcoin",
        symbol="btc",
        name="Bitcoin",
        current_price=Decimal("42000.00"),
        market_cap=Decimal("800000000000"),
        total_volume=Decimal("20000000000"),
        price_change_24h=Decimal("1.5"),
        last_updated=datetime.utcnow(),
        currency="usd",
    )


@pytest.fixture
def mock_session() -> responses.RequestsMock:
    with responses.RequestsMock() as rsps:
        yield rsps


# ---------------------------------------------------------------------------
# Model tests
# ---------------------------------------------------------------------------

def test_coin_price_defaults(sample_coin: CoinPrice) -> None:
    assert sample_coin.id == "bitcoin"
    assert sample_coin.current_price == Decimal("42000.00")


def test_coin_price_coerces_none() -> None:
    coin = CoinPrice(
        id="ethereum",
        symbol="eth",
        name="Ethereum",
        current_price=None,
        market_cap=None,
        total_volume=None,
        price_change_24h=None,
        last_updated=datetime.utcnow(),
    )
    assert coin.current_price == Decimal("0")


# ---------------------------------------------------------------------------
# CoinGecko client tests
# ---------------------------------------------------------------------------

def test_ping_success(mock_session: responses.RequestsMock) -> None:
    mock_session.add(responses.GET, "https://api.coingecko.com/api/v3/ping", json={}, status=200)
    client = CoinGeckoClient()
    assert client.ping() is True


def test_ping_failure(mock_session: responses.RequestsMock) -> None:
    mock_session.add(responses.GET, "https://api.coingecko.com/api/v3/ping", json={}, status=500)
    client = CoinGeckoClient()
    assert client.ping() is False


def test_top_coins_parses(mock_session: responses.RequestsMock) -> None:
    payload = [
        {
            "id": "bitcoin",
            "symbol": "btc",
            "name": "Bitcoin",
            "current_price": 43000.0,
            "market_cap": 800000000000,
            "total_volume": 20000000000,
            "price_change_24h": 2.5,
            "last_updated": "2024-01-01T00:00:00.000Z",
        }
    ]
    mock_session.add(
        responses.GET,
        "https://api.coingecko.com/api/v3/coins/markets",
        json=payload,
        status=200,
    )
    client = CoinGeckoClient()
    coins = client.top_coins(limit=1)
    assert len(coins) == 1
    assert coins[0].name == "Bitcoin"
    assert coins[0].current_price == Decimal("43000.0")


def test_top_coins_bad_format(mock_session: responses.RequestsMock) -> None:
    mock_session.add(
        responses.GET,
        "https://api.coingecko.com/api/v3/coins/markets",
        json={"error": "bad"},
        status=200,
    )
    client = CoinGeckoClient()
    with pytest.raises(CoinGeckoError, match="Unexpected response format"):
        client.top_coins(limit=1)


# ---------------------------------------------------------------------------
# Database tests
# ---------------------------------------------------------------------------

def test_save_and_read_coin_prices(temp_db: Database, sample_coin: CoinPrice) -> None:
    temp_db.save_coin_prices([sample_coin])
    rows = temp_db.get_latest_prices(limit=1)
    assert len(rows) == 1
    assert rows[0].id == sample_coin.id


def test_price_history_deduplication(temp_db: Database) -> None:
    from price_pulse.models import PricePoint
    ts = datetime.utcnow()
    points = [
        PricePoint(coin_id="bitcoin", currency="usd", timestamp=ts, price=Decimal("100")),
        PricePoint(coin_id="bitcoin", currency="usd", timestamp=ts, price=Decimal("100")),
    ]
    temp_db.save_price_history(points)
    rows = temp_db.get_price_history("bitcoin", days=7)
    assert len(rows) == 1


def test_create_and_delete_alert(temp_db: Database) -> None:
    alert = PriceAlert(coin_id="bitcoin", target_price=Decimal("50000"), direction="above")
    created = temp_db.create_alert(alert)
    assert created.id is not None
    assert len(temp_db.get_active_alerts()) == 1
    assert temp_db.delete_alert(created.id) is True
    assert temp_db.delete_alert(created.id) is False


# ---------------------------------------------------------------------------
# Scraper tests
# ---------------------------------------------------------------------------

def test_scraper_unsupported_source() -> None:
    scraper = ProductScraper()
    with pytest.raises(ScraperError, match="Unsupported source"):
        scraper.scrape("bestbuy", "laptop")


def test_scraper_parse_money() -> None:
    scraper = ProductScraper()
    result = scraper._parse_money("$1,234.56")
    assert result is not None
    assert result[0] == Decimal("1234.56")
    assert result[1] == "$"


def test_scraper_parse_money_returns_none_for_garbage() -> None:
    scraper = ProductScraper()
    assert scraper._parse_money("free") is None


# ---------------------------------------------------------------------------
# Integration-style tests
# ---------------------------------------------------------------------------

def test_save_product_listings(temp_db: Database) -> None:
    listings = [
        ProductListing(
            source="amazon",
            title="Laptop",
            price=Decimal("999.99"),
            currency="USD",
            url="https://example.com",
        )
    ]
    temp_db.save_product_listings(listings)
    assert len(temp_db.get_recent_listings(source="amazon", limit=1)) == 1


def test_full_pipeline_mocked(mock_session: responses.RequestsMock, temp_db: Database) -> None:
    payload = [
        {
            "id": "bitcoin",
            "symbol": "btc",
            "name": "Bitcoin",
            "current_price": 43000.0,
            "market_cap": 800000000000,
            "total_volume": 20000000000,
            "price_change_24h": 2.5,
            "last_updated": "2024-01-01T00:00:00.000Z",
        }
    ]
    mock_session.add(
        responses.GET,
        "https://api.coingecko.com/api/v3/coins/markets",
        json=payload,
        status=200,
    )
    client = CoinGeckoClient()
    coins = client.top_coins(limit=1)
    temp_db.save_coin_prices(coins)
    assert temp_db.get_latest_prices(limit=1)[0].symbol == "btc"
