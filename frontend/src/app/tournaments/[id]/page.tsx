'use client'

import { useState, useMemo } from 'react'
import { useParams } from 'next/navigation'
import Link from 'next/link'
import { clsx } from 'clsx'
import { format } from 'date-fns'
import {
  useTournament,
  useTournamentLeaderboard,
  useTournamentKnowledge,
  useStartTournament,
  usePauseTournament,
  useResumeTournament,
  useAdvanceTournament,
  type TournamentLeaderboardEntry,
  type KnowledgeEntry,
  type Generation,
} from '@/lib/api'
import { StatusBadge } from '@/components/StatusBadge'
import { GenerationTimeline } from '@/components/GenerationTimeline'

// ===== Helper Functions =====

function formatPercent(value: number | null | undefined): string {
  if (value == null) return '--'
  const prefix = value >= 0 ? '+' : ''
  return `${prefix}${value.toFixed(1)}%`
}

function formatNumber(value: number | null | undefined): string {
  if (value == null) return '--'
  return value.toFixed(2)
}

// ===== Agent Status Badge =====

function AgentStatusBadge({ status }: { status: TournamentLeaderboardEntry['status'] }) {
  const config = {
    survived: { bg: 'bg-emerald-900/50', text: 'text-emerald-400', label: 'Survived' },
    culled: { bg: 'bg-red-900/50', text: 'text-red-400', label: 'Culled' },
    active: { bg: 'bg-blue-900/50', text: 'text-blue-400', label: 'Active' },
  }

  const c = config[status]

  return (
    <span className={clsx('inline-flex items-center rounded-full px-2 py-0.5 text-xs font-medium', c.bg, c.text)}>
      {c.label}
    </span>
  )
}

// ===== Knowledge Category Badge =====

function CategoryBadge({ category }: { category: string }) {
  const colors: Record<string, { bg: string; text: string }> = {
    Strategy: { bg: 'bg-blue-900/50', text: 'text-blue-400' },
    Risk: { bg: 'bg-yellow-900/50', text: 'text-yellow-400' },
    Timing: { bg: 'bg-purple-900/50', text: 'text-purple-400' },
    'Anti-pattern': { bg: 'bg-red-900/50', text: 'text-red-400' },
  }
  const c = colors[category] || { bg: 'bg-gray-700', text: 'text-gray-400' }

  return (
    <span className={clsx('inline-flex items-center rounded-full px-2 py-0.5 text-xs font-medium', c.bg, c.text)}>
      {category}
    </span>
  )
}

// ===== Confidence Bar =====

function ConfidenceBar({ value }: { value: number }) {
  // Normalize: if value is in 0-1 range (from backend), scale to 0-100
  const pct = value <= 1 ? Math.round(value * 100) : Math.round(value)
  return (
    <div className="flex items-center gap-2">
      <div className="h-1.5 flex-1 rounded-full bg-gray-700 overflow-hidden">
        <div
          className={clsx(
            'h-full rounded-full transition-all',
            pct >= 80 ? 'bg-emerald-500' :
            pct >= 60 ? 'bg-yellow-500' :
            pct >= 40 ? 'bg-orange-500' :
            'bg-red-500'
          )}
          style={{ width: `${pct}%` }}
        />
      </div>
      <span className="text-xs text-gray-400 tabular-nums w-8 text-right">{pct}%</span>
    </div>
  )
}

// ===== Performance Chart (SVG) =====

