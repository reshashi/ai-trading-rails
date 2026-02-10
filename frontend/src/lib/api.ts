'use client'

import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'

const API_URL = process.env.NEXT_PUBLIC_API_URL || 'http://localhost:8000'

// Types
export type AgentStatus = 'active' | 'paused' | 'terminated' | 'initializing' | 'researching' | 'error'

export interface Agent {
  id: string
  name: string
  description: string | null
  hypothesis: string
  strategy: string
  status: AgentStatus
  initialCapital: number
  currentCapital: number
  totalReturn: number
  sharpeRatio: number
  maxDrawdown: number
  winRate: number
  totalTrades: number
  dailyPnL: number
  paperTrading: boolean
  createdAt: string
  config: Record<string, unknown> | null
}

export interface Trade {
  id: string
  agentId: string
  symbol: string
  side: 'BUY' | 'SELL'
  quantity: number
  price: number
  commission: number
  executedAt: string
  isOption: boolean
}

export interface Position {
  symbol: string
  quantity: number
  averageCost: number
  marketValue: number
  unrealizedPnl: number
}

export interface LeaderboardEntry {
  rank: number
  agent: Agent
}

export interface EquityPoint {
  timestamp: string
  value: number
}

export interface Experiment {
  id: string
  name: string
  hypothesis: string
  status: 'pending' | 'running' | 'completed'
  initialCapital: number
  durationDays: number
  createdAt: string
}

// Mock data for development
const mockAgents: Agent[] = [
  {
    id: '1',
    name: 'SPY Put Seller',
    description: 'Sells cash-secured puts on SPY at 0.16 delta',
    hypothesis: 'Sell 0.16 delta puts on SPY weekly',
    strategy: 'cash-secured-puts',
    status: 'active',
    initialCapital: 100000,
    currentCapital: 112500,
    totalReturn: 12.5,
    sharpeRatio: 1.8,
    maxDrawdown: -5.2,
    winRate: 72,
    totalTrades: 45,
    dailyPnL: 245.50,
    paperTrading: true,
    createdAt: '2026-01-15T10:00:00Z',
    config: null,
  },
  {
    id: '2',
    name: 'Iron Condor Bot',
    description: 'Iron condors on QQQ at 1 standard deviation',
    hypothesis: 'Iron condors on QQQ at 1 SD',
    strategy: 'iron-condors',
    status: 'active',
    initialCapital: 50000,
    currentCapital: 54150,
    totalReturn: 8.3,
    sharpeRatio: 2.1,
    maxDrawdown: -3.8,
    winRate: 68,
    totalTrades: 32,
    dailyPnL: -120.00,
    paperTrading: true,
    createdAt: '2026-01-20T14:30:00Z',
    config: null,
  },
  {
    id: '3',
    name: 'Elliott Wave Trader',
    description: 'Trade wave 3 extensions on tech stocks',
    hypothesis: 'Trade wave 3 extensions on tech stocks',
    strategy: 'elliott-wave',
    status: 'paused',
    initialCapital: 75000,
    currentCapital: 73425,
    totalReturn: -2.1,
    sharpeRatio: 0.4,
    maxDrawdown: -12.5,
    winRate: 45,
    totalTrades: 18,
    dailyPnL: 0,
    paperTrading: true,
    createdAt: '2026-01-22T09:00:00Z',
    config: null,
  },
]

const mockLeaderboard: LeaderboardEntry[] = mockAgents.map((agent, index) => ({
  rank: index + 1,
  agent,
}))

// API functions
async function fetchWithFallback<T>(url: string, fallback: T): Promise<T> {
  try {
    const response = await fetch(`${API_URL}${url}`)
    if (!response.ok) throw new Error('API error')
    return response.json()
  } catch {
    console.log('Using mock data for', url)
    return fallback
  }
}

// React Query hooks
export function useLeaderboard() {
  return useQuery({
    queryKey: ['leaderboard'],
    queryFn: () => fetchWithFallback('/api/leaderboard', mockLeaderboard),
    refetchInterval: 5000,
  })
}

export function useAgents() {
  return useQuery({
    queryKey: ['agents'],
    queryFn: () => fetchWithFallback('/api/agents', mockAgents),
  })
}

