"""Yahoo Finance market data ingestion service."""

from __future__ import annotations

from collections.abc import Callable
from datetime import date, timedelta
import logging
import math
from typing import Any

from app.domain.entities import Price
from app.domain.interfaces import MarketDataRepository

DownloadFn = Callable[[str, date | None, date | None], Any]
NameResolverFn = Callable[[str], str]
logger = logging.getLogger(__name__)
_REPAIR_LOOKBACK_DAYS = 5


class YahooMarketDataService:
    """Fetch and transform Yahoo Finance data into domain price entities."""

    def __init__(
        self,
        repository: MarketDataRepository,
        download_fn: DownloadFn | None = None,
        name_resolver: NameResolverFn | None = None,
    ) -> None:
        self._repository = repository
        self._download_fn = download_fn or self._default_download
        self._name_resolver = name_resolver or self._default_name_resolver

    def resolve_asset_name(self, symbol: str) -> str:
        """Resolve a human-readable asset name for first-time asset creation."""
        normalized_symbol = symbol.strip().upper()
        resolved_name = self._name_resolver(normalized_symbol).strip()
        return resolved_name or normalized_symbol

    def fetch_incremental_prices(
        self,
        symbol: str,
        *,
        start_date: date | None = None,
        end_date: date | None = None,
    ) -> list[Price]:
        """Fetch historical rows for the requested range or incrementally when range is omitted."""
        normalized_symbol = symbol.strip().upper()
        latest_date = self._repository.get_latest_price_date(normalized_symbol)
        # Re-fetch a small trailing window when doing incremental syncs so revised Yahoo candles can be repaired.
        repair_start = (latest_date - timedelta(days=_REPAIR_LOOKBACK_DAYS)) if latest_date is not None else None
        download_start = start_date if start_date is not None else repair_start
        # Yahoo end date is exclusive; add one day so API users can send inclusive end_date.
        download_end = (end_date + timedelta(days=1)) if end_date is not None else (date.today() + timedelta(days=1))

        raw_frame = self._download_fn(normalized_symbol, download_start, download_end)
        if raw_frame is None or raw_frame.empty:
            return []

        normalized_frame = self._normalize_frame(raw_frame)
        required_columns = {"Open", "High", "Low", "Close", "Adj Close", "Volume"}
        missing = required_columns.difference(set(normalized_frame.columns))
        if missing:
            raise ValueError(f"Missing expected Yahoo columns: {sorted(missing)}")

        prices: list[Price] = []
        for index, row in normalized_frame.sort_index().iterrows():
            row_date = index.date() if hasattr(index, "date") else index
            if start_date is not None and row_date < start_date:
                continue
            if end_date is not None and row_date > end_date:
                continue
            open_price = float(row["Open"])
            high_price = float(row["High"])
            low_price = float(row["Low"])
            close_price = float(row["Close"])
            adjusted_close = float(row["Adj Close"])
            volume = int(row["Volume"])

            is_all_zero_candle = (
                open_price == 0.0
                and high_price == 0.0
                and low_price == 0.0
                and close_price == 0.0
                and adjusted_close == 0.0
                and volume == 0
            )
            if is_all_zero_candle:
                logger.warning("yahoo_skip_all_zero_candle symbol=%s date=%s", normalized_symbol, row_date)
                continue

            is_partial_zero_candle = (
                open_price == 0.0
                and high_price == 0.0
                and low_price == 0.0
                and volume == 0
                and (close_price > 0.0 or adjusted_close > 0.0)
            )
            if is_partial_zero_candle:
                logger.warning(
                    "yahoo_skip_malformed_candle symbol=%s date=%s close=%s",
                    normalized_symbol,
                    row_date,
                    close_price,
                )
                continue

            if not all(math.isfinite(value) for value in (open_price, high_price, low_price, close_price, adjusted_close)):
                logger.warning("yahoo_skip_non_finite_candle symbol=%s date=%s", normalized_symbol, row_date)
                continue

            prices.append(
                Price(
                    id=None,
                    asset_id=None,
                    date=row_date,
                    open=open_price,
                    high=high_price,
                    low=low_price,
                    close=close_price,
                    adjusted_close=adjusted_close,
                    volume=volume,
                )
            )

        return prices

    def sync_symbol(
        self,
        symbol: str,
        *,
        start_date: date | None = None,
        end_date: date | None = None,
    ) -> int:
        """Sync a symbol end-to-end and return inserted rows."""
        normalized_symbol = symbol.strip().upper()
        asset = self._repository.get_asset_by_symbol(normalized_symbol)
        if asset is None:
            asset_name = self.resolve_asset_name(normalized_symbol)
            self._repository.create_asset(normalized_symbol, asset_name)

        prices = self.fetch_incremental_prices(
            normalized_symbol,
            start_date=start_date,
            end_date=end_date,
        )
        return self._repository.save_prices(normalized_symbol, prices)

    @staticmethod
    def _default_download(symbol: str, start: date | None, end: date | None) -> Any:
        try:
            import yfinance as yf
        except ModuleNotFoundError as exc:  # pragma: no cover
            raise RuntimeError("yfinance is required for Yahoo ingestion. Run: uv add yfinance") from exc

        return yf.download(
            tickers=symbol,
            start=start.isoformat() if start is not None else None,
            end=end.isoformat() if end is not None else None,
            interval="1d",
            auto_adjust=False,
            actions=False,
            progress=False,
            threads=False,
        )

    @staticmethod
    def _default_name_resolver(symbol: str) -> str:
        try:
            import yfinance as yf
        except ModuleNotFoundError:
            return symbol

        try:
            ticker = yf.Ticker(symbol)
            info = ticker.get_info()
        except Exception:
            return symbol

        return str(info.get("longName") or info.get("shortName") or symbol)

    @staticmethod
    def _normalize_frame(frame: Any) -> Any:
        """Normalize Yahoo output (single/multi-index columns) to a flat schema."""
        columns = frame.columns
        if hasattr(columns, "nlevels") and columns.nlevels > 1:
            frame = frame.copy()
            frame.columns = [column[0] for column in columns]
        return frame

    # TODO: Add provider abstraction so Yahoo can be swapped with Polygon/AlphaVantage/IBKR.
    # TODO: Add corporate actions adjustment pipeline for splits and dividends consistency.
    # TODO: Add async market data fetcher using httpx + asyncio for high-throughput ingestion.
