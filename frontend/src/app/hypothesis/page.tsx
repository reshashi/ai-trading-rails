'use client'

import Link from 'next/link'
import { clsx } from 'clsx'
import { format } from 'date-fns'
import { useExperiments, type Experiment } from '@/lib/api'
import { StatusBadge } from '@/components/StatusBadge'
import { MetricCard } from '@/components/MetricCard'

// ===== Helper Functions =====

function formatDate(dateStr: string | null): string {
  if (!dateStr) return '-'
  return format(new Date(dateStr), 'MMM d, yyyy')
}

function formatPercent(value: number): string {
  const prefix = value >= 0 ? '+' : ''
  return `${prefix}${value.toFixed(1)}%`
}

// ===== Experiment Card Component =====

function ExperimentCard({ experiment }: { experiment: Experiment }) {
  const statusColors = {
    draft: 'border-gray-600',
    running: 'border-blue-500',
    completed: 'border-green-500',
    failed: 'border-red-500',
  }

  return (
    <div
      className={clsx(
        'rounded-lg border-l-4 bg-gray-800 p-4 transition-colors hover:bg-gray-750',
        statusColors[experiment.status]
      )}
    >
      <div className="flex items-start justify-between">
        <div>
          <h3 className="font-semibold text-white">{experiment.name}</h3>
          <p className="mt-1 text-sm text-gray-400">{experiment.hypothesis}</p>
        </div>
        <StatusBadge status={experiment.status} size="sm" />
      </div>

      {/* Dates */}
      <div className="mt-4 flex items-center gap-4 text-xs text-gray-500">
        <span>Created: {formatDate(experiment.createdAt)}</span>
        {experiment.startDate && <span>Started: {formatDate(experiment.startDate)}</span>}
        {experiment.endDate && <span>Ended: {formatDate(experiment.endDate)}</span>}
      </div>

      {/* Results (if completed) */}
      {experiment.results && (
        <div className="mt-4 grid grid-cols-3 gap-4 border-t border-gray-700 pt-4">
          <div>
            <p className="text-xs text-gray-500">Return</p>
            <p
              className={clsx(
                'font-semibold',
                experiment.results.totalReturn >= 0 ? 'text-profit' : 'text-loss'
              )}
            >
              {formatPercent(experiment.results.totalReturn)}
            </p>
          </div>
          <div>
            <p className="text-xs text-gray-500">Sharpe</p>
            <p className="font-semibold text-white">
              {experiment.results.sharpeRatio.toFixed(2)}
            </p>
          </div>
          <div>
            <p className="text-xs text-gray-500">Win Rate</p>
            <p className="font-semibold text-white">{experiment.results.winRate}%</p>
          </div>
        </div>
      )}

      {/* Conclusion (if completed) */}
      {experiment.results?.conclusion && (
        <div className="mt-3 rounded bg-gray-900/50 p-2">
          <p className="text-xs text-gray-400">
            <span className="font-medium">Conclusion: </span>
            {experiment.results.conclusion}
          </p>
        </div>
      )}

      {/* Actions */}
      <div className="mt-4 flex justify-end gap-2">
        {experiment.status === 'draft' && (
          <button className="rounded bg-emerald-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-emerald-700">
            Start Experiment
          </button>
        )}
        {experiment.status === 'running' && (
          <button className="rounded bg-yellow-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-yellow-700">
            Stop Experiment
          </button>
        )}
        <button className="rounded border border-gray-600 px-3 py-1.5 text-xs font-medium text-gray-300 hover:border-gray-500 hover:text-white">
          View Details
        </button>
      </div>
    </div>
  )
}

// ===== Main Page Component =====