export function useAgent(id: string) {
  return useQuery({
    queryKey: ['agent', id],
    queryFn: () => fetchWithFallback(`/api/agents/${id}`, mockAgents.find(a => a.id === id) || mockAgents[0]),
    enabled: !!id,
  })
}

export function useTrades(agentId?: string) {
  return useQuery({
    queryKey: ['trades', agentId],
    queryFn: () => fetchWithFallback<Trade[]>(
      agentId ? `/api/trades?agent_id=${agentId}` : '/api/trades',
      []
    ),
  })
}

export function usePositions(agentId: string) {
  return useQuery({
    queryKey: ['positions', agentId],
    queryFn: () => fetchWithFallback<Position[]>(`/api/agents/${agentId}/positions`, []),
    enabled: !!agentId,
  })
}

export function useEquityCurve(agentId: string) {
  return useQuery({
    queryKey: ['equity', agentId],
    queryFn: () => fetchWithFallback<EquityPoint[]>(`/api/agents/${agentId}/equity`, [
      { timestamp: '2026-01-15', value: 100000 },
      { timestamp: '2026-01-22', value: 102500 },
      { timestamp: '2026-01-29', value: 105000 },
      { timestamp: '2026-02-04', value: 112500 },
    ]),
    enabled: !!agentId,
  })
}

export function useExperiments() {
  return useQuery({
    queryKey: ['experiments'],
    queryFn: () => fetchWithFallback<Experiment[]>('/api/experiments', []),
  })
}

export function useCreateAgent() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: async (data: Partial<Agent>) => {
      const response = await fetch(`${API_URL}/api/agents`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(data),
      })
      return response.json()
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['agents'] })
    },
  })
}

export function useCreateExperiment() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: async (data: Record<string, unknown>) => {
      const response = await fetch(`${API_URL}/api/experiments`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(data),
      })
      return response.json()
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['experiments'] })
    },
  })
}

// =====================================================
// Tournament Types
// =====================================================

export interface Tournament {
  id: string
  name: string
  hypothesis: string
  status: 'pending' | 'running' | 'paused' | 'completed' | 'failed'
  config: TournamentConfig
  currentGenerationNum: number
  maxGenerations: number
  createdAt: string
  updatedAt: string
  completedAt: string | null
  generations?: Generation[]
}

export interface TournamentConfig {
  hypothesis: string
  symbols: string[]
  agentCount: number
  survivalRate: number
  generationDurationHours: number
  initialCapitalPerAgent: number
  maxGenerations: number
  assetType?: string
  startDate?: string
  endDate?: string
}

export interface Generation {
  id: string
  generationNum: number
  status: 'pending' | 'spawning' | 'trading' | 'evaluating' | 'culled' | 'complete'
  startTime: string | null
  endTime: string | null
  durationHours: number
  agentCount: number
  survivors: number
  bestReturnPct: number | null
  avgReturnPct: number | null
  knowledgeSummary: Record<string, unknown> | null
}

export interface KnowledgeEntry {
  id: string
  category: string
  insight: string
  confidence: number
  validatedCount: number
  invalidatedCount: number
}

export interface TournamentLeaderboardEntry {
  rank: number
  agentId: string
  agentName: string
  generationNum: number
  totalReturnPct: number
  sharpeRatio: number | null
  maxDrawdownPct: number | null
  winRate: number | null
  status: 'survived' | 'culled' | 'active'
}

// =====================================================
// Tournament Mock Data
// =====================================================

