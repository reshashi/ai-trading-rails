'use client'

import { clsx } from 'clsx'
import { type LeaderboardEntry } from '@/stores/playback'

interface PlaybackLeaderboardProps {
  entries: LeaderboardEntry[]
  onAgentClick?: (agentId: string) => void
  selectedAgentId?: string | null
}

export function PlaybackLeaderboard({
  entries,
  onAgentClick,
  selectedAgentId,
}: PlaybackLeaderboardProps) {
  return (
    <div className="rounded-lg bg-gray-800 overflow-hidden">
      <div className="border-b border-gray-700 px-4 py-3">
        <h3 className="text-xs font-medium text-gray-400 uppercase tracking-wider">
          Live Leaderboard
        </h3>
      </div>
      <div className="divide-y divide-gray-700/50 max-h-[400px] overflow-y-auto">
        {entries.map((entry, index) => (
          <button
            key={entry.id}
            onClick={() => onAgentClick?.(entry.id)}
            className={clsx(
              'flex w-full items-center gap-3 px-4 py-2.5 text-left transition-all duration-300',
              selectedAgentId === entry.id && 'bg-gray-700/50',
              entry.isDead && 'opacity-40',
              !entry.isDead && 'hover:bg-gray-700/30'
            )}
          >
            {/* Rank */}
            <span
              className={clsx(
                'flex h-6 w-6 flex-shrink-0 items-center justify-center rounded-full text-[10px] font-bold transition-all duration-500',
                index === 0 && 'bg-yellow-500 text-yellow-950',
                index === 1 && 'bg-gray-400 text-gray-900',
                index === 2 && 'bg-orange-600 text-orange-950',
                index > 2 && 'bg-gray-700 text-gray-300'
              )}
            >
              {index + 1}
            </span>

            {/* Name + type + strategy */}
            <div className="flex-1 min-w-0">
              <p className="text-sm font-medium text-white truncate">
                {entry.isOptions ? (
                  <span className="text-purple-400 mr-1">[OPT]</span>
                ) : null}
                {entry.name}
              </p>
              <p className="text-[10px] text-gray-500 truncate capitalize">
                {entry.isDead ? (
                  <span className="text-red-400">Eliminated</span>
                ) : (
                  entry.strategyType.replace(/_/g, ' ')
                )}
              </p>
            </div>

            {/* Return */}
            <span
              className={clsx(
                'text-sm font-medium tabular-nums transition-all duration-300',
                entry.returnPct >= 0 ? 'text-emerald-400' : 'text-red-400'
              )}
            >
              {entry.returnPct >= 0 ? '+' : ''}
              {entry.returnPct.toFixed(1)}%
            </span>
          </button>
        ))}
        {entries.length === 0 && (
          <div className="px-4 py-6 text-center text-sm text-gray-500">
            Waiting for data...
          </div>
        )}
      </div>
    </div>
  )
}
