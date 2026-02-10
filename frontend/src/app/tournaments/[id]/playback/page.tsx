'use client'

import { useEffect, useRef, useState, useCallback, useMemo } from 'react'
import { useParams, useSearchParams } from 'next/navigation'
import Link from 'next/link'
import {
  useTournament,
  usePlaybackMetadata,
  usePlaybackBars,
  type PlaybackBarData,
} from '@/lib/api'
import { usePlaybackStore, type PlaybackSpeed } from '@/stores/playback'
import { PlaybackControls } from '@/components/PlaybackControls'
import { PlaybackLeaderboard } from '@/components/PlaybackLeaderboard'
import { PlaybackTradeFeed } from '@/components/PlaybackTradeFeed'
import { PlaybackAgentDetail } from '@/components/PlaybackAgentDetail'
import { PlaybackCandlestickChart } from '@/components/Charts/PlaybackCandlestickChart'
import { PlaybackEquityCurves } from '@/components/Charts/PlaybackEquityCurves'

const BATCH_SIZE = 50

export default function PlaybackPage() {
  const params = useParams()
  const searchParams = useSearchParams()
  const tournamentId = params.id as string
  const genNum = parseInt(searchParams.get('gen') || '1')

  const { data: tournament } = useTournament(tournamentId)
  const { data: metadata } = usePlaybackMetadata(tournamentId, genNum)

  const store = usePlaybackStore()

  // Batch fetching state
  const [fetchFrom, setFetchFrom] = useState(0)
  const [fetchTo, setFetchTo] = useState(BATCH_SIZE)
  const [allBarsLoaded, setAllBarsLoaded] = useState(false)
  const barsBufferRef = useRef<PlaybackBarData[]>([])
  const playbackIndexRef = useRef(0)
  const timerRef = useRef<ReturnType<typeof setInterval> | null>(null)
  const [selectedAgent, setSelectedAgent] = useState<string | null>(null)

  // Fetch bars in batches
  const { data: barsData } = usePlaybackBars(
    tournamentId,
    genNum,
    fetchFrom,
    fetchTo,
    !allBarsLoaded
  )

  // Initialize store when metadata arrives
  useEffect(() => {
    if (!metadata || metadata.total_bars === 0) return
    store.initialize({
      totalBars: metadata.total_bars,
      symbols: metadata.symbols,
      agents: metadata.agents,
    })
  }, [metadata])

  // Buffer fetched bars
  useEffect(() => {
    if (!barsData || barsData.bars.length === 0) return

    barsBufferRef.current = [...barsBufferRef.current, ...barsData.bars]

    // Check if we need more
    if (barsBufferRef.current.length >= (metadata?.total_bars || 0)) {
      setAllBarsLoaded(true)
    } else {
      // Fetch next batch
      setFetchFrom(fetchTo)
      setFetchTo(fetchTo + BATCH_SIZE)
    }

    // If we just got the first batch and status is loading, mark as paused (ready)
    if (store.status === 'loading' && barsBufferRef.current.length > 0) {
      store.pause()
    }
  }, [barsData])

  // Playback engine
  const tickPlayback = useCallback(() => {
    const idx = playbackIndexRef.current
    const buffer = barsBufferRef.current

    if (idx >= buffer.length) {
      // Wait for more data or complete
      if (allBarsLoaded) {
        store.pause()
      }
      return
    }

    store.appendBar(buffer[idx])
    playbackIndexRef.current = idx + 1
  }, [allBarsLoaded, store])

  // Start/stop timer when play/pause
  useEffect(() => {
    if (store.status === 'playing') {
      if (timerRef.current) clearInterval(timerRef.current)
      const interval = Math.max(50, 1000 / store.speed)
      timerRef.current = setInterval(tickPlayback, interval)
    } else {
      if (timerRef.current) {
        clearInterval(timerRef.current)
        timerRef.current = null
      }
    }

    return () => {
      if (timerRef.current) clearInterval(timerRef.current)
    }
  }, [store.status, store.speed, tickPlayback])

  // Handle speed change while playing
  useEffect(() => {
    if (store.status === 'playing' && timerRef.current) {
      clearInterval(timerRef.current)
      const interval = Math.max(50, 1000 / store.speed)
      timerRef.current = setInterval(tickPlayback, interval)
    }
  }, [store.speed])

  // Handle seek
  const handleSeek = useCallback((barIndex: number) => {
    // Rebuild state from bar 0 to barIndex
    const buffer = barsBufferRef.current
    if (barIndex >= buffer.length) return

    // Reset store
    if (metadata) {
      store.initialize({
        totalBars: metadata.total_bars,
        symbols: metadata.symbols,
        agents: metadata.agents,
      })
    }

    // Replay up to barIndex
    for (let i = 0; i <= barIndex; i++) {
      store.appendBar(buffer[i])
    }
    playbackIndexRef.current = barIndex + 1
    store.pause()
  }, [metadata, store])

  // Handle play
  const handlePlay = useCallback(() => {
    if (store.status === 'complete') {
      // Restart from beginning
      handleSeek(0)
    }
    store.play()
  }, [store, handleSeek])

  // Build timestamps array for equity curves
  const timestamps = useMemo(() => {
    const firstSymbol = store.symbols[0]
    if (!firstSymbol || !store.candles[firstSymbol]) return []
    return store.candles[firstSymbol].map((c) => c.time)
  }, [store.candles, store.symbols])

  // Selected agent data for detail panel
  const selectedAgentEntry = useMemo(() => {
    if (!selectedAgent) return null
    return store.leaderboard.find((e) => e.id === selectedAgent) || null
  }, [selectedAgent, store.leaderboard])

  const selectedAgentRank = useMemo(() => {
    if (!selectedAgent) return 0
    const idx = store.leaderboard.findIndex((e) => e.id === selectedAgent)
    return idx >= 0 ? idx + 1 : 0
  }, [selectedAgent, store.leaderboard])

  // Primary symbol for candlestick chart
  const primarySymbol = store.symbols[0] || ''

  // Loading state
  if (!tournament || !metadata) {
    return (
      <div className="mx-auto max-w-7xl px-4 py-8 sm:px-6 lg:px-8">
        <div className="animate-pulse space-y-6">
          <div className="h-8 w-64 rounded bg-gray-700" />
          <div className="h-96 rounded-lg bg-gray-800" />
        </div>
      </div>
    )
  }

  if (metadata.total_bars === 0) {
    return (
      <div className="mx-auto max-w-7xl px-4 py-8 sm:px-6 lg:px-8">
        <div className="rounded-lg bg-gray-800 py-12 text-center">
          <p className="text-lg text-gray-400">No playback data available for this generation</p>
          <Link
            href={`/tournaments/${tournamentId}`}
            className="mt-4 inline-block rounded-lg bg-gray-700 px-4 py-2 text-sm text-white hover:bg-gray-600"
          >
            Back to Tournament
          </Link>
        </div>
      </div>
    )
  }

  return (
    <div className="mx-auto max-w-7xl px-4 py-4 sm:px-6 lg:px-8">
      {/* Header */}
      <div className="mb-4 flex items-center justify-between">
        <div className="flex items-center gap-3">
          <Link
            href={`/tournaments/${tournamentId}`}
            className="rounded-lg border border-gray-600 px-3 py-1.5 text-sm text-gray-300 transition-colors hover:border-gray-500 hover:text-white"
          >
            Back
          </Link>
          <div>
            <h1 className="text-lg font-bold text-white">
              {tournament.name}
              <span className="ml-2 text-sm font-normal text-gray-400">
                Gen {genNum}
              </span>
            </h1>
          </div>
        </div>
      </div>

      {/* Controls */}
      <div className="mb-4 rounded-lg bg-gray-800 p-4">
        <PlaybackControls
          status={store.status}
          currentBarIndex={store.currentBarIndex}
          totalBars={store.totalBars}
          speed={store.speed}
          onPlay={handlePlay}
          onPause={() => store.pause()}
          onSpeedChange={(s: PlaybackSpeed) => store.setSpeed(s)}
          onSeek={handleSeek}
        />
      </div>

      {/* Main content */}
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
        {/* Left column: Charts */}
        <div className="lg:col-span-2 space-y-4">
          {/* Candlestick chart */}
          {primarySymbol && (
            <PlaybackCandlestickChart
              candles={store.candles[primarySymbol] || []}
              trades={store.trades}
              symbol={primarySymbol}
              height={350}
            />
          )}

          {/* Equity curves */}
          <PlaybackEquityCurves
            equityCurves={store.equityCurves}
            leaderboard={store.leaderboard}
            timestamps={timestamps}
            height={250}
            selectedAgentId={selectedAgent}
          />
        </div>

        {/* Right column: Leaderboard + Agent Detail / Trade Feed */}
        <div className="space-y-4">
          <PlaybackLeaderboard
            entries={store.leaderboard}
            onAgentClick={setSelectedAgent}
            selectedAgentId={selectedAgent}
          />
          {selectedAgentEntry ? (
            <PlaybackAgentDetail
              agent={selectedAgentEntry}
              equityCurve={store.equityCurves[selectedAgent!] || []}
              trades={store.trades}
              rank={selectedAgentRank}
              onClose={() => setSelectedAgent(null)}
            />
          ) : (
            <PlaybackTradeFeed trades={store.trades} />
          )}
        </div>
      </div>
    </div>
  )
}