const mockGenerationsRunning: Generation[] = [
  {
    id: 'gen-1a',
    generationNum: 1,
    status: 'complete',
    startTime: '2026-02-01T08:00:00Z',
    endTime: '2026-02-02T08:00:00Z',
    durationHours: 24,
    agentCount: 20,
    survivors: 10,
    bestReturnPct: 8.4,
    avgReturnPct: 2.1,
    knowledgeSummary: { patterns: 3, antiPatterns: 1 },
  },
  {
    id: 'gen-2a',
    generationNum: 2,
    status: 'complete',
    startTime: '2026-02-02T08:15:00Z',
    endTime: '2026-02-03T08:15:00Z',
    durationHours: 24,
    agentCount: 20,
    survivors: 10,
    bestReturnPct: 11.2,
    avgReturnPct: 4.3,
    knowledgeSummary: { patterns: 5, antiPatterns: 2 },
  },
  {
    id: 'gen-3a',
    generationNum: 3,
    status: 'complete',
    startTime: '2026-02-03T08:30:00Z',
    endTime: '2026-02-04T08:30:00Z',
    durationHours: 24,
    agentCount: 20,
    survivors: 10,
    bestReturnPct: 14.7,
    avgReturnPct: 5.8,
    knowledgeSummary: { patterns: 7, antiPatterns: 3 },
  },
  {
    id: 'gen-4a',
    generationNum: 4,
    status: 'complete',
    startTime: '2026-02-04T09:00:00Z',
    endTime: '2026-02-05T09:00:00Z',
    durationHours: 24,
    agentCount: 20,
    survivors: 10,
    bestReturnPct: 12.1,
    avgReturnPct: 6.2,
    knowledgeSummary: { patterns: 9, antiPatterns: 4 },
  },
  {
    id: 'gen-5a',
    generationNum: 5,
    status: 'trading',
    startTime: '2026-02-05T09:15:00Z',
    endTime: null,
    durationHours: 24,
    agentCount: 20,
    survivors: 0,
    bestReturnPct: 6.3,
    avgReturnPct: 1.9,
    knowledgeSummary: null,
  },
]

const mockGenerationsCompleted: Generation[] = [
  {
    id: 'gen-1b',
    generationNum: 1,
    status: 'complete',
    startTime: '2026-01-15T10:00:00Z',
    endTime: '2026-01-15T16:00:00Z',
    durationHours: 6,
    agentCount: 15,
    survivors: 8,
    bestReturnPct: 5.2,
    avgReturnPct: 1.1,
    knowledgeSummary: { patterns: 2, antiPatterns: 1 },
  },
  {
    id: 'gen-2b',
    generationNum: 2,
    status: 'complete',
    startTime: '2026-01-15T16:30:00Z',
    endTime: '2026-01-15T22:30:00Z',
    durationHours: 6,
    agentCount: 15,
    survivors: 8,
    bestReturnPct: 7.8,
    avgReturnPct: 2.9,
    knowledgeSummary: { patterns: 4, antiPatterns: 2 },
  },
  {
    id: 'gen-3b',
    generationNum: 3,
    status: 'complete',
    startTime: '2026-01-16T06:00:00Z',
    endTime: '2026-01-16T12:00:00Z',
    durationHours: 6,
    agentCount: 15,
    survivors: 8,
    bestReturnPct: 9.1,
    avgReturnPct: 4.2,
    knowledgeSummary: { patterns: 6, antiPatterns: 3 },
  },
  {
    id: 'gen-4b',
    generationNum: 4,
    status: 'complete',
    startTime: '2026-01-16T12:30:00Z',
    endTime: '2026-01-16T18:30:00Z',
    durationHours: 6,
    agentCount: 15,
    survivors: 8,
    bestReturnPct: 11.5,
    avgReturnPct: 5.7,
    knowledgeSummary: { patterns: 8, antiPatterns: 3 },
  },
  {
    id: 'gen-5b',
    generationNum: 5,
    status: 'complete',
    startTime: '2026-01-16T19:00:00Z',
    endTime: '2026-01-17T01:00:00Z',
    durationHours: 6,
    agentCount: 15,
    survivors: 8,
    bestReturnPct: 13.9,
    avgReturnPct: 7.1,
    knowledgeSummary: { patterns: 10, antiPatterns: 4 },
  },
]

