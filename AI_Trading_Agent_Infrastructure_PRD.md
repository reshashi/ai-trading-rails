# Product Requirements Document
## AI Trading Agent Infrastructure ("The Rails")

**Version:** 1.1  
**Date:** February 4, 2026  
**Owner:** Mudunuri Ventures Ltd  
**Status:** Draft

---

## 1. Executive Summary

This document outlines the requirements for building a modular, production-grade infrastructure system (the **Rails**) that enables autonomous AI trading agents to operate, learn, and compete across various strategies and objectives.

### 1.1 Vision: Stockfish for Stock Trading

Our north star is to build the **Stockfish of trading**—an engine that can:

- **Evaluate any market position** with deep analytical rigor, combining technical analysis (Fibonacci, Elliott Wave, etc.), options Greeks, and market microstructure
- **Search the strategy space** efficiently, exploring thousands of potential trades and their outcomes
- **Learn and improve** through self-play, backtesting, and real-market feedback
- **Enable rapid hypothesis testing** where new strategies can be deployed, measured, and iterated on within hours, not weeks

Just as Stockfish revolutionized chess by combining deep search with precise evaluation, we aim to create infrastructure where AI agents can develop superhuman intuition for market dynamics.

### 1.2 Design Principles

| Principle | Description |
|-----------|-------------|
| **Stateless Price Data** | No database storage for asset prices—all market data fetched real-time from sources. Keeps system simple and authoritative. |
| **Hypothesis-First** | Every agent run is an experiment. The system optimizes for fast iteration cycles: hypothesis → deploy → measure → learn. |
| **Composable Analysis** | Technical indicators, wave patterns, and risk metrics are modular building blocks agents can combine freely. |
| **Observable Everything** | Every decision, trade, and reflection is logged and visualizable. No black boxes. |

### 1.3 Target Use Case

**Example Agent Prompt:**

> "I want you to debate with other agents what you think is the safest trading strategy for generating cashflow by selling options. Please research all trading blogs, forums, and discords where they discuss these strategies, then go into my IBKR account and paper trade it. At the end of every day, reflect on what you could have done better, and update your actions for the next trading day. Repeat this process for 10 trading days."

---

## 2. Problem Statement

### 2.1 Current Challenges

- **Fragmented Tooling:** Existing solutions require stitching together multiple disconnected systems for market data, order execution, portfolio tracking, and performance analysis.

- **Lack of Standardization:** No common interface exists for AI agents to interact with trading infrastructure, making it difficult to compare strategies or swap out components.

- **Missing Learning Loops:** Most systems execute strategies statically without built-in mechanisms for agents to reflect, learn, and adapt.

- **Slow Iteration:** Testing a new hypothesis typically requires days of setup, making rapid experimentation impractical.

- **No Unified Evaluation:** Unlike chess engines with standardized position evaluation, trading lacks a common framework for assessing strategy quality.

### 2.2 Opportunity

By creating a unified infrastructure layer with well-defined interfaces—and building in baseline analytical capabilities like Fibonacci and Elliott Wave—we enable rapid experimentation with diverse AI trading strategies while maintaining rigorous risk controls and performance measurement.

---

## 3. Architecture Overview

```
┌─────────────────────────────────────────────────────────────────┐
│                    USER INTERFACE / LEADERBOARD                  │
│         (Real-time metrics, agent comparison, hypothesis lab)    │
└─────────────────────────────────────────────────────────────────┘
                                 │
                                 ▼
┌─────────────────────────────────────────────────────────────────┐
│                 AGENT FRAMEWORK / ORCHESTRATION                  │
│    (Lifecycle management, multi-agent debate, reflection)        │
└─────────────────────────────────────────────────────────────────┘
                                 │
                                 ▼
┌─────────────────────────────────────────────────────────────────┐
│                    ANALYSIS ENGINE ("Stockfish")                 │
│  ┌──────────────┐  ┌──────────────┐  ┌──────────────┐          │
│  │  Fibonacci   │  │ Elliott Wave │  │   Options    │          │
│  │  Retracements│  │   Counter    │  │   Greeks     │          │
│  └──────────────┘  └──────────────┘  └──────────────┘          │
│  ┌──────────────┐  ┌──────────────┐  ┌──────────────┐          │
│  │   Volume     │  │  Momentum    │  │   Custom     │          │
│  │   Profile    │  │  Indicators  │  │  Indicators  │          │
│  └──────────────┘  └──────────────┘  └──────────────┘          │
└─────────────────────────────────────────────────────────────────┘
                                 │
                                 ▼
┌─────────────────────────────────────────────────────────────────┐
│                   CORE INFRASTRUCTURE RAILS                      │
│  ┌──────────────┐  ┌──────────────┐  ┌──────────────┐          │
│  │  Brokerage   │  │    Order     │  │    Risk      │          │
│  │ Integration  │  │   Execution  │  │  Management  │          │
│  └──────────────┘  └──────────────┘  └──────────────┘          │
└─────────────────────────────────────────────────────────────────┘
                                 │
                 ┌───────────────┼───────────────┐
                 ▼               ▼               ▼
            ┌────────┐    ┌───────────┐    ┌──────────┐
            │  IBKR  │    │  Market   │    │ Postgres │
            │  API   │    │   Data    │    │(Trades & │
            │        │    │  (Live)   │    │ Metrics) │
            └────────┘    └───────────┘    └──────────┘
```

