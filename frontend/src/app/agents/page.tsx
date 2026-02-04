'use client'

import { useState, useMemo } from 'react'
import { clsx } from 'clsx'
import { useAgents } from '@/lib/api'
import { useTradingStore, processAgents, getUniqueStrategies, type SortField } from '@/lib/store'
import { AgentCard } from '@/components/AgentCard'
import { MetricCard } from '@/components/MetricCard'

// ===== Search Input Component =====

function SearchInput({
  value,
  onChange,
  placeholder = 'Search...',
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

// ===== Filter Dropdown =====

function FilterSelect({
  label,
  value,
  options,
  onChange,
}: {
  label: string
  value: string
  options: { value: string; label: string }[]
  onChange: (value: string) => void
}) {
  return (
    <div>
      <label className="mb-1 block text-xs text-gray-400">{label}</label>
      <select
        value={value}
        onChange={(e) => onChange(e.target.value)}
        className="rounded-lg border border-gray-700 bg-gray-800 px-3 py-2 text-sm text-white focus:border-emerald-500 focus:outline-none focus:ring-1 focus:ring-emerald-500"
      >
        {options.map((opt) => (
          <option key={opt.value} value={opt.value}>
            {opt.label}
          </option>
        ))}
      </select>
    </div>
  )
}

// ===== Sort Button =====

function SortButton({
  field,
  label,
  currentField,
  direction,
  onClick,
}: {
  field: SortField
  label: string
  currentField: SortField
  direction: 'asc' | 'desc'
  onClick: (field: SortField) => void
}) {
  const isActive = currentField === field

  return (
    <button
      onClick={() => onClick(field)}
      className={clsx(
        'flex items-center gap-1 rounded-lg px-3 py-1.5 text-sm transition-colors',
        isActive ? 'bg-emerald-900/50 text-emerald-400' : 'text-gray-400 hover:text-white'
      )}
    >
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
    </button>
  )
}

// ===== Main Page Component =====

export default function AgentsPage() {
  const { data: agents, isLoading, error } = useAgents()

  const {
    filters,
    setFilter,
    sortField,
    sortDirection,
    setSortField,
    toggleSortDirection,
  } = useTradingStore()

  const [viewMode, setViewMode] = useState<'grid' | 'list'>('grid')

  // Process agents with filters and sorting
  const processedAgents = useMemo(() => {
    if (!agents) return []
    return processAgents(agents, filters, sortField, sortDirection)
  }, [agents, filters, sortField, sortDirection])

  // Get unique strategies for filter dropdown
  const strategies = useMemo(() => {
    if (!agents) return []
    return getUniqueStrategies(agents)
  }, [agents])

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
    if (!agents || agents.length === 0) {
      return { active: 0, totalPnL: 0, avgReturn: 0, avgSharpe: 0 }
    }

    const activeAgents = agents.filter((a) => a.status === 'active')
    return {
      active: activeAgents.length,
      totalPnL: agents.reduce((sum, a) => sum + a.dailyPnL, 0),
      avgReturn: agents.reduce((sum, a) => sum + a.totalReturn, 0) / agents.length,
      avgSharpe: agents.reduce((sum, a) => sum + a.sharpeRatio, 0) / agents.length,
    }
  }, [agents])

  if (error) {
    return (
      <div className="mx-auto max-w-7xl px-4 py-8">
        <div className="rounded-lg bg-red-900/20 p-4 text-red-400">
          Error loading agents: {error.message}
        </div>
      </div>
    )
  }

  return (
    <div className="mx-auto max-w-7xl px-4 py-8 sm:px-6 lg:px-8">
      {/* Header */}
      <div className="mb-8">
        <h1 className="text-3xl font-bold text-white">Trading Agents</h1>
        <p className="mt-2 text-gray-400">
          Manage and monitor all your AI trading agents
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
          label="Total Daily P&L"
          value={summaryStats.totalPnL}
          format="currency"
        />
        <MetricCard
          label="Avg Return"
          value={summaryStats.avgReturn}
          format="percent"
        />
        <MetricCard
          label="Avg Sharpe"
          value={summaryStats.avgSharpe.toFixed(2)}
          variant="neutral"
        />
      </div>

      {/* Filters and Sort */}
      <div className="mb-6 flex flex-col gap-4 lg:flex-row lg:items-end lg:justify-between">
        <div className="flex flex-wrap items-end gap-4">
          <div className="w-64">
            <SearchInput
              value={filters.searchQuery}
              onChange={(value) => setFilter('searchQuery', value)}
              placeholder="Search agents..."
            />
          </div>

          <FilterSelect
            label="Status"
            value={filters.status}
            options={[
              { value: 'all', label: 'All Status' },
              { value: 'active', label: 'Active' },
              { value: 'paused', label: 'Paused' },
              { value: 'stopped', label: 'Stopped' },
              { value: 'error', label: 'Error' },
            ]}
            onChange={(value) => setFilter('status', value as typeof filters.status)}
          />

          <FilterSelect
            label="Strategy"
            value={filters.strategy}
            options={[
              { value: 'all', label: 'All Strategies' },
              ...strategies.map((s) => ({ value: s, label: s })),
            ]}
            onChange={(value) => setFilter('strategy', value)}
          />
        </div>

        <div className="flex items-center gap-4">
          {/* Sort Options */}
          <div className="flex items-center gap-1 rounded-lg bg-gray-800 p-1">
            <SortButton
              field="totalReturn"
              label="Return"
              currentField={sortField}
              direction={sortDirection}
              onClick={handleSortClick}
            />
            <SortButton
              field="sharpeRatio"
              label="Sharpe"
              currentField={sortField}
              direction={sortDirection}
              onClick={handleSortClick}
            />
            <SortButton
              field="dailyPnL"
              label="Daily"
              currentField={sortField}
              direction={sortDirection}
              onClick={handleSortClick}
            />
          </div>

          {/* View Toggle */}
          <div className="flex rounded-lg bg-gray-800 p-1">
            <button
              onClick={() => setViewMode('grid')}
              className={clsx(
                'rounded-md px-3 py-1.5 transition-colors',
                viewMode === 'grid' ? 'bg-gray-700 text-white' : 'text-gray-400 hover:text-white'
              )}
            >
              <svg className="h-5 w-5" fill="currentColor" viewBox="0 0 20 20">
                <path d="M5 3a2 2 0 00-2 2v2a2 2 0 002 2h2a2 2 0 002-2V5a2 2 0 00-2-2H5zM5 11a2 2 0 00-2 2v2a2 2 0 002 2h2a2 2 0 002-2v-2a2 2 0 00-2-2H5zM11 5a2 2 0 012-2h2a2 2 0 012 2v2a2 2 0 01-2 2h-2a2 2 0 01-2-2V5zM11 13a2 2 0 012-2h2a2 2 0 012 2v2a2 2 0 01-2 2h-2a2 2 0 01-2-2v-2z" />
              </svg>
            </button>
            <button
              onClick={() => setViewMode('list')}
              className={clsx(
                'rounded-md px-3 py-1.5 transition-colors',
                viewMode === 'list' ? 'bg-gray-700 text-white' : 'text-gray-400 hover:text-white'
              )}
            >
              <svg className="h-5 w-5" fill="currentColor" viewBox="0 0 20 20">
                <path
                  fillRule="evenodd"
                  d="M3 4a1 1 0 011-1h12a1 1 0 110 2H4a1 1 0 01-1-1zm0 4a1 1 0 011-1h12a1 1 0 110 2H4a1 1 0 01-1-1zm0 4a1 1 0 011-1h12a1 1 0 110 2H4a1 1 0 01-1-1zm0 4a1 1 0 011-1h12a1 1 0 110 2H4a1 1 0 01-1-1z"
                  clipRule="evenodd"
                />
              </svg>
            </button>
          </div>
        </div>
      </div>

      {/* Results Count */}
      <div className="mb-4 text-sm text-gray-400">
        Showing {processedAgents.length} of {agents?.length || 0} agents
      </div>

      {/* Loading State */}
      {isLoading && (
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {[...Array(6)].map((_, i) => (
            <div key={i} className="animate-pulse rounded-lg bg-gray-800 p-4">
              <div className="mb-3 flex items-start justify-between">
                <div className="h-5 w-32 rounded bg-gray-700" />
                <div className="h-5 w-16 rounded bg-gray-700" />
              </div>
              <div className="mb-4 h-10 rounded bg-gray-700" />
              <div className="grid grid-cols-2 gap-4">
                {[...Array(4)].map((_, j) => (
                  <div key={j} className="h-12 rounded bg-gray-700" />
                ))}
              </div>
            </div>
          ))}
        </div>
      )}

      {/* Agent Grid/List */}
      {!isLoading && processedAgents.length > 0 && (
        <div
          className={clsx(
            viewMode === 'grid'
              ? 'grid gap-4 sm:grid-cols-2 lg:grid-cols-3'
              : 'flex flex-col gap-3'
          )}
        >
          {processedAgents.map((agent, index) => (
            <AgentCard
              key={agent.id}
              agent={agent}
              rank={index + 1}
              showRank={sortField === 'totalReturn'}
            />
          ))}
        </div>
      )}

      {/* Empty State */}
      {!isLoading && processedAgents.length === 0 && (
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
            Try adjusting your filters or search query
          </p>
          <button
            onClick={() => {
              setFilter('searchQuery', '')
              setFilter('status', 'all')
              setFilter('strategy', 'all')
            }}
            className="mt-4 rounded-lg bg-emerald-600 px-4 py-2 text-sm font-medium text-white hover:bg-emerald-700"
          >
            Clear Filters
          </button>
        </div>
      )}
    </div>
  )
}