const mockTournaments: Tournament[] = [
  {
    id: 'tourn-1',
    name: 'BTC Momentum Divergence',
    hypothesis: 'Bitcoin price divergences between spot and perpetual futures create exploitable momentum signals. Agents should learn to detect funding rate spikes combined with open interest changes to predict short-term directional moves of 2-5% within 24 hours.',
    status: 'running',
    config: {
      hypothesis: 'Bitcoin price divergences between spot and perpetual futures create exploitable momentum signals.',
      symbols: ['BTC', 'ETH'],
      agentCount: 20,
      survivalRate: 0.5,
      generationDurationHours: 24,
      initialCapitalPerAgent: 100000,
      maxGenerations: 10,
    },
    currentGenerationNum: 5,
    maxGenerations: 10,
    createdAt: '2026-02-01T08:00:00Z',
    updatedAt: '2026-02-05T09:15:00Z',
    completedAt: null,
    generations: mockGenerationsRunning,
  },
  {
    id: 'tourn-2',
    name: 'MSTR-BTC Correlation Alpha',
    hypothesis: 'MicroStrategy (MSTR) stock price consistently lags Bitcoin spot moves by 15-45 minutes during high volatility. Agents can exploit this delay by using BTC as a leading indicator to trade MSTR options for leveraged directional bets.',
    status: 'completed',
    config: {
      hypothesis: 'MicroStrategy stock price lags Bitcoin spot moves by 15-45 minutes during high volatility.',
      symbols: ['MSTR', 'BTC', 'IBIT'],
      agentCount: 15,
      survivalRate: 0.5,
      generationDurationHours: 6,
      initialCapitalPerAgent: 50000,
      maxGenerations: 5,
    },
    currentGenerationNum: 5,
    maxGenerations: 5,
    createdAt: '2026-01-15T10:00:00Z',
    updatedAt: '2026-01-17T01:00:00Z',
    completedAt: '2026-01-17T01:00:00Z',
    generations: mockGenerationsCompleted,
  },
]

const mockTournamentLeaderboard: Record<string, TournamentLeaderboardEntry[]> = {
  'tourn-1': [
    { rank: 1, agentId: 'a1', agentName: 'Momentum Hunter v4.2', generationNum: 5, totalReturnPct: 18.7, sharpeRatio: 2.4, maxDrawdownPct: -4.2, winRate: 71, status: 'active' },
    { rank: 2, agentId: 'a2', agentName: 'Funding Arb Alpha', generationNum: 5, totalReturnPct: 15.3, sharpeRatio: 2.1, maxDrawdownPct: -5.8, winRate: 68, status: 'active' },
    { rank: 3, agentId: 'a3', agentName: 'OI Divergence Bot', generationNum: 5, totalReturnPct: 13.9, sharpeRatio: 1.9, maxDrawdownPct: -6.1, winRate: 64, status: 'active' },
    { rank: 4, agentId: 'a4', agentName: 'Perp Basis Trader', generationNum: 5, totalReturnPct: 12.1, sharpeRatio: 1.7, maxDrawdownPct: -7.3, winRate: 62, status: 'active' },
    { rank: 5, agentId: 'a5', agentName: 'Volume Profile Scanner', generationNum: 5, totalReturnPct: 11.4, sharpeRatio: 1.6, maxDrawdownPct: -5.5, winRate: 60, status: 'active' },
    { rank: 6, agentId: 'a6', agentName: 'VWAP Reversion Agent', generationNum: 5, totalReturnPct: 9.8, sharpeRatio: 1.4, maxDrawdownPct: -8.2, winRate: 58, status: 'active' },
    { rank: 7, agentId: 'a7', agentName: 'RSI Momentum v2', generationNum: 5, totalReturnPct: 8.5, sharpeRatio: 1.3, maxDrawdownPct: -6.9, winRate: 56, status: 'active' },
    { rank: 8, agentId: 'a8', agentName: 'Bollinger Breakout', generationNum: 5, totalReturnPct: 7.2, sharpeRatio: 1.1, maxDrawdownPct: -9.4, winRate: 54, status: 'active' },
    { rank: 9, agentId: 'a9', agentName: 'EMA Crossover Bot', generationNum: 5, totalReturnPct: 5.1, sharpeRatio: 0.9, maxDrawdownPct: -10.1, winRate: 51, status: 'active' },
    { rank: 10, agentId: 'a10', agentName: 'Mean Reversion Simple', generationNum: 5, totalReturnPct: 3.8, sharpeRatio: 0.7, maxDrawdownPct: -11.3, winRate: 49, status: 'active' },
    { rank: 11, agentId: 'a11', agentName: 'Stochastic Oscillator', generationNum: 4, totalReturnPct: 2.4, sharpeRatio: 0.5, maxDrawdownPct: -13.7, winRate: 46, status: 'culled' },
    { rank: 12, agentId: 'a12', agentName: 'MACD Follower', generationNum: 4, totalReturnPct: 1.1, sharpeRatio: 0.3, maxDrawdownPct: -15.2, winRate: 44, status: 'culled' },
    { rank: 13, agentId: 'a13', agentName: 'Random Walk Baseline', generationNum: 3, totalReturnPct: -1.5, sharpeRatio: -0.2, maxDrawdownPct: -18.4, winRate: 41, status: 'culled' },
    { rank: 14, agentId: 'a14', agentName: 'Buy & Hold BTC', generationNum: 2, totalReturnPct: -3.2, sharpeRatio: -0.5, maxDrawdownPct: -22.1, winRate: 38, status: 'culled' },
  ],
  'tourn-2': [
    { rank: 1, agentId: 'b1', agentName: 'Lag Exploiter Pro', generationNum: 5, totalReturnPct: 22.4, sharpeRatio: 2.8, maxDrawdownPct: -3.1, winRate: 74, status: 'survived' },
    { rank: 2, agentId: 'b2', agentName: 'MSTR Options Sniper', generationNum: 5, totalReturnPct: 19.1, sharpeRatio: 2.5, maxDrawdownPct: -4.5, winRate: 71, status: 'survived' },
    { rank: 3, agentId: 'b3', agentName: 'Correlation Alpha v3', generationNum: 5, totalReturnPct: 16.8, sharpeRatio: 2.2, maxDrawdownPct: -5.2, winRate: 68, status: 'survived' },
    { rank: 4, agentId: 'b4', agentName: 'BTC Lead Signal', generationNum: 5, totalReturnPct: 14.2, sharpeRatio: 1.9, maxDrawdownPct: -6.8, winRate: 65, status: 'survived' },
    { rank: 5, agentId: 'b5', agentName: 'Volatility Regime Bot', generationNum: 5, totalReturnPct: 12.5, sharpeRatio: 1.7, maxDrawdownPct: -7.1, winRate: 63, status: 'survived' },
    { rank: 6, agentId: 'b6', agentName: 'IBIT Pair Trader', generationNum: 5, totalReturnPct: 10.3, sharpeRatio: 1.5, maxDrawdownPct: -8.4, winRate: 60, status: 'survived' },
    { rank: 7, agentId: 'b7', agentName: 'Time Decay Harvester', generationNum: 4, totalReturnPct: 4.8, sharpeRatio: 0.8, maxDrawdownPct: -12.6, winRate: 52, status: 'culled' },
    { rank: 8, agentId: 'b8', agentName: 'Naive Momentum', generationNum: 3, totalReturnPct: -2.1, sharpeRatio: -0.3, maxDrawdownPct: -19.5, winRate: 42, status: 'culled' },
  ],
}

