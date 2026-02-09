"""Yahoo Finance market data provider.

Uses the yfinance library to fetch real-time quotes, historical OHLCV data,
and options chain information for US equities and ETFs.
"""

import asyncio
import logging
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation
from typing import Optional

import yfinance as yf

from .models import (
    Greeks,
    MarketSnapshot,
    OHLCV,
    OptionContract,
    OptionsChain,
    Quote,
    Timeframe,
)
from .service import MarketDataService

logger = logging.getLogger(__name__)

# Mapping from our Timeframe enum to yfinance interval strings
_TIMEFRAME_TO_YF_INTERVAL: dict[Timeframe, str] = {
    Timeframe.MINUTE_1: "1m",
    Timeframe.MINUTE_5: "5m",
    Timeframe.MINUTE_15: "15m",
    Timeframe.MINUTE_30: "30m",
    Timeframe.HOUR_1: "1h",
    Timeframe.HOUR_4: "1h",  # yfinance has no 4h; we fetch 1h and resample
    Timeframe.DAY_1: "1d",
    Timeframe.WEEK_1: "1wk",
    Timeframe.MONTH_1: "1mo",
}

# yfinance restricts intraday data to certain lookback windows
_YF_MAX_PERIOD: dict[str, int] = {
    "1m": 7,        # 7 calendar days
    "5m": 60,       # 60 calendar days
    "15m": 60,
    "30m": 60,
    "1h": 730,      # ~2 years
    "1d": 36500,    # effectively unlimited
    "1wk": 36500,
    "1mo": 36500,
}


def _to_decimal(value: object, default: Decimal = Decimal("0")) -> Decimal:
    """Safely convert a value to Decimal, returning default on failure."""
    if value is None:
        return default
    try:
        return Decimal(str(value))
    except (InvalidOperation, ValueError, TypeError):
        return default


