# PRD: AI Trading Agent Infrastructure ("The Rails")

## 1. Executive Summary

This project creates a modular, production-grade infrastructure system (the "Rails") that enables autonomous AI trading agents to operate, learn, and compete across various strategies and objectives. The vision is to build the "Stockfish of trading" - an engine that can evaluate any market position with deep analytical rigor, search the strategy space efficiently, learn through self-play and backtesting, and enable rapid hypothesis testing.

## 2. Goals & Success Criteria

- [ ] New hypothesis can be deployed and trading within 30 minutes of definition
- [ ] 20+ agents can run simultaneously without performance degradation
- [ ] Leaderboard reflects real-time performance within 1 second
- [ ] Agents demonstrate measurable improvement via reflection (tracked via strategy versions)
- [ ] Fibonacci and Elliott Wave accuracy tracked and improving over time
- [ ] Zero unintended live trades during paper trading; all risk limits enforced
- [ ] Complete audit trail available for every agent decision and trade
- [ ] IBKR paper trading integration works end-to-end
- [ ] Core database schema created (trades, agents, strategies, experiments)
- [ ] Single agent can execute a simple strategy via CLI

## 3. Technical Requirements

### Tech Stack
- **Backend**: Python (FastAPI) - Rich trading libraries, async support, ML ecosystem
- **Database**: PostgreSQL - Reliable, excellent for structured trade data
- **Cache**: Redis - Real-time quotes, pub/sub, rate limiting
- **Message Queue**: Redis Streams - Order flow, events, agent communication
- **Frontend**: Next.js + TailwindCSS - Modern, responsive, real-time updates
- **Charts**: TradingView Lightweight Charts - Professional financial charting
- **LLM Integration**: Claude API (Anthropic) - Agent intelligence, research, reflection
- **Brokerage**: IBKR TWS API - Professional-grade trading infrastructure
- **Market Data**: IBKR + Polygon.io (backup) - Real-time quotes and historical data

### Files to Create

#### Backend Core
- `backend/` - Python FastAPI backend root
- `backend/pyproject.toml` - Python project configuration (uv/poetry)
- `backend/src/main.py` - FastAPI application entry point
- `backend/src/config.py` - Configuration management
- `backend/src/database/` - Database models and migrations
- `backend/src/database/models.py` - SQLAlchemy models
- `backend/src/database/migrations/` - Alembic migrations
- `backend/src/services/` - Core business logic services
- `backend/src/services/brokerage/` - Brokerage integration (IBKR)
- `backend/src/services/market_data/` - Market data service
- `backend/src/services/order_execution/` - Order execution engine
- `backend/src/services/portfolio/` - Portfolio management
- `backend/src/services/risk/` - Risk management module
- `backend/src/analysis/` - Analysis engine ("Stockfish")
- `backend/src/analysis/fibonacci.py` - Fibonacci analysis module
- `backend/src/analysis/elliott_wave.py` - Elliott Wave counter
- `backend/src/analysis/indicators.py` - Technical indicators
- `backend/src/analysis/options.py` - Options-specific analysis
- `backend/src/agents/` - Agent framework
- `backend/src/agents/base.py` - Base trading agent class
- `backend/src/agents/lifecycle.py` - Agent lifecycle management
- `backend/src/agents/reflection.py` - Reflection framework
- `backend/src/api/` - API routes
- `backend/src/api/agents.py` - Agent management endpoints
- `backend/src/api/trades.py` - Trade endpoints
- `backend/src/api/leaderboard.py` - Leaderboard endpoints
- `backend/tests/` - Test suite

#### Frontend
- `frontend/` - Next.js frontend root
- `frontend/package.json` - Node dependencies
- `frontend/src/app/` - Next.js app router
- `frontend/src/app/page.tsx` - Home/Leaderboard page
- `frontend/src/app/agents/` - Agent management pages
- `frontend/src/app/hypothesis/` - Hypothesis lab pages
- `frontend/src/components/` - React components
- `frontend/src/components/Leaderboard.tsx` - Leaderboard table
- `frontend/src/components/AgentDetail.tsx` - Agent detail view
- `frontend/src/components/Charts/` - TradingView chart components
- `frontend/src/lib/` - Utility functions

