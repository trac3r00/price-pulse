"""SQLite persistence layer for price history, alerts, and scraped products."""
from __future__ import annotations

import logging
import os
from contextlib import contextmanager
from datetime import datetime
from decimal import Decimal
from pathlib import Path
from typing import Generator, Optional

from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    Integer,
    Numeric,
    String,
    create_engine,
    event,
)
from sqlalchemy.orm import Session, declarative_base, sessionmaker

from price_pulse.models import CoinPrice, PriceAlert, PricePoint, ProductListing

logger = logging.getLogger(__name__)
Base = declarative_base()

DEFAULT_DB_PATH = Path("price_pulse.db")


class CoinPriceRecord(Base):
    __tablename__ = "coin_prices"

    id = Column(Integer, primary_key=True)
    coin_id = Column(String, nullable=False, index=True)
    symbol = Column(String, nullable=False)
    name = Column(String, nullable=False)
    currency = Column(String, nullable=False)
    current_price = Column(Numeric(precision=24, scale=12), nullable=False)
    market_cap = Column(Numeric(precision=24, scale=2), nullable=False)
    total_volume = Column(Numeric(precision=24, scale=2), nullable=False)
    price_change_24h = Column(Numeric(precision=24, scale=12), nullable=False)
    last_updated = Column(DateTime, nullable=False)
    recorded_at = Column(DateTime, default=datetime.utcnow, nullable=False)


class PriceHistoryRecord(Base):
    __tablename__ = "price_history"

    id = Column(Integer, primary_key=True)
    coin_id = Column(String, nullable=False, index=True)
    currency = Column(String, nullable=False)
    timestamp = Column(DateTime, nullable=False)
    price = Column(Numeric(precision=24, scale=12), nullable=False)

    __table_args__ = (
        # Ensure we don't duplicate history points during ingestion.
        # SQLite does not enforce index name length, so keep it simple.
    )


class PriceAlertRecord(Base):
    __tablename__ = "price_alerts"

    id = Column(Integer, primary_key=True)
    coin_id = Column(String, nullable=False, index=True)
    currency = Column(String, nullable=False)
    target_price = Column(Numeric(precision=24, scale=12), nullable=False)
    direction = Column(String, nullable=False)
    active = Column(Boolean, default=True, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)


class ProductListingRecord(Base):
    __tablename__ = "product_listings"

    id = Column(Integer, primary_key=True)
    source = Column(String, nullable=False)
    title = Column(String)
    price = Column(Numeric(precision=24, scale=2))
    currency = Column(String)
    url = Column(String)
    rating = Column(String)
    scraped_at = Column(DateTime, default=datetime.utcnow, nullable=False)


def _enable_sqlite_wal(dbapi_conn, _record):
    """Enable WAL mode for better concurrent read/write performance."""
    if dbapi_conn.__class__.__name__.startswith("SQLite"):
        dbapi_conn.execute("PRAGMA journal_mode=WAL")


