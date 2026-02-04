"""Core business logic services.

This module provides all trading-related services:
- Brokerage: IBKR client integration
- Market Data: Real-time quotes and historical data
- Order Execution: Order lifecycle management
- Portfolio: Position and P&L tracking
- Risk: Risk limits and enforcement
"""

from .brokerage import (
    AccountSummary,
    BrokerageClient,
    BrokerOrderStatus,
    IBKRClient,
    MockBrokerageClient,
    Order,
    OrderAction,
    OrderResult,
    OrderSide,
    OrderStatus,
    OrderType,
    Position,
    create_client,
)
from .market_data import (
    Greeks,
    MarketDataService,
    MarketSnapshot,
    MockMarketDataService,
    OHLCV,
    OptionContract,
    OptionsChain,
    PolygonMarketDataService,
    Quote,
    Timeframe,
    create_market_data_service,
)
from .order_execution import (
    ExecutionResult,
    OrderExecutionEngine,
    OrderState,
    OrderTracker,
    OrderValidator,
    ValidationContext,
    ValidationResult,
    create_execution_engine,
    validate_order,
)
from .portfolio import (
    MarginInfo,
    PnLSummary,
    PortfolioService,
    PortfolioSummary,
    PositionSnapshot,
    TradeRecord,
    create_portfolio_service,
)
from .risk import (
    AGGRESSIVE_LIMITS,
    CONSERVATIVE_LIMITS,
    MODERATE_LIMITS,
    RiskCheckResult,
    RiskLimits,
    RiskManager,
    RiskReport,
    RiskState,
    create_risk_manager,
)

__all__ = [
    # Brokerage
    "AccountSummary",
    "BrokerageClient",
    "BrokerOrderStatus",
    "IBKRClient",
    "MockBrokerageClient",
    "Order",
    "OrderAction",
    "OrderResult",
    "OrderSide",
    "OrderStatus",
    "OrderType",
    "Position",
    "create_client",
    # Market Data
    "Greeks",
    "MarketDataService",
    "MarketSnapshot",
    "MockMarketDataService",
    "OHLCV",
    "OptionContract",
    "OptionsChain",
    "PolygonMarketDataService",
    "Quote",
    "Timeframe",
    "create_market_data_service",
    # Order Execution
    "ExecutionResult",
    "OrderExecutionEngine",
    "OrderState",
    "OrderTracker",
    "OrderValidator",
    "ValidationContext",
    "ValidationResult",
    "create_execution_engine",
    "validate_order",
    # Portfolio
    "MarginInfo",
    "PnLSummary",
    "PortfolioService",
    "PortfolioSummary",
    "PositionSnapshot",
    "TradeRecord",
    "create_portfolio_service",
    # Risk
    "AGGRESSIVE_LIMITS",
    "CONSERVATIVE_LIMITS",
    "MODERATE_LIMITS",
    "RiskCheckResult",
    "RiskLimits",
    "RiskManager",
    "RiskReport",
    "RiskState",
    "create_risk_manager",
]
