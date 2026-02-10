'use client'

import { useEffect, useRef } from 'react'
import { createChart, type IChartApi, type ISeriesApi, ColorType } from 'lightweight-charts'
import { type LeaderboardEntry } from '@/stores/playback'

interface PlaybackEquityCurvesProps {
  equityCurves: Record<string, number[]>
  leaderboard: LeaderboardEntry[]
  timestamps: number[]
  height?: number
  selectedAgentId?: string | null
}

// Predefined colors for agent lines
const AGENT_COLORS = [
  '#10b981', '#3b82f6', '#f59e0b', '#ef4444', '#8b5cf6',
  '#ec4899', '#06b6d4', '#f97316', '#84cc16', '#6366f1',
  '#14b8a6', '#e11d48', '#a855f7', '#0ea5e9', '#eab308',
]

export function PlaybackEquityCurves({
  equityCurves,
  leaderboard,
  timestamps,
  height = 250,
  selectedAgentId,
}: PlaybackEquityCurvesProps) {
  const containerRef = useRef<HTMLDivElement>(null)
  const chartRef = useRef<IChartApi | null>(null)
  const seriesMapRef = useRef<Map<string, ISeriesApi<'Line'>>>(new Map())
  const prevLengthRef = useRef(0)

  // Initialize chart once
  useEffect(() => {
    if (!containerRef.current) return

    const chart = createChart(containerRef.current, {
      layout: {
        background: { type: ColorType.Solid, color: '#1f2937' },
        textColor: '#9ca3af',
      },
      grid: {
        vertLines: { color: '#374151' },
        horzLines: { color: '#374151' },
      },
      width: containerRef.current.clientWidth,
      height,
      timeScale: {
        timeVisible: true,
        secondsVisible: false,
        borderColor: '#374151',
      },
      rightPriceScale: {
        borderColor: '#374151',
      },
      crosshair: {
        mode: 0,
      },
    })

    chartRef.current = chart

    const resizeObserver = new ResizeObserver((entries) => {
      for (const entry of entries) {
        chart.applyOptions({ width: entry.contentRect.width })
      }
    })
    resizeObserver.observe(containerRef.current)

    return () => {
      resizeObserver.disconnect()
      chart.remove()
      chartRef.current = null
      seriesMapRef.current.clear()
    }
  }, [height])

  // Update data
  useEffect(() => {
    if (!chartRef.current || timestamps.length === 0) return

    const chart = chartRef.current
    const seriesMap = seriesMapRef.current

    // Use top 10 agents from leaderboard for line series
    const topAgents = leaderboard.slice(0, 10)

    for (let i = 0; i < topAgents.length; i++) {
      const agent = topAgents[i]
      const curve = equityCurves[agent.id]
      if (!curve || curve.length === 0) continue

      let series = seriesMap.get(agent.id)
      if (!series) {
        const color = AGENT_COLORS[i % AGENT_COLORS.length]
        series = chart.addLineSeries({
          color,
          lineWidth: (selectedAgentId === agent.id ? 3 : 2) as any,
          priceLineVisible: false,
          lastValueVisible: false,
        })
        seriesMap.set(agent.id, series)
      }

      // Build data from initial equity as percentage return
      const initial = curve[0] || 100000
      const data = curve.map((val, idx) => ({
        time: timestamps[idx] || timestamps[timestamps.length - 1],
        value: ((val - initial) / initial) * 100,
      }))

      series.setData(data as any[])

      // Highlight selected
      series.applyOptions({
        lineWidth: (selectedAgentId === agent.id ? 3 : 2) as any,
      })
    }

    // Scroll to latest
    chart.timeScale().scrollToRealTime()
    prevLengthRef.current = timestamps.length
  }, [equityCurves, leaderboard, timestamps, selectedAgentId])

  return (
    <div className="rounded-lg bg-gray-800 overflow-hidden">
      <div className="border-b border-gray-700 px-4 py-2.5">
        <h3 className="text-xs font-medium text-gray-400 uppercase tracking-wider">
          Equity Curves (% Return)
        </h3>
      </div>
      <div ref={containerRef} />
    </div>
  )
}
