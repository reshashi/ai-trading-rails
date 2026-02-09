"""CoinGecko market data provider for cryptocurrency quotes and history.

Uses the pycoingecko library to fetch real-time prices, historical OHLCV data,
and market overview information for cryptocurrencies.  Options-related methods
are not applicable to crypto and raise ``NotImplementedError`` or return empty
results as appropriate.
"""

import asyncio
import logging
import time
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation
from typing import Optional

from pycoingecko import CoinGeckoAPI

from .models import (
    MarketSnapshot,
    OHLCV,
    OptionsChain,
    Quote,
    Timeframe,
)
from .service import MarketDataService

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Symbol-to-CoinGecko-ID mapping
# ---------------------------------------------------------------------------

_SYMBOL_TO_COINGECKO_ID: dict[str, str] = {
    "BTC": "bitcoin",
    "ETH": "ethereum",
    "SOL": "solana",
    "DOGE": "dogecoin",
    "ADA": "cardano",
    "DOT": "polkadot",
    "LINK": "chainlink",
    "AVAX": "avalanche-2",
    "MATIC": "matic-network",
    "UNI": "uniswap",
    "XRP": "ripple",
    "LTC": "litecoin",
    "ATOM": "cosmos",
    "NEAR": "near",
    "APT": "aptos",
    "ARB": "arbitrum",
    "OP": "optimism",
    "FIL": "filecoin",
    "AAVE": "aave",
    "MKR": "maker",
    "CRV": "curve-dao-token",
    "SNX": "havven",
    "SHIB": "shiba-inu",
    "PEPE": "pepe",
    "BNB": "binancecoin",
    "TRX": "tron",
    "TON": "the-open-network",
    "SUI": "sui",
    "SEI": "sei-network",
    "INJ": "injective-protocol",
    "TIA": "celestia",
    "RENDER": "render-token",
    "FET": "fetch-ai",
}

# Timeframe -> approximate seconds-per-bar (used to compute the date range
# needed to pull *bars* data points from CoinGecko's market chart endpoint).
_TIMEFRAME_SECONDS: dict[Timeframe, int] = {
    Timeframe.MINUTE_1: 60,
    Timeframe.MINUTE_5: 300,
    Timeframe.MINUTE_15: 900,
    Timeframe.MINUTE_30: 1800,
    Timeframe.HOUR_1: 3600,
    Timeframe.HOUR_4: 14400,
    Timeframe.DAY_1: 86400,
    Timeframe.WEEK_1: 604800,
    Timeframe.MONTH_1: 2592000,
}


def _to_decimal(value: object, default: Decimal = Decimal("0")) -> Decimal:
    """Safely convert a value to Decimal."""
    if value is None:
        return default
    try:
        return Decimal(str(value))
    except (InvalidOperation, ValueError, TypeError):
        return default


def _normalize_symbol(symbol: str) -> str:
    """Strip common suffixes (``-USD``, ``/USD``) and upper-case the symbol."""
    s = symbol.upper()
    for suffix in ("-USD", "/USD", "USD", "-USDT", "/USDT"):
        if s.endswith(suffix):
            s = s[: -len(suffix)]
            break
    return s


def _resolve_coingecko_id(symbol: str) -> str:
    """Resolve a trading symbol to a CoinGecko coin ID.

    Raises:
        KeyError: If the symbol cannot be mapped to a CoinGecko ID.
    """
    normalized = _normalize_symbol(symbol)
    cg_id = _SYMBOL_TO_COINGECKO_ID.get(normalized)
    if cg_id is None:
        raise KeyError(
            f"Unknown crypto symbol '{symbol}'. "
            f"Add a mapping in _SYMBOL_TO_COINGECKO_ID or use the CoinGecko coin ID directly."
        )
    return cg_id


