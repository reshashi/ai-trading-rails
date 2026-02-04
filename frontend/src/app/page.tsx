'use client'

import { useState, useMemo } from 'react'
import Link from 'next/link'
import { clsx } from 'clsx'
import { useLeaderboard, type LeaderboardEntry, type Agent } from '@/lib/api'
import { useTradingStore, type SortField } from '@/lib/store'
import { MetricCard } from '@/components/MetricCard'
import { StatusBadge } from '@/components/StatusBadge'
import { AgentCard } from '@/components/AgentCard'

// ===== Helper Functions =====

function formatPnL(value: number): string {
  const prefix = value >= 0 ? '+' : ''
  return `${prefix}$${Math.abs(value).toLocaleString('en-US', {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  })}`
}

function formatPercent(value: number): string {
  const prefix = value >= 0 ? '+' : ''
  return `${prefix}${value.toFixed(1)}%`
}

// ===== Search Input Component =====

function SearchInput({
  value,
  onChange,
  placeholder = 'Search agents...',
}: {
  value: string
  onChange: (value: string) => void
  placeholder?: string
}) {
  return (
    <div className="relative">
      <svg
        className="absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-gray-400"
        fill="none"
        stroke="currentColor"
        viewBox="0 0 24 24"
      >
        <path
          strokeLinecap="round"
          strokeLinejoin="round"
          strokeWidth={2}
          d="M21 21l-6-6m2-5a7 7 0 11-14 0 7 7 0 0114 0z"
        />
      </svg>
      <input
        type="text"
        value={value}
        onChange={(e) => onChange(e.target.value)}
        placeholder={placeholder}
        className="w-full rounded-lg border border-gray-700 bg-gray-800 py-2 pl-10 pr-4 text-sm text-white placeholder-gray-500 focus:border-emerald-500 focus:outline-none focus:ring-1 focus:ring-emerald-500"
      />
    </div>
  )
}

// ===== Sortable Table Header =====

function SortableHeader({
  label,
  field,
  currentField,
  direction,
  onClick,
}: {
  label: string
  field: SortField
  currentField: SortField
  direction: 'asc' | 'desc'
  onClick: (field: SortField) => void
}) {
  const isActive = currentField === field

  return (
    <th
      className="cursor-pointer select-none px-6 py-3 text-left text-xs font-medium uppercase tracking-wider text-gray-400 hover:text-white"
      onClick={() => onClick(field)}
    >
      <span className="flex items-center gap-1">
        {label}
        {isActive && (
          <svg
            className={clsx('h-4 w-4 transition-transform', direction === 'asc' && 'rotate-180')}
            fill="currentColor"
            viewBox="0 0 20 20"
          >
            <path
              fillRule="evenodd"
              d="M5.293 7.293a1 1 0 011.414 0L10 10.586l3.293-3.293a1 1 0 111.414 1.414l-4 4a1 1 0 01-1.414 0l-4-4a1 1 0 010-1.414z"
              clipRule="evenodd"
            />
          </svg>
        )}
      </span>
    </th>
  )
}

// ===== Main Page Component =====