class YahooFinanceProvider(MarketDataService):
    """Market data provider backed by Yahoo Finance (yfinance).

    All blocking yfinance calls are dispatched to a thread pool via
    ``asyncio.to_thread`` so the async event loop is never blocked.
    """

    def __init__(self) -> None:
        self._ticker_cache: dict[str, yf.Ticker] = {}

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _get_ticker(self, symbol: str) -> yf.Ticker:
        """Return a cached yfinance Ticker instance for *symbol*."""
        symbol = symbol.upper()
        if symbol not in self._ticker_cache:
            self._ticker_cache[symbol] = yf.Ticker(symbol)
        return self._ticker_cache[symbol]

    def _sync_get_quote(self, symbol: str) -> Quote:
        """Fetch a quote synchronously (runs inside a worker thread)."""
        ticker = self._get_ticker(symbol)
        info = ticker.info  # dict – may raise on invalid symbols

        # fast_info provides a lighter subset; fall back to info for missing fields
        fast = ticker.fast_info

        last_price = _to_decimal(getattr(fast, "last_price", None)) or _to_decimal(
            info.get("regularMarketPrice")
        )
        prev_close = _to_decimal(
            getattr(fast, "previous_close", None)
        ) or _to_decimal(info.get("regularMarketPreviousClose"))
        open_price = _to_decimal(getattr(fast, "open", None)) or _to_decimal(
            info.get("regularMarketOpen")
        )
        day_high = _to_decimal(getattr(fast, "day_high", None)) or _to_decimal(
            info.get("regularMarketDayHigh")
        )
        day_low = _to_decimal(getattr(fast, "day_low", None)) or _to_decimal(
            info.get("regularMarketDayLow")
        )
        volume = int(
            getattr(fast, "last_volume", 0)
            or info.get("regularMarketVolume", 0)
            or 0
        )

        bid = _to_decimal(info.get("bid"))
        ask = _to_decimal(info.get("ask"))
        bid_size = int(info.get("bidSize", 0) or 0)
        ask_size = int(info.get("askSize", 0) or 0)

        change = last_price - prev_close if prev_close else Decimal("0")
        change_pct = (
            (change / prev_close * 100) if prev_close and prev_close != 0 else Decimal("0")
        )

        return Quote(
            symbol=symbol.upper(),
            bid=bid.quantize(Decimal("0.01")),
            ask=ask.quantize(Decimal("0.01")),
            bid_size=bid_size,
            ask_size=ask_size,
            last=last_price.quantize(Decimal("0.01")),
            last_size=0,  # yfinance does not provide last trade size
            volume=volume,
            open=open_price.quantize(Decimal("0.01")),
            high=day_high.quantize(Decimal("0.01")),
            low=day_low.quantize(Decimal("0.01")),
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
        """Fetch historical bars synchronously (runs inside a worker thread)."""
        ticker = self._get_ticker(symbol)
        interval = _TIMEFRAME_TO_YF_INTERVAL[timeframe]
        need_resample_4h = timeframe == Timeframe.HOUR_4

        if end_date is None:
            end_date = datetime.now(tz=timezone.utc)

        # We request extra bars to account for non-trading days and the 4h resample
        request_bars = bars * 4 if need_resample_4h else bars
        max_lookback_days = _YF_MAX_PERIOD.get(interval, 36500)

        # Determine start date from the number of bars requested
        if interval in ("1d", "1wk", "1mo"):
            multiplier = {"1d": 1, "1wk": 7, "1mo": 31}[interval]
            start_date = end_date - timedelta(days=int(request_bars * multiplier * 1.5) + 5)
        else:
            # Intraday – approximate calendar days needed
            minutes_map = {"1m": 1, "5m": 5, "15m": 15, "30m": 30, "1h": 60}
            mins = minutes_map.get(interval, 60)
            trading_minutes_per_day = 390  # 6.5 hours
            days_needed = (request_bars * mins) / trading_minutes_per_day
            start_date = end_date - timedelta(days=int(days_needed * 1.8) + 5)
            # Clamp to yfinance max lookback
            earliest_allowed = end_date - timedelta(days=max_lookback_days)
            if start_date < earliest_allowed:
                start_date = earliest_allowed

        df = ticker.history(
            start=start_date.strftime("%Y-%m-%d"),
            end=(end_date + timedelta(days=1)).strftime("%Y-%m-%d"),
            interval=interval,
            auto_adjust=True,
        )

        if df.empty:
            logger.warning("Yahoo Finance returned no data for %s (%s)", symbol, interval)
            return []

        # Resample to 4-hour bars if requested
        if need_resample_4h:
            df = (
                df.resample("4h")
                .agg(
                    {
                        "Open": "first",
                        "High": "max",
                        "Low": "min",
                        "Close": "last",
                        "Volume": "sum",
                    }
                )
                .dropna()
            )

        # Take only the last *bars* rows
        df = df.tail(bars)

        result: list[OHLCV] = []
        for ts, row in df.iterrows():
            timestamp = ts.to_pydatetime()  # type: ignore[union-attr]
            if timestamp.tzinfo is not None:
                timestamp = timestamp.astimezone(timezone.utc).replace(tzinfo=None)

            vwap = _to_decimal((row["High"] + row["Low"] + row["Close"]) / 3)

            result.append(
                OHLCV(
                    symbol=symbol.upper(),
                    timestamp=timestamp,
                    open=_to_decimal(row["Open"]).quantize(Decimal("0.01")),
                    high=_to_decimal(row["High"]).quantize(Decimal("0.01")),
                    low=_to_decimal(row["Low"]).quantize(Decimal("0.01")),
                    close=_to_decimal(row["Close"]).quantize(Decimal("0.01")),
                    volume=int(row["Volume"]),
                    timeframe=timeframe,
                    vwap=vwap.quantize(Decimal("0.01")),
                )
            )

        return result

    def _sync_get_options_chain(
        self,
        underlying: str,
        expiry: date,
    ) -> OptionsChain:
        """Fetch options chain synchronously (runs inside a worker thread)."""
        ticker = self._get_ticker(underlying)
        expiry_str = expiry.isoformat()

        chain = ticker.option_chain(expiry_str)
        info = ticker.info
        underlying_price = _to_decimal(info.get("regularMarketPrice"))

        def _build_contract(row: object, option_type: str) -> OptionContract:
            """Map a single row from the yfinance options DataFrame."""
            greeks = Greeks(
                delta=Decimal("0"),
                gamma=Decimal("0"),
                theta=Decimal("0"),
                vega=Decimal("0"),
                rho=Decimal("0"),
                implied_volatility=_to_decimal(
                    getattr(row, "impliedVolatility", 0)
                ).quantize(Decimal("0.0001")),
            )
            return OptionContract(
                symbol=str(getattr(row, "contractSymbol", "")),
                underlying=underlying.upper(),
                expiry=expiry,
                strike=_to_decimal(getattr(row, "strike", 0)).quantize(Decimal("0.01")),
                option_type=option_type,
                bid=_to_decimal(getattr(row, "bid", 0)).quantize(Decimal("0.01")),
                ask=_to_decimal(getattr(row, "ask", 0)).quantize(Decimal("0.01")),
                last=_to_decimal(getattr(row, "lastPrice", 0)).quantize(Decimal("0.01")),
                volume=int(getattr(row, "volume", 0) or 0),
                open_interest=int(getattr(row, "openInterest", 0) or 0),
                greeks=greeks,
                in_the_money=bool(getattr(row, "inTheMoney", False)),
            )

        calls = [_build_contract(row, "CALL") for row in chain.calls.itertuples()]
        puts = [_build_contract(row, "PUT") for row in chain.puts.itertuples()]

        return OptionsChain(
            underlying=underlying.upper(),
            underlying_price=underlying_price.quantize(Decimal("0.01")),
            expiry=expiry,
            calls=calls,
            puts=puts,
        )

    def _sync_get_option_expirations(self, underlying: str) -> list[date]:
        """Fetch option expiration dates synchronously."""
        ticker = self._get_ticker(underlying)
        raw_dates = ticker.options  # tuple of date strings like "2024-01-19"
        result: list[date] = []
        for ds in raw_dates:
            try:
                result.append(date.fromisoformat(ds))
            except (ValueError, TypeError):
                logger.warning("Skipping unparseable expiration date: %s", ds)
        return sorted(result)

    # ------------------------------------------------------------------
    # Public async interface (MarketDataService)
    # ------------------------------------------------------------------

    async def get_quote(self, symbol: str) -> Quote:
        """Get a real-time quote from Yahoo Finance.

        Args:
            symbol: Ticker symbol (e.g. ``"AAPL"``, ``"SPY"``).

        Returns:
            A populated :class:`Quote` dataclass.

        Raises:
            KeyError: If the symbol is invalid or not found.
            ConnectionError: If Yahoo Finance is unreachable.
        """
        logger.debug("Fetching Yahoo Finance quote for %s", symbol)
        try:
            return await asyncio.to_thread(self._sync_get_quote, symbol)
        except KeyError as exc:
            logger.error("Symbol not found on Yahoo Finance: %s", symbol)
            raise KeyError(f"Symbol not found: {symbol}") from exc
        except Exception as exc:
            logger.error("Failed to fetch quote for %s: %s", symbol, exc)
            raise ConnectionError(
                f"Yahoo Finance request failed for {symbol}: {exc}"
            ) from exc

    async def get_historical(
        self,
        symbol: str,
        timeframe: Timeframe,
        bars: int,
        end_date: Optional[datetime] = None,
    ) -> list[OHLCV]:
        """Get historical OHLCV bars from Yahoo Finance.

        Args:
            symbol: Ticker symbol.
            timeframe: Bar size / interval.
            bars: Number of bars to retrieve.
            end_date: End timestamp (defaults to now).

        Returns:
            List of :class:`OHLCV` bars, oldest first.

        Raises:
            ValueError: If the requested timeframe is unsupported.
            ConnectionError: If Yahoo Finance is unreachable.
        """
        if timeframe not in _TIMEFRAME_TO_YF_INTERVAL:
            raise ValueError(f"Unsupported timeframe for Yahoo Finance: {timeframe}")

        logger.debug(
            "Fetching %d %s bars for %s from Yahoo Finance", bars, timeframe.value, symbol
        )
        try:
            return await asyncio.to_thread(
                self._sync_get_historical, symbol, timeframe, bars, end_date
            )
        except ValueError:
            raise
        except Exception as exc:
            logger.error(
                "Failed to fetch historical data for %s: %s", symbol, exc
            )
            raise ConnectionError(
                f"Yahoo Finance history request failed for {symbol}: {exc}"
            ) from exc

    async def get_options_chain(
        self,
        underlying: str,
        expiry: date,
    ) -> OptionsChain:
        """Get the options chain for a given underlying and expiry from Yahoo Finance.

        Args:
            underlying: Underlying ticker symbol.
            expiry: Option expiration date.

        Returns:
            A populated :class:`OptionsChain`.

        Raises:
            ValueError: If the expiry date is not available.
            ConnectionError: If Yahoo Finance is unreachable.
        """
        logger.debug(
            "Fetching options chain for %s expiring %s from Yahoo Finance",
            underlying,
            expiry,
        )
        try:
            return await asyncio.to_thread(
                self._sync_get_options_chain, underlying, expiry
            )
        except ValueError as exc:
            logger.error(
                "Invalid expiry %s for %s: %s", expiry, underlying, exc
            )
            raise
        except Exception as exc:
            logger.error(
                "Failed to fetch options chain for %s: %s", underlying, exc
            )
            raise ConnectionError(
                f"Yahoo Finance options request failed for {underlying}: {exc}"
            ) from exc

    async def get_market_snapshot(self) -> MarketSnapshot:
        """Get a market snapshot with SPY price, VIX level, and market status.

        Returns:
            A populated :class:`MarketSnapshot`.
        """
        logger.debug("Fetching market snapshot from Yahoo Finance")
        try:
            spy_quote, vix_quote = await asyncio.gather(
                self.get_quote("SPY"),
                self.get_quote("^VIX"),
            )
        except (ConnectionError, KeyError) as exc:
            logger.error("Failed to fetch market snapshot: %s", exc)
            raise

        now = datetime.now(tz=timezone.utc)
        hour_et = (now - timedelta(hours=5)).hour  # rough EST offset
        minute_et = (now - timedelta(hours=5)).minute
        weekday = now.weekday()

        if weekday >= 5:
            market_status = "closed"
        elif (hour_et == 9 and minute_et >= 30) or (10 <= hour_et < 16):
            market_status = "open"
        elif 4 <= hour_et < 9 or (hour_et == 9 and minute_et < 30):
            market_status = "pre"
        elif 16 <= hour_et < 20:
            market_status = "post"
        else:
            market_status = "closed"

        return MarketSnapshot(
            timestamp=now.replace(tzinfo=None),
            spy_price=spy_quote.last,
            vix=vix_quote.last,
            market_status=market_status,
            trading_day=now.date(),
        )

    async def get_option_expirations(self, underlying: str) -> list[date]:
        """Get available option expiration dates from Yahoo Finance.

        Args:
            underlying: Underlying ticker symbol.

        Returns:
            Sorted list of expiration :class:`date` objects.
        """
        logger.debug(
            "Fetching option expirations for %s from Yahoo Finance", underlying
        )
        try:
            return await asyncio.to_thread(
                self._sync_get_option_expirations, underlying
            )
        except Exception as exc:
            logger.error(
                "Failed to fetch option expirations for %s: %s", underlying, exc
            )
            raise ConnectionError(
                f"Yahoo Finance expirations request failed for {underlying}: {exc}"
            ) from exc
