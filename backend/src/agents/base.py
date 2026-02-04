"""Base trading agent implementation.

The TradingAgent is the core class that represents an autonomous trading agent
capable of analyzing markets, executing trades, and learning from its performance.
"""

from dataclasses import asdict
from datetime import datetime, timedelta
from decimal import Decimal
from typing import Any
from uuid import UUID, uuid4

import structlog

from .lifecycle import AgentLifecycleManager
from .llm import ClaudeClient, MockClaudeClient
from .protocols import (
    AnalysisProtocol,
    BrokerageProtocol,
    DatabaseProtocol,
    MarketDataProtocol,
    MockAnalysis,
    MockBrokerage,
    MockDatabase,
    MockMarketData,
    MockPortfolio,
    MockRisk,
    PortfolioProtocol,
    RiskProtocol,
)
from .reflection import DailyReflection
from .types import (
    AgentConfig,
    AgentState,
    AnalysisResult,
    FinalReport,
    MarketContext,
    Order,
    OrderResult,
    OrderSide,
    Portfolio,
    Position,
    ReflectionReport,
    Strategy,
    StrategyDelta,
)

logger = structlog.get_logger()


class TradingAgent:
    """A trading agent that can analyze markets, execute trades, and learn.

    The agent follows a lifecycle:
    1. Initialize - Connect to services, load configuration
    2. Research - Gather market data, analyze strategies
    3. Active - Execute trading strategy
    4. Reflect - Analyze performance and update strategy
    5. Terminate - Clean up and generate final report

    The agent uses:
    - Brokerage service for order execution
    - Market data service for real-time prices
    - Portfolio service for position tracking
    - Risk service for risk management
    - Analysis engine for technical analysis
    - LLM for research, analysis, and reflection
    """

    def __init__(
        self,
        config: AgentConfig,
        brokerage: BrokerageProtocol | None = None,
        market_data: MarketDataProtocol | None = None,
        portfolio: PortfolioProtocol | None = None,
        risk: RiskProtocol | None = None,
        analysis: AnalysisProtocol | None = None,
        database: DatabaseProtocol | None = None,
        llm: ClaudeClient | MockClaudeClient | None = None,
    ) -> None:
        """Initialize the trading agent.

        Args:
            config: Agent configuration
            brokerage: Brokerage service (optional, defaults to mock)
            market_data: Market data service (optional, defaults to mock)
            portfolio: Portfolio service (optional, defaults to mock)
            risk: Risk service (optional, defaults to mock)
            analysis: Analysis engine (optional, defaults to mock)
            database: Database service (optional, defaults to mock)
            llm: LLM client (optional, defaults to mock)
        """
        self._id = uuid4()
        self._config = config
        self._created_at = datetime.utcnow()

        # Initialize services (use mocks if not provided)
        self._brokerage = brokerage or MockBrokerage()
        self._market_data = market_data or MockMarketData()
        self._portfolio = portfolio or MockPortfolio()
        self._risk = risk or MockRisk()
        self._analysis = analysis or MockAnalysis()
        self._database = database or MockDatabase()
        self._llm = llm or MockClaudeClient()

        # Initialize lifecycle manager
        self._lifecycle = AgentLifecycleManager(self._id)

        # Initialize reflection framework
        self._reflection = DailyReflection(llm_client=self._llm)

        # Initialize strategy
        self._strategy = Strategy(
            name=config.strategy_name,
            description=config.description or "",
            entry_criteria=config.config.get("entry_criteria", {}),
            exit_criteria=config.config.get("exit_criteria", {}),
            risk_parameters={
                "max_position_size": float(config.max_position_size),
                "daily_loss_limit": float(config.daily_loss_limit),
                "max_drawdown_pct": float(config.max_drawdown_pct),
            },
        )
        self._strategy_versions: list[Strategy] = [self._strategy]

        # State
        self._initial_capital = config.initial_capital
        self._current_capital = config.initial_capital
        self._paper_trading = config.paper_trading
        self._trades: list[dict[str, Any]] = []
        self._reflections: list[ReflectionReport] = []

        logger.info(
            "Trading agent created",
            agent_id=str(self._id),
            name=config.name,
            initial_capital=float(config.initial_capital),
            paper_trading=config.paper_trading,
        )

    # Properties
    @property
    def agent_id(self) -> UUID:
        """Get the agent's unique ID."""
        return self._id

    @property
    def name(self) -> str:
        """Get the agent's name."""
        return self._config.name

    @property
    def state(self) -> AgentState:
        """Get the agent's current state."""
        return self._lifecycle.state

    @property
    def current_capital(self) -> Decimal:
        """Get the agent's current capital."""
        return self._current_capital

    @property
    def is_active(self) -> bool:
        """Check if the agent is actively trading."""
        return self._lifecycle.is_active

    @property
    def can_trade(self) -> bool:
        """Check if the agent can make trades."""
        return self._lifecycle.can_trade

    # Lifecycle methods
    async def initialize(self) -> None:
        """Initialize the agent and connect to services.

        This method:
        1. Connects to the brokerage
        2. Validates account access
        3. Saves agent to database
        4. Transitions to RESEARCHING state
        """
        logger.info("Initializing agent", agent_id=str(self._id))

        try:
            # Connect to brokerage
            connected = await self._brokerage.connect()
            if not connected:
                raise RuntimeError("Failed to connect to brokerage")

            # Validate account
            summary = await self._brokerage.get_account_summary()
            logger.info("Connected to brokerage", account=summary)

            # Save to database
            agent_data = {
                "name": self._config.name,
                "description": self._config.description,
                "initial_capital": float(self._initial_capital),
                "current_capital": float(self._current_capital),
                "paper_trading": self._paper_trading,
                "max_position_size": float(self._config.max_position_size),
                "daily_loss_limit": float(self._config.daily_loss_limit),
                "max_drawdown_pct": float(self._config.max_drawdown_pct),
                "config": self._config.config,
                "status": AgentState.INITIALIZING.value,
            }
            await self._database.save_agent(agent_data)

            # Transition to researching
            await self._lifecycle.start_research("Initialization complete")

            logger.info("Agent initialized", agent_id=str(self._id))

        except Exception as e:
            logger.error("Agent initialization failed", error=str(e))
            await self._lifecycle.error(str(e))
            raise

    async def terminate(self, liquidate: bool = False) -> FinalReport:
        """Terminate the agent and generate a final report.

        Args:
            liquidate: Whether to liquidate all positions before terminating

        Returns:
            FinalReport with performance summary
        """
        logger.info(
            "Terminating agent",
            agent_id=str(self._id),
            liquidate=liquidate,
        )

        liquidated_positions: list[Position] = []

        if liquidate:
            # Get current positions
            positions = await self.get_positions()

            # Close all positions
            for position in positions:
                try:
                    side = OrderSide.SELL if position.quantity > 0 else OrderSide.BUY
                    order = Order(
                        symbol=position.symbol,
                        side=side,
                        quantity=abs(position.quantity),
                    )
                    await self.submit_order(order)
                    liquidated_positions.append(position)
                except Exception as e:
                    logger.error(
                        "Failed to liquidate position",
                        symbol=position.symbol,
                        error=str(e),
                    )

        # Disconnect from brokerage
        await self._brokerage.disconnect()

        # Calculate final metrics
        total_return = self._current_capital - self._initial_capital
        total_return_pct = (total_return / self._initial_capital * 100) if self._initial_capital > 0 else Decimal("0")

        # Calculate win rate
        winning_trades = sum(1 for t in self._trades if Decimal(str(t.get("pnl", 0))) > 0)
        win_rate = Decimal(str(winning_trades / len(self._trades) * 100)) if self._trades else Decimal("0")

        # Calculate max drawdown
        max_drawdown = self._calculate_max_drawdown()

        # Transition to terminated
        await self._lifecycle.terminate(
            "Agent terminated",
            metadata={
                "liquidated": liquidate,
                "final_capital": float(self._current_capital),
            },
        )

        # Update database
        await self._database.update_agent(
            str(self._id),
            {
                "status": AgentState.TERMINATED.value,
                "terminated_at": datetime.utcnow().isoformat(),
                "current_capital": float(self._current_capital),
            },
        )

        report = FinalReport(
            agent_id=self._id,
            started_at=self._created_at,
            terminated_at=datetime.utcnow(),
            termination_reason="Manual termination" if liquidate else "Clean shutdown",
            final_capital=self._current_capital,
            total_return=total_return,
            total_return_pct=total_return_pct,
            total_trades=len(self._trades),
            win_rate=win_rate,
            max_drawdown=max_drawdown,
            liquidated_positions=liquidated_positions,
            reflections_count=len(self._reflections),
            strategy_versions=len(self._strategy_versions),
        )

        logger.info(
            "Agent terminated",
            agent_id=str(self._id),
            final_capital=float(self._current_capital),
            total_return_pct=float(total_return_pct),
        )

        return report

    # Trading methods
    async def analyze(
        self,
        symbol: str,
        analyses: list[str],
    ) -> AnalysisResult:
        """Analyze a symbol using the analysis engine.

        Args:
            symbol: The symbol to analyze
            analyses: List of analysis types to run (e.g., ["fibonacci", "elliott_wave"])

        Returns:
            AnalysisResult with signals and confidence
        """
        logger.debug(
            "Analyzing symbol",
            agent_id=str(self._id),
            symbol=symbol,
            analyses=analyses,
        )

        result = await self._analysis.analyze(symbol, analyses)

        return AnalysisResult(
            symbol=symbol,
            timestamp=datetime.utcnow(),
            analyses=result.get("analyses", {}),
            signals=result.get("signals", []),
            confidence=result.get("confidence", 0.5),
            raw_data=result,
        )

    async def submit_order(self, order: Order) -> OrderResult:
        """Submit an order to the brokerage.

        Args:
            order: The order to submit

        Returns:
            OrderResult with status and fills

        Raises:
            RuntimeError: If agent cannot trade or risk check fails
        """
        if not self.can_trade:
            raise RuntimeError(
                f"Agent cannot trade in state {self.state.value}"
            )

        logger.info(
            "Submitting order",
            agent_id=str(self._id),
            symbol=order.symbol,
            side=order.side.value,
            quantity=float(order.quantity),
        )

        # Run risk checks
        allowed, reason = await self._risk.check_order(str(self._id), order)
        if not allowed:
            logger.warning("Order rejected by risk check", reason=reason)
            return OrderResult(
                order_id=uuid4(),
                broker_order_id=None,
                status="REJECTED",
                message=reason,
            )

        # Submit to brokerage
        result = await self._brokerage.submit_order(order)

        # Record trade if filled
        if result.status == "FILLED":
            trade = {
                "agent_id": str(self._id),
                "order_id": str(result.order_id),
                "symbol": order.symbol,
                "side": order.side.value,
                "quantity": float(order.quantity),
                "price": float(result.average_fill_price or 0),
                "executed_at": datetime.utcnow(),
                "pnl": 0,  # Would be calculated from position
                "capital_before": float(self._current_capital),
            }
            self._trades.append(trade)
            await self._database.save_trade(trade)

            # Update capital (simplified)
            if order.side == OrderSide.BUY:
                cost = order.quantity * (result.average_fill_price or Decimal("0"))
                self._current_capital -= cost
            else:
                proceeds = order.quantity * (result.average_fill_price or Decimal("0"))
                self._current_capital += proceeds

        logger.info(
            "Order submitted",
            agent_id=str(self._id),
            order_id=str(result.order_id),
            status=result.status,
        )

        return result

    async def get_positions(self) -> list[Position]:
        """Get current positions.

        Returns:
            List of current positions
        """
        return await self._brokerage.get_positions()

    async def get_portfolio(self) -> Portfolio:
        """Get portfolio summary.

        Returns:
            Portfolio summary
        """
        return await self._portfolio.get_portfolio(str(self._id))

    # Reflection methods
    async def reflect(self, period: str = "1d") -> ReflectionReport:
        """Generate a reflection on recent performance.

        Args:
            period: The period to reflect on ("1d", "1w", "1m")

        Returns:
            ReflectionReport with analysis and learnings
        """
        logger.info(
            "Generating reflection",
            agent_id=str(self._id),
            period=period,
        )

        # Parse period
        if period == "1d":
            days = 1
        elif period == "1w":
            days = 7
        elif period == "1m":
            days = 30
        else:
            days = 1

        end = datetime.utcnow()
        start = end - timedelta(days=days)

        # Generate reflection
        report = await self._reflection.generate_reflection(self, start, end)
        self._reflections.append(report)

        # Save to database
        await self._database.save_reflection({
            "agent_id": str(self._id),
            "period_start": start.isoformat(),
            "period_end": end.isoformat(),
            "analysis": report.analysis,
            "learnings": [asdict(learning) for learning in report.learnings],
            "improvements": [asdict(improvement) for improvement in report.improvements],
        })

        logger.info(
            "Reflection generated",
            agent_id=str(self._id),
            learnings_count=len(report.learnings),
            improvements_count=len(report.improvements),
        )

        return report

    async def update_strategy(self, delta: StrategyDelta) -> Strategy:
        """Update the trading strategy.

        Args:
            delta: Changes to apply to the strategy

        Returns:
            The updated Strategy
        """
        logger.info(
            "Updating strategy",
            agent_id=str(self._id),
            has_entry_changes=delta.entry_criteria is not None,
            has_exit_changes=delta.exit_criteria is not None,
            has_risk_changes=delta.risk_parameters is not None,
        )

        # Create new strategy version
        new_strategy = Strategy(
            name=self._strategy.name,
            description=delta.description or self._strategy.description,
            version=self._strategy.version + 1,
            entry_criteria={
                **self._strategy.entry_criteria,
                **(delta.entry_criteria or {}),
            },
            exit_criteria={
                **self._strategy.exit_criteria,
                **(delta.exit_criteria or {}),
            },
            risk_parameters={
                **self._strategy.risk_parameters,
                **(delta.risk_parameters or {}),
            },
        )

        self._strategy = new_strategy
        self._strategy_versions.append(new_strategy)

        # Save to database
        await self._database.save_strategy({
            "agent_id": str(self._id),
            "version": new_strategy.version,
            "name": new_strategy.name,
            "entry_criteria": new_strategy.entry_criteria,
            "exit_criteria": new_strategy.exit_criteria,
            "risk_parameters": new_strategy.risk_parameters,
        })

        logger.info(
            "Strategy updated",
            agent_id=str(self._id),
            new_version=new_strategy.version,
        )

        return new_strategy

    # Helper methods for reflection protocol
    async def get_trades(
        self,
        start: datetime,
        end: datetime,
    ) -> list[dict[str, Any]]:
        """Get trades for a time period.

        Args:
            start: Start of period
            end: End of period

        Returns:
            List of trade dictionaries
        """
        return [
            t for t in self._trades
            if start <= t.get("executed_at", datetime.utcnow()) <= end
        ]

    def get_strategy(self) -> dict[str, Any]:
        """Get the current strategy as a dictionary.

        Returns:
            Strategy dictionary
        """
        return {
            "name": self._strategy.name,
            "description": self._strategy.description,
            "version": self._strategy.version,
            "entry_criteria": self._strategy.entry_criteria,
            "exit_criteria": self._strategy.exit_criteria,
            "risk_parameters": self._strategy.risk_parameters,
        }

    def _calculate_max_drawdown(self) -> Decimal:
        """Calculate maximum drawdown from trade history.

        Returns:
            Maximum drawdown amount
        """
        if not self._trades:
            return Decimal("0")

        peak = self._initial_capital
        max_dd = Decimal("0")
        capital = self._initial_capital

        for trade in self._trades:
            pnl = Decimal(str(trade.get("pnl", 0)))
            capital += pnl

            if capital > peak:
                peak = capital

            drawdown = peak - capital
            if drawdown > max_dd:
                max_dd = drawdown

        return max_dd

    # State transitions
    async def activate(self) -> None:
        """Activate the agent for trading."""
        await self._lifecycle.activate()
        await self._database.update_agent(
            str(self._id), {"status": AgentState.ACTIVE.value}
        )

    async def pause(self, reason: str = "Manual pause") -> None:
        """Pause the agent."""
        await self._lifecycle.pause(reason)
        await self._database.update_agent(
            str(self._id), {"status": AgentState.PAUSED.value}
        )

    async def resume(self) -> None:
        """Resume the agent from paused state."""
        await self._lifecycle.resume()
        await self._database.update_agent(
            str(self._id), {"status": AgentState.ACTIVE.value}
        )

    # LLM-powered methods
    async def research(self, topic: str, context: str = "") -> str:
        """Research a trading topic using LLM.

        Args:
            topic: The topic to research
            context: Additional context

        Returns:
            Research findings
        """
        return await self._llm.research(topic, context)

    async def analyze_position(
        self,
        position: Position,
        market: MarketContext,
    ) -> dict[str, Any]:
        """Analyze a position using LLM.

        Args:
            position: The position to analyze
            market: Market context

        Returns:
            Analysis with recommendation
        """
        decision = await self._llm.analyze_trade(position, market)
        return {
            "action": decision.action,
            "rationale": decision.rationale,
            "confidence": decision.confidence,
            "risk_assessment": decision.risk_assessment,
        }

    def to_dict(self) -> dict[str, Any]:
        """Serialize the agent to a dictionary.

        Returns:
            Dictionary representation
        """
        return {
            "id": str(self._id),
            "name": self._config.name,
            "state": self.state.value,
            "initial_capital": float(self._initial_capital),
            "current_capital": float(self._current_capital),
            "paper_trading": self._paper_trading,
            "created_at": self._created_at.isoformat(),
            "strategy": self.get_strategy(),
            "trades_count": len(self._trades),
            "reflections_count": len(self._reflections),
            "lifecycle": self._lifecycle.to_dict(),
        }