const mockTournamentKnowledge: Record<string, KnowledgeEntry[]> = {
  'tourn-1': [
    { id: 'k1', category: 'Strategy', insight: 'Funding rate spikes above 0.03% combined with rising open interest predict 3-5% upward moves within 6 hours with 72% accuracy.', confidence: 87, validatedCount: 14, invalidatedCount: 2 },
    { id: 'k2', category: 'Risk', insight: 'Positions should be reduced by 50% when BTC volatility exceeds 2x the 30-day average, as drawdowns increase 3x during these periods.', confidence: 82, validatedCount: 11, invalidatedCount: 3 },
    { id: 'k3', category: 'Timing', insight: 'The 4-hour window after US market close (4-8pm ET) shows highest momentum signal reliability, likely due to reduced spot market arbitrage.', confidence: 78, validatedCount: 9, invalidatedCount: 3 },
    { id: 'k4', category: 'Strategy', insight: 'Combining funding rate with liquidation heatmaps improves entry timing. Wait for liquidation cascade before entering counter-trend positions.', confidence: 74, validatedCount: 8, invalidatedCount: 3 },
    { id: 'k5', category: 'Anti-pattern', insight: 'Trading during exchange maintenance windows or after large stablecoin depegs produces consistently negative returns. These periods should be excluded.', confidence: 91, validatedCount: 18, invalidatedCount: 2 },
    { id: 'k6', category: 'Risk', insight: 'Maximum position size should not exceed 15% of portfolio per trade. Agents that exceeded this threshold had 2.3x higher max drawdown.', confidence: 85, validatedCount: 12, invalidatedCount: 2 },
    { id: 'k7', category: 'Timing', insight: 'Weekend trading (Saturday 6am - Sunday 6pm UTC) has lower signal quality. Reducing position sizes by 30% during weekends improves risk-adjusted returns.', confidence: 69, validatedCount: 7, invalidatedCount: 4 },
    { id: 'k8', category: 'Strategy', insight: 'ETH/BTC ratio acts as a secondary confirmation signal. When ETH outperforms BTC while BTC funding rates spike, momentum signals are 15% more reliable.', confidence: 65, validatedCount: 6, invalidatedCount: 4 },
  ],
  'tourn-2': [
    { id: 'k9', category: 'Strategy', insight: 'MSTR stock consistently lags BTC spot by 18-32 minutes during moves exceeding 3%. This window is optimal for directional options plays.', confidence: 92, validatedCount: 22, invalidatedCount: 2 },
    { id: 'k10', category: 'Risk', insight: 'MSTR options IV crush after earnings makes post-earnings periods unsuitable. Wait 3 trading days after earnings for signal normalization.', confidence: 88, validatedCount: 15, invalidatedCount: 2 },
    { id: 'k11', category: 'Timing', insight: 'The lag window is shortest (15 min) during US market open and longest (45 min) during pre-market. Adjust entry timing based on session.', confidence: 84, validatedCount: 13, invalidatedCount: 3 },
    { id: 'k12', category: 'Anti-pattern', insight: 'Shorting MSTR when BTC drops works poorly because Saylor buying announcements create asymmetric upside risk. Long-only strategies outperform.', confidence: 79, validatedCount: 10, invalidatedCount: 3 },
    { id: 'k13', category: 'Strategy', insight: 'Using IBIT as a hedge against MSTR positions reduces portfolio drawdown by 40% while sacrificing only 8% of upside returns.', confidence: 76, validatedCount: 9, invalidatedCount: 3 },
    { id: 'k14', category: 'Risk', insight: 'Daily options expiration (0DTE) on MSTR provide highest returns but require strict stop-losses at 60% of premium paid to manage tail risk.', confidence: 71, validatedCount: 8, invalidatedCount: 4 },
  ],
}

