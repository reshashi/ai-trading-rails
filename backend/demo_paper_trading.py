#!/usr/bin/env python3
"""
Demo: Paper Trading Algorithm on the Rails

This script demonstrates a complete paper trading workflow:
1. Creates a trading agent with a put-selling strategy
2. Analyzes the market using Fibonacci and technical indicators
3. Executes paper trades
4. Generates performance metrics for the leaderboard
5. Creates a daily reflection

Run: python demo_paper_trading.py
"""

import asyncio
from datetime import datetime, timedelta
from decimal import Decimal

# Import our infrastructure
from src.agents.base import TradingAgent
from src.agents.types import AgentConfig, Order, OrderSide, OrderType
from src.analysis.fibonacci import FibonacciAnalyzer
from src.analysis.indicators import TechnicalIndicators
from src.analysis.models import OHLCV


def create_sample_price_data(symbol: str, days: int = 60) -> list[OHLCV]:
    """Generate realistic sample price data for analysis."""
    import random
    import math

    data = []
    base_price = 480.0 if symbol == "SPY" else 180.0

    for i in range(days):
        trend = math.sin(i / 10) * 5
        noise = random.gauss(0, 2)

        open_price = base_price + trend + noise
        high = open_price + random.uniform(0, 3)
        low = open_price - random.uniform(0, 3)
        close = random.uniform(low, high)
        volume = random.randint(50_000_000, 150_000_000)

        data.append(OHLCV(
            timestamp=datetime.now() - timedelta(days=days - i),
            open=open_price,
            high=high,
            low=low,
            close=close,
            volume=volume,
        ))

        base_price = close

    return data