#### Infrastructure
- `docker-compose.yml` - Local development setup
- `Dockerfile.backend` - Backend container
- `Dockerfile.frontend` - Frontend container
- `.env.example` - Environment variables template
- `README.md` - Project documentation
- `.github/workflows/` - CI/CD pipelines

### Dependencies

**Backend (Python)**:
- fastapi, uvicorn - Web framework
- sqlalchemy, alembic - ORM and migrations
- asyncpg - Async PostgreSQL driver
- redis, aioredis - Redis client
- ib_insync - IBKR TWS API wrapper
- anthropic - Claude API client
- pandas, numpy - Data analysis
- pytest, pytest-asyncio - Testing

**Frontend (Node)**:
- next, react - Framework
- tailwindcss - Styling
- lightweight-charts - TradingView charts
- tanstack/react-query - Data fetching
- zustand - State management

## 4. Worker Task Breakdown

### Worker 1: infra-setup
- **Task**: Initialize GitHub repository, set up project structure, Docker configuration, CI/CD pipelines
- **Owns**: .github/, docker-compose.yml, Dockerfile.*, .env.example, README.md, .gitignore
- **Off-limits**: backend/src/, frontend/src/
- **Depends on**: none

### Worker 2: backend-core
- **Task**: Create FastAPI backend with database models, core services structure, and configuration
- **Owns**: backend/pyproject.toml, backend/src/main.py, backend/src/config.py, backend/src/database/, backend/src/api/
- **Off-limits**: backend/src/services/, backend/src/analysis/, backend/src/agents/, frontend/
- **Depends on**: infra-setup

### Worker 3: trading-services
- **Task**: Implement brokerage integration, market data service, order execution, portfolio management, and risk module
- **Owns**: backend/src/services/
- **Off-limits**: backend/src/analysis/, backend/src/agents/, frontend/, backend/src/database/
- **Depends on**: backend-core

### Worker 4: analysis-engine
- **Task**: Build the analysis engine with Fibonacci, Elliott Wave, technical indicators, and options analysis
- **Owns**: backend/src/analysis/
- **Off-limits**: backend/src/services/, backend/src/agents/, frontend/
- **Depends on**: backend-core

### Worker 5: agent-framework
- **Task**: Create the agent framework with lifecycle management, LLM integration, reflection, and hypothesis testing
- **Owns**: backend/src/agents/, backend/tests/
- **Off-limits**: backend/src/services/, backend/src/analysis/, frontend/
- **Depends on**: trading-services, analysis-engine

### Worker 6: frontend-ui
- **Task**: Build the Next.js frontend with leaderboard, agent detail views, charts, and hypothesis lab
- **Owns**: frontend/
- **Off-limits**: backend/
- **Depends on**: backend-core

## 5. Verification Plan

How to verify the project is complete:

### Automated Checks
- [ ] `cd backend && pytest` passes
- [ ] `cd frontend && npm run build` passes
- [ ] `cd frontend && npm run type-check` passes
- [ ] `docker-compose build` succeeds
- [ ] `docker-compose up` starts all services

### Manual Verification
- [ ] Can create a new agent via API
- [ ] Can submit a paper trade order to IBKR (with mock/paper credentials)
- [ ] Leaderboard displays agent metrics
- [ ] Agent detail page shows positions and P&L
- [ ] Fibonacci analysis returns correct retracement levels
- [ ] Elliott Wave counter identifies basic wave patterns
- [ ] Risk limits block orders that exceed thresholds
- [ ] Agent reflection generates daily summary

### Integration Points
- [ ] Database migrations apply cleanly
- [ ] Redis pub/sub delivers price updates
- [ ] WebSocket connection delivers real-time leaderboard updates
- [ ] API endpoints return proper error responses
