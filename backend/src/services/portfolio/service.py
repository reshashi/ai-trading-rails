"""Portfolio management service."""

import logging
from datetime import datetime, timedelta
from decimal import Decimal
from typing import Optional
from uuid import UUID

from ..brokerage.client import BrokerageClient
from ..brokerage.models import Position as BrokerPosition
from ..market_data.service import MarketDataService
from .models import (
    MarginInfo,
    PnLSummary,
    PortfolioSummary,
    PositionSnapshot,
    TradeRecord,
)

logger = logging.getLogger(__name__)


class PortfolioService:
    """Service for portfolio management and P&L tracking."""

    def __init__(
        self,
        broker_client: BrokerageClient,
        market_data_service: MarketDataService,
    ):
        self._broker = broker_client
        self._market_data = market_data_service
        # In-memory trade history for P&L calculation
        # In production, this would be loaded from database
        self._trades: dict[UUID, list[TradeRecord]] = {}
        self._daily_snapshots: dict[UUID, dict[str, Decimal]] = {}

    async def get_positions(self, agent_id: UUID) -> list[PositionSnapshot]:
        """Get current positions for an agent.

        Args:
            agent_id: Agent identifier

        Returns:
            List of position snapshots
        """
        # Get raw positions from broker
        broker_positions = await self._broker.get_positions()

        # Get account summary for total value calculation
        account = await self._broker.get_account_summary()
        total_value = account.net_liquidation

        positions = []
        for pos in broker_positions:
            # Calculate position weight
            weight = Decimal("0")
            if total_value > 0:
                weight = (pos.market_value / total_value * 100).quantize(Decimal("0.01"))

            # Calculate unrealized P&L percent
            unrealized_pnl_pct = Decimal("0")
            cost_basis = pos.average_cost * pos.quantity
            if cost_basis != 0:
                unrealized_pnl_pct = (
                    pos.unrealized_pnl / abs(cost_basis) * 100
                ).quantize(Decimal("0.01"))

            snapshot = PositionSnapshot(
                symbol=pos.symbol,
                quantity=pos.quantity,
                average_cost=pos.average_cost,
                market_price=pos.market_price,
                market_value=pos.market_value,
                unrealized_pnl=pos.unrealized_pnl,
                unrealized_pnl_percent=unrealized_pnl_pct,
                realized_pnl=pos.realized_pnl,
                cost_basis=cost_basis,
                weight=weight,
                is_option=pos.is_option,
                option_type=pos.option_type,
                strike=pos.strike,
                expiry=pos.expiry,
                underlying=pos.underlying,
            )

            # Calculate delta exposure for options
            if pos.is_option:
                try:
                    # Get option greeks
                    chain = await self._market_data.get_options_chain(
                        pos.underlying or pos.symbol[:4],  # Approximate underlying
                        pos.expiry.date() if pos.expiry else datetime.now().date(),
                    )
                    # Find the matching contract
                    contracts = chain.calls if pos.option_type == "CALL" else chain.puts
                    for contract in contracts:
                        if contract.strike == pos.strike and contract.greeks:
                            snapshot.delta_exposure = (
                                contract.greeks.delta * pos.quantity * 100
                            )
                            break
                except Exception as e:
                    logger.warning(f"Could not get greeks for {pos.symbol}: {e}")

            positions.append(snapshot)

        return positions

    async def calculate_pnl(
        self,
        agent_id: UUID,
        period_start: Optional[datetime] = None,
    ) -> PnLSummary:
        """Calculate P&L summary for an agent.

        Args:
            agent_id: Agent identifier
            period_start: Start of period (defaults to start of day)

        Returns:
            PnLSummary with detailed P&L breakdown
        """
        now = datetime.utcnow()
        if period_start is None:
            # Default to start of trading day (9:30 AM ET)
            period_start = now.replace(hour=14, minute=30, second=0, microsecond=0)
            if now < period_start:
                period_start -= timedelta(days=1)

        # Get current positions
        positions = await self.get_positions(agent_id)

        # Get account summary
        account = await self._broker.get_account_summary()

        # Calculate unrealized P&L
        total_unrealized_pnl = sum(p.unrealized_pnl for p in positions)
        total_realized_pnl = sum(p.realized_pnl for p in positions)

        # Get starting value from snapshot
        starting_value = self._daily_snapshots.get(agent_id, {}).get(
            "value",
            account.net_liquidation - total_unrealized_pnl - total_realized_pnl,
        )
        ending_value = account.net_liquidation

        total_pnl = total_realized_pnl + total_unrealized_pnl
        total_pnl_pct = Decimal("0")
        if starting_value > 0:
            total_pnl_pct = (total_pnl / starting_value * 100).quantize(Decimal("0.01"))

        # Get trade statistics
        trades = self._trades.get(agent_id, [])
        period_trades = [t for t in trades if t.executed_at >= period_start]

        winning_trades = sum(1 for t in period_trades if t.realized_pnl > 0)
        losing_trades = sum(1 for t in period_trades if t.realized_pnl < 0)
        total_trades = len(period_trades)

        win_rate = Decimal("0")
        if total_trades > 0:
            win_rate = (Decimal(winning_trades) / total_trades * 100).quantize(Decimal("0.01"))

        wins = [t.realized_pnl for t in period_trades if t.realized_pnl > 0]
        losses = [abs(t.realized_pnl) for t in period_trades if t.realized_pnl < 0]

        average_win = sum(wins) / len(wins) if wins else Decimal("0")
        average_loss = sum(losses) / len(losses) if losses else Decimal("0")

        profit_factor = Decimal("0")
        if losses and sum(losses) > 0:
            profit_factor = (sum(wins) / sum(losses)).quantize(Decimal("0.01"))

        daily_realized = sum(t.realized_pnl for t in period_trades)

        return PnLSummary(
            daily_realized_pnl=daily_realized,
            daily_unrealized_pnl=total_unrealized_pnl,
            daily_total_pnl=daily_realized + total_unrealized_pnl,
            daily_pnl_percent=total_pnl_pct,
            total_realized_pnl=total_realized_pnl,
            total_unrealized_pnl=total_unrealized_pnl,
            total_pnl=total_pnl,
            total_pnl_percent=total_pnl_pct,
            period_start=period_start,
            period_end=now,
            starting_value=starting_value,
            ending_value=ending_value,
            winning_trades=winning_trades,
            losing_trades=losing_trades,
            total_trades=total_trades,
            win_rate=win_rate,
            average_win=average_win,
            average_loss=average_loss,
            profit_factor=profit_factor,
        )

    async def get_margin_usage(self, agent_id: UUID) -> MarginInfo:
        """Get margin usage information for an agent.

        Args:
            agent_id: Agent identifier

        Returns:
            MarginInfo with margin details
        """
        account = await self._broker.get_account_summary()
        positions = await self.get_positions(agent_id)

        # Calculate exposures
        long_exposure = sum(
            p.market_value for p in positions if p.quantity > 0
        )
        short_exposure = sum(
            abs(p.market_value) for p in positions if p.quantity < 0
        )
        gross_exposure = long_exposure + short_exposure
        net_exposure = long_exposure - short_exposure

        # Calculate leverage
        equity = account.net_liquidation
        gross_leverage = Decimal("0")
        net_leverage = Decimal("0")
        if equity > 0:
            gross_leverage = (gross_exposure / equity).quantize(Decimal("0.01"))
            net_leverage = (net_exposure / equity).quantize(Decimal("0.01"))

        # Margin usage
        margin_usage_pct = Decimal("0")
        if account.maintenance_margin > 0:
            margin_usage_pct = (
                (account.gross_position_value * Decimal("0.25"))
                / account.net_liquidation
                * 100
            ).quantize(Decimal("0.01"))

        maintenance_excess = account.excess_liquidity

        # Check for margin call
        is_margin_call = account.excess_liquidity < 0
        margin_call_amount = abs(min(account.excess_liquidity, Decimal("0")))

        return MarginInfo(
            initial_margin=account.maintenance_margin * Decimal("2"),
            maintenance_margin=account.maintenance_margin,
            available_margin=account.available_funds,
            gross_leverage=gross_leverage,
            net_leverage=net_leverage,
            buying_power=account.buying_power,
            day_trading_buying_power=account.buying_power,  # Simplified
            margin_usage_percent=margin_usage_pct,
            maintenance_excess=maintenance_excess,
            is_margin_call=is_margin_call,
            margin_call_amount=margin_call_amount,
        )

    async def get_portfolio_summary(self, agent_id: UUID) -> PortfolioSummary:
        """Get complete portfolio summary.

        Args:
            agent_id: Agent identifier

        Returns:
            PortfolioSummary with all portfolio details
        """
        positions = await self.get_positions(agent_id)
        pnl_summary = await self.calculate_pnl(agent_id)
        margin_info = await self.get_margin_usage(agent_id)
        account = await self._broker.get_account_summary()

        # Count positions
        long_positions = sum(1 for p in positions if p.quantity > 0)
        short_positions = sum(1 for p in positions if p.quantity < 0)

        # Calculate exposures
        long_exposure = sum(p.market_value for p in positions if p.quantity > 0)
        short_exposure = sum(abs(p.market_value) for p in positions if p.quantity < 0)
        options_exposure = sum(p.market_value for p in positions if p.is_option)
        total_delta = sum(p.delta_exposure or Decimal("0") for p in positions if p.is_option)

        # Calculate concentration
        weights = sorted([p.weight for p in positions], reverse=True)
        largest_weight = weights[0] if weights else Decimal("0")
        top_5_concentration = sum(weights[:5]) if weights else Decimal("0")

        return PortfolioSummary(
            agent_id=agent_id,
            total_value=account.net_liquidation,
            cash_balance=account.total_cash,
            securities_value=account.gross_position_value,
            position_count=len(positions),
            long_positions=long_positions,
            short_positions=short_positions,
            largest_position_weight=largest_weight,
            top_5_concentration=top_5_concentration,
            long_exposure=long_exposure,
            short_exposure=short_exposure,
            net_exposure=long_exposure - short_exposure,
            gross_exposure=long_exposure + short_exposure,
            options_exposure=options_exposure,
            total_delta=total_delta,
            pnl_summary=pnl_summary,
            margin_info=margin_info,
            positions=positions,
        )

    def record_trade(self, agent_id: UUID, trade: TradeRecord) -> None:
        """Record a trade for P&L tracking.

        Args:
            agent_id: Agent identifier
            trade: Trade record
        """
        if agent_id not in self._trades:
            self._trades[agent_id] = []
        self._trades[agent_id].append(trade)
        logger.info(f"Recorded trade {trade.trade_id} for agent {agent_id}")

    def take_snapshot(self, agent_id: UUID, value: Decimal) -> None:
        """Take a portfolio value snapshot (typically at start of day).

        Args:
            agent_id: Agent identifier
            value: Portfolio value at snapshot time
        """
        self._daily_snapshots[agent_id] = {
            "value": value,
            "timestamp": datetime.utcnow(),
        }
        logger.info(f"Recorded snapshot for agent {agent_id}: ${value}")


def create_portfolio_service(
    broker_client: BrokerageClient,
    market_data_service: MarketDataService,
) -> PortfolioService:
    """Factory function to create portfolio service.

    Args:
        broker_client: Brokerage client instance
        market_data_service: Market data service instance

    Returns:
        Configured PortfolioService
    """
    return PortfolioService(broker_client, market_data_service)
