"""Command-line interface for the price-pulse scraper."""
from __future__ import annotations

import logging
import os
from typing import Optional

import click
from dotenv import load_dotenv

from price_pulse.database import Database
from price_pulse.scraper import ProductScraper, ScraperError

load_dotenv()

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger(__name__)


@click.group()
@click.version_option(version="0.1.0")
def main() -> None:
    """Price Pulse CLI for scraping and managing price data."""


@main.command()
@click.option("--source", type=click.Choice(["amazon", "ebay"]), required=True)
@click.option("--query", required=True, help="Search query")
@click.option("--max-results", default=5, show_default=True)
@click.option("--save", is_flag=True, help="Persist results to the database")
def scrape(source: str, query: str, max_results: int, save: bool) -> None:
    """Scrape product listings from Amazon or eBay."""
    scraper = ProductScraper()
    try:
        listings = scraper.scrape(source, query, max_results=max_results)
    except ScraperError as exc:
        logger.error("Scraping failed: %s", exc)
        raise click.ClickException(str(exc)) from exc

    if not listings:
        click.echo("No results found.")
        return

    for item in listings:
        click.echo(
            f"{item.source.upper():8} | {item.title or 'N/A'} | "
            f"{item.price or 'N/A'} {item.currency or ''} | {item.url or 'N/A'}"
        )

    if save:
        db = Database()
        db.save_product_listings(listings)
        click.echo(f"Saved {len(listings)} listings to database.")


@main.command()
@click.option("--source", type=click.Choice(["amazon", "ebay"]))
@click.option("--limit", default=10, show_default=True)
def listings(source: Optional[str], limit: int) -> None:
    """Show recent scraped listings."""
    db = Database()
    items = db.get_recent_listings(source=source, limit=limit)
    if not items:
        click.echo("No listings found.")
        return
    for item in items:
        click.echo(
            f"{item.scraped_at} | {item.source.upper()} | {item.title or 'N/A'} | "
            f"{item.price or 'N/A'} {item.currency or ''}"
        )


if __name__ == "__main__":
    main()