**Key Architectural Decision:** Asset prices are **not stored** in the database. All price data is fetched real-time from market data providers. The database stores only: agent configurations, trade history, performance metrics, reflections, and strategy versions.

---

## 4. Core Infrastructure Components

### 4.1 Brokerage Integration Layer

**Purpose:** Provide a unified API for interacting with brokerage accounts, starting with Interactive Brokers (IBKR).

**Capabilities:**
- Account authentication and session management
- Paper trading mode with full API parity to live trading
- Order types: market, limit, stop, stop-limit, trailing stop, bracket orders
- Options support: single legs, spreads, multi-leg strategies (iron condors, butterflies, strangles, straddles)
- Real-time position and balance synchronization
- Order status tracking and fill notifications

**Interface:**
```python
class BrokerageClient:
    def connect(credentials) -> Session
    def get_account_summary() -> AccountSummary
    def get_positions() -> List[Position]
    def submit_order(order: Order) -> OrderResult
    def cancel_order(order_id: str) -> CancelResult
    def get_order_status(order_id: str) -> OrderStatus
    def stream_executions() -> AsyncIterator[Execution]
```

### 4.2 Market Data Service

**Purpose:** Centralized real-time market data access with no persistence layer for prices.

**Capabilities:**
- Real-time quotes (bid, ask, last, volume) via streaming
- Historical OHLCV data at multiple timeframes (fetched on-demand, not stored)
- Options chain data with full Greeks (delta, gamma, theta, vega, rho, IV)
- Event-driven architecture with pub/sub capabilities
- Rate limit management and request batching

**Interface:**
```python
class MarketDataService:
    def get_quote(symbol: str) -> Quote
    def stream_quotes(symbols: List[str]) -> AsyncIterator[Quote]
    def get_historical(symbol: str, timeframe: str, bars: int) -> List[OHLCV]
    def get_options_chain(underlying: str, expiry: date) -> OptionsChain
    def get_greeks(option_symbol: str) -> Greeks
```

### 4.3 Order Execution Engine

**Purpose:** Handle order lifecycle from submission to completion with full auditability.

**Capabilities:**
- Pre-trade validation (buying power, position limits, risk checks)
- Smart order routing
- Order state machine (pending → submitted → partial → filled/cancelled/rejected)
- Partial fill handling and averaging
- Complete audit trail with microsecond timestamps

### 4.4 Portfolio & Position Management

**Purpose:** Track all positions and P&L with real-time mark-to-market.

**Capabilities:**
- Real-time position tracking per agent
- P&L calculation (realized and unrealized) using live prices
- Cost basis tracking (FIFO, LIFO, specific lot identification)
- Options position management (assignment/exercise tracking, expiration handling)
- Margin utilization monitoring

### 4.5 Risk Management Module

**Purpose:** Enforce risk limits and prevent catastrophic losses.

**Capabilities:**
- Maximum position size limits (per symbol, per agent, portfolio-wide)
- Daily loss limits with automatic trading halt
- Maximum drawdown thresholds
- Concentration limits (max % of portfolio in single position)
- Options-specific limits (max Greeks exposure, naked position limits)
- Buying power utilization caps
- **Kill switch** for emergency agent termination
- Configurable approval workflows for orders above thresholds

---

