# AI Trading Agent Infrastructure ("The Rails")

> Build the Stockfish of Trading - A modular infrastructure for autonomous AI trading agents

## Vision

This project creates a production-grade infrastructure system that enables autonomous AI trading agents to:

- **Evaluate any market position** with deep analytical rigor (Fibonacci, Elliott Wave, Options Greeks)
- **Search the strategy space** efficiently, exploring thousands of potential trades
- **Learn and improve** through self-play, backtesting, and real-market feedback
- **Enable rapid hypothesis testing** - deploy, measure, and iterate within hours

## Architecture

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

## Key Design Principles

| Principle | Description |
|-----------|-------------|
| **Stateless Price Data** | No database storage for asset prices—all market data fetched real-time |
| **Hypothesis-First** | Every agent run is an experiment: hypothesis → deploy → measure → learn |
| **Composable Analysis** | Technical indicators are modular building blocks agents combine freely |
| **Observable Everything** | Every decision, trade, and reflection is logged and visualizable |

## Tech Stack

- **Backend**: Python (FastAPI) + PostgreSQL + Redis
- **Frontend**: Next.js + TailwindCSS + TradingView Charts
- **Brokerage**: Interactive Brokers (IBKR) TWS API
- **AI**: Claude API (Anthropic) for agent intelligence

## Quick Start

### Prerequisites

- Python 3.11+
- Node.js 20+
- Docker & Docker Compose
- IBKR account (paper trading)

### Development Setup

```bash
# Clone the repository
git clone https://github.com/yourusername/ai-trading-rails.git
cd ai-trading-rails

# Start infrastructure (Postgres, Redis)
docker-compose up -d postgres redis

# Backend setup
cd backend
python -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
alembic upgrade head
uvicorn src.main:app --reload

# Frontend setup (new terminal)
cd frontend
npm install
npm run dev
```

### Running an Agent

```bash
# Via CLI
python -m src.agents.cli run \
  --strategy "sell-puts-spy" \
  --capital 10000 \
  --duration "10d" \
  --paper-trading
```

## Project Structure

```
ai-trading-rails/
├── backend/
│   ├── src/
│   │   ├── main.py              # FastAPI entry point
│   │   ├── config.py            # Configuration
│   │   ├── database/            # Models & migrations
│   │   ├── services/            # Core business logic
│   │   │   ├── brokerage/       # IBKR integration
│   │   │   ├── market_data/     # Real-time data
│   │   │   ├── order_execution/ # Order engine
│   │   │   ├── portfolio/       # Position tracking
│   │   │   └── risk/            # Risk management
│   │   ├── analysis/            # Analysis engine
│   │   │   ├── fibonacci.py     # Fib analysis
│   │   │   ├── elliott_wave.py  # Wave counter
│   │   │   └── indicators.py    # Technical indicators
│   │   ├── agents/              # Agent framework
│   │   │   ├── base.py          # Base agent class
│   │   │   ├── lifecycle.py     # Lifecycle management
│   │   │   └── reflection.py    # Learning framework
│   │   └── api/                 # API routes
│   └── tests/
├── frontend/
│   ├── src/
│   │   ├── app/                 # Next.js pages
│   │   ├── components/          # React components
│   │   └── lib/                 # Utilities
│   └── package.json
├── docker-compose.yml
└── README.md
```

## Example Agent Prompt

> "I want you to debate with other agents what you think is the safest trading strategy for generating cashflow by selling options. Please research all trading blogs, forums, and discords where they discuss these strategies, then go into my IBKR account and paper trade it. At the end of every day, reflect on what you could have done better, and update your actions for the next trading day. Repeat this process for 10 trading days."

## Success Criteria

1. **Speed**: New hypothesis deployed and trading within 30 minutes
2. **Scale**: 20+ agents running simultaneously
3. **Accuracy**: Real-time leaderboard within 1 second latency
4. **Learning**: Agents demonstrate measurable improvement via reflection
5. **Safety**: Zero unintended live trades; all risk limits enforced
6. **Auditability**: Complete trail for every agent decision and trade

## Documentation

- [Full PRD](./AI_Trading_Agent_Infrastructure_PRD.md)
- [API Documentation](./docs/api.md) (coming soon)
- [Agent Development Guide](./docs/agents.md) (coming soon)
- [Analysis Engine Reference](./docs/analysis.md) (coming soon)

## License

Proprietary - Mudunuri Ventures Ltd
