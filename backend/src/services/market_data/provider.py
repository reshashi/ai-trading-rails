"""Unified market data provider that routes requests to the appropriate backend.

Symbols are automatically classified as cryptocurrency or traditional equity and
dispatched to :class:`CoinGeckoProvider` or :class:`YahooFinanceProvider`
respectively.  The routing is transparent to callers -- they simply use the
standard :class:`MarketDataService` interface.
"""

import logging
from datetime import date, datetime
from typing import Optional

from .coingecko_provider import CoinGeckoProvider
from .models import (
    MarketSnapshot,
    OHLCV,
    OptionsChain,
    Quote,
    Timeframe,
)
from .service import MarketDataService, MockMarketDataService
from .yahoo_provider import YahooFinanceProvider

logger = logging.getLogger(__name__)

# Canonical set of crypto ticker symbols recognised by the router.
# Extend this set as new coins are added to the CoinGecko mapping.
_CRYPTO_SYMBOLS: frozenset[str] = frozenset({
    "BTC", "ETH", "SOL", "DOGE", "ADA", "DOT", "LINK", "AVAX", "MATIC",
    "UNI", "XRP", "LTC", "ATOM", "NEAR", "APT", "ARB", "OP", "FIL",
    "AAVE", "MKR", "CRV", "SNX", "SHIB", "PEPE", "BNB", "TRX", "TON",
    "SUI", "SEI", "INJ", "TIA", "RENDER", "FET",
})


def _is_crypto(symbol: str) -> bool:
    """Return True if *symbol* should be routed to the crypto provider."""
    upper = symbol.upper()
    # Explicit crypto suffixes
    if upper.endswith("-USD") or upper.endswith("/USD"):
        base = upper.split("-")[0].split("/")[0]
        return base in _CRYPTO_SYMBOLS
    return upper in _CRYPTO_SYMBOLS


class MarketDataProvider(MarketDataService):
    """Unified market data provider that routes to Yahoo Finance or CoinGecko.

    Equity / ETF symbols are served by Yahoo Finance.  Crypto symbols
    (those listed in ``_CRYPTO_SYMBOLS`` or ending in ``-USD``) are served
    by CoinGecko.
    """

    def __init__(self) -> None:
        self._yahoo = YahooFinanceProvider()
        self._coingecko = CoinGeckoProvider()

    def _get_provider(self, symbol: str) -> MarketDataService:
        """Select the appropriate provider based on the symbol type.

        Args:
            symbol: A ticker or crypto symbol.

        Returns:
            The :class:`MarketDataService` implementation that handles *symbol*.
        """
        if _is_crypto(symbol):
            logger.debug("Routing %s to CoinGecko provider", symbol)
            return self._coingecko
        logger.debug("Routing %s to Yahoo Finance provider", symbol)
        return self._yahoo

    # ------------------------------------------------------------------
    # MarketDataService interface -- delegate to the resolved provider
    # ------------------------------------------------------------------

    async def get_quote(self, symbol: str) -> Quote:
        """Get a real-time quote, routing to the correct provider.

        Args:
            symbol: Ticker or crypto symbol.

        Returns:
            A populated :class:`Quote`.
        """
        return await self._get_provider(symbol).get_quote(symbol)

    async def get_historical(
        self,
        symbol: str,
        timeframe: Timeframe,
        bars: int,
        end_date: Optional[datetime] = None,
    ) -> list[OHLCV]:
        """Get historical bars, routing to the correct provider.

        Args:
            symbol: Ticker or crypto symbol.
            timeframe: Bar interval.
            bars: Number of bars.
            end_date: End timestamp (defaults to now).

        Returns:
            List of :class:`OHLCV` bars, oldest first.
        """
        return await self._get_provider(symbol).get_historical(
            symbol, timeframe, bars, end_date
        )

    async def get_options_chain(
        self,
        underlying: str,
        expiry: date,
    ) -> OptionsChain:
        """Get options chain, routing to the correct provider.

        Args:
            underlying: Underlying symbol.
            expiry: Expiration date.

        Returns:
            A populated :class:`OptionsChain`.

        Raises:
            NotImplementedError: If the underlying is a crypto symbol
                (options are not supported via CoinGecko).
        """
        return await self._get_provider(underlying).get_options_chain(underlying, expiry)

    async def get_market_snapshot(self) -> MarketSnapshot:
        """Get a market snapshot from the equity (Yahoo Finance) provider.

        Returns:
            A :class:`MarketSnapshot` with SPY and VIX data.
        """
        return await self._yahoo.get_market_snapshot()

    async def get_option_expirations(self, underlying: str) -> list[date]:
        """Get option expirations, routing to the correct provider.

        Args:
            underlying: Underlying symbol.

        Returns:
            Sorted list of expiration dates (empty for crypto).
        """
        return await self._get_provider(underlying).get_option_expirations(underlying)


def create_market_data_provider(use_mock: bool = False) -> MarketDataService:
    """Factory function to create the appropriate market data provider.

    Args:
        use_mock: If ``True``, return a :class:`MockMarketDataService` instead
            of connecting to live data sources.

    Returns:
        A :class:`MarketDataService` instance ready for use.
    """
    if use_mock:
        logger.info("Creating mock market data provider")
        return MockMarketDataService()
    logger.info("Creating live market data provider (Yahoo Finance + CoinGecko)")
    return MarketDataProvider()