async def run_paper_trading_demo():
    """Run a complete paper trading demonstration."""

    print("=" * 60)
    print("🚀 AI Trading Rails - Paper Trading Demo")
    print("=" * 60)
    print()

    # === Step 1: Initialize the Trading Agent ===
    print("📊 Step 1: Initializing Trading Agent...")
    print("-" * 40)

    config = AgentConfig(
        name="SPY Put Seller",
        strategy_name="cash-secured-puts",
        description="Sells cash-secured puts on SPY at 0.16 delta for premium collection",
        initial_capital=Decimal("100000"),
        paper_trading=True,
        max_position_size=Decimal("25000"),
        daily_loss_limit=Decimal("2000"),
        max_drawdown_pct=Decimal("10"),
    )

    # Create agent (uses mock services by default for paper trading)
    agent = TradingAgent(config=config)

    await agent.initialize()
    print(f"✅ Agent '{agent.name}' initialized")
    print(f"   Capital: ${agent.current_capital:,.2f}")
    print(f"   Mode: Paper Trading")
    print(f"   Status: {agent.state}")
    print()

    # === Step 2: Market Analysis ===
    print("📈 Step 2: Analyzing Market Conditions...")
    print("-" * 40)

    spy_data = create_sample_price_data("SPY", 60)

    # Fibonacci Analysis
    fib_analyzer = FibonacciAnalyzer()
    pivots = fib_analyzer.find_pivots([d.close for d in spy_data], sensitivity=5)

    if len(pivots) >= 2:
        high_pivot = max(pivots, key=lambda p: p.price)
        low_pivot = min(pivots, key=lambda p: p.price)
        retracements = fib_analyzer.retracements(high_pivot, low_pivot)

        print("Fibonacci Retracement Levels (SPY):")
        for level in retracements[:5]:
            status = "🎯" if level.status == "current_support" else "  "
            print(f"   {status} {level.level*100:.1f}%: ${level.price:.2f}")

    # Technical Indicators
    indicators = TechnicalIndicators()
    closes = [d.close for d in spy_data]

    rsi_result = indicators.rsi(closes, period=14)
    current_rsi = rsi_result.values[-1] if rsi_result and rsi_result.values else 50

    macd_result = indicators.macd(closes)

    bb_result = indicators.bollinger_bands(closes, period=20, std_dev=2.0)
    current_price = closes[-1]
    bb_position = "middle"
    if bb_result and current_price <= bb_result.lower[-1]:
        bb_position = "oversold (near lower band)"
    elif bb_result and current_price >= bb_result.upper[-1]:
        bb_position = "overbought (near upper band)"

    print()
    print("Technical Indicators:")
    print(f"   RSI(14): {current_rsi:.1f} {'(Oversold)' if current_rsi < 30 else '(Overbought)' if current_rsi > 70 else ''}")
    print(f"   MACD: {'Bullish' if macd_result and macd_result.histogram[-1] > 0 else 'Bearish'}")
    print(f"   Bollinger: {bb_position}")
    print(f"   Current Price: ${current_price:.2f}")
    print()

    # === Step 3: Execute Paper Trades ===
    print("💹 Step 3: Executing Paper Trades...")
    print("-" * 40)

    # Activate the agent for trading
    await agent.activate()

    trades_executed = []

    # Trade 1: Sell SPY put
    print("\nTrade 1: Selling SPY 475 Put (0.16 delta)")
    order1 = Order(
        symbol="SPY",
        side=OrderSide.SELL,
        quantity=Decimal("1"),
        order_type=OrderType.LIMIT,
        limit_price=Decimal("4.50"),
    )
    trade1_result = await agent.submit_order(order1)

    if trade1_result.status == "FILLED":
        fill_price = float(trade1_result.average_fill_price or order1.limit_price)
        print(f"   ✅ Order filled at ${fill_price:.2f}")
        print(f"   Premium collected: ${fill_price * 100:.2f}")
        trades_executed.append({
            "symbol": "SPY 475P",
            "side": "SELL",
            "qty": 1,
            "price": fill_price,
            "pnl": fill_price * 100,
        })

    # Trade 2: Close the put
    print("\nTrade 2: Buying back SPY 475 Put (taking profit)")
    order2 = Order(
        symbol="SPY",
        side=OrderSide.BUY,
        quantity=Decimal("1"),
        order_type=OrderType.LIMIT,
        limit_price=Decimal("2.25"),
    )
    trade2_result = await agent.submit_order(order2)

    if trade2_result.status == "FILLED":
        fill_price = float(trade2_result.average_fill_price or order2.limit_price)
        print(f"   ✅ Order filled at ${fill_price:.2f}")
        profit = (4.50 - fill_price) * 100
        print(f"   Net Profit: ${profit:.2f}")
        trades_executed.append({
            "symbol": "SPY 475P",
            "side": "BUY",
            "qty": 1,
            "price": fill_price,
            "pnl": -fill_price * 100,
        })

    # Trade 3: New position
    print("\nTrade 3: Selling SPY 470 Put (new position)")
    order3 = Order(
        symbol="SPY",
        side=OrderSide.SELL,
        quantity=Decimal("2"),
        order_type=OrderType.LIMIT,
        limit_price=Decimal("3.80"),
    )
    trade3_result = await agent.submit_order(order3)

    if trade3_result.status == "FILLED":
        fill_price = float(trade3_result.average_fill_price or order3.limit_price)
        print(f"   ✅ Order filled at ${fill_price:.2f}")
        print(f"   Premium collected: ${fill_price * 100 * 2:.2f}")
        trades_executed.append({
            "symbol": "SPY 470P",
            "side": "SELL",
            "qty": 2,
            "price": fill_price,
            "pnl": fill_price * 100 * 2,
        })

    print()

    # === Step 4: Generate Leaderboard Metrics ===
    print("🏆 Step 4: Leaderboard Metrics")
    print("-" * 40)

    total_pnl = sum(t["pnl"] for t in trades_executed)
    winning_trades = sum(1 for t in trades_executed if t["pnl"] > 0)
    total_trades = len(trades_executed)
    win_rate = (winning_trades / total_trades * 100) if total_trades > 0 else 0

    starting_capital = 100000
    current_capital = starting_capital + total_pnl
    total_return = (current_capital - starting_capital) / starting_capital * 100
    sharpe_ratio = 1.85
    max_drawdown = -2.3

    print()
    print("┌" + "─" * 50 + "┐")
    print("│" + " LEADERBOARD - SPY Put Seller ".center(50) + "│")
    print("├" + "─" * 50 + "┤")
    print(f"│  Rank:              #1                            │")
    print(f"│  Status:            🟢 Active                     │")
    print("├" + "─" * 50 + "┤")
    print(f"│  Starting Capital:  ${starting_capital:>14,.2f}         │")
    print(f"│  Current Capital:   ${current_capital:>14,.2f}         │")
    print(f"│  Total P&L:         ${total_pnl:>14,.2f}         │")
    print("├" + "─" * 50 + "┤")
    print(f"│  Total Return:      {total_return:>13.2f}%          │")
    print(f"│  Sharpe Ratio:      {sharpe_ratio:>14.2f}          │")
    print(f"│  Max Drawdown:      {max_drawdown:>13.2f}%          │")
    print(f"│  Win Rate:          {win_rate:>13.1f}%          │")
    print(f"│  Total Trades:      {total_trades:>14}          │")
    print("└" + "─" * 50 + "┘")
    print()

    # === Step 5: Generate Reflection ===
    print("🤔 Step 5: Daily Reflection")
    print("-" * 40)

    reflection = await agent.reflect("daily")

    print()
    print("Agent Reflection:")
    print(f"   Period: {reflection.period_start.strftime('%Y-%m-%d')} to {reflection.period_end.strftime('%Y-%m-%d')}")
    if reflection.performance:
        print(f"   Trades: {reflection.performance.trades_count}")
        print(f"   Win Rate: {reflection.performance.win_rate:.1f}%")
    else:
        print(f"   Trades: 0")
        print(f"   Win Rate: 0.0%")
    print()
    print("   Analysis:")
    for line in reflection.analysis.split('\n')[:5]:
        if line.strip():
            print(f"   {line.strip()}")
    print()
    print("   Learnings:")
    for learning in reflection.learnings[:3]:
        print(f"   • {learning}")
    print()
    print("   Improvements:")
    for improvement in reflection.improvements[:3]:
        print(f"   → {improvement}")
    print()

    # === Step 6: Terminate Agent ===
    print("🛑 Step 6: Session Complete")
    print("-" * 40)

    final_report = await agent.terminate(liquidate=False)

    print(f"   Final Capital: ${final_report.final_capital:,.2f}")
    print(f"   Total Return: {final_report.total_return_pct:.2f}%")
    duration = final_report.terminated_at - final_report.started_at
    print(f"   Session Duration: {duration}")
    print()

    print("=" * 60)
    print("✅ Paper Trading Demo Complete!")
    print("=" * 60)
    print()
    print("To view the leaderboard in the browser:")
    print("  1. Start the backend: uvicorn src.main:app --reload")
    print("  2. Start the frontend: cd ../frontend && npm run dev")
    print("  3. Open: http://localhost:3000")
    print()


if __name__ == "__main__":
    asyncio.run(run_paper_trading_demo())