## 5. Analysis Engine

The Analysis Engine provides the "evaluation function" for our trading Stockfish—a composable set of technical analysis tools that agents can use to assess market conditions and identify opportunities.

### 5.1 Fibonacci Analysis Module

**Purpose:** Identify potential support/resistance levels and price targets using Fibonacci mathematics.

**Capabilities:**

| Tool | Description | Output |
|------|-------------|--------|
| **Retracement Levels** | Calculate key retracement levels (23.6%, 38.2%, 50%, 61.8%, 78.6%) from swing high/low | Price levels with confidence scores |
| **Extension Levels** | Project price targets beyond the current range (127.2%, 161.8%, 261.8%) | Target prices with historical hit rates |
| **Fibonacci Fans** | Trendlines at Fibonacci angles from significant pivot points | Dynamic support/resistance lines |
| **Fibonacci Time Zones** | Vertical lines at Fibonacci intervals to predict timing of moves | Future timestamp projections |
| **Fibonacci Clusters** | Identify confluence zones where multiple Fib levels align | High-probability reversal zones |
| **Auto Pivot Detection** | Automatically identify significant swing highs/lows for Fib calculations | Pivot points with significance scores |

**Interface:**
```python
class FibonacciAnalyzer:
    def find_pivots(prices: List[OHLCV], sensitivity: float) -> List[Pivot]
    def retracements(high: Pivot, low: Pivot) -> List[FibLevel]
    def extensions(pivot1: Pivot, pivot2: Pivot, pivot3: Pivot) -> List[FibLevel]
    def clusters(symbol: str, timeframes: List[str]) -> List[ConfluenceZone]
    def time_zones(start_pivot: Pivot, direction: str) -> List[TimeZone]
```

**Example Output:**
```json
{
  "symbol": "SPY",
  "analysis_time": "2026-02-04T14:30:00Z",
  "swing_high": {"price": 502.50, "timestamp": "2026-01-15"},
  "swing_low": {"price": 478.20, "timestamp": "2026-01-28"},
  "retracement_levels": [
    {"level": 0.236, "price": 484.03, "status": "broken"},
    {"level": 0.382, "price": 487.48, "status": "tested"},
    {"level": 0.500, "price": 490.35, "status": "current_resistance"},
    {"level": 0.618, "price": 493.22, "status": "untested"},
    {"level": 0.786, "price": 497.29, "status": "untested"}
  ],
  "cluster_zones": [
    {"price_range": [492.80, 493.50], "confluence_count": 3, "strength": "high"}
  ]
}
```

### 5.2 Elliott Wave Module

**Purpose:** Identify wave patterns to predict market direction and magnitude of moves.

**Capabilities:**

| Tool | Description | Output |
|------|-------------|--------|
| **Wave Counter** | Automatically identify and label Elliott Wave patterns (impulse waves 1-5, corrective waves A-B-C) | Wave labels with confidence % |
| **Wave Validation** | Check if identified patterns follow Elliott Wave rules (wave 2 never retraces > 100% of wave 1, wave 3 never shortest, etc.) | Validation status and violations |
| **Degree Classification** | Classify waves by degree (Grand Supercycle → Subminuette) | Wave hierarchy tree |
| **Pattern Recognition** | Identify specific corrective patterns (zigzag, flat, triangle, combination) | Pattern type with completion % |
| **Wave Projection** | Project targets for current/next wave based on Fibonacci relationships | Price targets with probabilities |
| **Alternative Counts** | Generate multiple valid wave interpretations ranked by probability | Ranked scenarios |

**Interface:**
```python
class ElliottWaveAnalyzer:
    def count_waves(prices: List[OHLCV], degree: str) -> WaveCount
    def validate_count(wave_count: WaveCount) -> ValidationResult
    def identify_pattern(prices: List[OHLCV]) -> CorrectionPattern
    def project_wave(current_wave: Wave, wave_number: int) -> WaveProjection
    def alternative_counts(prices: List[OHLCV], max_alternatives: int) -> List[WaveCount]
    def get_position_in_cycle(wave_count: WaveCount) -> CyclePosition
```

