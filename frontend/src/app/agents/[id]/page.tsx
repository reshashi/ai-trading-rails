'use client'

import { useParams } from 'next/navigation'
import Link from 'next/link'
import { clsx } from 'clsx'
import { format } from 'date-fns'
import { useAgent, useTrades, usePositions, useEquityCurve, type Trade, type Position } from '@/lib/api'
import { MetricCard } from '@/components/MetricCard'
import { StatusBadge } from '@/components/StatusBadge'
import { DataTable, type Column } from '@/components/DataTable'
import { EquityCurve } from '@/components/Charts/EquityCurve'

// ===== Helper Functions =====

function formatCurrency(value: number): string {
  const prefix = value >= 0 ? '+' : ''
  return `${prefix}$${Math.abs(value).toLocaleString('en-US', {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  })}`
}

function formatPercent(value: number): string {
  const prefix = value >= 0 ? '+' : ''
  return `${prefix}${value.toFixed(2)}%`
}

function formatDate(dateStr: string | null): string {
  if (!dateStr) return '-'
  return format(new Date(dateStr), 'MMM d, yyyy HH:mm')
}

// ===== Position Table Columns =====

const positionColumns: Column<Position>[] = [
  {
    key: 'symbol',
    header: 'Symbol',
    accessor: 'symbol',
    sortable: true,
  },
  {
    key: 'quantity',
    header: 'Qty',
    accessor: 'quantity',
    sortable: true,
    align: 'right',
  },
  {
    key: 'avgEntryPrice',
    header: 'Avg Entry',
    accessor: (row) => `$${row.avgEntryPrice.toFixed(2)}`,
    sortable: true,
    align: 'right',
  },
  {
    key: 'currentPrice',
    header: 'Current',
    accessor: (row) => `$${row.currentPrice.toFixed(2)}`,
    sortable: true,
    align: 'right',
  },
  {
    key: 'unrealizedPnL',
    header: 'P&L',
    accessor: (row) => (
      <span className={row.unrealizedPnL >= 0 ? 'text-profit' : 'text-loss'}>
        {formatCurrency(row.unrealizedPnL)}
      </span>
    ),
    sortable: true,
    align: 'right',
  },
  {
    key: 'unrealizedPnLPercent',
    header: '%',
    accessor: (row) => (
      <span className={row.unrealizedPnLPercent >= 0 ? 'text-profit' : 'text-loss'}>
        {formatPercent(row.unrealizedPnLPercent)}
      </span>
    ),
    sortable: true,
    align: 'right',
  },
]

// ===== Trade Table Columns =====

const tradeColumns: Column<Trade>[] = [
  {
    key: 'timestamp',
    header: 'Time',
    accessor: (row) => formatDate(row.timestamp),
    sortable: true,
  },
  {
    key: 'symbol',
    header: 'Symbol',
    accessor: 'symbol',
    sortable: true,
  },
  {
    key: 'side',
    header: 'Side',
    accessor: (row) => (
      <span
        className={clsx(
          'rounded px-2 py-0.5 text-xs font-medium uppercase',
          row.side === 'buy' ? 'bg-green-900/50 text-green-400' : 'bg-red-900/50 text-red-400'
        )}
      >
        {row.side}
      </span>
    ),
    sortable: true,
  },
  {
    key: 'quantity',
    header: 'Qty',
    accessor: 'quantity',
    sortable: true,
    align: 'right',
  },
  {
    key: 'price',
    header: 'Price',
    accessor: (row) => `$${row.price.toFixed(2)}`,
    sortable: true,
    align: 'right',
  },
  {
    key: 'status',
    header: 'Status',
    accessor: (row) => <StatusBadge status={row.status} size="sm" />,
    sortable: true,
  },
  {
    key: 'pnl',
    header: 'P&L',
    accessor: (row) =>
      row.pnl !== null ? (
        <span className={row.pnl >= 0 ? 'text-profit' : 'text-loss'}>
          {formatCurrency(row.pnl)}
        </span>
      ) : (
        '-'
      ),
    sortable: true,
    align: 'right',
  },
]

// ===== Main Page Component =====