function GenerationPerformanceChart({ generations }: { generations: Generation[] }) {
  const completedGens = generations.filter(
    (g) => g.bestReturnPct != null && g.avgReturnPct != null
  )

  if (completedGens.length < 2) {
    return (
      <div className="rounded-lg bg-gray-800 p-5">
        <h3 className="mb-4 text-sm font-medium text-gray-400 uppercase tracking-wider">
          Generation Performance
        </h3>
        <div className="flex h-48 items-center justify-center text-gray-500 text-sm">
          Need at least 2 completed generations to show chart
        </div>
      </div>
    )
  }

  const bestReturns = completedGens.map((g) => g.bestReturnPct!)
  const avgReturns = completedGens.map((g) => g.avgReturnPct!)

  const allValues = [...bestReturns, ...avgReturns]
  const maxVal = Math.max(...allValues, 0)
  const minVal = Math.min(...allValues, 0)
  const range = maxVal - minVal || 1
  const padding = range * 0.1

  const chartWidth = 500
  const chartHeight = 200
  const marginLeft = 45
  const marginRight = 20
  const marginTop = 10
  const marginBottom = 30
  const plotWidth = chartWidth - marginLeft - marginRight
  const plotHeight = chartHeight - marginTop - marginBottom

  const scaleX = (i: number) => marginLeft + (i / (completedGens.length - 1)) * plotWidth
  const scaleY = (v: number) =>
    marginTop + plotHeight - ((v - (minVal - padding)) / (range + 2 * padding)) * plotHeight

  const zeroY = scaleY(0)

  const bestPath = completedGens
    .map((g, i) => `${i === 0 ? 'M' : 'L'} ${scaleX(i)} ${scaleY(g.bestReturnPct!)}`)
    .join(' ')

  const avgPath = completedGens
    .map((g, i) => `${i === 0 ? 'M' : 'L'} ${scaleX(i)} ${scaleY(g.avgReturnPct!)}`)
    .join(' ')

  // Y-axis ticks
  const yTicks: number[] = []
  const tickStep = range > 20 ? 5 : range > 10 ? 2 : 1
  const tickStart = Math.floor((minVal - padding) / tickStep) * tickStep
  const tickEnd = Math.ceil((maxVal + padding) / tickStep) * tickStep
  for (let t = tickStart; t <= tickEnd; t += tickStep) {
    yTicks.push(t)
  }

  return (
    <div className="rounded-lg bg-gray-800 p-5">
      <h3 className="mb-4 text-sm font-medium text-gray-400 uppercase tracking-wider">
        Generation Performance
      </h3>

      <svg viewBox={`0 0 ${chartWidth} ${chartHeight}`} className="w-full" preserveAspectRatio="xMidYMid meet">
        {/* Grid lines */}
        {yTicks.map((tick) => (
          <g key={tick}>
            <line
              x1={marginLeft}
              y1={scaleY(tick)}
              x2={chartWidth - marginRight}
              y2={scaleY(tick)}
              stroke="rgb(55, 65, 81)"
              strokeWidth="1"
              strokeDasharray={tick === 0 ? '' : '4,4'}
              opacity={tick === 0 ? 0.8 : 0.4}
            />
            <text
              x={marginLeft - 8}
              y={scaleY(tick) + 4}
              textAnchor="end"
              fill="rgb(156, 163, 175)"
              fontSize="10"
            >
              {tick}%
            </text>
          </g>
        ))}

        {/* Zero line */}
        {minVal < 0 && (
          <line
            x1={marginLeft}
            y1={zeroY}
            x2={chartWidth - marginRight}
            y2={zeroY}
            stroke="rgb(107, 114, 128)"
            strokeWidth="1"
          />
        )}

        {/* X-axis labels */}
        {completedGens.map((g, i) => (
          <text
            key={g.id}
            x={scaleX(i)}
            y={chartHeight - 5}
            textAnchor="middle"
            fill="rgb(156, 163, 175)"
            fontSize="10"
          >
            G{g.generationNum}
          </text>
        ))}

        {/* Average returns line */}
        <path d={avgPath} fill="none" stroke="rgb(156, 163, 175)" strokeWidth="2" opacity="0.6" />

        {/* Best returns line */}
        <path d={bestPath} fill="none" stroke="rgb(16, 185, 129)" strokeWidth="2.5" />

        {/* Data points - Best */}
        {completedGens.map((g, i) => (
          <circle
            key={`best-${g.id}`}
            cx={scaleX(i)}
            cy={scaleY(g.bestReturnPct!)}
            r="4"
            fill="rgb(16, 185, 129)"
            stroke="rgb(17, 24, 39)"
            strokeWidth="2"
          />
        ))}

        {/* Data points - Avg */}
        {completedGens.map((g, i) => (
          <circle
            key={`avg-${g.id}`}
            cx={scaleX(i)}
            cy={scaleY(g.avgReturnPct!)}
            r="3"
            fill="rgb(156, 163, 175)"
            stroke="rgb(17, 24, 39)"
            strokeWidth="2"
          />
        ))}
      </svg>

      {/* Legend */}
      <div className="mt-3 flex items-center justify-center gap-6 text-xs text-gray-400">
        <span className="flex items-center gap-1.5">
          <span className="h-2 w-4 rounded-full bg-emerald-500" /> Best Return
        </span>
        <span className="flex items-center gap-1.5">
          <span className="h-2 w-4 rounded-full bg-gray-400 opacity-60" /> Avg Return
        </span>
      </div>
    </div>
  )
}

