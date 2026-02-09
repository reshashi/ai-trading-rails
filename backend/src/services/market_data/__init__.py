"""Market data services.

This module provides real-time quotes, historical OHLCV data,
and options chain information. No persistence - all data is fetched on-demand.

Providers:
    - :class:`YahooFinanceProvider` -- US equities, ETFs, indices via Yahoo Finance
    - :class:`CoinGeckoProvider` -- Cryptocurrencies via CoinGecko
    - :class:`MarketDataProvider` -- Unified router that auto-selects the right backend
    - :class:`MockMarketDataService` -- Deterministic mock for testing/paper trading
"""

from .coingecko_provider import CoinGeckoProvider
from .models import (
    Greeks,
    MarketSnapshot,
    OHLCV,
    OptionContract,
    OptionsChain,
    Quote,
    Timeframe,
)
from .provider import MarketDataProvider, create_market_data_provider
from .service import (
    MarketDataService,
    MockMarketDataService,
    PolygonMarketDataService,
    create_market_data_service,
)
from .yahoo_provider import YahooFinanceProvider

__all__ = [
    # Models
    "Greeks",
    "MarketSnapshot",
    "OHLCV",
    "OptionContract",
    "OptionsChain",
    "Quote",
    "Timeframe",
    # Abstract base
    "MarketDataService",
    # Live providers
    "YahooFinanceProvider",
    "CoinGeckoProvider",
    "MarketDataProvider",
    # Legacy / stub providers
    "MockMarketDataService",
    "PolygonMarketDataService",
    # Factory functions
    "create_market_data_service",
    "create_market_data_provider",
]