**Example Output:**
```json
{
  "symbol": "AAPL",
  "analysis_time": "2026-02-04T14:30:00Z",
  "primary_count": {
    "degree": "Intermediate",
    "current_wave": "3",
    "wave_structure": [
      {"wave": "1", "start": 168.50, "end": 182.30, "confidence": 0.92},
      {"wave": "2", "start": 182.30, "end": 174.60, "confidence": 0.88},
      {"wave": "3", "start": 174.60, "end": null, "status": "in_progress"}
    ],
    "validation": {"passed": true, "rules_checked": 5},
    "confidence": 0.78
  },
  "wave_3_projection": {
    "minimum_target": 196.40,
    "typical_target": 208.50,
    "extended_target": 224.80,
    "fibonacci_relationships": {
      "1.618_of_wave_1": 196.40,
      "2.618_of_wave_1": 210.70
    }
  },
  "alternative_counts": [
    {"interpretation": "Already in wave 5", "confidence": 0.15},
    {"interpretation": "Complex correction (WXY)", "confidence": 0.07}
  ],
  "cycle_position": {
    "description": "Middle of impulse wave up",
    "bullish_bias": 0.85,
    "expected_volatility": "increasing"
  }
}
```

### 5.3 Additional Technical Indicators

Beyond Fibonacci and Elliott Wave, the Analysis Engine includes:

**Trend Indicators:**
- Moving Averages (SMA, EMA, WMA, HMA)
- MACD (Moving Average Convergence Divergence)
- ADX (Average Directional Index)
- Ichimoku Cloud

**Momentum Indicators:**
- RSI (Relative Strength Index)
- Stochastic Oscillator
- CCI (Commodity Channel Index)
- Williams %R

**Volatility Indicators:**
- Bollinger Bands
- ATR (Average True Range)
- Keltner Channels
- VIX correlation analysis

**Volume Analysis:**
- Volume Profile (Point of Control, Value Area)
- OBV (On-Balance Volume)
- VWAP (Volume Weighted Average Price)
- Accumulation/Distribution

### 5.4 Options-Specific Analysis

**Greeks Calculator:**
- Real-time Greeks computation for any position
- Portfolio-level Greeks aggregation
- Greeks sensitivity analysis (what-if scenarios)

**Volatility Analysis:**
- Implied Volatility surface visualization
- IV Rank and IV Percentile
- Term structure analysis
- Skew analysis

**Probability Analysis:**
- Probability of Profit (POP) calculation
- Expected move computation
- Probability of touching strike levels
- Monte Carlo simulation for complex positions

### 5.5 Composable Analysis Chains

Agents can chain multiple analyses together for comprehensive market evaluation:

```python
# Example: Multi-timeframe confluence analysis
async def analyze_opportunity(symbol: str) -> OpportunityScore:
    # Fibonacci analysis on daily
    daily_fibs = await fib.clusters(symbol, ["1D"])
    
    # Elliott Wave position
    wave_position = await elliott.get_position_in_cycle(
        await elliott.count_waves(await data.get_historical(symbol, "1D", 200))
    )
    
    # Momentum confirmation on 4H
    rsi = await indicators.rsi(symbol, "4H", 14)
    
    # Options sentiment
    put_call_ratio = await options.put_call_ratio(symbol)
    
    # Combine into opportunity score
    return evaluate_confluence(daily_fibs, wave_position, rsi, put_call_ratio)
```

---

## 6. Agent Framework

### 6.1 Agent Lifecycle

| Phase | Description | System Actions |
|-------|-------------|----------------|
| **Initialization** | Agent receives objective, constraints, and initial capital allocation | Create agent record, allocate paper/live funds, set risk limits |
| **Research** | Agent gathers information from external sources (web, forums, papers) | Provide research tools API, log all sources consulted |
| **Strategy Formation** | Agent formulates trading strategy based on research and analysis | Store strategy document, validate against risk parameters |
| **Execution** | Agent executes trades according to strategy | Process orders, update positions, calculate real-time P&L |
| **Reflection** | Agent analyzes daily performance and identifies improvements | Generate performance reports, store learnings, update strategy |
| **Termination** | Agent completes objective or hits stop condition | Close positions (if configured), generate final report, archive |

### 6.2 Agent API Contract

