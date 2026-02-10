'use client'

import Link from 'next/link'
import { clsx } from 'clsx'
import { StatusBadge } from './StatusBadge'
import type { Agent } from '@/lib/api'

interface AgentCardProps {
  agent: Agent
  rank?: number
  showRank?: boolean
  className?: string
}

function formatPercent(value: number): string {
  const prefix = value >= 0 ? '+' : ''
  return `${prefix}${value.toFixed(1)}%`
}

function formatCurrency(value: number): string {
  const prefix = value >= 0 ? '+' : ''
  return `${prefix}$${Math.abs(value).toLocaleString('en-US', {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  })}`
}

export function AgentCard({ agent, rank, showRank = false, className }: AgentCardProps) {
  return (
    <Link
      href={`/agents/${agent.id}`}
      className={clsx(
        'block rounded-lg bg-gray-800 p-4 transition-all hover:bg-gray-750 hover:ring-1 hover:ring-gray-600',
        className
      )}
    >
      {/* Header */}
      <div className="flex items-start justify-between">
        <div className="flex items-center gap-3">
          {showRank && rank && (
            <span
              className={clsx(
                'flex h-8 w-8 items-center justify-center rounded-full text-sm font-bold',
                rank === 1 && 'bg-yellow-500 text-yellow-950',
                rank === 2 && 'bg-gray-400 text-gray-900',
                rank === 3 && 'bg-orange-600 text-orange-950',
                rank > 3 && 'bg-gray-700 text-gray-300'
              )}
            >
              {rank}
            </span>
          )}
          <div>
            <h3 className="font-semibold text-white">{agent.name}</h3>
            <p className="text-xs text-gray-400">{agent.strategy}</p>
          </div>
        </div>
        <StatusBadge status={agent.status} size="sm" />
      </div>

      {/* Hypothesis */}
      <p className="mt-3 line-clamp-2 text-sm text-gray-400">{agent.hypothesis}</p>

      {/* Metrics Grid */}
      <div className="mt-4 grid grid-cols-2 gap-4">
        <div>
          <p className="text-xs text-gray-500">Total Return</p>
          <p
            className={clsx(
              'text-lg font-semibold',
              agent.totalReturn >= 0 ? 'text-profit' : 'text-loss'
            )}
          >
            {formatPercent(agent.totalReturn)}
          </p>
        </div>
        <div>
          <p className="text-xs text-gray-500">Daily P&L</p>
          <p
            className={clsx(
              'text-lg font-semibold',
              agent.dailyPnL >= 0 ? 'text-profit' : 'text-loss'
            )}
          >
            {formatCurrency(agent.dailyPnL)}
          </p>
        </div>
        <div>
          <p className="text-xs text-gray-500">Sharpe Ratio</p>
          <p className="text-lg font-semibold text-white">{agent.sharpeRatio.toFixed(2)}</p>
        </div>
        <div>
          <p className="text-xs text-gray-500">Win Rate</p>
          <p className="text-lg font-semibold text-white">{agent.winRate}%</p>
        </div>
      </div>

      {/* Footer Stats */}
      <div className="mt-4 flex items-center justify-between border-t border-gray-700 pt-3 text-xs text-gray-500">
        <span>Max DD: {formatPercent(agent.maxDrawdown)}</span>
        <span>{agent.totalTrades} trades</span>
        <span>{agent.paperTrading ? 'Paper' : 'Live'}</span>
      </div>
    </Link>
  )
}

// Compact variant for lists
interface AgentCardCompactProps {
  agent: Agent
  onClick?: () => void
  isSelected?: boolean
  className?: string
}

export function AgentCardCompact({
  agent,
  onClick,
  isSelected = false,
  className,
}: AgentCardCompactProps) {
  return (
    <div
      onClick={onClick}
      className={clsx(
        'flex cursor-pointer items-center justify-between rounded-lg p-3 transition-colors',
        isSelected ? 'bg-gray-700 ring-1 ring-emerald-500' : 'bg-gray-800 hover:bg-gray-750',
        className
      )}
    >
      <div className="flex items-center gap-3">
        <div>
          <p className="font-medium text-white">{agent.name}</p>
          <p className="text-xs text-gray-400">{agent.strategy}</p>
        </div>
      </div>

      <div className="flex items-center gap-4">
        <div className="text-right">
          <p
            className={clsx(
              'font-semibold',
              agent.totalReturn >= 0 ? 'text-profit' : 'text-loss'
            )}
          >
            {formatPercent(agent.totalReturn)}
          </p>
          <p className="text-xs text-gray-500">Return</p>
        </div>
        <StatusBadge status={agent.status} size="sm" showDot={false} />
      </div>
    </div>
  )
}
