"""Market data service for real-time and historical data."""

import logging
from abc import ABC, abstractmethod
from datetime import date, datetime, timedelta
from decimal import Decimal
from typing import Optional
import random

from .models import (
    Greeks,
    MarketSnapshot,
    OHLCV,
    OptionContract,
    OptionsChain,
    Quote,
    Timeframe,
)

logger = logging.getLogger(__name__)


class MarketDataService(ABC):
    """Abstract base class for market data services."""

    @abstractmethod
    async def get_quote(self, symbol: str) -> Quote:
        """Get real-time quote for a symbol.

        Args:
            symbol: Stock/ETF symbol (e.g., "AAPL", "SPY")

        Returns:
            Quote object with current market data
        """
        pass

    @abstractmethod
    async def get_historical(
        self,
        symbol: str,
        timeframe: Timeframe,
        bars: int,
        end_date: Optional[datetime] = None,
    ) -> list[OHLCV]:
        """Get historical OHLCV data.

        Args:
            symbol: Stock/ETF symbol
            timeframe: Bar timeframe (1m, 5m, 1d, etc.)
            bars: Number of bars to retrieve
            end_date: End date for data (defaults to now)

        Returns:
            List of OHLCV bars, oldest first
        """
        pass

    @abstractmethod
    async def get_options_chain(
        self,
        underlying: str,
        expiry: date,
    ) -> OptionsChain:
        """Get options chain for an underlying.

        Args:
            underlying: Underlying stock symbol
            expiry: Expiration date

        Returns:
            OptionsChain with calls and puts
        """
        pass

    @abstractmethod
    async def get_market_snapshot(self) -> MarketSnapshot:
        """Get current market snapshot (SPY, VIX, market status)."""
        pass

    @abstractmethod
    async def get_option_expirations(self, underlying: str) -> list[date]:
        """Get available option expiration dates for an underlying."""
        pass


class PolygonMarketDataService(MarketDataService):
    """Market data service using Polygon.io API.

    This is a stub implementation. Actual implementation requires
    polygon-api-client library and valid API key.
    """

    def __init__(self, api_key: str):
        self._api_key = api_key
        self._client = None  # Would be polygon.RESTClient

    async def get_quote(self, symbol: str) -> Quote:
        """Get quote from Polygon.io."""
        # Actual implementation:
        # from polygon import RESTClient
        # client = RESTClient(self._api_key)
        # snapshot = client.get_snapshot_ticker("stocks", symbol)

        raise NotImplementedError("Polygon.io integration not yet implemented")

    async def get_historical(
        self,
        symbol: str,
        timeframe: Timeframe,
        bars: int,
        end_date: Optional[datetime] = None,
    ) -> list[OHLCV]:
        """Get historical data from Polygon.io."""
        raise NotImplementedError("Polygon.io integration not yet implemented")

    async def get_options_chain(
        self,
        underlying: str,
        expiry: date,
    ) -> OptionsChain:
        """Get options chain from Polygon.io."""
        raise NotImplementedError("Polygon.io integration not yet implemented")

    async def get_market_snapshot(self) -> MarketSnapshot:
        """Get market snapshot from Polygon.io."""
        raise NotImplementedError("Polygon.io integration not yet implemented")

    async def get_option_expirations(self, underlying: str) -> list[date]:
        """Get option expirations from Polygon.io."""
        raise NotImplementedError("Polygon.io integration not yet implemented")