class CoinGeckoProvider(MarketDataService):
    """Market data provider backed by the CoinGecko public API.

    All blocking ``pycoingecko`` calls are dispatched to a thread pool via
    ``asyncio.to_thread``.  A simple per-second rate limiter keeps request
    volume within the free-tier limit (~10-30 calls/minute).
    """

    # Minimum interval between API calls in seconds (free tier guard).
    _MIN_CALL_INTERVAL: float = 2.5

    def __init__(self) -> None:
        self._cg = CoinGeckoAPI()
        self._last_call_ts: float = 0.0

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _rate_limit(self) -> None:
        """Block (in the worker thread) until the minimum call interval has elapsed."""
        elapsed = time.monotonic() - self._last_call_ts
        if elapsed < self._MIN_CALL_INTERVAL:
            time.sleep(self._MIN_CALL_INTERVAL - elapsed)
        self._last_call_ts = time.monotonic()

    def _sync_get_quote(self, symbol: str) -> Quote:
        """Fetch a crypto quote synchronously."""
        cg_id = _resolve_coingecko_id(symbol)
        self._rate_limit()

        data = self._cg.get_price(
            ids=cg_id,
            vs_currencies="usd",
            include_24hr_vol="true",
            include_24hr_change="true",
            include_last_updated_at="true",
            include_market_cap="true",
        )

        if cg_id not in data:
            raise KeyError(f"CoinGecko returned no data for {cg_id}")

        coin = data[cg_id]
        price = _to_decimal(coin.get("usd"))
        change_pct = _to_decimal(coin.get("usd_24h_change"))
        volume_24h = int(_to_decimal(coin.get("usd_24h_vol")))

        # CoinGecko doesn't provide bid/ask, open, high, low in this endpoint.
        # We use the price as a best-effort proxy and fill unknowns with zeros.
        change = price * change_pct / Decimal("100") if change_pct else Decimal("0")
        prev_close = price - change if change else price

        normalized = _normalize_symbol(symbol)

        return Quote(
            symbol=normalized,
            bid=price.quantize(Decimal("0.01")),
            ask=price.quantize(Decimal("0.01")),
            bid_size=0,
            ask_size=0,
            last=price.quantize(Decimal("0.01")),
            last_size=0,
            volume=volume_24h,
            open=Decimal("0"),  # not available from this endpoint
            high=Decimal("0"),
            low=Decimal("0"),
            close=prev_close.quantize(Decimal("0.01")),
            change=change.quantize(Decimal("0.01")),
            change_percent=change_pct.quantize(Decimal("0.01")),
        )

    def _sync_get_historical(
        self,
        symbol: str,
        timeframe: Timeframe,
        bars: int,
        end_date: Optional[datetime],
    ) -> list[OHLCV]:
        """Fetch historical market chart data synchronously.

        CoinGecko's ``/coins/{id}/market_chart/range`` returns granularity
        that depends on the date range:
          - 1-day range  -> ~5-minute candles
          - 1-90 days    -> hourly candles
          - >90 days     -> daily candles

        We pick a date range that matches the requested timeframe as closely
        as possible and then sub-sample to the requested number of bars.
        """
        cg_id = _resolve_coingecko_id(symbol)
        if end_date is None:
            end_date = datetime.now(tz=timezone.utc)
        elif end_date.tzinfo is None:
            end_date = end_date.replace(tzinfo=timezone.utc)

        secs_per_bar = _TIMEFRAME_SECONDS.get(timeframe, 86400)
        total_seconds = secs_per_bar * bars

        # Add 20 % buffer so we have enough points after sub-sampling
        start_dt = end_date - timedelta(seconds=int(total_seconds * 1.2))
        from_ts = int(start_dt.timestamp())
        to_ts = int(end_date.timestamp())

        self._rate_limit()
        data = self._cg.get_coin_market_chart_range_by_id(
            id=cg_id,
            vs_currency="usd",
            from_timestamp=str(from_ts),
            to_timestamp=str(to_ts),
        )

        prices: list[list[float]] = data.get("prices", [])
        volumes: list[list[float]] = data.get("total_volumes", [])

        if not prices:
            logger.warning("CoinGecko returned no price data for %s", symbol)
            return []

        # Build a volume lookup keyed by timestamp (ms)
        vol_map: dict[int, float] = {}
        for entry in volumes:
            if len(entry) >= 2:
                vol_map[int(entry[0])] = entry[1]

        # Sub-sample: pick points that are closest to each expected bar timestamp
        target_timestamps: list[float] = []
        for i in range(bars):
            target_timestamps.append(
                end_date.timestamp() - secs_per_bar * (bars - 1 - i)
            )

        # Build raw points (ts_ms, price)
        raw_points: list[tuple[int, float]] = [
            (int(p[0]), p[1]) for p in prices if len(p) >= 2
        ]
        if not raw_points:
            return []

        # For each target, pick the nearest raw point
        sampled: list[tuple[int, float]] = []
        raw_idx = 0
        for target_ts in target_timestamps:
            target_ms = target_ts * 1000
            # Advance raw_idx to closest
            while (
                raw_idx < len(raw_points) - 1
                and abs(raw_points[raw_idx + 1][0] - target_ms)
                <= abs(raw_points[raw_idx][0] - target_ms)
            ):
                raw_idx += 1
            sampled.append(raw_points[raw_idx])

        normalized = _normalize_symbol(symbol)
        result: list[OHLCV] = []
        for ts_ms, price_val in sampled:
            ts = datetime.fromtimestamp(ts_ms / 1000, tz=timezone.utc).replace(tzinfo=None)
            price = _to_decimal(price_val).quantize(Decimal("0.01"))
            vol = int(vol_map.get(ts_ms, 0))

            result.append(
                OHLCV(
                    symbol=normalized,
                    timestamp=ts,
                    open=price,
                    high=price,
                    low=price,
                    close=price,
                    volume=vol,
                    timeframe=timeframe,
                    vwap=price,
                )
            )

        return result[-bars:]  # trim to exact count

    def _sync_get_market_snapshot(self) -> MarketSnapshot:
        """Build a crypto market snapshot synchronously."""
        self._rate_limit()

        # Fetch BTC price and global data
        btc_data = self._cg.get_price(
            ids="bitcoin",
            vs_currencies="usd",
            include_24hr_change="true",
        )
        btc_price = _to_decimal(btc_data.get("bitcoin", {}).get("usd"))

        # Use the Fear & Greed index as a volatility proxy.
        # CoinGecko doesn't provide it directly, so we fall back to a default.
        # A more advanced implementation could call alternative.me API.
        vix_proxy = Decimal("50")  # neutral default
        try:
            self._rate_limit()
            global_data = self._cg.get_global()
            # market_cap_change_percentage_24h_usd can serve as a rough sentiment proxy
            mkt_change = _to_decimal(
                global_data.get("data", global_data).get(
                    "market_cap_change_percentage_24h_usd", 0
                )
            )
            # Map change to a pseudo-VIX: larger absolute change -> higher "volatility"
            vix_proxy = (abs(mkt_change) * Decimal("3") + Decimal("15")).quantize(
                Decimal("0.01")
            )
        except Exception as exc:
            logger.warning("Could not fetch CoinGecko global data: %s", exc)

        now = datetime.now(tz=timezone.utc)
        return MarketSnapshot(
            timestamp=now.replace(tzinfo=None),
            spy_price=btc_price.quantize(Decimal("0.01")),  # BTC as the "index"
            vix=vix_proxy,
            market_status="open",  # crypto markets are always open
            trading_day=now.date(),
        )

    # ------------------------------------------------------------------
    # Public async interface (MarketDataService)
    # ------------------------------------------------------------------

    async def get_quote(self, symbol: str) -> Quote:
        """Get a real-time cryptocurrency quote from CoinGecko.

        Args:
            symbol: Crypto symbol (e.g. ``"BTC"``, ``"ETH"``, ``"SOL-USD"``).

        Returns:
            A populated :class:`Quote` dataclass.

        Raises:
            KeyError: If the symbol cannot be mapped to a CoinGecko coin ID.
            ConnectionError: If the CoinGecko API is unreachable.
        """
        logger.debug("Fetching CoinGecko quote for %s", symbol)
        try:
            return await asyncio.to_thread(self._sync_get_quote, symbol)
        except KeyError:
            raise
        except Exception as exc:
            logger.error("CoinGecko quote request failed for %s: %s", symbol, exc)
            raise ConnectionError(
                f"CoinGecko request failed for {symbol}: {exc}"
            ) from exc

    async def get_historical(
        self,
        symbol: str,
        timeframe: Timeframe,
        bars: int,
        end_date: Optional[datetime] = None,
    ) -> list[OHLCV]:
        """Get historical cryptocurrency price data from CoinGecko.

        Note: CoinGecko only provides price (not true OHLC candles) on the
        free tier.  The returned bars will have open == high == low == close.

        Args:
            symbol: Crypto symbol.
            timeframe: Desired bar interval.
            bars: Number of bars to retrieve.
            end_date: End timestamp (defaults to now).

        Returns:
            List of :class:`OHLCV` bars, oldest first.
        """
        logger.debug(
            "Fetching %d %s bars for %s from CoinGecko", bars, timeframe.value, symbol
        )
        try:
            return await asyncio.to_thread(
                self._sync_get_historical, symbol, timeframe, bars, end_date
            )
        except KeyError:
            raise
        except Exception as exc:
            logger.error(
                "CoinGecko historical request failed for %s: %s", symbol, exc
            )
            raise ConnectionError(
                f"CoinGecko history request failed for {symbol}: {exc}"
            ) from exc

    async def get_options_chain(
        self,
        underlying: str,
        expiry: date,
    ) -> OptionsChain:
        """Not supported for cryptocurrency markets.

        Raises:
            NotImplementedError: Always. Crypto does not have standardized
                exchange-traded options chains available via CoinGecko.
        """
        raise NotImplementedError(
            "Options chains are not available for cryptocurrencies via CoinGecko. "
            "Use a derivatives exchange API (e.g. Deribit) for crypto options."
        )

    async def get_market_snapshot(self) -> MarketSnapshot:
        """Get a crypto market snapshot using Bitcoin as the benchmark.

        Returns:
            A :class:`MarketSnapshot` where ``spy_price`` is the BTC price
            and ``vix`` is a volatility proxy derived from 24h market cap change.
        """
        logger.debug("Fetching crypto market snapshot from CoinGecko")
        try:
            return await asyncio.to_thread(self._sync_get_market_snapshot)
        except Exception as exc:
            logger.error("CoinGecko market snapshot failed: %s", exc)
            raise ConnectionError(
                f"CoinGecko market snapshot request failed: {exc}"
            ) from exc

    async def get_option_expirations(self, underlying: str) -> list[date]:
        """Return an empty list -- crypto options are not supported via CoinGecko.

        Args:
            underlying: Ignored.

        Returns:
            An empty list.
        """
        return []