// =====================================================
// Tournament Hooks
// =====================================================

export function useTournaments() {
  return useQuery({
    queryKey: ['tournaments'],
    queryFn: () => fetchWithFallback<Tournament[]>('/api/tournaments', mockTournaments),
    refetchInterval: 10000,
  })
}

export function useTournament(id: string) {
  return useQuery({
    queryKey: ['tournament', id],
    queryFn: () => fetchWithFallback<Tournament>(
      `/api/tournaments/${id}`,
      mockTournaments.find(t => t.id === id) || mockTournaments[0]
    ),
    enabled: !!id,
    refetchInterval: 5000,
  })
}

export function useTournamentLeaderboard(id: string) {
  return useQuery({
    queryKey: ['tournament-leaderboard', id],
    queryFn: () => fetchWithFallback<TournamentLeaderboardEntry[]>(
      `/api/tournaments/${id}/leaderboard`,
      mockTournamentLeaderboard[id] || []
    ),
    enabled: !!id,
    refetchInterval: 5000,
  })
}

export function useTournamentKnowledge(id: string) {
  return useQuery({
    queryKey: ['tournament-knowledge', id],
    queryFn: () => fetchWithFallback<KnowledgeEntry[]>(
      `/api/tournaments/${id}/knowledge`,
      mockTournamentKnowledge[id] || []
    ),
    enabled: !!id,
  })
}

export function useCreateTournament() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: async (data: { name: string; hypothesis: string; config: Partial<TournamentConfig> }) => {
      // Flatten config to match backend TournamentCreate schema (snake_case)
      const payload = {
        name: data.name,
        hypothesis: data.hypothesis,
        symbols: data.config.symbols,
        agent_count: data.config.agentCount,
        generation_duration_hours: data.config.generationDurationHours,
        max_generations: data.config.maxGenerations,
        initial_capital_per_agent: data.config.initialCapitalPerAgent,
        survival_rate: data.config.survivalRate,
      }
      const response = await fetch(`${API_URL}/api/tournaments`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
      })
      if (!response.ok) throw new Error('Failed to create tournament')
      return response.json() as Promise<Tournament>
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['tournaments'] })
    },
  })
}

