'use client'

import Link from 'next/link'
import { clsx } from 'clsx'
import { format } from 'date-fns'
import { StatusBadge } from './StatusBadge'
import type { Tournament } from '@/lib/api'

interface TournamentCardProps {
  tournament: Tournament
  className?: string
}

function formatPercent(value: number | null | undefined): string {
  if (value == null) return '--'
  const prefix = value >= 0 ? '+' : ''
  return `${prefix}${value.toFixed(1)}%`
}

export function TournamentCard({ tournament, className }: TournamentCardProps) {
  const generations = tournament.generations || []
  const completedGenerations = generations.filter(
    (g) => g.status === 'complete' || g.status === 'culled'
  )
  const progressPercent = tournament.maxGenerations > 0
    ? (tournament.currentGenerationNum / tournament.maxGenerations) * 100
    : 0

  // Find the best return across all generations
  const bestReturn = generations.reduce<number | null>((best, g) => {
    if (g.bestReturnPct == null) return best
    return best == null ? g.bestReturnPct : Math.max(best, g.bestReturnPct)
  }, null)

  // Count active agents (from the most recent generation)
  const currentGen = generations.find(
    (g) => g.generationNum === tournament.currentGenerationNum
  )
  const activeAgents = currentGen?.agentCount ?? tournament.config.agentCount

  return (
    <Link
      href={`/tournaments/${tournament.id}`}
      className={clsx(
        'block rounded-lg bg-gray-800 p-5 transition-all hover:bg-gray-750 hover:ring-1 hover:ring-gray-600',
        className
      )}
    >
      {/* Header */}
      <div className="flex items-start justify-between gap-3">
        <h3 className="font-semibold text-white truncate">{tournament.name}</h3>
        <StatusBadge status={tournament.status} size="sm" />
      </div>

      {/* Hypothesis */}
      <p className="mt-2 line-clamp-2 text-sm text-gray-400">
        {tournament.hypothesis}
      </p>

      {/* Symbol Tags */}
      <div className="mt-3 flex flex-wrap gap-1.5">
        {tournament.config.symbols.map((symbol) => (
          <span
            key={symbol}
            className="rounded bg-gray-700 px-2 py-0.5 text-xs font-medium text-gray-300"
          >
            {symbol}
          </span>
        ))}
      </div>

      {/* Progress Bar */}
      <div className="mt-4">
        <div className="flex items-center justify-between text-xs text-gray-400 mb-1.5">
          <span>Generation {tournament.currentGenerationNum} / {tournament.maxGenerations}</span>
          <span>{Math.round(progressPercent)}%</span>
        </div>
        <div className="h-2 w-full rounded-full bg-gray-700 overflow-hidden">
          <div
            className={clsx(
              'h-full rounded-full transition-all duration-500',
              tournament.status === 'completed' ? 'bg-blue-500' :
              tournament.status === 'running' ? 'bg-emerald-500' :
              tournament.status === 'paused' ? 'bg-yellow-500' :
              tournament.status === 'failed' ? 'bg-red-500' :
              'bg-gray-500'
            )}
            style={{ width: `${Math.min(progressPercent, 100)}%` }}
          />
        </div>
      </div>

      {/* Key Metrics */}
      <div className="mt-4 grid grid-cols-3 gap-3">
        <div>
          <p className="text-xs text-gray-500">Best Return</p>
          <p
            className={clsx(
              'text-sm font-semibold',
              bestReturn != null && bestReturn >= 0 ? 'text-profit' : bestReturn != null ? 'text-loss' : 'text-gray-400'
            )}
          >
            {formatPercent(bestReturn)}
          </p>
        </div>
        <div>
          <p className="text-xs text-gray-500">Agents</p>
          <p className="text-sm font-semibold text-white">{activeAgents}</p>
        </div>
        <div>
          <p className="text-xs text-gray-500">Gens Done</p>
          <p className="text-sm font-semibold text-white">{completedGenerations.length}</p>
        </div>
      </div>

      {/* Footer */}
      <div className="mt-4 flex items-center justify-between border-t border-gray-700 pt-3 text-xs text-gray-500">
        <span>Created {format(new Date(tournament.createdAt), 'MMM d, yyyy')}</span>
        <span>{tournament.config.agentCount} agents/gen</span>
      </div>
    </Link>
  )
}
