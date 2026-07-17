"""CLI scraper for e-commerce product prices (Amazon and eBay)."""
from __future__ import annotations

import logging
import random
import re
import time
from decimal import Decimal, InvalidOperation
from typing import Optional
from urllib.parse import urljoin, urlparse

import requests
from bs4 import BeautifulSoup

from price_pulse.models import ProductListing

logger = logging.getLogger(__name__)

USER_AGENTS = [
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:121.0) Gecko/20100101 Firefox/121.0",
]

DEFAULT_TIMEOUT = 10


class ScraperError(Exception):
    """Raised when a scraping operation fails."""


class ProductScraper:
    """Rotating-user-agent scraper for Amazon and eBay product listings."""

    def __init__(self, timeout: int = DEFAULT_TIMEOUT, delay: float = 1.0) -> None:
        self.timeout = timeout
        self.delay = delay
        self.session = requests.Session()

    def _headers(self) -> dict[str, str]:
        return {
            "User-Agent": random.choice(USER_AGENTS),
            "Accept-Language": "en-US,en;q=0.9",
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Accept-Encoding": "gzip, deflate, br",
            "DNT": "1",
            "Connection": "keep-alive",
        }

    def _get(self, url: str) -> BeautifulSoup:
        """Fetch a URL and return a parsed BeautifulSoup tree."""
        time.sleep(self.delay)
        try:
            response = self.session.get(
                url, headers=self._headers(), timeout=self.timeout
            )
        except requests.RequestException as exc:
            raise ScraperError(f"Request failed: {exc}") from exc
        if not response.ok:
            raise ScraperError(
                f"HTTP {response.status_code} for {url}: {response.text[:200]}"
            )
        return BeautifulSoup(response.text, "html.parser")

    def _parse_money(self, text: Optional[str]) -> Optional[tuple[Decimal, str]]:
        """Extract a (price, currency) tuple from a money string."""
        if not text:
            return None
        # Look for the last numeric sequence with optional decimals and commas.
        match = re.search(r"[\d,]+\.\d{2}", text.replace(",", ""))
        if not match:
            return None
        try:
            price = Decimal(match.group(0))
        except InvalidOperation:
            return None
        currency = re.sub(r"[\d,\s.]", "", text).strip()
        return price, currency or "$"

    def scrape_amazon(self, query: str, max_results: int = 5) -> list[ProductListing]:
        """Search Amazon for ``query`` and return product listings."""
        search_url = f"https://www.amazon.com/s?k={requests.utils.quote(query)}"
        soup = self._get(search_url)
        results: list[ProductListing] = []
        for card in soup.select("[data-component-type='s-search-result']")[:max_results]:
            title_el = card.select_one("h2 a span")
            price_el = card.select_one(".a-price .a-offscreen")
            rating_el = card.select_one(".a-icon-alt")
            link_el = card.select_one("h2 a")

            title = title_el.get_text(strip=True) if title_el else None
            price = self._parse_money(price_el.get_text(strip=True)) if price_el else None
            url = urljoin("https://www.amazon.com", link_el["href"]) if link_el else None

            results.append(
                ProductListing(
                    source="amazon",
                    title=title,
                    price=price[0] if price else None,
                    currency=price[1] if price else None,
                    url=url,
                    rating=rating_el.get_text(strip=True) if rating_el else None,
                )
            )
        return results

    def scrape_ebay(self, query: str, max_results: int = 5) -> list[ProductListing]:
        """Search eBay for ``query`` and return product listings."""
        search_url = f"https://www.ebay.com/sch/i.html?_nkw={requests.utils.quote(query)}"
        soup = self._get(search_url)
        results: list[ProductListing] = []
        for item in soup.select(".s-item")[:max_results]:
            title_el = item.select_one(".s-item__title")
            price_el = item.select_one(".s-item__price")
            link_el = item.select_one(".s-item__link")
            rating_el = item.select_one(".s-item__reviews")

            title = title_el.get_text(strip=True) if title_el else None
            price = self._parse_money(price_el.get_text(strip=True)) if price_el else None
            url = link_el["href"] if link_el else None

            results.append(
                ProductListing(
                    source="ebay",
                    title=title,
                    price=price[0] if price else None,
                    currency=price[1] if price else None,
                    url=url,
                    rating=rating_el.get_text(strip=True) if rating_el else None,
                )
            )
        return results

    def scrape(self, source: str, query: str, max_results: int = 5) -> list[ProductListing]:
        """Dispatch to the correct scraper based on ``source``."""
        source = source.lower()
        if source == "amazon":
            return self.scrape_amazon(query, max_results=max_results)
        if source == "ebay":
            return self.scrape_ebay(query, max_results=max_results)
        raise ScraperError(f"Unsupported source: {source}")
