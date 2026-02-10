'use client'

import { clsx } from 'clsx'
import { type PlaybackSpeed } from '@/stores/playback'

interface PlaybackControlsProps {
  status: 'idle' | 'loading' | 'playing' | 'paused' | 'complete'
  currentBarIndex: number
  totalBars: number
  speed: PlaybackSpeed
  onPlay: () => void
  onPause: () => void
  onSpeedChange: (speed: PlaybackSpeed) => void
  onSeek: (barIndex: number) => void
}

const speeds: PlaybackSpeed[] = [1, 2, 4, 8]

export function PlaybackControls({
  status,
  currentBarIndex,
  totalBars,
  speed,
  onPlay,
  onPause,
  onSpeedChange,
  onSeek,
}: PlaybackControlsProps) {
  const progress = totalBars > 0 ? ((currentBarIndex + 1) / totalBars) * 100 : 0
  const isPlaying = status === 'playing'

  return (
    <div className="flex items-center gap-4">
      {/* Play/Pause */}
      <button
        onClick={isPlaying ? onPause : onPlay}
        disabled={status === 'loading'}
        className={clsx(
          'flex h-10 w-10 items-center justify-center rounded-lg transition-colors',
          status === 'loading'
            ? 'bg-gray-700 text-gray-500 cursor-not-allowed'
            : 'bg-emerald-600 text-white hover:bg-emerald-700'
        )}
      >
        {isPlaying ? (
          <svg className="h-5 w-5" fill="currentColor" viewBox="0 0 24 24">
            <rect x="6" y="4" width="4" height="16" />
            <rect x="14" y="4" width="4" height="16" />
          </svg>
        ) : (
          <svg className="h-5 w-5" fill="currentColor" viewBox="0 0 24 24">
            <polygon points="6,4 20,12 6,20" />
          </svg>
        )}
      </button>

      {/* Speed buttons */}
      <div className="flex gap-1">
        {speeds.map((s) => (
          <button
            key={s}
            onClick={() => onSpeedChange(s)}
            className={clsx(
              'rounded px-2 py-1 text-xs font-medium transition-colors',
              s === speed
                ? 'bg-emerald-600 text-white'
                : 'bg-gray-700 text-gray-400 hover:bg-gray-600 hover:text-white'
            )}
          >
            {s}x
          </button>
        ))}
      </div>

      {/* Scrubber */}
      <div className="flex flex-1 items-center gap-3">
        <input
          type="range"
          min={0}
          max={Math.max(0, totalBars - 1)}
          value={Math.max(0, currentBarIndex)}
          onChange={(e) => onSeek(parseInt(e.target.value))}
          className="flex-1 accent-emerald-500"
        />
        <span className="text-xs text-gray-400 tabular-nums whitespace-nowrap">
          {currentBarIndex + 1} / {totalBars}
        </span>
      </div>

      {/* Progress bar (visual) */}
      <div className="hidden sm:block w-16">
        <div className="h-1.5 rounded-full bg-gray-700 overflow-hidden">
          <div
            className="h-full rounded-full bg-emerald-500 transition-all duration-200"
            style={{ width: `${progress}%` }}
          />
        </div>
      </div>
    </div>
  )
}
