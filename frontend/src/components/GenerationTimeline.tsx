'use client'

import { clsx } from 'clsx'
import type { Generation } from '@/lib/api'

interface GenerationTimelineProps {
  generations: Generation[]
  currentGenerationNum: number
  maxGenerations: number
  className?: string
}

function formatPercent(value: number | null): string {
  if (value == null) return '--'
  const prefix = value >= 0 ? '+' : ''
  return `${prefix}${value.toFixed(1)}%`
}

function formatDuration(hours: number): string {
  if (hours < 1) return `${Math.round(hours * 60)}m`
  if (hours < 24) return `${hours}h`
  const days = Math.floor(hours / 24)
  const remaining = hours % 24
  if (remaining === 0) return `${days}d`
  return `${days}d ${remaining}h`
}

const statusColors: Record<string, { ring: string; bg: string; text: string; pulse?: boolean }> = {
  complete: { ring: 'ring-emerald-500', bg: 'bg-emerald-500', text: 'text-emerald-400' },
  culled: { ring: 'ring-emerald-500', bg: 'bg-emerald-500', text: 'text-emerald-400' },
  trading: { ring: 'ring-blue-500', bg: 'bg-blue-500', text: 'text-blue-400', pulse: true },
  evaluating: { ring: 'ring-yellow-500', bg: 'bg-yellow-500', text: 'text-yellow-400', pulse: true },
  spawning: { ring: 'ring-purple-500', bg: 'bg-purple-500', text: 'text-purple-400', pulse: true },
  pending: { ring: 'ring-gray-600', bg: 'bg-gray-600', text: 'text-gray-500' },
}

const statusLabels: Record<string, string> = {
  complete: 'Complete',
  culled: 'Culled',
  trading: 'Trading',
  evaluating: 'Evaluating',
  spawning: 'Spawning',
  pending: 'Pending',
}

export function GenerationTimeline({
  generations,
  currentGenerationNum,
  maxGenerations,
  className,
}: GenerationTimelineProps) {
  // Build a full list of generation slots (including future ones)
  const allSlots: Array<{ num: number; generation: Generation | null }> = []
  for (let i = 1; i <= maxGenerations; i++) {
    const gen = generations.find((g) => g.generationNum === i) ?? null
    allSlots.push({ num: i, generation: gen })
  }

  return (
    <div className={clsx('rounded-lg bg-gray-800 p-5', className)}>
      <h3 className="mb-4 text-sm font-medium text-gray-400 uppercase tracking-wider">
        Generation Timeline
      </h3>

      {/* Horizontal scrollable timeline */}
      <div className="overflow-x-auto pb-2">
        <div className="flex items-start gap-0 min-w-max">
          {allSlots.map((slot, index) => {
            const gen = slot.generation
            const colors = gen
              ? statusColors[gen.status] || statusColors.pending
              : statusColors.pending
            const isCurrent = slot.num === currentGenerationNum
            const isActive = gen && (gen.status === 'trading' || gen.status === 'evaluating' || gen.status === 'spawning')
            const isCompleted = gen && (gen.status === 'complete' || gen.status === 'culled')
            const isFuture = !gen

            return (
              <div key={slot.num} className="flex items-start">
                {/* Node */}
                <div className="flex flex-col items-center" style={{ minWidth: '100px' }}>
                  {/* Circle */}
                  <div className="relative">
                    {isActive && (
                      <div
                        className={clsx(
                          'absolute inset-0 rounded-full animate-ping opacity-30',
                          colors.bg
                        )}
                        style={{ width: '36px', height: '36px', top: '-2px', left: '-2px' }}
                      />
                    )}
                    <div
                      className={clsx(
                        'flex h-8 w-8 items-center justify-center rounded-full text-xs font-bold ring-2 transition-all',
                        colors.ring,
                        isCurrent ? 'ring-offset-2 ring-offset-gray-800 scale-110' : '',
                        isCompleted ? colors.bg + ' text-white' : '',
                        isActive ? colors.bg + ' text-white' : '',
                        isFuture ? 'bg-gray-700 text-gray-500' : '',
                        !isCompleted && !isActive && !isFuture ? 'bg-gray-700 text-gray-400' : ''
                      )}
                    >
                      {isCompleted ? (
                        <svg className="h-4 w-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                          <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2.5} d="M5 13l4 4L19 7" />
                        </svg>
                      ) : (
                        slot.num
                      )}
                    </div>
                  </div>

                  {/* Label */}
                  <p className={clsx(
                    'mt-2 text-xs font-medium',
                    isCurrent ? 'text-white' : 'text-gray-400'
                  )}>
                    Gen {slot.num}
                  </p>

                  {/* Status */}
                  <p className={clsx('text-[10px]', colors.text)}>
                    {gen ? statusLabels[gen.status] || gen.status : 'Pending'}
                  </p>

                  {/* Metrics (only for completed or active) */}
                  {gen && (gen.status === 'complete' || gen.status === 'culled' || isActive) && (
                    <div className="mt-1.5 text-center space-y-0.5">
                      <p className={clsx(
                        'text-xs font-semibold',
                        gen.bestReturnPct != null && gen.bestReturnPct >= 0 ? 'text-profit' : 'text-loss'
                      )}>
                        {formatPercent(gen.bestReturnPct)}
                      </p>
                      <p className="text-[10px] text-gray-500">
                        {gen.survivors > 0 ? `${gen.survivors} survived` : `${gen.agentCount} agents`}
                      </p>
                      <p className="text-[10px] text-gray-500">
                        {formatDuration(gen.durationHours)}
                      </p>
                    </div>
                  )}
                </div>

                {/* Connector line */}
                {index < allSlots.length - 1 && (
                  <div className="flex items-center" style={{ paddingTop: '14px' }}>
                    <div
                      className={clsx(
                        'h-0.5 w-6',
                        isCompleted ? 'bg-emerald-500/50' : 'bg-gray-700'
                      )}
                    />
                  </div>
                )}
              </div>
            )
          })}
        </div>
      </div>
    </div>
  )
}