class Database:
    """SQLAlchemy-backed database facade."""

    def __init__(self, db_path: Optional[Path | str] = None) -> None:
        self.db_path = Path(db_path or os.getenv("DB_PATH", DEFAULT_DB_PATH)).expanduser()
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.engine = create_engine(f"sqlite:///{self.db_path}", future=True)
        event.listen(self.engine, "connect", _enable_sqlite_wal)
        Base.metadata.create_all(self.engine)
        self.Session = sessionmaker(bind=self.engine, expire_on_commit=False)

    @contextmanager
    def session(self) -> Generator[Session, None, None]:
        db = self.Session()
        try:
            yield db
            db.commit()
        except Exception:
            db.rollback()
            raise
        finally:
            db.close()

    def save_coin_prices(self, prices: list[CoinPrice]) -> None:
        """Persist a snapshot of current coin prices."""
        records = [self._coin_to_record(c) for c in prices]
        with self.session() as db:
            db.add_all(records)

    def get_latest_prices(self, limit: int = 10) -> list[CoinPrice]:
        """Return the most recent recorded price snapshot."""
        with self.session() as db:
            rows = (
                db.query(CoinPriceRecord)
                .order_by(CoinPriceRecord.recorded_at.desc())
                .limit(limit)
                .all()
            )
            return [self._record_to_coin(r) for r in rows]

    def save_price_history(self, points: list[PricePoint]) -> None:
        """Persist price history points, skipping exact duplicates."""
        records = [self._point_to_record(p) for p in points]
        with self.session() as db:
            for rec in records:
                exists = (
                    db.query(PriceHistoryRecord)
                    .filter_by(
                        coin_id=rec.coin_id,
                        currency=rec.currency,
                        timestamp=rec.timestamp,
                    )
                    .first()
                )
                if not exists:
                    db.add(rec)

    def get_price_history(self, coin_id: str, days: int = 7) -> list[PricePoint]:
        """Return price history for a coin within the last ``days`` days."""
        cutoff = datetime.utcnow() - __import__("datetime").timedelta(days=days)
        with self.session() as db:
            rows = (
                db.query(PriceHistoryRecord)
                .filter(
                    PriceHistoryRecord.coin_id == coin_id,
                    PriceHistoryRecord.timestamp >= cutoff,
                )
                .order_by(PriceHistoryRecord.timestamp.asc())
                .all()
            )
            return [self._record_to_point(r) for r in rows]

    def create_alert(self, alert: PriceAlert) -> PriceAlert:
        """Create a new price alert."""
        rec = PriceAlertRecord(
            coin_id=alert.coin_id,
            currency=alert.currency,
            target_price=alert.target_price,
            direction=alert.direction,
            active=alert.active,
            created_at=alert.created_at or datetime.utcnow(),
        )
        with self.session() as db:
            db.add(rec)
            db.flush()
            db.refresh(rec)
            return self._record_to_alert(rec)

    def get_active_alerts(self) -> list[PriceAlert]:
        """Return all active price alerts."""
        with self.session() as db:
            rows = (
                db.query(PriceAlertRecord)
                .filter(PriceAlertRecord.active == True)
                .order_by(PriceAlertRecord.created_at.desc())
                .all()
            )
            return [self._record_to_alert(r) for r in rows]

    def delete_alert(self, alert_id: int) -> bool:
        """Delete an alert by id; return True if it existed."""
        with self.session() as db:
            row = db.query(PriceAlertRecord).filter_by(id=alert_id).first()
            if row:
                db.delete(row)
                return True
            return False

    def save_product_listings(self, listings: list[ProductListing]) -> None:
        """Persist scraped product listings."""
        records = [self._product_to_record(p) for p in listings]
        with self.session() as db:
            db.add_all(records)

    def get_recent_listings(self, source: Optional[str] = None, limit: int = 50) -> list[ProductListing]:
        """Return recent product listings, optionally filtered by source."""
        with self.session() as db:
            query = db.query(ProductListingRecord)
            if source:
                query = query.filter_by(source=source)
            rows = (
                query.order_by(ProductListingRecord.scraped_at.desc())
                .limit(limit)
                .all()
            )
            return [self._record_to_product(r) for r in rows]

    # Helpers --------------------------------------------------------------

    def _coin_to_record(self, coin: CoinPrice) -> CoinPriceRecord:
        return CoinPriceRecord(
            coin_id=coin.id,
            symbol=coin.symbol,
            name=coin.name,
            currency=coin.currency,
            current_price=coin.current_price,
            market_cap=coin.market_cap,
            total_volume=coin.total_volume,
            price_change_24h=coin.price_change_24h,
            last_updated=coin.last_updated,
        )

    def _record_to_coin(self, rec: CoinPriceRecord) -> CoinPrice:
        return CoinPrice(
            id=rec.coin_id,
            symbol=rec.symbol,
            name=rec.name,
            current_price=rec.current_price,
            market_cap=rec.market_cap,
            total_volume=rec.total_volume,
            price_change_24h=rec.price_change_24h,
            last_updated=rec.last_updated,
            currency=rec.currency,
        )

    def _point_to_record(self, point: PricePoint) -> PriceHistoryRecord:
        return PriceHistoryRecord(
            coin_id=point.coin_id,
            currency=point.currency,
            timestamp=point.timestamp,
            price=point.price,
        )

    def _record_to_point(self, rec: PriceHistoryRecord) -> PricePoint:
        return PricePoint(
            coin_id=rec.coin_id,
            currency=rec.currency,
            timestamp=rec.timestamp,
            price=rec.price,
        )

    def _record_to_alert(self, rec: PriceAlertRecord) -> PriceAlert:
        return PriceAlert(
            id=rec.id,
            coin_id=rec.coin_id,
            currency=rec.currency,
            target_price=Decimal(str(rec.target_price)),
            direction=rec.direction,
            active=rec.active,
            created_at=rec.created_at,
        )

    def _product_to_record(self, product: ProductListing) -> ProductListingRecord:
        return ProductListingRecord(
            source=product.source,
            title=product.title,
            price=product.price,
            currency=product.currency,
            url=product.url,
            rating=product.rating,
            scraped_at=product.scraped_at,
        )

    def _record_to_product(self, rec: ProductListingRecord) -> ProductListing:
        return ProductListing(
            source=rec.source,
            title=rec.title,
            price=rec.price,
            currency=rec.currency,
            url=rec.url,
            rating=rec.rating,
            scraped_at=rec.scraped_at,
        )