export default function LeaderboardPage() {
  const { data: leaderboard, isLoading, error } = useLeaderboard()
  const { leaderboardView, setLeaderboardView, sortField, sortDirection, setSortField, toggleSortDirection } =
    useTradingStore()

  const [searchQuery, setSearchQuery] = useState('')

  // Filter and sort leaderboard
  const filteredLeaderboard = useMemo(() => {
    if (!leaderboard) return []

    let filtered = leaderboard

    // Apply search filter
    if (searchQuery) {
      const query = searchQuery.toLowerCase()
      filtered = filtered.filter(
        (entry) =>
          entry.agent.name.toLowerCase().includes(query) ||
          entry.agent.hypothesis.toLowerCase().includes(query) ||
          entry.agent.strategy.toLowerCase().includes(query)
      )
    }

    // Apply sorting
    return [...filtered].sort((a, b) => {
      const aAgent = a.agent
      const bAgent = b.agent
      let comparison = 0

      switch (sortField) {
        case 'totalReturn':
          comparison = aAgent.totalReturn - bAgent.totalReturn
          break
        case 'sharpeRatio':
          comparison = aAgent.sharpeRatio - bAgent.sharpeRatio
          break
        case 'maxDrawdown':
          comparison = bAgent.maxDrawdown - aAgent.maxDrawdown // Less negative is better
          break
        case 'winRate':
          comparison = aAgent.winRate - bAgent.winRate
          break
        case 'dailyPnL':
          comparison = aAgent.dailyPnL - bAgent.dailyPnL
          break
        case 'name':
          comparison = aAgent.name.localeCompare(bAgent.name)
          break
        default:
          comparison = 0
      }

      return sortDirection === 'asc' ? comparison : -comparison
    })
  }, [leaderboard, searchQuery, sortField, sortDirection])

  // Handle sort click
  const handleSortClick = (field: SortField) => {
    if (field === sortField) {
      toggleSortDirection()
    } else {
      setSortField(field)
    }
  }

  // Calculate summary stats
  const summaryStats = useMemo(() => {
    if (!leaderboard || leaderboard.length === 0) {
      return { active: 0, totalPnL: 0, bestReturn: 0, avgWinRate: 0 }
    }

    const agents = leaderboard.map((e) => e.agent)
    const activeAgents = agents.filter((a) => a.status === 'active')

    return {
      active: activeAgents.length,
      totalPnL: agents.reduce((sum, a) => sum + a.dailyPnL, 0),
      bestReturn: Math.max(...agents.map((a) => a.totalReturn)),
      avgWinRate: agents.reduce((sum, a) => sum + a.winRate, 0) / agents.length,
    }
  }, [leaderboard])

  if (error) {
    return (
      <div className="mx-auto max-w-7xl px-4 py-8">
        <div className="rounded-lg bg-red-900/20 p-4 text-red-400">
          Error loading leaderboard: {error.message}
        </div>
      </div>
    )
  }

  return (
    <div className="mx-auto max-w-7xl px-4 py-8 sm:px-6 lg:px-8">
      {/* Header */}
      <div className="mb-8">
        <h1 className="text-3xl font-bold text-white">Agent Leaderboard</h1>
        <p className="mt-2 text-gray-400">
          Real-time performance metrics for all trading agents
        </p>
      </div>

      {/* Summary Cards */}
      <div className="mb-8 grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <MetricCard
          label="Active Agents"
          value={summaryStats.active}
          format="number"
          variant="neutral"
        />
        <MetricCard
          label="Total P&L Today"
          value={summaryStats.totalPnL}
          format="currency"
        />
        <MetricCard
          label="Best Performer"
          value={summaryStats.bestReturn}
          format="percent"
        />
        <MetricCard
          label="Avg Win Rate"
          value={`${summaryStats.avgWinRate.toFixed(0)}%`}
          variant="neutral"
        />
      </div>

      {/* Filters and Controls */}
      <div className="mb-6 flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
        <div className="w-full sm:w-64">
          <SearchInput
            value={searchQuery}
            onChange={setSearchQuery}
            placeholder="Search agents..."
          />
        </div>

        <div className="flex items-center gap-4">
          {/* View Toggle */}
          <div className="flex rounded-lg bg-gray-800 p-1">
            <button
              onClick={() => setLeaderboardView('table')}
              className={clsx(
                'rounded-md px-3 py-1.5 text-sm font-medium transition-colors',
                leaderboardView === 'table'
                  ? 'bg-gray-700 text-white'
                  : 'text-gray-400 hover:text-white'
              )}
            >
              Table
            </button>
            <button
              onClick={() => setLeaderboardView('cards')}
              className={clsx(
                'rounded-md px-3 py-1.5 text-sm font-medium transition-colors',
                leaderboardView === 'cards'
                  ? 'bg-gray-700 text-white'
                  : 'text-gray-400 hover:text-white'
              )}
            >
              Cards
            </button>
          </div>

          {/* Refresh indicator */}
          <div className="text-xs text-gray-500">
            {isLoading ? (
              <span className="flex items-center gap-1">
                <svg className="h-3 w-3 animate-spin" fill="none" viewBox="0 0 24 24">
                  <circle
                    className="opacity-25"
                    cx="12"
                    cy="12"
                    r="10"
                    stroke="currentColor"
                    strokeWidth="4"
                  />
                  <path
                    className="opacity-75"
                    fill="currentColor"
                    d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4zm2 5.291A7.962 7.962 0 014 12H0c0 3.042 1.135 5.824 3 7.938l3-2.647z"
                  />
                </svg>
                Updating...
              </span>
            ) : (
              'Live'
            )}
          </div>
        </div>
      </div>

      {/* Results Count */}
      <div className="mb-4 text-sm text-gray-400">
        Showing {filteredLeaderboard.length} of {leaderboard?.length || 0} agents
        {searchQuery && ` matching "${searchQuery}"`}
      </div>

      {/* Loading State */}
      {isLoading && !leaderboard && (
        <div className="animate-pulse">
          <div className="overflow-hidden rounded-lg bg-gray-800">
            <div className="h-12 bg-gray-900" />
            {[...Array(5)].map((_, i) => (
              <div key={i} className="border-t border-gray-700 p-4">
                <div className="h-6 w-full rounded bg-gray-700" />
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Table View */}
      {leaderboardView === 'table' && !isLoading && filteredLeaderboard.length > 0 && (
        <div className="overflow-hidden rounded-lg bg-gray-800">
          <table className="min-w-full divide-y divide-gray-700">
            <thead className="bg-gray-900">
              <tr>
                <th className="px-6 py-3 text-left text-xs font-medium uppercase tracking-wider text-gray-400">
                  Rank
                </th>
                <th className="px-6 py-3 text-left text-xs font-medium uppercase tracking-wider text-gray-400">
                  Agent
                </th>
                <th className="px-6 py-3 text-left text-xs font-medium uppercase tracking-wider text-gray-400">
                  Status
                </th>
                <SortableHeader
                  label="Total Return"
                  field="totalReturn"
                  currentField={sortField}
                  direction={sortDirection}
                  onClick={handleSortClick}
                />
                <SortableHeader
                  label="Sharpe"
                  field="sharpeRatio"
                  currentField={sortField}
                  direction={sortDirection}
                  onClick={handleSortClick}
                />
                <SortableHeader
                  label="Max DD"
                  field="maxDrawdown"
                  currentField={sortField}
                  direction={sortDirection}
                  onClick={handleSortClick}
                />
                <SortableHeader
                  label="Win Rate"
                  field="winRate"
                  currentField={sortField}
                  direction={sortDirection}
                  onClick={handleSortClick}
                />
                <SortableHeader
                  label="Today P&L"
                  field="dailyPnL"
                  currentField={sortField}
                  direction={sortDirection}
                  onClick={handleSortClick}
                />
              </tr>
            </thead>
            <tbody className="divide-y divide-gray-700">
              {filteredLeaderboard.map((entry, index) => (
                <tr
                  key={entry.agent.id}
                  className="cursor-pointer transition-colors hover:bg-gray-750"
                >
                  <td className="whitespace-nowrap px-6 py-4 text-sm font-medium">
                    <span
                      className={clsx(
                        'flex h-7 w-7 items-center justify-center rounded-full text-xs font-bold',
                        index === 0 && 'bg-yellow-500 text-yellow-950',
                        index === 1 && 'bg-gray-400 text-gray-900',
                        index === 2 && 'bg-orange-600 text-orange-950',
                        index > 2 && 'bg-gray-700 text-gray-300'
                      )}
                    >
                      {index + 1}
                    </span>
                  </td>
                  <td className="px-6 py-4">
                    <Link href={`/agents/${entry.agent.id}`} className="block">
                      <p className="font-medium text-white hover:text-emerald-400">
                        {entry.agent.name}
                      </p>
                      <p className="text-sm text-gray-400">{entry.agent.hypothesis}</p>
                    </Link>
                  </td>
                  <td className="whitespace-nowrap px-6 py-4">
                    <StatusBadge status={entry.agent.status} size="sm" />
                  </td>
                  <td
                    className={clsx(
                      'whitespace-nowrap px-6 py-4 text-sm font-medium',
                      entry.agent.totalReturn >= 0 ? 'text-profit' : 'text-loss'
                    )}
                  >
                    {formatPercent(entry.agent.totalReturn)}
                  </td>
                  <td className="whitespace-nowrap px-6 py-4 text-sm">
                    {entry.agent.sharpeRatio.toFixed(2)}
                  </td>
                  <td className="whitespace-nowrap px-6 py-4 text-sm text-loss">
                    {formatPercent(entry.agent.maxDrawdown)}
                  </td>
                  <td className="whitespace-nowrap px-6 py-4 text-sm">
                    {entry.agent.winRate}%
                  </td>
                  <td
                    className={clsx(
                      'whitespace-nowrap px-6 py-4 text-sm font-medium',
                      entry.agent.dailyPnL >= 0 ? 'text-profit' : 'text-loss'
                    )}
                  >
                    {formatPnL(entry.agent.dailyPnL)}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {/* Cards View */}
      {leaderboardView === 'cards' && !isLoading && filteredLeaderboard.length > 0 && (
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {filteredLeaderboard.map((entry, index) => (
            <AgentCard
              key={entry.agent.id}
              agent={entry.agent}
              rank={index + 1}
              showRank
            />
          ))}
        </div>
      )}

      {/* Empty State */}
      {!isLoading && filteredLeaderboard.length === 0 && (
        <div className="rounded-lg bg-gray-800 py-12 text-center">
          <svg
            className="mx-auto h-12 w-12 text-gray-500"
            fill="none"
            stroke="currentColor"
            viewBox="0 0 24 24"
          >
            <path
              strokeLinecap="round"
              strokeLinejoin="round"
              strokeWidth={1.5}
              d="M9.172 16.172a4 4 0 015.656 0M9 10h.01M15 10h.01M21 12a9 9 0 11-18 0 9 9 0 0118 0z"
            />
          </svg>
          <h3 className="mt-4 text-lg font-medium text-white">No agents found</h3>
          <p className="mt-2 text-gray-400">
            {searchQuery
              ? `No agents matching "${searchQuery}"`
              : 'No trading agents are running yet'}
          </p>
          {searchQuery && (
            <button
              onClick={() => setSearchQuery('')}
              className="mt-4 rounded-lg bg-emerald-600 px-4 py-2 text-sm font-medium text-white hover:bg-emerald-700"
            >
              Clear Search
            </button>
          )}
        </div>
      )}
    </div>
  )
}
