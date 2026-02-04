"""Initial schema with all models.

Revision ID: 001_initial_schema
Revises:
Create Date: 2026-02-04

This migration creates the initial database schema for the Trading Rails platform,
including all core models: Agent, Trade, Order, Position, Strategy, Reflection, and Experiment.
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "001_initial_schema"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Create enum types
    op.execute("CREATE TYPE agentstatus AS ENUM ('initializing', 'researching', 'active', 'paused', 'terminated', 'error')")
    op.execute("CREATE TYPE orderstatus AS ENUM ('pending', 'submitted', 'partial', 'filled', 'cancelled', 'rejected')")

    # Create agents table
    op.create_table(
        "agents",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("name", sa.String(255), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column(
            "status",
            sa.Enum(
                "initializing",
                "researching",
                "active",
                "paused",
                "terminated",
                "error",
                name="agentstatus",
                create_type=False,
            ),
            nullable=False,
            server_default="initializing",
        ),
        sa.Column("initial_capital", sa.Numeric(18, 2), nullable=False),
        sa.Column("current_capital", sa.Numeric(18, 2), nullable=False),
        sa.Column("paper_trading", sa.Boolean(), nullable=False, server_default="true"),
        sa.Column("max_position_size", sa.Numeric(18, 2), nullable=False),
        sa.Column("daily_loss_limit", sa.Numeric(18, 2), nullable=False),
        sa.Column("max_drawdown_pct", sa.Numeric(5, 2), nullable=False),
        sa.Column("config", postgresql.JSON(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.text("now()")),
        sa.Column("updated_at", sa.DateTime(), nullable=False, server_default=sa.text("now()")),
        sa.Column("terminated_at", sa.DateTime(), nullable=True),
    )
    op.create_index("ix_agents_status", "agents", ["status"])

    # Create orders table
    op.create_table(
        "orders",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("agent_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("agents.id"), nullable=False),
        sa.Column("broker_order_id", sa.String(100), nullable=True),
        sa.Column("symbol", sa.String(20), nullable=False),
        sa.Column("side", sa.String(10), nullable=False),
        sa.Column("order_type", sa.String(20), nullable=False),
        sa.Column("quantity", sa.Numeric(18, 8), nullable=False),
        sa.Column("limit_price", sa.Numeric(18, 8), nullable=True),
        sa.Column("stop_price", sa.Numeric(18, 8), nullable=True),
        sa.Column(
            "status",
            sa.Enum(
                "pending",
                "submitted",
                "partial",
                "filled",
                "cancelled",
                "rejected",
                name="orderstatus",
                create_type=False,
            ),
            nullable=False,
            server_default="pending",
        ),
        sa.Column("filled_quantity", sa.Numeric(18, 8), nullable=False, server_default="0"),
        sa.Column("average_fill_price", sa.Numeric(18, 8), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.text("now()")),
        sa.Column("submitted_at", sa.DateTime(), nullable=True),
        sa.Column("filled_at", sa.DateTime(), nullable=True),
        sa.Column("rejection_reason", sa.Text(), nullable=True),
    )
    op.create_index("ix_orders_agent_id", "orders", ["agent_id"])
    op.create_index("ix_orders_status", "orders", ["status"])

    # Create trades table
    op.create_table(
        "trades",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("agent_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("agents.id"), nullable=False),
        sa.Column("order_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("orders.id"), nullable=True),
        sa.Column("symbol", sa.String(20), nullable=False),
        sa.Column("side", sa.String(10), nullable=False),
        sa.Column("quantity", sa.Numeric(18, 8), nullable=False),
        sa.Column("price", sa.Numeric(18, 8), nullable=False),
        sa.Column("commission", sa.Numeric(18, 4), nullable=False, server_default="0"),
        sa.Column("is_option", sa.Boolean(), nullable=False, server_default="false"),
        sa.Column("option_type", sa.String(10), nullable=True),
        sa.Column("strike", sa.Numeric(18, 2), nullable=True),
        sa.Column("expiry", sa.DateTime(), nullable=True),
        sa.Column("executed_at", sa.DateTime(), nullable=False, server_default=sa.text("now()")),
        sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.text("now()")),
    )
    op.create_index("ix_trades_agent_id", "trades", ["agent_id"])
    op.create_index("ix_trades_symbol", "trades", ["symbol"])
    op.create_index("ix_trades_executed_at", "trades", ["executed_at"])

    # Create positions table
    op.create_table(
        "positions",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("agent_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("agents.id"), nullable=False),
        sa.Column("symbol", sa.String(20), nullable=False),
        sa.Column("quantity", sa.Numeric(18, 8), nullable=False),
        sa.Column("average_cost", sa.Numeric(18, 8), nullable=False),
        sa.Column("market_value", sa.Numeric(18, 2), nullable=False),
        sa.Column("unrealized_pnl", sa.Numeric(18, 2), nullable=False),
        sa.Column("is_option", sa.Boolean(), nullable=False, server_default="false"),
        sa.Column("option_type", sa.String(10), nullable=True),
        sa.Column("strike", sa.Numeric(18, 2), nullable=True),
        sa.Column("expiry", sa.DateTime(), nullable=True),
        sa.Column("snapshot_at", sa.DateTime(), nullable=False, server_default=sa.text("now()")),
    )
    op.create_index("ix_positions_agent_id", "positions", ["agent_id"])
    op.create_index("ix_positions_symbol", "positions", ["symbol"])

    # Create strategies table
    op.create_table(
        "strategies",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("agent_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("agents.id"), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("name", sa.String(255), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("entry_criteria", postgresql.JSON(), nullable=False),
        sa.Column("exit_criteria", postgresql.JSON(), nullable=False),
        sa.Column("risk_parameters", postgresql.JSON(), nullable=False),
        sa.Column("diff_from_previous", postgresql.JSON(), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default="true"),
        sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.text("now()")),
    )
    op.create_index("ix_strategies_agent_id", "strategies", ["agent_id"])

    # Create reflections table
    op.create_table(
        "reflections",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("agent_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("agents.id"), nullable=False),
        sa.Column("period_start", sa.DateTime(), nullable=False),
        sa.Column("period_end", sa.DateTime(), nullable=False),
        sa.Column("starting_capital", sa.Numeric(18, 2), nullable=False),
        sa.Column("ending_capital", sa.Numeric(18, 2), nullable=False),
        sa.Column("trades_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("win_rate", sa.Numeric(5, 2), nullable=True),
        sa.Column("max_drawdown", sa.Numeric(5, 2), nullable=True),
        sa.Column("fib_accuracy", sa.Numeric(5, 2), nullable=True),
        sa.Column("wave_accuracy", sa.Numeric(5, 2), nullable=True),
        sa.Column("analysis", sa.Text(), nullable=False),
        sa.Column("learnings", postgresql.JSON(), nullable=False, server_default="[]"),
        sa.Column("improvements", postgresql.JSON(), nullable=False, server_default="[]"),
        sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.text("now()")),
    )
    op.create_index("ix_reflections_agent_id", "reflections", ["agent_id"])

    # Create experiments table
    op.create_table(
        "experiments",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("agent_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("agents.id"), nullable=True),
        sa.Column("name", sa.String(255), nullable=False),
        sa.Column("hypothesis", sa.Text(), nullable=False),
        sa.Column("success_metrics", postgresql.JSON(), nullable=False),
        sa.Column("entry_criteria", postgresql.JSON(), nullable=False),
        sa.Column("exit_criteria", postgresql.JSON(), nullable=False),
        sa.Column("duration_days", sa.Integer(), nullable=False),
        sa.Column("initial_capital", sa.Numeric(18, 2), nullable=False),
        sa.Column("status", sa.String(20), nullable=False, server_default="pending"),
        sa.Column("results", postgresql.JSON(), nullable=True),
        sa.Column("conclusion", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.text("now()")),
        sa.Column("started_at", sa.DateTime(), nullable=True),
        sa.Column("completed_at", sa.DateTime(), nullable=True),
    )
    op.create_index("ix_experiments_status", "experiments", ["status"])


def downgrade() -> None:
    # Drop tables in reverse order (respect foreign key constraints)
    op.drop_index("ix_experiments_status", table_name="experiments")
    op.drop_table("experiments")

    op.drop_index("ix_reflections_agent_id", table_name="reflections")
    op.drop_table("reflections")

    op.drop_index("ix_strategies_agent_id", table_name="strategies")
    op.drop_table("strategies")

    op.drop_index("ix_positions_symbol", table_name="positions")
    op.drop_index("ix_positions_agent_id", table_name="positions")
    op.drop_table("positions")

    op.drop_index("ix_trades_executed_at", table_name="trades")
    op.drop_index("ix_trades_symbol", table_name="trades")
    op.drop_index("ix_trades_agent_id", table_name="trades")
    op.drop_table("trades")

    op.drop_index("ix_orders_status", table_name="orders")
    op.drop_index("ix_orders_agent_id", table_name="orders")
    op.drop_table("orders")

    op.drop_index("ix_agents_status", table_name="agents")
    op.drop_table("agents")

    # Drop enum types
    op.execute("DROP TYPE orderstatus")
    op.execute("DROP TYPE agentstatus")
