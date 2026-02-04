"""Market data models."""

from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal
from enum import Enum
from typing import Optional


class Timeframe(str, Enum):
    """Timeframe for historical data."""

    MINUTE_1 = "1m"
    MINUTE_5 = "5m"
    MINUTE_15 = "15m"
    MINUTE_30 = "30m"
    HOUR_1 = "1h"
    HOUR_4 = "4h"
    DAY_1 = "1d"
    WEEK_1 = "1w"
    MONTH_1 = "1M"


@dataclass
class Quote:
    """Real-time quote data."""

    symbol: str
    bid: Decimal
    ask: Decimal
    bid_size: int
    ask_size: int
    last: Decimal
    last_size: int
    volume: int
    open: Decimal
    high: Decimal
    low: Decimal
    close: Decimal  # Previous close
    change: Decimal
    change_percent: Decimal
    timestamp: datetime = field(default_factory=datetime.utcnow)

    @property
    def mid(self) -> Decimal:
        """Calculate mid price."""
        return (self.bid + self.ask) / 2

    @property
    def spread(self) -> Decimal:
        """Calculate bid-ask spread."""
        return self.ask - self.bid

    @property
    def spread_percent(self) -> Decimal:
        """Calculate spread as percentage of mid price."""
        if self.mid == 0:
            return Decimal("0")
        return (self.spread / self.mid) * 100


@dataclass
class OHLCV:
    """OHLCV (candlestick) data."""

    symbol: str
    timestamp: datetime
    open: Decimal
    high: Decimal
    low: Decimal
    close: Decimal
    volume: int
    timeframe: Timeframe = Timeframe.DAY_1
    vwap: Optional[Decimal] = None  # Volume-weighted average price
    trades: Optional[int] = None  # Number of trades

    @property
    def range(self) -> Decimal:
        """Price range (high - low)."""
        return self.high - self.low

    @property
    def body(self) -> Decimal:
        """Candle body size (absolute)."""
        return abs(self.close - self.open)

    @property
    def is_bullish(self) -> bool:
        """Check if candle is bullish (close > open)."""
        return self.close > self.open

    @property
    def is_bearish(self) -> bool:
        """Check if candle is bearish (close < open)."""
        return self.close < self.open


@dataclass
class Greeks:
    """Option Greeks."""

    delta: Decimal
    gamma: Decimal
    theta: Decimal
    vega: Decimal
    rho: Decimal
    implied_volatility: Decimal


@dataclass
class OptionContract:
    """Single option contract data."""

    symbol: str  # Option symbol (e.g., "AAPL230120C00150000")
    underlying: str
    expiry: date
    strike: Decimal
    option_type: str  # "CALL" or "PUT"

    # Pricing
    bid: Decimal
    ask: Decimal
    last: Decimal
    volume: int
    open_interest: int

    # Greeks
    greeks: Optional[Greeks] = None

    # Metadata
    in_the_money: bool = False
    timestamp: datetime = field(default_factory=datetime.utcnow)

    @property
    def mid(self) -> Decimal:
        """Calculate mid price."""
        return (self.bid + self.ask) / 2

    @property
    def spread(self) -> Decimal:
        """Calculate bid-ask spread."""
        return self.ask - self.bid

    def intrinsic_value(self, underlying_price: Decimal) -> Decimal:
        """Calculate intrinsic value."""
        if self.option_type == "CALL":
            return max(underlying_price - self.strike, Decimal("0"))
        else:  # PUT
            return max(self.strike - underlying_price, Decimal("0"))

    def time_value(self, underlying_price: Decimal) -> Decimal:
        """Calculate time value (extrinsic value)."""
        return self.mid - self.intrinsic_value(underlying_price)


@dataclass
class OptionsChain:
    """Full options chain for an underlying."""

    underlying: str
    underlying_price: Decimal
    expiry: date
    calls: list[OptionContract]
    puts: list[OptionContract]
    timestamp: datetime = field(default_factory=datetime.utcnow)

    def get_call(self, strike: Decimal) -> Optional[OptionContract]:
        """Get call option at specific strike."""
        for call in self.calls:
            if call.strike == strike:
                return call
        return None

    def get_put(self, strike: Decimal) -> Optional[OptionContract]:
        """Get put option at specific strike."""
        for put in self.puts:
            if put.strike == strike:
                return put
        return None

    def get_atm_strike(self) -> Decimal:
        """Get at-the-money strike (closest to underlying price)."""
        all_strikes = [c.strike for c in self.calls]
        if not all_strikes:
            return self.underlying_price
        return min(all_strikes, key=lambda s: abs(s - self.underlying_price))

    def get_calls_by_moneyness(self, itm: bool = False) -> list[OptionContract]:
        """Get calls filtered by moneyness."""
        return [
            c for c in self.calls
            if (c.strike < self.underlying_price) == itm
        ]

    def get_puts_by_moneyness(self, itm: bool = False) -> list[OptionContract]:
        """Get puts filtered by moneyness."""
        return [
            p for p in self.puts
            if (p.strike > self.underlying_price) == itm
        ]


@dataclass
class MarketSnapshot:
    """Market-wide snapshot data."""

    timestamp: datetime
    spy_price: Decimal
    vix: Decimal
    market_status: str  # "open", "closed", "pre", "post"
    trading_day: date

    @property
    def is_market_open(self) -> bool:
        """Check if market is currently open."""
        return self.market_status == "open"

    @property
    def is_high_volatility(self) -> bool:
        """Check if VIX indicates high volatility (>20)."""
        return self.vix > Decimal("20")