// ===== Main Page =====

export default function TournamentDetailPage() {
  const params = useParams()
  const id = params.id as string

  const { data: tournament, isLoading: loadingTournament } = useTournament(id)
  const { data: leaderboard, isLoading: loadingLeaderboard } = useTournamentLeaderboard(id)
  const { data: knowledge } = useTournamentKnowledge(id)

  const startTournament = useStartTournament()
  const pauseTournament = usePauseTournament()
  const resumeTournament = useResumeTournament()
  const advanceTournament = useAdvanceTournament()

  const [knowledgeFilter, setKnowledgeFilter] = useState<string>('all')
  const [showKnowledge, setShowKnowledge] = useState(true)

  // Filter knowledge entries
  const filteredKnowledge = useMemo(() => {
    if (!knowledge) return []
    const sorted = [...knowledge].sort((a, b) => b.confidence - a.confidence)
    if (knowledgeFilter === 'all') return sorted
    return sorted.filter((k: KnowledgeEntry) => k.category === knowledgeFilter)
  }, [knowledge, knowledgeFilter])

  // Get unique knowledge categories
  const knowledgeCategories = useMemo(() => {
    if (!knowledge) return []
    return Array.from(new Set(knowledge.map((k: KnowledgeEntry) => k.category)))
  }, [knowledge])

  // Loading state
  if (loadingTournament && !tournament) {
    return (
      <div className="mx-auto max-w-7xl px-4 py-8 sm:px-6 lg:px-8">
        <div className="animate-pulse space-y-6">
          <div className="h-8 w-64 rounded bg-gray-700" />
          <div className="h-4 w-96 rounded bg-gray-700" />
          <div className="h-32 rounded-lg bg-gray-800" />
          <div className="h-64 rounded-lg bg-gray-800" />
        </div>
      </div>
    )
  }

  if (!tournament) {
    return (
      <div className="mx-auto max-w-7xl px-4 py-8 sm:px-6 lg:px-8">
        <div className="rounded-lg bg-gray-800 py-12 text-center">
          <p className="text-lg text-gray-400">Tournament not found</p>
          <Link
            href="/tournaments"
            className="mt-4 inline-block rounded-lg bg-gray-700 px-4 py-2 text-sm text-white hover:bg-gray-600"
          >
            Back to Tournaments
          </Link>
        </div>
      </div>
    )
  }

  const generations = tournament.generations || []
  const isRunning = tournament.status === 'running'
  const isPaused = tournament.status === 'paused'
  const isPending = tournament.status === 'pending'
  const isCompleted = tournament.status === 'completed'

  return (
    <div className="mx-auto max-w-7xl px-4 py-8 sm:px-6 lg:px-8">
      {/* Breadcrumb */}
      <nav className="mb-6 flex items-center gap-2 text-sm text-gray-400">
        <Link href="/tournaments" className="hover:text-white transition-colors">
          Tournaments
        </Link>
        <span>/</span>
        <span className="text-white truncate">{tournament.name}</span>
      </nav>

      {/* Header */}
      <div className="mb-6 flex flex-col gap-4 sm:flex-row sm:items-start sm:justify-between">
        <div className="flex-1 min-w-0">
          <div className="flex items-center gap-3 flex-wrap">
            <h1 className="text-2xl font-bold text-white sm:text-3xl">{tournament.name}</h1>
            <StatusBadge status={tournament.status} size="lg" />
          </div>

          {/* Symbols */}
          <div className="mt-3 flex flex-wrap gap-1.5">
            {tournament.config.symbols.map((symbol) => (
              <span
                key={symbol}
                className="rounded bg-gray-700 px-2 py-0.5 text-xs font-medium text-gray-300"
              >
                {symbol}
              </span>
            ))}
            <span className="text-xs text-gray-500 self-center ml-1">
              {tournament.config.agentCount} agents &middot; {tournament.config.survivalRate * 100}% survival &middot; Created {format(new Date(tournament.createdAt), 'MMM d, yyyy')}
            </span>
          </div>
        </div>

        {/* Control Buttons */}
        <div className="flex items-center gap-2 flex-shrink-0">
          {/* Watch Playback button - available when there are completed generations */}
          {generations.length > 0 && (
            <Link
              href={`/tournaments/${id}/playback?gen=${tournament.currentGenerationNum}`}
              className="rounded-lg border border-purple-600 px-4 py-2 text-sm font-medium text-purple-400 transition-colors hover:bg-purple-900/20"
            >
              Watch Playback
            </Link>
          )}
          {isPending && (
            <button
              onClick={() => startTournament.mutate(id)}
              disabled={startTournament.isPending}
              className="rounded-lg bg-emerald-600 px-4 py-2 text-sm font-medium text-white transition-colors hover:bg-emerald-700 disabled:opacity-50"
            >
              {startTournament.isPending ? 'Starting...' : 'Start'}
            </button>
          )}
          {isRunning && (
            <>
              <button
                onClick={() => pauseTournament.mutate(id)}
                disabled={pauseTournament.isPending}
                className="rounded-lg border border-yellow-600 px-4 py-2 text-sm font-medium text-yellow-400 transition-colors hover:bg-yellow-900/20 disabled:opacity-50"
              >
                {pauseTournament.isPending ? 'Pausing...' : 'Pause'}
              </button>
              <button
                onClick={() => advanceTournament.mutate(id)}
                disabled={advanceTournament.isPending}
                className="rounded-lg bg-blue-600 px-4 py-2 text-sm font-medium text-white transition-colors hover:bg-blue-700 disabled:opacity-50"
              >
                {advanceTournament.isPending ? 'Advancing...' : 'Advance Gen'}
              </button>
            </>
          )}
          {isPaused && (
            <button
              onClick={() => resumeTournament.mutate(id)}
              disabled={resumeTournament.isPending}
              className="rounded-lg bg-emerald-600 px-4 py-2 text-sm font-medium text-white transition-colors hover:bg-emerald-700 disabled:opacity-50"
            >
              {resumeTournament.isPending ? 'Resuming...' : 'Resume'}
            </button>
          )}
        </div>
      </div>

      {/* Hypothesis */}
      <div className="mb-6 rounded-lg bg-gray-800 p-5">
        <h3 className="mb-2 text-sm font-medium text-gray-400 uppercase tracking-wider">Hypothesis</h3>
        <p className="text-sm leading-relaxed text-gray-300">{tournament.hypothesis}</p>
      </div>

      {/* Summary Metrics */}
      <div className="mb-6 grid grid-cols-2 gap-3 sm:grid-cols-4">
        <div className="rounded-lg bg-gray-800 p-4">
          <p className="text-xs text-gray-400">Generation</p>
          <p className="text-xl font-bold text-white">
            {tournament.currentGenerationNum}
            <span className="text-sm font-normal text-gray-500"> / {tournament.maxGenerations}</span>
          </p>
        </div>
        <div className="rounded-lg bg-gray-800 p-4">
          <p className="text-xs text-gray-400">Best Return</p>
          {(() => {
            const best = generations.reduce<number | null>((b, g) => {
              if (g.bestReturnPct == null) return b
              return b == null ? g.bestReturnPct : Math.max(b, g.bestReturnPct)
            }, null)
            return (
              <p className={clsx(
                'text-xl font-bold',
                best != null && best >= 0 ? 'text-profit' : best != null ? 'text-loss' : 'text-gray-400'
              )}>
                {formatPercent(best)}
              </p>
            )
          })()}
        </div>
        <div className="rounded-lg bg-gray-800 p-4">
          <p className="text-xs text-gray-400">Active Agents</p>
          <p className="text-xl font-bold text-white">
            {leaderboard?.filter((e: TournamentLeaderboardEntry) => e.status === 'active').length ?? tournament.config.agentCount}
          </p>
        </div>
        <div className="rounded-lg bg-gray-800 p-4">
          <p className="text-xs text-gray-400">Knowledge Items</p>
          <p className="text-xl font-bold text-white">{knowledge?.length ?? 0}</p>
        </div>
      </div>

      {/* Generation Timeline */}
      <div className="mb-6">
        {/* Show horizontal on desktop, vertical on mobile */}
        <div className="hidden sm:block">
          <GenerationTimeline
            generations={generations}
            currentGenerationNum={tournament.currentGenerationNum}
            maxGenerations={tournament.maxGenerations}
          />
        </div>
        <div className="sm:hidden">
          {/* On mobile, use a simplified view */}
          <GenerationTimeline
            generations={generations}
            currentGenerationNum={tournament.currentGenerationNum}
            maxGenerations={tournament.maxGenerations}
          />
        </div>
      </div>

      {/* Performance Chart */}
      <div className="mb-6">
        <GenerationPerformanceChart generations={generations} />
      </div>

      {/* Leaderboard */}
      <div className="mb-6 rounded-lg bg-gray-800">
        <div className="flex items-center justify-between border-b border-gray-700 p-5">
          <h3 className="text-sm font-medium text-gray-400 uppercase tracking-wider">
            {isRunning ? 'Current Generation Leaderboard' : 'Tournament Leaderboard'}
          </h3>
          {isRunning && (
            <span className="flex items-center gap-1.5 text-xs text-gray-500">
              <span className="h-2 w-2 rounded-full bg-emerald-500 animate-pulse" />
              Live
            </span>
          )}
        </div>

        {loadingLeaderboard && !leaderboard ? (
          <div className="p-5 animate-pulse space-y-3">
            {[...Array(5)].map((_, i) => (
              <div key={i} className="h-10 rounded bg-gray-700" />
            ))}
          </div>
        ) : leaderboard && leaderboard.length > 0 ? (
          <div className="overflow-x-auto">
            <table className="min-w-full divide-y divide-gray-700">
              <thead className="bg-gray-900">
                <tr>
                  <th className="px-4 py-3 text-left text-xs font-medium uppercase tracking-wider text-gray-400">Rank</th>
                  <th className="px-4 py-3 text-left text-xs font-medium uppercase tracking-wider text-gray-400">Agent</th>
                  <th className="px-4 py-3 text-left text-xs font-medium uppercase tracking-wider text-gray-400">Gen</th>
                  <th className="px-4 py-3 text-right text-xs font-medium uppercase tracking-wider text-gray-400">Return</th>
                  <th className="px-4 py-3 text-right text-xs font-medium uppercase tracking-wider text-gray-400">Sharpe</th>
                  <th className="px-4 py-3 text-right text-xs font-medium uppercase tracking-wider text-gray-400">Max DD</th>
                  <th className="px-4 py-3 text-right text-xs font-medium uppercase tracking-wider text-gray-400">Win Rate</th>
                  <th className="px-4 py-3 text-right text-xs font-medium uppercase tracking-wider text-gray-400">Status</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-gray-700">
                {leaderboard.map((entry: TournamentLeaderboardEntry) => (
                  <tr
                    key={entry.agentId}
                    className={clsx(
                      'transition-colors',
                      entry.status === 'culled' && 'opacity-60'
                    )}
                  >
                    <td className="whitespace-nowrap px-4 py-3 text-sm">
                      <span
                        className={clsx(
                          'flex h-6 w-6 items-center justify-center rounded-full text-[10px] font-bold',
                          entry.rank === 1 && 'bg-yellow-500 text-yellow-950',
                          entry.rank === 2 && 'bg-gray-400 text-gray-900',
                          entry.rank === 3 && 'bg-orange-600 text-orange-950',
                          entry.rank > 3 && 'bg-gray-700 text-gray-300'
                        )}
                      >
                        {entry.rank}
                      </span>
                    </td>
                    <td className="whitespace-nowrap px-4 py-3 text-sm font-medium text-white">
                      {entry.agentName}
                    </td>
                    <td className="whitespace-nowrap px-4 py-3 text-sm text-gray-400">
                      {entry.generationNum}
                    </td>
                    <td className={clsx(
                      'whitespace-nowrap px-4 py-3 text-right text-sm font-medium',
                      entry.totalReturnPct >= 0 ? 'text-profit' : 'text-loss'
                    )}>
                      {formatPercent(entry.totalReturnPct)}
                    </td>
                    <td className="whitespace-nowrap px-4 py-3 text-right text-sm text-gray-300">
                      {formatNumber(entry.sharpeRatio)}
                    </td>
                    <td className="whitespace-nowrap px-4 py-3 text-right text-sm text-loss">
                      {formatPercent(entry.maxDrawdownPct)}
                    </td>
                    <td className="whitespace-nowrap px-4 py-3 text-right text-sm text-gray-300">
                      {entry.winRate != null ? `${entry.winRate}%` : '--'}
                    </td>
                    <td className="whitespace-nowrap px-4 py-3 text-right">
                      <AgentStatusBadge status={entry.status} />
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <div className="p-8 text-center text-sm text-gray-500">
            No agent data available yet
          </div>
        )}
      </div>

      {/* Knowledge Panel */}
      <div className="rounded-lg bg-gray-800">
        <button
          onClick={() => setShowKnowledge(!showKnowledge)}
          className="flex w-full items-center justify-between p-5 text-left"
        >
          <div className="flex items-center gap-3">
            <h3 className="text-sm font-medium text-gray-400 uppercase tracking-wider">
              Evolved Knowledge
            </h3>
            {knowledge && (
              <span className="rounded-full bg-gray-700 px-2 py-0.5 text-xs text-gray-400">
                {knowledge.length}
              </span>
            )}
          </div>
          <svg
            className={clsx(
              'h-5 w-5 text-gray-400 transition-transform',
              showKnowledge && 'rotate-180'
            )}
            fill="none"
            stroke="currentColor"
            viewBox="0 0 24 24"
          >
            <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M19 9l-7 7-7-7" />
          </svg>
        </button>

        {showKnowledge && (
          <div className="border-t border-gray-700">
            {/* Category Filter */}
            {knowledgeCategories.length > 0 && (
              <div className="flex items-center gap-1 border-b border-gray-700 px-5 py-3 overflow-x-auto">
                <button
                  onClick={() => setKnowledgeFilter('all')}
                  className={clsx(
                    'whitespace-nowrap rounded-md px-3 py-1 text-xs font-medium transition-colors',
                    knowledgeFilter === 'all'
                      ? 'bg-gray-700 text-white'
                      : 'text-gray-400 hover:text-white'
                  )}
                >
                  All
                </button>
                {knowledgeCategories.map((cat: string) => (
                  <button
                    key={cat}
                    onClick={() => setKnowledgeFilter(cat)}
                    className={clsx(
                      'whitespace-nowrap rounded-md px-3 py-1 text-xs font-medium transition-colors',
                      knowledgeFilter === cat
                        ? 'bg-gray-700 text-white'
                        : 'text-gray-400 hover:text-white'
                    )}
                  >
                    {cat}
                  </button>
                ))}
              </div>
            )}

            {/* Knowledge Entries */}
            {filteredKnowledge.length > 0 ? (
              <div className="divide-y divide-gray-700">
                {filteredKnowledge.map((entry: KnowledgeEntry) => (
                  <div key={entry.id} className="p-5">
                    <div className="flex items-start justify-between gap-3 mb-2">
                      <CategoryBadge category={entry.category} />
                      <div className="flex items-center gap-3 text-xs text-gray-500 flex-shrink-0">
                        <span className="text-emerald-400">{entry.validatedCount} validated</span>
                        <span className="text-red-400">{entry.invalidatedCount} invalidated</span>
                      </div>
                    </div>
                    <p className="text-sm text-gray-300 leading-relaxed">{entry.insight}</p>
                    <div className="mt-3 max-w-xs">
                      <p className="text-[10px] text-gray-500 mb-1">Confidence</p>
                      <ConfidenceBar value={entry.confidence} />
                    </div>
                  </div>
                ))}
              </div>
            ) : (
              <div className="p-8 text-center text-sm text-gray-500">
                {knowledge && knowledge.length > 0
                  ? 'No knowledge entries match this filter'
                  : 'No knowledge has been evolved yet'}
              </div>
            )}
          </div>
        )}
      </div>
    </div>
  )
}