export default function AgentDetailPage() {
  const params = useParams()
  const agentId = params.id as string

  const { data: agent, isLoading: agentLoading, error: agentError } = useAgent(agentId)
  const { data: trades, isLoading: tradesLoading } = useTrades(agentId)
  const { data: positions, isLoading: positionsLoading } = usePositions(agentId)
  const { data: equityData, isLoading: equityLoading } = useEquityCurve(agentId)

  if (agentError) {
    return (
      <div className="mx-auto max-w-7xl px-4 py-8">
        <div className="rounded-lg bg-red-900/20 p-4 text-red-400">
          Error loading agent: {agentError.message}
        </div>
      </div>
    )
  }

  if (agentLoading || !agent) {
    return (
      <div className="mx-auto max-w-7xl px-4 py-8">
        <div className="animate-pulse">
          <div className="mb-6 h-8 w-48 rounded bg-gray-700" />
          <div className="mb-8 grid grid-cols-4 gap-4">
            {[...Array(4)].map((_, i) => (
              <div key={i} className="h-24 rounded-lg bg-gray-800" />
            ))}
          </div>
          <div className="h-64 rounded-lg bg-gray-800" />
        </div>
      </div>
    )
  }

  return (
    <div className="mx-auto max-w-7xl px-4 py-8 sm:px-6 lg:px-8">
      {/* Breadcrumb */}
      <nav className="mb-6 flex items-center gap-2 text-sm text-gray-400">
        <Link href="/agents" className="hover:text-white">
          Agents
        </Link>
        <span>/</span>
        <span className="text-white">{agent.name}</span>
      </nav>

      {/* Header */}
      <div className="mb-8 flex items-start justify-between">
        <div>
          <div className="flex items-center gap-4">
            <h1 className="text-3xl font-bold text-white">{agent.name}</h1>
            <StatusBadge status={agent.status} size="lg" />
          </div>
          <p className="mt-2 text-gray-400">{agent.strategy}</p>
        </div>

        <div className="flex gap-2">
          <button
            className={clsx(
              'rounded-lg px-4 py-2 text-sm font-medium transition-colors',
              agent.status === 'active'
                ? 'bg-yellow-600 text-white hover:bg-yellow-700'
                : 'bg-emerald-600 text-white hover:bg-emerald-700'
            )}
          >
            {agent.status === 'active' ? 'Pause Agent' : 'Resume Agent'}
          </button>
          <button className="rounded-lg border border-gray-600 px-4 py-2 text-sm font-medium text-gray-300 transition-colors hover:border-gray-500 hover:text-white">
            Settings
          </button>
        </div>
      </div>

      {/* Hypothesis */}
      <div className="mb-8 rounded-lg bg-gray-800 p-4">
        <h3 className="mb-2 text-sm font-medium text-gray-400">Hypothesis</h3>
        <p className="text-white">{agent.hypothesis}</p>
      </div>

      {/* Key Metrics */}
      <div className="mb-8 grid grid-cols-2 gap-4 lg:grid-cols-4 xl:grid-cols-6">
        <MetricCard
          label="Total Return"
          value={agent.totalReturn}
          format="percent"
          size="md"
        />
        <MetricCard
          label="Daily P&L"
          value={agent.dailyPnL}
          format="currency"
          size="md"
        />
        <MetricCard
          label="Sharpe Ratio"
          value={agent.sharpeRatio.toFixed(2)}
          variant="neutral"
          size="md"
        />
        <MetricCard
          label="Win Rate"
          value={`${agent.winRate}%`}
          variant="neutral"
          size="md"
        />
        <MetricCard
          label="Max Drawdown"
          value={agent.maxDrawdown}
          format="percent"
          size="md"
        />
        <MetricCard
          label="Open Positions"
          value={agent.openPositions}
          format="number"
          variant="neutral"
          size="md"
        />
      </div>

      {/* Capital Info */}
      <div className="mb-8 grid grid-cols-1 gap-4 lg:grid-cols-3">
        <div className="rounded-lg bg-gray-800 p-4">
          <p className="text-sm text-gray-400">Capital Allocated</p>
          <p className="text-xl font-bold text-white">
            ${agent.capitalAllocated.toLocaleString('en-US')}
          </p>
        </div>
        <div className="rounded-lg bg-gray-800 p-4">
          <p className="text-sm text-gray-400">Current Equity</p>
          <p className="text-xl font-bold text-white">
            ${agent.currentEquity.toLocaleString('en-US')}
          </p>
        </div>
        <div className="rounded-lg bg-gray-800 p-4">
          <p className="text-sm text-gray-400">Total Trades</p>
          <p className="text-xl font-bold text-white">{agent.totalTrades}</p>
        </div>
      </div>

      {/* Equity Curve */}
      <div className="mb-8">
        <h2 className="mb-4 text-xl font-semibold text-white">Equity Curve</h2>
        {equityLoading ? (
          <div className="h-80 animate-pulse rounded-lg bg-gray-800" />
        ) : equityData && equityData.length > 0 ? (
          <EquityCurve data={equityData} height={320} showPnL />
        ) : (
          <div className="flex h-64 items-center justify-center rounded-lg bg-gray-800">
            <p className="text-gray-400">No equity data available</p>
          </div>
        )}
      </div>

      {/* Positions */}
      <div className="mb-8">
        <h2 className="mb-4 text-xl font-semibold text-white">
          Open Positions ({positions?.length || 0})
        </h2>
        <DataTable
          data={positions || []}
          columns={positionColumns}
          keyExtractor={(row) => row.id}
          loading={positionsLoading}
          emptyMessage="No open positions"
          defaultSortKey="unrealizedPnL"
        />
      </div>

      {/* Trade History */}
      <div className="mb-8">
        <h2 className="mb-4 text-xl font-semibold text-white">
          Trade History ({trades?.length || 0})
        </h2>
        <DataTable
          data={trades || []}
          columns={tradeColumns}
          keyExtractor={(row) => row.id}
          loading={tradesLoading}
          emptyMessage="No trades yet"
          defaultSortKey="timestamp"
        />
      </div>

      {/* Agent Info */}
      <div className="mb-8 rounded-lg bg-gray-800 p-4">
        <h3 className="mb-4 text-lg font-semibold text-white">Agent Information</h3>
        <div className="grid grid-cols-2 gap-4 text-sm lg:grid-cols-4">
          <div>
            <p className="text-gray-400">Created</p>
            <p className="text-white">{formatDate(agent.createdAt)}</p>
          </div>
          <div>
            <p className="text-gray-400">Last Trade</p>
            <p className="text-white">{formatDate(agent.lastTradeAt)}</p>
          </div>
          <div>
            <p className="text-gray-400">Agent ID</p>
            <p className="font-mono text-white">{agent.id}</p>
          </div>
          <div>
            <p className="text-gray-400">Strategy Type</p>
            <p className="text-white">{agent.strategy}</p>
          </div>
        </div>
      </div>
    </div>
  )
}
