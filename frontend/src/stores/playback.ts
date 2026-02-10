import { create } from 'zustand'

export interface CandleData {
  time: number // unix timestamp
  open: number
  high: number
  low: number
  close: number
}

export interface LeaderboardEntry {
  id: string
  name: string
  equity: number
  cash: number
  returnPct: number
  isDead: boolean
  strategyType: string
  isOptions: boolean
  positionsCount: number
  drawdownPct: number
}

export interface TradeEntry {
  barIndex: number
  agentId: string
  agentName: string
  symbol: string
  side: string
  price: number
  quantity: number
  isOption: boolean
  optionType?: string
  timestamp: string
}

export type PlaybackSpeed = 1 | 2 | 4 | 8

export interface PlaybackState {
  // Status
  status: 'idle' | 'loading' | 'playing' | 'paused' | 'complete'

  // Bar data
  currentBarIndex: number
  totalBars: number
  speed: PlaybackSpeed

  // Symbols
  symbols: string[]

  // Candle data per symbol (grows bar by bar)
  candles: Record<string, CandleData[]>

  // Equity curves per agent (agentId -> equity values)
  equityCurves: Record<string, number[]>

  // Leaderboard (re-sorted each bar)
  leaderboard: LeaderboardEntry[]

  // Initial equity for return calculation
  initialEquities: Record<string, number>

  // Agent metadata
  agentMetadata: Record<string, { name: string; strategyType: string; isOptions: boolean }>

  // Recent trades
  trades: TradeEntry[]

  // Timer ref
  _timerId: ReturnType<typeof setInterval> | null

  // Actions
  initialize: (params: {
    totalBars: number
    symbols: string[]
    agents: Array<{ id: string; name: string; strategy_type: string; is_options: boolean }>
  }) => void
  appendBar: (bar: {
    bar_index: number
    timestamp: string
    candles: Record<string, { o: number; h: number; l: number; c: number; v: number }>
    agents: Array<{
      id: string
      equity: number
      cash: number
      positions_count: number
      trade: Record<string, unknown> | null
      is_dead: boolean
      drawdown_pct: number
    }>
  }) => void
  play: () => void
  pause: () => void
  setSpeed: (speed: PlaybackSpeed) => void
  seekTo: (barIndex: number) => void
  reset: () => void
  tick: () => void
}

export const usePlaybackStore = create<PlaybackState>((set, get) => ({
  status: 'idle',
  currentBarIndex: -1,
  totalBars: 0,
  speed: 1,
  symbols: [],
  candles: {},
  equityCurves: {},
  leaderboard: [],
  initialEquities: {},
  agentMetadata: {},
  trades: [],
  _timerId: null,

  initialize: ({ totalBars, symbols, agents }) => {
    const metadata: Record<string, { name: string; strategyType: string; isOptions: boolean }> = {}
    for (const agent of agents) {
      metadata[agent.id] = {
        name: agent.name,
        strategyType: agent.strategy_type,
        isOptions: agent.is_options,
      }
    }

    const candleInit: Record<string, CandleData[]> = {}
    for (const sym of symbols) {
      candleInit[sym] = []
    }

    set({
      status: 'loading',
      totalBars,
      symbols,
      candles: candleInit,
      equityCurves: {},
      leaderboard: [],
      initialEquities: {},
      agentMetadata: metadata,
      trades: [],
      currentBarIndex: -1,
    })
  },

  appendBar: (bar) => {
    const state = get()

    // Append candles
    const newCandles = { ...state.candles }
    const ts = Math.floor(new Date(bar.timestamp).getTime() / 1000)
    for (const [sym, ohlcv] of Object.entries(bar.candles)) {
      const existing = newCandles[sym] || []
      newCandles[sym] = [
        ...existing,
        {
          time: ts,
          open: ohlcv.o,
          high: ohlcv.h,
          low: ohlcv.l,
          close: ohlcv.c,
        },
      ]
    }

    // Append equity curves
    const newCurves = { ...state.equityCurves }
    const newInitials = { ...state.initialEquities }
    for (const agent of bar.agents) {
      const existing = newCurves[agent.id] || []
      newCurves[agent.id] = [...existing, agent.equity]

      // Track initial equity
      if (!(agent.id in newInitials)) {
        newInitials[agent.id] = agent.equity
      }
    }

    // Build leaderboard
    const leaderboard: LeaderboardEntry[] = bar.agents.map((a) => {
      const initial = newInitials[a.id] || a.equity
      const returnPct = initial > 0 ? ((a.equity - initial) / initial) * 100 : 0
      const meta = state.agentMetadata[a.id]
      return {
        id: a.id,
        name: meta?.name || 'unknown',
        equity: a.equity,
        cash: a.cash,
        returnPct,
        isDead: a.is_dead,
        strategyType: meta?.strategyType || 'unknown',
        isOptions: meta?.isOptions || false,
        positionsCount: a.positions_count,
        drawdownPct: a.drawdown_pct,
      }
    })
    leaderboard.sort((a, b) => b.returnPct - a.returnPct)

    // Collect trades
    const newTrades = [...state.trades]
    for (const agent of bar.agents) {
      if (agent.trade) {
        const meta = state.agentMetadata[agent.id]
        newTrades.push({
          barIndex: bar.bar_index,
          agentId: agent.id,
          agentName: meta?.name || 'unknown',
          symbol: (agent.trade.symbol as string) || '',
          side: (agent.trade.side as string) || '',
          price: (agent.trade.price as number) || 0,
          quantity: (agent.trade.quantity as number) || 0,
          isOption: (agent.trade.is_option as boolean) || false,
          optionType: (agent.trade.option_type as string) || undefined,
          timestamp: bar.timestamp,
        })
      }
    }
    // Keep last 100 trades
    const trimmedTrades = newTrades.slice(-100)

    set({
      candles: newCandles,
      equityCurves: newCurves,
      initialEquities: newInitials,
      leaderboard,
      trades: trimmedTrades,
      currentBarIndex: bar.bar_index,
      status: bar.bar_index >= state.totalBars - 1 ? 'complete' : state.status,
    })
  },

  play: () => {
    const state = get()
    if (state._timerId) clearInterval(state._timerId)

    set({ status: 'playing' })
    // Timer is managed externally via the tick function
  },

  pause: () => {
    const state = get()
    if (state._timerId) {
      clearInterval(state._timerId)
    }
    set({ status: 'paused', _timerId: null })
  },

  setSpeed: (speed) => set({ speed }),

  seekTo: (barIndex) => {
    set({ currentBarIndex: barIndex })
  },

  tick: () => {
    // Called externally by the playback engine interval
  },

  reset: () => {
    const state = get()
    if (state._timerId) clearInterval(state._timerId)
    set({
      status: 'idle',
      currentBarIndex: -1,
      totalBars: 0,
      speed: 1,
      symbols: [],
      candles: {},
      equityCurves: {},
      leaderboard: [],
      initialEquities: {},
      trades: [],
      _timerId: null,
    })
  },
}))
