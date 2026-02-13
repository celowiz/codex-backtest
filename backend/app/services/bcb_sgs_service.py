"""Banco Central SGS data ingestion service for CDI and related benchmarks."""

from __future__ import annotations

import json
from datetime import date, datetime, timedelta
from typing import Iterable
from urllib.parse import urlencode
from urllib.request import urlopen

from app.domain.entities import Price
from app.domain.interfaces import MarketDataRepository


class BcbSgsService:
    """Fetch and transform BCB SGS series into price-like entities."""

    def __init__(
        self,
        repository: MarketDataRepository,
        *,
        base_url: str = "https://api.bcb.gov.br/dados/serie/bcdata.sgs",
        cdi_series_id: int = 12,
    ) -> None:
        self._repository = repository
        self._base_url = base_url.rstrip("/")
        self._cdi_series_id = cdi_series_id

    def sync_cdi(self, *, start_date: date | None = None, end_date: date | None = None) -> int:
        """Sync CDI daily series into the market data store."""
        return self.sync_series(
            symbol="CDI",
            series_id=self._cdi_series_id,
            start_date=start_date,
            end_date=end_date,
        )

    def sync_series(
        self,
        *,
        symbol: str,
        series_id: int,
        start_date: date | None = None,
        end_date: date | None = None,
    ) -> int:
        """Sync an SGS series into prices, using a cumulative index."""
        normalized_symbol = symbol.strip().upper()
        asset = self._repository.get_asset_by_symbol(normalized_symbol)
        if asset is None:
            self._repository.create_asset(normalized_symbol, normalized_symbol)

        latest_date = self._repository.get_latest_price_date(normalized_symbol)
        latest_value = 1.0
        if latest_date is not None:
            latest_rows = self._repository.get_prices(normalized_symbol, start_date=latest_date, end_date=latest_date)
            if latest_rows:
                latest_value = float(latest_rows[-1].close)

        if start_date is None and latest_date is not None:
            start_date = latest_date + timedelta(days=1)

        if end_date is not None and start_date is not None and start_date > end_date:
            return 0

        records = self._fetch_series(series_id, start_date=start_date, end_date=end_date)
        if not records:
            return 0

        prices: list[Price] = []
        current_value = latest_value
        for record_date, daily_rate in records:
            current_value *= 1.0 + daily_rate
            prices.append(
                Price(
                    id=None,
                    asset_id=None,
                    date=record_date,
                    open=current_value,
                    high=current_value,
                    low=current_value,
                    close=current_value,
                    adjusted_close=current_value,
                    volume=0,
                )
            )

        return self._repository.save_prices(normalized_symbol, prices)

    def _fetch_series(
        self,
        series_id: int,
        *,
        start_date: date | None,
        end_date: date | None,
    ) -> list[tuple[date, float]]:
        """Fetch SGS data and return (date, daily_rate) entries."""
        if start_date is None and end_date is None:
            raise ValueError("start_date or end_date must be provided for SGS series fetch.")

        date_ranges = list(_chunk_date_range(start_date, end_date))
        records: list[tuple[date, float]] = []
        for chunk_start, chunk_end in date_ranges:
            params = {
                "formato": "json",
                "dataInicial": chunk_start.strftime("%d/%m/%Y") if chunk_start else None,
                "dataFinal": chunk_end.strftime("%d/%m/%Y") if chunk_end else None,
            }
            query = urlencode({key: value for key, value in params.items() if value})
            url = f"{self._base_url}/{series_id}/dados?{query}"
            with urlopen(url, timeout=30) as response:  # nosec - controlled endpoint
                payload = json.loads(response.read().decode("utf-8"))

            for item in payload:
                raw_date = item.get("data")
                raw_value = item.get("valor")
                if not raw_date or raw_value is None:
                    continue
                parsed_date = datetime.strptime(raw_date, "%d/%m/%Y").date()
                value_str = str(raw_value).replace(",", ".")
                daily_rate = float(value_str) / 100.0
                records.append((parsed_date, daily_rate))

        records.sort(key=lambda item: item[0])
        return records


def _chunk_date_range(
    start_date: date | None,
    end_date: date | None,
    *,
    max_days: int = 3650,
) -> Iterable[tuple[date | None, date | None]]:
    if start_date is None or end_date is None:
        yield start_date, end_date
        return

    current = start_date
    while current <= end_date:
        chunk_end = min(current + timedelta(days=max_days), end_date)
        yield current, chunk_end
        current = chunk_end + timedelta(days=1)
