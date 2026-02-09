'use client'

import { useState, useMemo } from 'react'
import Link from 'next/link'
import { clsx } from 'clsx'
import { useTournaments, type Tournament } from '@/lib/api'
import { TournamentCard } from '@/components/TournamentCard'

type FilterTab = 'all' | 'running' | 'completed' | 'pending'

const filterTabs: { key: FilterTab; label: string }[] = [
  { key: 'all', label: 'All' },
  { key: 'running', label: 'Running' },
  { key: 'completed', label: 'Completed' },
  { key: 'pending', label: 'Pending' },
]

export default function TournamentsPage() {
  const { data: tournaments, isLoading, error } = useTournaments()
  const [activeFilter, setActiveFilter] = useState<FilterTab>('all')

  const filteredTournaments = useMemo(() => {
    if (!tournaments) return []
    if (activeFilter === 'all') return tournaments
    return tournaments.filter((t: Tournament) => t.status === activeFilter)
  }, [tournaments, activeFilter])

  // Summary stats
  const stats = useMemo(() => {
    if (!tournaments) return { total: 0, running: 0, completed: 0, pending: 0 }
    return {
      total: tournaments.length,
      running: tournaments.filter((t: Tournament) => t.status === 'running').length,
      completed: tournaments.filter((t: Tournament) => t.status === 'completed').length,
      pending: tournaments.filter((t: Tournament) => t.status === 'pending' || t.status === 'paused').length,
    }
  }, [tournaments])

  if (error) {
    return (
      <div className="mx-auto max-w-7xl px-4 py-8">
        <div className="rounded-lg bg-red-900/20 p-4 text-red-400">
          Error loading tournaments: {error.message}
        </div>
      </div>
    )
  }

  return (
    <div className="mx-auto max-w-7xl px-4 py-8 sm:px-6 lg:px-8">
      {/* Header */}
      <div className="mb-8 flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h1 className="text-3xl font-bold text-white">Tournaments</h1>
          <p className="mt-2 text-gray-400">
            Evolutionary trading tournaments &mdash; spawn, compete, evolve
          </p>
        </div>
        <Link
          href="/tournaments/new"
          className="inline-flex items-center gap-2 rounded-lg bg-emerald-600 px-5 py-2.5 text-sm font-medium text-white transition-colors hover:bg-emerald-700"
        >
          <svg className="h-4 w-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
            <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M12 4v16m8-8H4" />
          </svg>
          New Tournament
        </Link>
      </div>

      {/* Summary Stats */}
      <div className="mb-6 grid grid-cols-2 gap-3 sm:grid-cols-4">
        <div className="rounded-lg bg-gray-800 p-3">
          <p className="text-xs text-gray-400">Total</p>
          <p className="text-xl font-bold text-white">{stats.total}</p>
        </div>
        <div className="rounded-lg bg-gray-800 p-3">
          <p className="text-xs text-gray-400">Running</p>
          <p className="text-xl font-bold text-emerald-400">{stats.running}</p>
        </div>
        <div className="rounded-lg bg-gray-800 p-3">
          <p className="text-xs text-gray-400">Completed</p>
          <p className="text-xl font-bold text-blue-400">{stats.completed}</p>
        </div>
        <div className="rounded-lg bg-gray-800 p-3">
          <p className="text-xs text-gray-400">Pending</p>
          <p className="text-xl font-bold text-gray-400">{stats.pending}</p>
        </div>
      </div>

      {/* Filter Tabs */}
      <div className="mb-6 flex items-center gap-1 rounded-lg bg-gray-800 p-1 w-fit">
        {filterTabs.map((tab) => (
          <button
            key={tab.key}
            onClick={() => setActiveFilter(tab.key)}
            className={clsx(
              'rounded-md px-4 py-1.5 text-sm font-medium transition-colors',
              activeFilter === tab.key
                ? 'bg-gray-700 text-white'
                : 'text-gray-400 hover:text-white'
            )}
          >
            {tab.label}
            {tab.key !== 'all' && tournaments && (
              <span className="ml-1.5 text-xs text-gray-500">
                {tab.key === 'running' ? stats.running :
                 tab.key === 'completed' ? stats.completed :
                 stats.pending}
              </span>
            )}
          </button>
        ))}
      </div>

      {/* Loading State */}
      {isLoading && !tournaments && (
        <div className="grid gap-4 sm:grid-cols-2">
          {[...Array(4)].map((_, i) => (
            <div key={i} className="animate-pulse rounded-lg bg-gray-800 p-5">
              <div className="flex items-center justify-between">
                <div className="h-5 w-40 rounded bg-gray-700" />
                <div className="h-5 w-16 rounded-full bg-gray-700" />
              </div>
              <div className="mt-3 h-10 w-full rounded bg-gray-700" />
              <div className="mt-3 flex gap-2">
                <div className="h-5 w-12 rounded bg-gray-700" />
                <div className="h-5 w-12 rounded bg-gray-700" />
              </div>
              <div className="mt-4 h-2 w-full rounded-full bg-gray-700" />
              <div className="mt-4 grid grid-cols-3 gap-3">
                <div className="h-10 rounded bg-gray-700" />
                <div className="h-10 rounded bg-gray-700" />
                <div className="h-10 rounded bg-gray-700" />
              </div>
            </div>
          ))}
        </div>
      )}

      {/* Tournament Grid */}
      {!isLoading && filteredTournaments.length > 0 && (
        <div className="grid gap-4 sm:grid-cols-2">
          {filteredTournaments.map((tournament: Tournament) => (
            <TournamentCard key={tournament.id} tournament={tournament} />
          ))}
        </div>
      )}

      {/* Empty State */}
      {!isLoading && filteredTournaments.length === 0 && (
        <div className="rounded-lg bg-gray-800 py-16 text-center">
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
          <h3 className="mt-4 text-lg font-medium text-white">
            {activeFilter === 'all'
              ? 'No tournaments yet'
              : `No ${activeFilter} tournaments`}
          </h3>
          <p className="mt-2 text-gray-400">
            {activeFilter === 'all'
              ? 'Create your first evolutionary tournament to get started.'
              : 'Try a different filter to see more tournaments.'}
          </p>
          {activeFilter === 'all' && (
            <Link
              href="/tournaments/new"
              className="mt-6 inline-flex items-center gap-2 rounded-lg bg-emerald-600 px-5 py-2.5 text-sm font-medium text-white transition-colors hover:bg-emerald-700"
            >
              <svg className="h-4 w-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M12 4v16m8-8H4" />
              </svg>
              New Tournament
            </Link>
          )}
        </div>
      )}
    </div>
  )
}
