'use client'

import { clsx } from 'clsx'
import { type TradeEntry } from '@/stores/playback'

interface PlaybackTradeFeedProps {
  trades: TradeEntry[]
}

export function PlaybackTradeFeed({ trades }: PlaybackTradeFeedProps) {
  // Show newest first
  const reversed = [...trades].reverse()

  return (
    <div className="rounded-lg bg-gray-800 overflow-hidden">
      <div className="border-b border-gray-700 px-4 py-3">
        <h3 className="text-xs font-medium text-gray-400 uppercase tracking-wider">
          Trade Feed
        </h3>
      </div>
      <div className="divide-y divide-gray-700/50 max-h-[400px] overflow-y-auto">
        {reversed.map((trade, i) => (
          <div
            key={`${trade.barIndex}-${trade.agentId}-${i}`}
            className="px-4 py-2 animate-in slide-in-from-right-2 duration-200"
          >
            <div className="flex items-center justify-between gap-2">
              <div className="flex items-center gap-2 min-w-0">
                <span
                  className={clsx(
                    'flex-shrink-0 rounded px-1.5 py-0.5 text-[10px] font-bold',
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
                      'flex-shrink-0 rounded px-1 py-0.5 text-[10px] font-bold',
                      trade.optionType === 'CALL'
                        ? 'bg-green-900/50 text-green-400'
                        : 'bg-red-900/50 text-red-400'
                    )}
                  >
                    {trade.optionType === 'CALL' ? 'C' : 'P'}
                  </span>
                )}
                <span className="text-xs text-gray-300 truncate">
                  {trade.agentName}
                </span>
              </div>
              <span className="text-xs text-gray-500 tabular-nums flex-shrink-0">
                Bar {trade.barIndex}
              </span>
            </div>
            <p className="mt-0.5 text-[11px] text-gray-500">
              {trade.quantity.toFixed(trade.isOption ? 0 : 4)} @ ${trade.price.toFixed(2)}
            </p>
          </div>
        ))}
        {trades.length === 0 && (
          <div className="px-4 py-6 text-center text-sm text-gray-500">
            No trades yet
          </div>
        )}
      </div>
    </div>
  )
}