```python
class TradingAgent:
    # Lifecycle
    def initialize(config: AgentConfig) -> None
    def terminate(liquidate_positions: bool = False) -> FinalReport
    
    # Research
    def research(topic: str, sources: List[str]) -> ResearchFindings
    def debate(agents: List[Agent], topic: str) -> DebateOutcome
    
    # Analysis (via Analysis Engine)
    def analyze(symbol: str, analyses: List[str]) -> AnalysisResult
    
    # Market Data (real-time, no storage)
    def get_quote(symbol: str) -> Quote
    def get_historical(symbol: str, timeframe: str, bars: int) -> List[OHLCV]
    def get_options_chain(underlying: str) -> OptionsChain
    
    # Trading
    def submit_order(order: Order) -> OrderResult
    def get_positions() -> List[Position]
    def get_portfolio() -> Portfolio
    
    # Learning
    def reflect(period: str) -> ReflectionReport
    def update_strategy(modifications: StrategyDelta) -> Strategy
```

### 6.3 Hypothesis Testing Framework

The system is optimized for rapid hypothesis testing:

```python
class Hypothesis:
    name: str                          # "Sell puts on SPY at 0.16 delta"
    description: str                   # Detailed hypothesis description
    entry_criteria: List[Condition]    # When to enter
    exit_criteria: List[Condition]     # When to exit
    risk_parameters: RiskConfig        # Position sizing, stop loss
    success_metrics: List[Metric]      # How to measure success
    duration: timedelta                # How long to test

class HypothesisLab:
    def create_experiment(hypothesis: Hypothesis) -> Experiment
    def deploy_agent(experiment: Experiment, capital: float) -> Agent
    def monitor(experiment: Experiment) -> RealTimeMetrics
    def conclude(experiment: Experiment) -> ExperimentReport
    def compare(experiments: List[Experiment]) -> ComparisonReport
```

**Experiment Flow:**
1. **Define** hypothesis with clear entry/exit criteria and success metrics
2. **Deploy** agent with allocated capital (paper trading)
3. **Monitor** in real-time via leaderboard
4. **Analyze** results with statistical rigor
5. **Iterate** based on learnings

### 6.4 Learning & Reflection Framework

**End-of-Day Reflection Prompt:**
```
Today's Performance Summary:
- Starting Capital: $X
- Ending Capital: $Y
- Trades Executed: N
- Win Rate: W%
- Largest Winner: $A (Symbol)
- Largest Loser: $B (Symbol)
- Max Drawdown: D%

Analysis Engine Signals vs Actual Outcomes:
- Fibonacci levels hit: X/Y
- Elliott Wave projections accuracy: Z%

Questions for Reflection:
1. Which trades aligned with my strategy? Which deviated?
2. What market conditions did I misjudge?
3. How can I improve my use of Fibonacci/Elliott Wave analysis?
4. What would I do differently tomorrow?
```

**Strategy Version Control:**
- Every strategy modification is versioned with a diff
- A/B testing between strategy versions
- Rollback capability to any previous version
- Performance attribution by strategy version

---

## 7. Leaderboard & Monitoring UI

### 7.1 Dashboard Overview

The leaderboard provides real-time visibility into all agents, their hypotheses, and performance metrics.

### 7.2 Core Metrics

| Metric | Description | Calculation |
|--------|-------------|-------------|
| **Total Return %** | Cumulative return since inception | (Current - Initial) / Initial × 100 |
| **Sharpe Ratio** | Risk-adjusted return | (Return - Rf) / StdDev |
| **Sortino Ratio** | Downside risk-adjusted return | (Return - Target) / DownsideDev |
| **Max Drawdown** | Largest peak-to-trough decline | (Peak - Trough) / Peak × 100 |
| **Win Rate** | Percentage of profitable trades | Winners / Total × 100 |
| **Profit Factor** | Gross profit vs gross loss | Gross Profit / Gross Loss |
| **Daily P&L** | Today's profit/loss | Realized + Unrealized change |
| **Hypothesis Score** | How well is the hypothesis performing vs expectations | Custom formula per hypothesis |
| **Fib Accuracy** | How often Fibonacci levels predicted correctly | Hits / Predictions × 100 |
| **Wave Accuracy** | Elliott Wave projection accuracy | Correct Projections / Total × 100 |

### 7.3 UI Components

**Leaderboard Table:**
- Sortable/filterable list of all agents
- Key metrics at a glance
- Status indicators (active, paused, terminated)
- Quick-action buttons (pause, terminate, drill-down)
- Hypothesis tags for grouping experiments