export default function HypothesisLabPage() {
  const { data: experiments, isLoading, error } = useExperiments()

  // Calculate summary stats
  const stats = {
    total: experiments?.length || 0,
    running: experiments?.filter((e) => e.status === 'running').length || 0,
    completed: experiments?.filter((e) => e.status === 'completed').length || 0,
    successRate: (() => {
      const completed = experiments?.filter((e) => e.status === 'completed') || []
      if (completed.length === 0) return 0
      const successful = completed.filter((e) => (e.results?.totalReturn || 0) > 0).length
      return Math.round((successful / completed.length) * 100)
    })(),
  }

  if (error) {
    return (
      <div className="mx-auto max-w-7xl px-4 py-8">
        <div className="rounded-lg bg-red-900/20 p-4 text-red-400">
          Error loading experiments: {error.message}
        </div>
      </div>
    )
  }

  return (
    <div className="mx-auto max-w-7xl px-4 py-8 sm:px-6 lg:px-8">
      {/* Header */}
      <div className="mb-8 flex items-start justify-between">
        <div>
          <h1 className="text-3xl font-bold text-white">Hypothesis Lab</h1>
          <p className="mt-2 text-gray-400">
            Test and validate trading hypotheses before deploying to production
          </p>
        </div>
        <Link
          href="/hypothesis/new"
          className="flex items-center gap-2 rounded-lg bg-emerald-600 px-4 py-2 font-medium text-white transition-colors hover:bg-emerald-700"
        >
          <svg className="h-5 w-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
            <path
              strokeLinecap="round"
              strokeLinejoin="round"
              strokeWidth={2}
              d="M12 4v16m8-8H4"
            />
          </svg>
          New Experiment
        </Link>
      </div>

      {/* Summary Cards */}
      <div className="mb-8 grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <MetricCard label="Total Experiments" value={stats.total} format="number" variant="neutral" />
        <MetricCard label="Running" value={stats.running} format="number" variant="neutral" />
        <MetricCard label="Completed" value={stats.completed} format="number" variant="neutral" />
        <MetricCard
          label="Success Rate"
          value={`${stats.successRate}%`}
          variant={stats.successRate > 50 ? 'profit' : stats.successRate > 0 ? 'neutral' : 'loss'}
        />
      </div>

      {/* Filters */}
      <div className="mb-6 flex items-center gap-4">
        <button className="rounded-lg bg-gray-700 px-4 py-2 text-sm font-medium text-white">
          All
        </button>
        <button className="rounded-lg px-4 py-2 text-sm font-medium text-gray-400 hover:bg-gray-800 hover:text-white">
          Running
        </button>
        <button className="rounded-lg px-4 py-2 text-sm font-medium text-gray-400 hover:bg-gray-800 hover:text-white">
          Completed
        </button>
        <button className="rounded-lg px-4 py-2 text-sm font-medium text-gray-400 hover:bg-gray-800 hover:text-white">
          Draft
        </button>
      </div>

      {/* Loading State */}
      {isLoading && (
        <div className="space-y-4">
          {[...Array(3)].map((_, i) => (
            <div key={i} className="animate-pulse rounded-lg bg-gray-800 p-4">
              <div className="flex items-start justify-between">
                <div className="space-y-2">
                  <div className="h-5 w-48 rounded bg-gray-700" />
                  <div className="h-4 w-96 rounded bg-gray-700" />
                </div>
                <div className="h-6 w-20 rounded bg-gray-700" />
              </div>
              <div className="mt-4 h-4 w-64 rounded bg-gray-700" />
            </div>
          ))}
        </div>
      )}

      {/* Experiment List */}
      {!isLoading && experiments && experiments.length > 0 && (
        <div className="space-y-4">
          {experiments.map((experiment) => (
            <ExperimentCard key={experiment.id} experiment={experiment} />
          ))}
        </div>
      )}

      {/* Empty State */}
      {!isLoading && (!experiments || experiments.length === 0) && (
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
              d="M19.428 15.428a2 2 0 00-1.022-.547l-2.387-.477a6 6 0 00-3.86.517l-.318.158a6 6 0 01-3.86.517L6.05 15.21a2 2 0 00-1.806.547M8 4h8l-1 1v5.172a2 2 0 00.586 1.414l5 5c1.26 1.26.367 3.414-1.415 3.414H4.828c-1.782 0-2.674-2.154-1.414-3.414l5-5A2 2 0 009 10.172V5L8 4z"
            />
          </svg>
          <h3 className="mt-4 text-lg font-medium text-white">No experiments yet</h3>
          <p className="mt-2 text-gray-400">
            Create your first experiment to test a trading hypothesis
          </p>
          <Link
            href="/hypothesis/new"
            className="mt-4 inline-block rounded-lg bg-emerald-600 px-4 py-2 text-sm font-medium text-white hover:bg-emerald-700"
          >
            Create Experiment
          </Link>
        </div>
      )}

      {/* Info Section */}
      <div className="mt-12 rounded-lg border border-gray-700 bg-gray-800/50 p-6">
        <h3 className="mb-4 text-lg font-semibold text-white">How Hypothesis Lab Works</h3>
        <div className="grid gap-6 lg:grid-cols-3">
          <div>
            <div className="mb-2 flex h-10 w-10 items-center justify-center rounded-lg bg-blue-900/50">
              <span className="text-lg font-bold text-blue-400">1</span>
            </div>
            <h4 className="mb-1 font-medium text-white">Define Hypothesis</h4>
            <p className="text-sm text-gray-400">
              Clearly state your trading hypothesis and the strategy configuration to test it.
            </p>
          </div>
          <div>
            <div className="mb-2 flex h-10 w-10 items-center justify-center rounded-lg bg-yellow-900/50">
              <span className="text-lg font-bold text-yellow-400">2</span>
            </div>
            <h4 className="mb-1 font-medium text-white">Run Experiment</h4>
            <p className="text-sm text-gray-400">
              The system will paper trade your strategy and collect performance data.
            </p>
          </div>
          <div>
            <div className="mb-2 flex h-10 w-10 items-center justify-center rounded-lg bg-green-900/50">
              <span className="text-lg font-bold text-green-400">3</span>
            </div>
            <h4 className="mb-1 font-medium text-white">Analyze Results</h4>
            <p className="text-sm text-gray-400">
              Review metrics, validate or invalidate hypothesis, deploy successful strategies.
            </p>
          </div>
        </div>
      </div>
    </div>
  )
}
