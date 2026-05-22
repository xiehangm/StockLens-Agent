from __future__ import annotations

import asyncio
from typing import Any

import httpx


class AlphaVantageClient:
    provider_name = "alpha_vantage"

    def __init__(self, api_key: str) -> None:
        self.api_key = api_key
        self.base_url = "https://www.alphavantage.co/query"

    async def fetch_quote(self, symbol: str) -> dict[str, Any]:
        symbol = symbol.strip().upper()
        if not self.api_key:
            raise RuntimeError("ALPHA_VANTAGE_API_KEY is not configured")

        try:
            async with httpx.AsyncClient(timeout=20) as client:
                quote_response = await client.get(
                    self.base_url,
                    params={
                        "function": "GLOBAL_QUOTE",
                        "symbol": symbol,
                        "apikey": self.api_key,
                    },
                )
                quote_response.raise_for_status()
                quote_payload = quote_response.json()

                await asyncio.sleep(1.2)

                daily_response = await client.get(
                    self.base_url,
                    params={
                        "function": "TIME_SERIES_DAILY",
                        "symbol": symbol,
                        "outputsize": "compact",
                        "apikey": self.api_key,
                    },
                )
                daily_response.raise_for_status()
                daily_payload = daily_response.json()
        except httpx.HTTPError as exc:
            raise RuntimeError("无法连接 Alpha Vantage 行情服务，请检查网络、代理或 API Key") from exc

        return self._normalize(symbol, quote_payload, daily_payload)

    def _normalize(
        self,
        symbol: str,
        quote_payload: dict[str, Any],
        daily_payload: dict[str, Any],
    ) -> dict[str, Any]:
        quote = quote_payload.get("Global Quote", {})
        time_series = daily_payload.get("Time Series (Daily)", {})
        prices = []
        for day, values in list(time_series.items())[:60]:
            prices.append(
                {
                    "date": day,
                    "open": self._float(values.get("1. open")),
                    "high": self._float(values.get("2. high")),
                    "low": self._float(values.get("3. low")),
                    "close": self._float(values.get("4. close")),
                    "volume": self._float(values.get("5. volume")),
                }
            )
        prices.reverse()

        latest_close = self._float(quote.get("05. price"))
        previous_close = self._float(quote.get("08. previous close"))
        change_percent = quote.get("10. change percent", "").replace("%", "")

        return {
            "symbol": symbol,
            "provider": self.provider_name,
            "quote": {
                "price": latest_close,
                "open": self._float(quote.get("02. open")),
                "high": self._float(quote.get("03. high")),
                "low": self._float(quote.get("04. low")),
                "volume": self._float(quote.get("06. volume")),
                "latest_trading_day": quote.get("07. latest trading day"),
                "previous_close": previous_close,
                "change": self._float(quote.get("09. change")),
                "change_percent": self._float(change_percent),
            },
            "daily": prices,
            "raw_notice": quote_payload.get("Note")
            or quote_payload.get("Information")
            or daily_payload.get("Note")
            or daily_payload.get("Information"),
        }

    def _float(self, value: Any) -> float | None:
        if value in (None, ""):
            return None
        try:
            return float(value)
        except (TypeError, ValueError):
            return None
