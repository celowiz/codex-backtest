"""SQLAlchemy implementation of the market data repository."""

from __future__ import annotations

from collections.abc import Iterator, Sequence
from datetime import date
from itertools import islice

from sqlalchemy import insert, select
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.domain.entities import Asset, Price
from app.domain.interfaces import MarketDataRepository
from app.infrastructure.db.models import AssetModel, PriceModel


def _chunked(values: list[date], chunk_size: int) -> Iterator[list[date]]:
    """Yield fixed-size chunks from a list."""
    iterator = iter(values)
    while chunk := list(islice(iterator, chunk_size)):
        yield chunk


class SQLMarketDataRepository(MarketDataRepository):
    """Market data repository backed by SQLAlchemy ORM models."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def get_asset_by_symbol(self, symbol: str) -> Asset | None:
        normalized_symbol = symbol.strip().upper()
        stmt = select(AssetModel).where(AssetModel.symbol == normalized_symbol)
        model = self._session.scalar(stmt)
        return self._to_asset_entity(model) if model is not None else None

    def create_asset(self, symbol: str, name: str) -> Asset:
        normalized_symbol = symbol.strip().upper()
        model = AssetModel(symbol=normalized_symbol, name=name.strip() or normalized_symbol)
        try:
            self._session.add(model)
            self._session.flush()
        except SQLAlchemyError:
            self._session.rollback()
            raise
        return self._to_asset_entity(model)

    def get_latest_price_date(self, symbol: str) -> date | None:
        normalized_symbol = symbol.strip().upper()
        stmt = (
            select(PriceModel.date)
            .join(AssetModel, PriceModel.asset_id == AssetModel.id)
            .where(AssetModel.symbol == normalized_symbol)
            .order_by(PriceModel.date.desc())
            .limit(1)
        )
        return self._session.scalar(stmt)

    def get_earliest_price_date(self, symbol: str) -> date | None:
        normalized_symbol = symbol.strip().upper()
        stmt = (
            select(PriceModel.date)
            .join(AssetModel, PriceModel.asset_id == AssetModel.id)
            .where(AssetModel.symbol == normalized_symbol)
            .order_by(PriceModel.date.asc())
            .limit(1)
        )
        return self._session.scalar(stmt)

    def save_prices(self, symbol: str, prices: Sequence[Price]) -> int:
        if not prices:
            return 0

        normalized_symbol = symbol.strip().upper()
        asset = self.get_asset_by_symbol(normalized_symbol)
        if asset is None:
            asset = self.create_asset(symbol=normalized_symbol, name=normalized_symbol)

        assert asset.id is not None  # Guaranteed by flush during creation or persisted row.

        # Keep one row per date in-memory before touching the database.
        unique_prices: dict[date, Price] = {}
        for price in prices:
            unique_prices[price.date] = price

        candidate_dates = sorted(unique_prices.keys())
        existing_dates: set[date] = set()

        # SQLite has an IN-clause parameter limit; chunking keeps queries portable.
        for chunk in _chunked(candidate_dates, chunk_size=900):
            existing_stmt = select(PriceModel.date).where(
                PriceModel.asset_id == asset.id,
                PriceModel.date.in_(chunk),
            )
            existing_dates.update(self._session.scalars(existing_stmt).all())

        rows_to_write = []
        inserted_rows = 0
        for price_date in candidate_dates:
            price = unique_prices[price_date]
            if price_date not in existing_dates:
                inserted_rows += 1
            rows_to_write.append(
                {
                    "asset_id": asset.id,
                    "date": price.date,
                    "open": price.open,
                    "high": price.high,
                    "low": price.low,
                    "close": price.close,
                    "adjusted_close": price.adjusted_close,
                    "volume": int(price.volume),
                }
            )

        if not rows_to_write:
            return 0

        try:
            bind = self._session.get_bind()
            dialect_name = bind.dialect.name if bind is not None else ""
            if dialect_name == "sqlite":
                insert_stmt = sqlite_insert(PriceModel).values(rows_to_write)
                upsert_stmt = insert_stmt.on_conflict_do_update(
                    index_elements=["asset_id", "date"],
                    set_={
                        "open": insert_stmt.excluded.open,
                        "high": insert_stmt.excluded.high,
                        "low": insert_stmt.excluded.low,
                        "close": insert_stmt.excluded.close,
                        "adjusted_close": insert_stmt.excluded.adjusted_close,
                        "volume": insert_stmt.excluded.volume,
                    },
                )
                self._session.execute(upsert_stmt)
            else:
                rows_to_insert = [row for row in rows_to_write if row["date"] not in existing_dates]
                if rows_to_insert:
                    self._session.execute(insert(PriceModel), rows_to_insert)
            self._session.flush()
        except SQLAlchemyError:
            self._session.rollback()
            raise

        return inserted_rows

    def get_prices(
        self,
        symbol: str,
        start_date: date | None = None,
        end_date: date | None = None,
    ) -> Sequence[Price]:
        normalized_symbol = symbol.strip().upper()

        stmt = (
            select(PriceModel)
            .join(AssetModel, PriceModel.asset_id == AssetModel.id)
            .where(AssetModel.symbol == normalized_symbol)
        )

        if start_date is not None:
            stmt = stmt.where(PriceModel.date >= start_date)
        if end_date is not None:
            stmt = stmt.where(PriceModel.date <= end_date)

        stmt = stmt.order_by(PriceModel.date.asc())
        price_models = self._session.scalars(stmt).all()
        # TODO: Add Redis caching for read-heavy historical price query ranges.
        return [self._to_price_entity(model) for model in price_models]

    @staticmethod
    def _to_asset_entity(model: AssetModel) -> Asset:
        return Asset(
            id=model.id,
            symbol=model.symbol,
            name=model.name,
            created_at=model.created_at,
        )

    @staticmethod
    def _to_price_entity(model: PriceModel) -> Price:
        return Price(
            id=model.id,
            asset_id=model.asset_id,
            date=model.date,
            open=model.open,
            high=model.high,
            low=model.low,
            close=model.close,
            adjusted_close=model.adjusted_close,
            volume=model.volume,
        )