class MockMarketDataService(MarketDataService):
    """Mock market data service for testing and paper trading."""

    def __init__(self, seed: Optional[int] = None):
        """Initialize mock service.

        Args:
            seed: Random seed for reproducible data generation
        """
        self._seed = seed
        if seed:
            random.seed(seed)

        # Base prices for common symbols
        self._base_prices = {
            "SPY": Decimal("450.00"),
            "QQQ": Decimal("380.00"),
            "AAPL": Decimal("175.00"),
            "MSFT": Decimal("350.00"),
            "GOOGL": Decimal("140.00"),
            "AMZN": Decimal("155.00"),
            "NVDA": Decimal("480.00"),
            "META": Decimal("330.00"),
            "TSLA": Decimal("245.00"),
        }

    def _get_base_price(self, symbol: str) -> Decimal:
        """Get base price for a symbol."""
        if symbol in self._base_prices:
            return self._base_prices[symbol]
        # Generate deterministic price based on symbol
        import hashlib
        hash_val = int(hashlib.md5(symbol.encode()).hexdigest()[:8], 16)
        return Decimal(str((hash_val % 400) + 50))

    def _add_noise(self, price: Decimal, volatility: float = 0.001) -> Decimal:
        """Add random noise to a price."""
        noise = Decimal(str(random.gauss(0, volatility)))
        return price * (1 + noise)

    async def get_quote(self, symbol: str) -> Quote:
        """Get simulated quote."""
        base_price = self._get_base_price(symbol)
        current_price = self._add_noise(base_price, 0.002)

        spread = current_price * Decimal("0.0005")  # 0.05% spread
        bid = current_price - spread / 2
        ask = current_price + spread / 2

        # Simulate daily change
        prev_close = base_price * (1 + Decimal(str(random.gauss(0, 0.01))))
        change = current_price - prev_close
        change_pct = (change / prev_close) * 100

        return Quote(
            symbol=symbol,
            bid=bid.quantize(Decimal("0.01")),
            ask=ask.quantize(Decimal("0.01")),
            bid_size=random.randint(100, 1000),
            ask_size=random.randint(100, 1000),
            last=current_price.quantize(Decimal("0.01")),
            last_size=random.randint(10, 500),
            volume=random.randint(1000000, 50000000),
            open=(base_price * Decimal(str(1 + random.gauss(0, 0.005)))).quantize(Decimal("0.01")),
            high=(current_price * Decimal("1.01")).quantize(Decimal("0.01")),
            low=(current_price * Decimal("0.99")).quantize(Decimal("0.01")),
            close=prev_close.quantize(Decimal("0.01")),
            change=change.quantize(Decimal("0.01")),
            change_percent=change_pct.quantize(Decimal("0.01")),
        )

    async def get_historical(
        self,
        symbol: str,
        timeframe: Timeframe,
        bars: int,
        end_date: Optional[datetime] = None,
    ) -> list[OHLCV]:
        """Generate simulated historical data."""
        if end_date is None:
            end_date = datetime.utcnow()

        # Determine time delta based on timeframe
        delta_map = {
            Timeframe.MINUTE_1: timedelta(minutes=1),
            Timeframe.MINUTE_5: timedelta(minutes=5),
            Timeframe.MINUTE_15: timedelta(minutes=15),
            Timeframe.MINUTE_30: timedelta(minutes=30),
            Timeframe.HOUR_1: timedelta(hours=1),
            Timeframe.HOUR_4: timedelta(hours=4),
            Timeframe.DAY_1: timedelta(days=1),
            Timeframe.WEEK_1: timedelta(weeks=1),
            Timeframe.MONTH_1: timedelta(days=30),
        }
        delta = delta_map.get(timeframe, timedelta(days=1))

        base_price = self._get_base_price(symbol)
        result = []

        # Generate bars going backwards in time
        current_time = end_date
        price = base_price

        for i in range(bars):
            bar_time = current_time - (delta * (bars - i - 1))

            # Random walk for price
            daily_vol = 0.02 if timeframe == Timeframe.DAY_1 else 0.005
            price_change = Decimal(str(random.gauss(0, daily_vol)))
            price = price * (1 + price_change)

            # Generate OHLC
            open_price = price * (1 + Decimal(str(random.gauss(0, 0.003))))
            close_price = price * (1 + Decimal(str(random.gauss(0, 0.003))))
            high_price = max(open_price, close_price) * Decimal(str(1 + abs(random.gauss(0, 0.005))))
            low_price = min(open_price, close_price) * Decimal(str(1 - abs(random.gauss(0, 0.005))))

            volume = random.randint(100000, 10000000)
            vwap = (open_price + close_price + high_price + low_price) / 4

            result.append(OHLCV(
                symbol=symbol,
                timestamp=bar_time,
                open=open_price.quantize(Decimal("0.01")),
                high=high_price.quantize(Decimal("0.01")),
                low=low_price.quantize(Decimal("0.01")),
                close=close_price.quantize(Decimal("0.01")),
                volume=volume,
                timeframe=timeframe,
                vwap=vwap.quantize(Decimal("0.01")),
                trades=random.randint(1000, 50000),
            ))

        return result

    async def get_options_chain(
        self,
        underlying: str,
        expiry: date,
    ) -> OptionsChain:
        """Generate simulated options chain."""
        underlying_price = self._get_base_price(underlying)

        # Generate strikes around current price
        atm_strike = round(float(underlying_price) / 5) * 5
        strikes = [
            Decimal(str(atm_strike + i * 5))
            for i in range(-10, 11)
        ]

        calls = []
        puts = []
        days_to_expiry = max((expiry - date.today()).days, 1)

        for strike in strikes:
            # Simple Black-Scholes-like pricing approximation
            moneyness = float(underlying_price - strike) / float(underlying_price)
            time_factor = (days_to_expiry / 365) ** 0.5
            base_iv = 0.25 + abs(moneyness) * 0.1

            # Call pricing
            if underlying_price > strike:
                call_intrinsic = underlying_price - strike
            else:
                call_intrinsic = Decimal("0")
            call_time_value = underlying_price * Decimal(str(base_iv * time_factor * 0.4))
            call_price = call_intrinsic + call_time_value

            # Put pricing (put-call parity approximation)
            if strike > underlying_price:
                put_intrinsic = strike - underlying_price
            else:
                put_intrinsic = Decimal("0")
            put_time_value = underlying_price * Decimal(str(base_iv * time_factor * 0.4))
            put_price = put_intrinsic + put_time_value

            # Generate Greeks
            call_delta = Decimal(str(max(0.01, min(0.99, 0.5 + moneyness * 2))))
            put_delta = call_delta - 1

            call_greeks = Greeks(
                delta=call_delta.quantize(Decimal("0.001")),
                gamma=Decimal(str(0.02 * time_factor)).quantize(Decimal("0.0001")),
                theta=Decimal(str(-0.05 / time_factor)).quantize(Decimal("0.01")),
                vega=Decimal(str(0.1 * time_factor)).quantize(Decimal("0.01")),
                rho=Decimal(str(0.01 * days_to_expiry / 365)).quantize(Decimal("0.001")),
                implied_volatility=Decimal(str(base_iv)).quantize(Decimal("0.001")),
            )

            put_greeks = Greeks(
                delta=put_delta.quantize(Decimal("0.001")),
                gamma=call_greeks.gamma,
                theta=call_greeks.theta,
                vega=call_greeks.vega,
                rho=-call_greeks.rho,
                implied_volatility=call_greeks.implied_volatility,
            )

            spread = max(Decimal("0.05"), call_price * Decimal("0.02"))

            calls.append(OptionContract(
                symbol=f"{underlying}{expiry.strftime('%y%m%d')}C{int(strike * 1000):08d}",
                underlying=underlying,
                expiry=expiry,
                strike=strike,
                option_type="CALL",
                bid=(call_price - spread / 2).quantize(Decimal("0.01")),
                ask=(call_price + spread / 2).quantize(Decimal("0.01")),
                last=call_price.quantize(Decimal("0.01")),
                volume=random.randint(10, 10000),
                open_interest=random.randint(100, 50000),
                greeks=call_greeks,
                in_the_money=underlying_price > strike,
            ))

            puts.append(OptionContract(
                symbol=f"{underlying}{expiry.strftime('%y%m%d')}P{int(strike * 1000):08d}",
                underlying=underlying,
                expiry=expiry,
                strike=strike,
                option_type="PUT",
                bid=(put_price - spread / 2).quantize(Decimal("0.01")),
                ask=(put_price + spread / 2).quantize(Decimal("0.01")),
                last=put_price.quantize(Decimal("0.01")),
                volume=random.randint(10, 10000),
                open_interest=random.randint(100, 50000),
                greeks=put_greeks,
                in_the_money=strike > underlying_price,
            ))

        return OptionsChain(
            underlying=underlying,
            underlying_price=underlying_price,
            expiry=expiry,
            calls=calls,
            puts=puts,
        )

    async def get_market_snapshot(self) -> MarketSnapshot:
        """Get simulated market snapshot."""
        now = datetime.utcnow()
        hour = now.hour

        # Determine market status (simplified)
        if now.weekday() >= 5:  # Weekend
            market_status = "closed"
        elif 14 <= hour < 21:  # 9:30 AM - 4:00 PM ET (approximate in UTC)
            market_status = "open"
        elif 13 <= hour < 14:
            market_status = "pre"
        elif 21 <= hour < 24:
            market_status = "post"
        else:
            market_status = "closed"

        spy_price = await self.get_quote("SPY")

        return MarketSnapshot(
            timestamp=now,
            spy_price=spy_price.last,
            vix=Decimal(str(15 + random.gauss(0, 3))).quantize(Decimal("0.01")),
            market_status=market_status,
            trading_day=now.date(),
        )

    async def get_option_expirations(self, underlying: str) -> list[date]:
        """Get simulated option expiration dates."""
        today = date.today()
        expirations = []

        # Weekly expirations for next 4 weeks (Fridays)
        current = today
        while current.weekday() != 4:  # Find next Friday
            current += timedelta(days=1)

        for _ in range(4):
            expirations.append(current)
            current += timedelta(weeks=1)

        # Monthly expirations (3rd Friday) for next 6 months
        for month_offset in range(1, 7):
            year = today.year + (today.month + month_offset - 1) // 12
            month = ((today.month + month_offset - 1) % 12) + 1

            # Find 3rd Friday
            first_day = date(year, month, 1)
            first_friday = first_day + timedelta(days=(4 - first_day.weekday() + 7) % 7)
            third_friday = first_friday + timedelta(weeks=2)

            if third_friday not in expirations:
                expirations.append(third_friday)

        return sorted(expirations)


def create_market_data_service(
    api_key: Optional[str] = None,
    use_mock: bool = True,
) -> MarketDataService:
    """Factory function to create market data service.

    Args:
        api_key: Polygon.io API key (required for live data)
        use_mock: If True, use mock service

    Returns:
        MarketDataService instance
    """
    if use_mock or not api_key:
        logger.info("Creating mock market data service")
        return MockMarketDataService()
    else:
        logger.info("Creating Polygon.io market data service")
        return PolygonMarketDataService(api_key)