// Compact vertical variant for smaller viewports
export function GenerationTimelineVertical({
  generations,
  currentGenerationNum,
  maxGenerations,
  className,
}: GenerationTimelineProps) {
  const allSlots: Array<{ num: number; generation: Generation | null }> = []
  for (let i = 1; i <= maxGenerations; i++) {
    const gen = generations.find((g) => g.generationNum === i) ?? null
    allSlots.push({ num: i, generation: gen })
  }

  return (
    <div className={clsx('rounded-lg bg-gray-800 p-5', className)}>
      <h3 className="mb-4 text-sm font-medium text-gray-400 uppercase tracking-wider">
        Generation Timeline
      </h3>

      <div className="space-y-0">
        {allSlots.map((slot, index) => {
          const gen = slot.generation
          const colors = gen
            ? statusColors[gen.status] || statusColors.pending
            : statusColors.pending
          const isCurrent = slot.num === currentGenerationNum
          const isCompleted = gen && (gen.status === 'complete' || gen.status === 'culled')
          const isActive = gen && (gen.status === 'trading' || gen.status === 'evaluating' || gen.status === 'spawning')
          const isFuture = !gen

          return (
            <div key={slot.num} className="flex gap-4">
              {/* Left rail */}
              <div className="flex flex-col items-center">
                <div
                  className={clsx(
                    'flex h-7 w-7 items-center justify-center rounded-full text-[10px] font-bold ring-2',
                    colors.ring,
                    isCurrent ? 'ring-offset-2 ring-offset-gray-800' : '',
                    isCompleted ? colors.bg + ' text-white' : '',
                    isActive ? colors.bg + ' text-white' : '',
                    isFuture ? 'bg-gray-700 text-gray-500' : '',
                    !isCompleted && !isActive && !isFuture ? 'bg-gray-700 text-gray-400' : ''
                  )}
                >
                  {isCompleted ? (
                    <svg className="h-3.5 w-3.5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                      <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2.5} d="M5 13l4 4L19 7" />
                    </svg>
                  ) : (
                    slot.num
                  )}
                </div>
                {index < allSlots.length - 1 && (
                  <div
                    className={clsx(
                      'w-0.5 flex-1 min-h-[24px]',
                      isCompleted ? 'bg-emerald-500/30' : 'bg-gray-700'
                    )}
                  />
                )}
              </div>

              {/* Content */}
              <div className={clsx('pb-4 flex-1', index < allSlots.length - 1 ? '' : 'pb-0')}>
                <div className="flex items-center gap-2">
                  <p className={clsx(
                    'text-sm font-medium',
                    isCurrent ? 'text-white' : 'text-gray-400'
                  )}>
                    Generation {slot.num}
                  </p>
                  <span className={clsx('text-[10px]', colors.text)}>
                    {gen ? statusLabels[gen.status] || gen.status : 'Pending'}
                  </span>
                </div>
                {gen && (isCompleted || isActive) && (
                  <div className="mt-1 flex items-center gap-4 text-xs text-gray-500">
                    <span className={clsx(
                      'font-medium',
                      gen.bestReturnPct != null && gen.bestReturnPct >= 0 ? 'text-profit' : 'text-loss'
                    )}>
                      Best: {formatPercent(gen.bestReturnPct)}
                    </span>
                    <span>Avg: {formatPercent(gen.avgReturnPct)}</span>
                    <span>{gen.agentCount} agents</span>
                    {gen.survivors > 0 && <span>{gen.survivors} survived</span>}
                  </div>
                )}
              </div>
            </div>
          )
        })}
      </div>
    </div>
  )
}