export function useStartTournament() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: async (id: string) => {
      const response = await fetch(`${API_URL}/api/tournaments/${id}/start`, {
        method: 'POST',
      })
      if (!response.ok) throw new Error('Failed to start tournament')
      return response.json() as Promise<Tournament>
    },
    onSuccess: (_data, id) => {
      queryClient.invalidateQueries({ queryKey: ['tournament', id] })
      queryClient.invalidateQueries({ queryKey: ['tournaments'] })
    },
  })
}

export function usePauseTournament() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: async (id: string) => {
      const response = await fetch(`${API_URL}/api/tournaments/${id}/pause`, {
        method: 'POST',
      })
      if (!response.ok) throw new Error('Failed to pause tournament')
      return response.json() as Promise<Tournament>
    },
    onSuccess: (_data, id) => {
      queryClient.invalidateQueries({ queryKey: ['tournament', id] })
      queryClient.invalidateQueries({ queryKey: ['tournaments'] })
    },
  })
}

export function useAdvanceTournament() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: async (id: string) => {
      const response = await fetch(`${API_URL}/api/tournaments/${id}/advance`, {
        method: 'POST',
      })
      if (!response.ok) throw new Error('Failed to advance tournament')
      return response.json() as Promise<Tournament>
    },
    onSuccess: (_data, id) => {
      queryClient.invalidateQueries({ queryKey: ['tournament', id] })
      queryClient.invalidateQueries({ queryKey: ['tournaments'] })
      queryClient.invalidateQueries({ queryKey: ['tournament-leaderboard', id] })
    },
  })
}

// =====================================================
// Playback Types & Hooks
// =====================================================

export interface PlaybackMetadata {
  total_bars: number
  symbols: string[]
  agents: Array<{ id: string; name: string; strategy_type: string; is_options: boolean }>
  start_time: string | null
  end_time: string | null
}

export interface PlaybackBarData {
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
}

export interface PlaybackBarsData {
  bars: PlaybackBarData[]
  total_bars: number
}

export function usePlaybackMetadata(tournamentId: string, genNum: number) {
  return useQuery({
    queryKey: ['playback-metadata', tournamentId, genNum],
    queryFn: () =>
      fetchWithFallback<PlaybackMetadata>(
        `/api/tournaments/${tournamentId}/playback/metadata?gen=${genNum}`,
        { total_bars: 0, symbols: [], agents: [], start_time: null, end_time: null }
      ),
    enabled: !!tournamentId,
    staleTime: Infinity,
  })
}

export function usePlaybackBars(
  tournamentId: string,
  genNum: number,
  from: number,
  to: number,
  enabled: boolean = true
) {
  return useQuery({
    queryKey: ['playback-bars', tournamentId, genNum, from, to],
    queryFn: () =>
      fetchWithFallback<PlaybackBarsData>(
        `/api/tournaments/${tournamentId}/playback/bars?gen=${genNum}&from=${from}&to=${to}`,
        { bars: [], total_bars: 0 }
      ),
    enabled: enabled && !!tournamentId,
    staleTime: Infinity,
  })
}

export function useValidateDates() {
  return useMutation({
    mutationFn: async (data: {
      symbols: string[]
      start_date: string
      end_date: string
      timeframe: string
    }) => {
      const response = await fetch(`${API_URL}/api/tournaments/validate-dates`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(data),
      })
      return response.json() as Promise<{ valid: boolean; available_bars: number; error?: string }>
    },
  })
}

export function useResumeTournament() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: async (id: string) => {
      const response = await fetch(`${API_URL}/api/tournaments/${id}/resume`, {
        method: 'POST',
      })
      if (!response.ok) throw new Error('Failed to resume tournament')
      return response.json() as Promise<Tournament>
    },
    onSuccess: (_data, id) => {
      queryClient.invalidateQueries({ queryKey: ['tournament', id] })
      queryClient.invalidateQueries({ queryKey: ['tournaments'] })
    },
  })
}
