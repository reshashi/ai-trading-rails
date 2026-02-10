'use client'

import { useMemo } from 'react'
import { clsx } from 'clsx'
import { type LeaderboardEntry, type TradeEntry } from '@/stores/playback'

interface PlaybackAgentDetailProps {
  agent: LeaderboardEntry
  equityCurve: number[]
  trades: TradeEntry[]
  rank: number
  onClose: () => void
}

export function PlaybackAgentDetail({
  agent,
  equityCurve,
  trades,
  rank,
  onClose,
}: PlaybackAgentDetailProps) {
  // Filter trades for this agent
  const agentTrades = useMemo(
    () => trades.filter((t) => t.agentId === agent.id).reverse(),
    [trades, agent.id]
  )

  // Mini sparkline from equity curve
  const sparkline = useMemo(() => {
    if (equityCurve.length < 2) return null
    const initial = equityCurve[0]
    const returns = equityCurve.map((v) =>
      initial > 0 ? ((v - initial) / initial) * 100 : 0
    )
    const min = Math.min(...returns)
    const max = Math.max(...returns)
    const range = max - min || 1

    const w = 200
    const h = 50
    const points = returns
      .map((v, i) => {
        const x = (i / (returns.length - 1)) * w
        const y = h - ((v - min) / range) * h
        return `${x},${y}`
      })
      .join(' ')

    return { points, w, h, lastReturn: returns[returns.length - 1] }
  }, [equityCurve])

  return (
    <div className="rounded-lg bg-gray-800 overflow-hidden">
      <div className="border-b border-gray-700 px-4 py-3 flex items-center justify-between">
        <div className="flex items-center gap-2">
          <span
            className={clsx(
              'flex h-6 w-6 flex-shrink-0 items-center justify-center rounded-full text-[10px] font-bold',
              rank === 1 && 'bg-yellow-500 text-yellow-950',
              rank === 2 && 'bg-gray-400 text-gray-900',
              rank === 3 && 'bg-orange-600 text-orange-950',
              rank > 3 && 'bg-gray-700 text-gray-300'
            )}
          >
            {rank}
          </span>
          <h3 className="text-sm font-medium text-white truncate">
            {agent.isOptions && (
              <span className="text-purple-400 mr-1">[OPT]</span>
            )}
            {agent.name}
          </h3>
        </div>
        <button
          onClick={onClose}
          className="text-gray-400 hover:text-white transition-colors"
        >
          <svg className="h-4 w-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
            <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M6 18L18 6M6 6l12 12" />
          </svg>
        </button>
      </div>

      <div className="p-4 space-y-4">
        {/* Strategy */}
        <div>
          <p className="text-[10px] text-gray-500 uppercase tracking-wider mb-1">Strategy</p>
          <p className="text-sm text-gray-300 capitalize">
            {agent.strategyType.replace(/_/g, ' ')}
          </p>
        </div>

        {/* Metrics grid */}
        <div className="grid grid-cols-2 gap-3">
          <div>
            <p className="text-[10px] text-gray-500 uppercase tracking-wider">Equity</p>
            <p className="text-sm font-medium text-white tabular-nums">
              ${agent.equity.toLocaleString(undefined, { maximumFractionDigits: 0 })}
            </p>
          </div>
          <div>
            <p className="text-[10px] text-gray-500 uppercase tracking-wider">Cash</p>
            <p className="text-sm font-medium text-white tabular-nums">
              ${agent.cash.toLocaleString(undefined, { maximumFractionDigits: 0 })}
            </p>
          </div>
          <div>
            <p className="text-[10px] text-gray-500 uppercase tracking-wider">Return</p>
            <p className={clsx(
              'text-sm font-medium tabular-nums',
              agent.returnPct >= 0 ? 'text-emerald-400' : 'text-red-400'
            )}>
              {agent.returnPct >= 0 ? '+' : ''}{agent.returnPct.toFixed(2)}%
            </p>
          </div>
          <div>
            <p className="text-[10px] text-gray-500 uppercase tracking-wider">Max Drawdown</p>
            <p className="text-sm font-medium text-red-400 tabular-nums">
              {agent.drawdownPct.toFixed(1)}%
            </p>
          </div>
          <div>
            <p className="text-[10px] text-gray-500 uppercase tracking-wider">Positions</p>
            <p className="text-sm font-medium text-white tabular-nums">
              {agent.positionsCount}
            </p>
          </div>
          <div>
            <p className="text-[10px] text-gray-500 uppercase tracking-wider">Status</p>
            <p className={clsx(
              'text-sm font-medium',
              agent.isDead ? 'text-red-400' : 'text-emerald-400'
            )}>
              {agent.isDead ? 'Eliminated' : 'Active'}
            </p>
          </div>
        </div>

        {/* Mini equity sparkline */}
        {sparkline && (
          <div>
            <p className="text-[10px] text-gray-500 uppercase tracking-wider mb-1">Equity Curve</p>
            <svg
              viewBox={`0 0 ${sparkline.w} ${sparkline.h}`}
              className="w-full h-12"
              preserveAspectRatio="none"
            >
              <polyline
                points={sparkline.points}
                fill="none"
                stroke={sparkline.lastReturn >= 0 ? '#10b981' : '#ef4444'}
                strokeWidth="1.5"
                vectorEffect="non-scaling-stroke"
              />
            </svg>
          </div>
        )}

        {/* Agent's trade history */}
        <div>
          <p className="text-[10px] text-gray-500 uppercase tracking-wider mb-1">
            Trades ({agentTrades.length})
          </p>
          <div className="max-h-[200px] overflow-y-auto divide-y divide-gray-700/50">
            {agentTrades.slice(0, 20).map((trade, i) => (
              <div key={`${trade.barIndex}-${i}`} className="py-1.5 flex items-center justify-between">
                <div className="flex items-center gap-1.5">
                  <span
                    className={clsx(
                      'rounded px-1 py-0.5 text-[10px] font-bold',
                      trade.side === 'BUY'
                        ? 'bg-emerald-900/50 text-emerald-400'
                        : 'bg-red-900/50 text-red-400'
                    )}
                  >
                    {trade.side}
                  </span>
                  {trade.isOption && (
                    <span
                      className={clsx(
                        'rounded px-1 py-0.5 text-[10px] font-bold',
                        trade.optionType === 'CALL'
                          ? 'bg-green-900/50 text-green-400'
                          : 'bg-red-900/50 text-red-400'
                      )}
                    >
                      {trade.optionType === 'CALL' ? 'C' : 'P'}
                    </span>
                  )}
                  <span className="text-xs text-gray-400">{trade.symbol}</span>
                </div>
                <span className="text-[11px] text-gray-500 tabular-nums">
                  {trade.quantity.toFixed(trade.isOption ? 0 : 4)} @ ${trade.price.toFixed(2)}
                </span>
              </div>
            ))}
            {agentTrades.length === 0 && (
              <p className="text-xs text-gray-500 py-2">No trades yet</p>
            )}
          </div>
        </div>
      </div>
    </div>
  )
}