**Agent Detail View:**
- Equity curve chart (interactive, zoomable)
- Current positions with live P&L
- Trade history with analysis context
- Strategy description and version history
- Reflection logs with learnings
- Risk utilization gauges
- Analysis Engine signals (Fib levels, wave counts on chart)

**Hypothesis Lab:**
- Create new experiments
- Side-by-side comparison of hypothesis results
- Statistical significance calculator
- Iteration tracking (hypothesis v1 → v2 → v3)

**Analysis Overlay:**
- Real-time charts with Fibonacci levels drawn
- Elliott Wave labels on price action
- Support/resistance zones highlighted
- Options Greeks heatmap

**Activity Feed:**
- Real-time stream of agent actions
- Orders, fills, reflections, strategy updates
- Alerts for risk limit approaches
- Analysis signals (new Fib cluster detected, wave count updated)

---

## 8. Data Architecture

### 8.1 What We Store (PostgreSQL)

| Table | Purpose | Retention |
|-------|---------|-----------|
| `agents` | Agent configurations, status, parameters | Permanent |
| `trades` | All executed trades with timestamps | 7 years |
| `positions` | Position snapshots (periodic) | 1 year |
| `orders` | Order lifecycle events | 7 years |
| `reflections` | Daily agent reflections and learnings | Permanent |
| `strategies` | Strategy versions with diffs | Permanent |
| `experiments` | Hypothesis definitions and results | Permanent |
| `metrics` | Computed performance metrics | 1 year |
| `analysis_signals` | Fib/Elliott signals and outcomes | 1 year |

### 8.2 What We Don't Store

- **Asset prices** — Always fetched real-time
- **Options chains** — Always fetched real-time
- **Market data streams** — Consumed but not persisted

### 8.3 Real-Time Data Flow

```
Market Data Provider (IBKR/Polygon/etc)
           │
           ▼
    ┌─────────────┐
    │   Redis     │ ← Latest quotes, pub/sub for price updates
    │  (Cache)    │
    └─────────────┘
           │
           ▼
    ┌─────────────┐
    │  Analysis   │ ← Computes Fib levels, wave counts on-demand
    │   Engine    │
    └─────────────┘
           │
           ▼
    ┌─────────────┐
    │   Agents    │ ← Make decisions based on analysis
    └─────────────┘
```

---

## 9. Technology Stack

| Layer | Technology | Rationale |
|-------|------------|-----------|
| **Backend** | Python (FastAPI) | Rich trading libraries, async support, ML ecosystem |
| **Database** | PostgreSQL | Reliable, excellent for structured trade data |
| **Cache** | Redis | Real-time quotes, pub/sub, rate limiting |
| **Message Queue** | Redis Streams | Order flow, events, agent communication |
| **Frontend** | Next.js + TailwindCSS | Modern, responsive, real-time updates |
| **Charts** | TradingView Lightweight Charts | Professional financial charting with drawing tools |
| **LLM Integration** | Claude API (Anthropic) | Agent intelligence, research, reflection |
| **Brokerage** | IBKR TWS API | Professional-grade trading infrastructure |
| **Market Data** | IBKR + Polygon.io (backup) | Real-time quotes and historical data |

---

## 10. Implementation Roadmap

### Phase 1: Foundation (Weeks 1-4)
- IBKR paper trading integration (auth, orders, positions)
- Real-time market data streaming (no persistence)
- Core database schema (trades, agents, strategies)
- Single agent execution capability via CLI

**Deliverable:** One agent can execute a simple strategy with real-time data

### Phase 2: Analysis Engine (Weeks 5-8)
- Fibonacci analysis module (retracements, extensions, clusters)
- Elliott Wave counter (basic wave identification)
- Technical indicator library (RSI, MACD, Bollinger)
- Analysis composition framework

**Deliverable:** Agents can request multi-factor analysis before trading

### Phase 3: Agent Framework (Weeks 9-12)
- Agent lifecycle management
- LLM integration for agent intelligence
- Reflection framework with daily summaries
- Multi-agent support with isolated contexts
- Hypothesis testing infrastructure

**Deliverable:** Multiple agents running experiments simultaneously

### Phase 4: Leaderboard UI (Weeks 13-16)
- Web dashboard with real-time agent status
- Performance metrics calculation and display
- Charts with Fibonacci/Elliott Wave overlays
- Hypothesis lab for experiment management
- Agent comparison mode

