'use client'

import { clsx } from 'clsx'
import type { AgentStatus } from '@/lib/api'

interface StatusBadgeProps {
  status: AgentStatus | string
  size?: 'sm' | 'md' | 'lg'
  showDot?: boolean
}

const statusConfig: Record<string, { bg: string; text: string; dot: string; label: string }> = {
  active: {
    bg: 'bg-green-900/50',
    text: 'text-green-400',
    dot: 'bg-green-400',
    label: 'Active',
  },
  paused: {
    bg: 'bg-yellow-900/50',
    text: 'text-yellow-400',
    dot: 'bg-yellow-400',
    label: 'Paused',
  },
  stopped: {
    bg: 'bg-gray-800',
    text: 'text-gray-400',
    dot: 'bg-gray-400',
    label: 'Stopped',
  },
  error: {
    bg: 'bg-red-900/50',
    text: 'text-red-400',
    dot: 'bg-red-400',
    label: 'Error',
  },
  running: {
    bg: 'bg-blue-900/50',
    text: 'text-blue-400',
    dot: 'bg-blue-400',
    label: 'Running',
  },
  completed: {
    bg: 'bg-green-900/50',
    text: 'text-green-400',
    dot: 'bg-green-400',
    label: 'Completed',
  },
  failed: {
    bg: 'bg-red-900/50',
    text: 'text-red-400',
    dot: 'bg-red-400',
    label: 'Failed',
  },
  draft: {
    bg: 'bg-gray-800',
    text: 'text-gray-400',
    dot: 'bg-gray-400',
    label: 'Draft',
  },
  open: {
    bg: 'bg-blue-900/50',
    text: 'text-blue-400',
    dot: 'bg-blue-400',
    label: 'Open',
  },
  closed: {
    bg: 'bg-gray-800',
    text: 'text-gray-400',
    dot: 'bg-gray-400',
    label: 'Closed',
  },
  pending: {
    bg: 'bg-yellow-900/50',
    text: 'text-yellow-400',
    dot: 'bg-yellow-400',
    label: 'Pending',
  },
}

const sizeClasses = {
  sm: 'px-1.5 py-0.5 text-xs',
  md: 'px-2 py-1 text-xs',
  lg: 'px-2.5 py-1.5 text-sm',
}

const dotSizes = {
  sm: 'h-1.5 w-1.5',
  md: 'h-2 w-2',
  lg: 'h-2.5 w-2.5',
}

export function StatusBadge({ status, size = 'md', showDot = true }: StatusBadgeProps) {
  const config = statusConfig[status] || {
    bg: 'bg-gray-800',
    text: 'text-gray-400',
    dot: 'bg-gray-400',
    label: status,
  }

  return (
    <span
      className={clsx(
        'inline-flex items-center gap-1.5 rounded-full font-medium',
        config.bg,
        config.text,
        sizeClasses[size]
      )}
    >
      {showDot && (
        <span className={clsx('rounded-full', config.dot, dotSizes[size])} />
      )}
      {config.label}
    </span>
  )
}