**Deliverable:** Full leaderboard showing all agents and analysis signals

### Phase 5: Advanced Features (Weeks 17-20)
- Options chain analysis and Greeks
- Multi-leg options order support
- Multi-agent debate framework
- Research tools integration (web, forums)
- Advanced Elliott Wave patterns

**Deliverable:** Full-featured system for options strategies

### Phase 6: Production Hardening (Weeks 21-24)
- Live trading mode with enhanced safeguards
- Comprehensive audit trails
- Alerting and notifications
- Performance optimization
- Statistical analysis tools for hypothesis validation

**Deliverable:** Production-ready system for live trading

---

## 11. Risks & Mitigations

| Risk | Severity | Mitigation |
|------|----------|------------|
| Agent makes catastrophic trades | Critical | Multi-layer risk limits, daily loss caps, position limits, human approval for large orders, kill switch |
| IBKR API instability | High | Reconnection logic, order queue during outages, local state maintenance |
| LLM hallucination in strategy | High | Validate all parameters against allowed ranges, require confirmation for unusual trades |
| Elliott Wave subjectivity | Medium | Multiple wave counts with confidence scores, require confluence with other signals |
| Fibonacci levels fail | Medium | Track historical accuracy, require volume confirmation, use clusters not single levels |
| Real-time data latency | Medium | Multiple data sources, latency monitoring, stale data detection |
| Overfitting to recent data | Medium | Out-of-sample testing, walk-forward analysis, minimum experiment duration |

---

## 12. Success Criteria

The project will be considered successful when:

1. **Speed:** New hypothesis deployed and trading within 30 minutes of definition
2. **Scale:** 20+ agents running simultaneously without performance degradation
3. **Accuracy:** Leaderboard reflects real-time performance within 1 second
4. **Learning:** Agents demonstrate measurable improvement via reflection (tracked via strategy versions)
5. **Analysis:** Fibonacci and Elliott Wave accuracy tracked and improving over time
6. **Safety:** Zero unintended live trades during paper trading; all risk limits enforced
7. **Auditability:** Complete trail available for every agent decision and trade

---

## Appendix A: Glossary

| Term | Definition |
|------|------------|
| **Agent** | An autonomous AI entity that executes a trading strategy within the system |
| **Rails** | The core infrastructure layer providing standardized interfaces for trading operations |
| **Hypothesis** | A testable trading theory with defined entry/exit criteria and success metrics |
| **Reflection** | The process by which an agent analyzes its performance and generates learnings |
| **Wave Count** | An Elliott Wave interpretation of price action showing impulse and corrective waves |
| **Fib Cluster** | A price zone where multiple Fibonacci levels from different timeframes converge |
| **Kill Switch** | Emergency mechanism to immediately halt all agent trading activity |
| **Stockfish Model** | Deep evaluation + efficient search + continuous learning = superhuman performance |

---

## Appendix B: Elliott Wave Rules Reference

**Impulse Wave Rules (Must Never Be Violated):**
1. Wave 2 never retraces more than 100% of Wave 1
2. Wave 3 is never the shortest of waves 1, 3, and 5
3. Wave 4 never enters the price territory of Wave 1

**Impulse Wave Guidelines (Usually Hold):**
- Wave 2 typically retraces 50-61.8% of Wave 1
- Wave 3 is often 1.618× Wave 1
- Wave 4 typically retraces 38.2% of Wave 3
- Wave 5 often equals Wave 1 or is 0.618× Wave 1

**Corrective Pattern Types:**
- Zigzag (5-3-5): Sharp correction
- Flat (3-3-5): Sideways correction
- Triangle (3-3-3-3-3): Converging correction
- Combination (W-X-Y): Complex correction

---

## Appendix C: Fibonacci Levels Reference

**Retracement Levels:**
- 23.6% — Shallow retracement (strong trend)
- 38.2% — Normal retracement
- 50.0% — Half retracement (not a Fib number but widely used)
- 61.8% — Golden ratio retracement (key level)
- 78.6% — Deep retracement (trend weakening)

**Extension Levels:**
- 127.2% — First extension target
- 161.8% — Golden ratio extension (most important)
- 200.0% — Double extension
- 261.8% — Extended target for strong moves

**Time Relationships:**
- Fib time zones: 1, 2, 3, 5, 8, 13, 21, 34, 55, 89 bars from pivot
