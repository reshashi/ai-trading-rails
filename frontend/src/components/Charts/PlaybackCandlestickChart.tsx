'use client'

import { useEffect, useRef, useCallback } from 'react'
import { createChart, type IChartApi, type ISeriesApi, ColorType } from 'lightweight-charts'
import { type CandleData, type TradeEntry } from '@/stores/playback'

interface PlaybackCandlestickChartProps {
  candles: CandleData[]
  trades: TradeEntry[]
  symbol: string
  height?: number
}

export function PlaybackCandlestickChart({
  candles,
  trades,
  symbol,
  height = 350,
}: PlaybackCandlestickChartProps) {
  const containerRef = useRef<HTMLDivElement>(null)
  const chartRef = useRef<IChartApi | null>(null)
  const seriesRef = useRef<ISeriesApi<'Candlestick'> | null>(null)
  const prevCandleCountRef = useRef(0)

  // Initialize chart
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

    const series = chart.addCandlestickSeries({
      upColor: '#10b981',
      downColor: '#ef4444',
      borderDownColor: '#ef4444',
      borderUpColor: '#10b981',
      wickDownColor: '#ef4444',
      wickUpColor: '#10b981',
    })

    chartRef.current = chart
    seriesRef.current = series
    prevCandleCountRef.current = 0

    // Handle resize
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
      seriesRef.current = null
    }
  }, [height])

  // Update data incrementally
  useEffect(() => {
    if (!seriesRef.current || candles.length === 0) return

    const prevCount = prevCandleCountRef.current
    if (candles.length > prevCount) {
      if (prevCount === 0) {
        // First load: set all data
        seriesRef.current.setData(candles as any)
      } else {
        // Incremental: update last candle
        const lastCandle = candles[candles.length - 1]
        seriesRef.current.update(lastCandle as any)
      }
      prevCandleCountRef.current = candles.length

      // Auto-scroll to latest
      if (chartRef.current) {
        chartRef.current.timeScale().scrollToRealTime()
      }
    }
  }, [candles])

  // Add trade markers
  useEffect(() => {
    if (!seriesRef.current || trades.length === 0) return

    const markers = trades
      .filter((t) => {
        // Only show trades for this symbol or underlying
        const tradeSymbol = t.symbol.split('_')[0] // Extract underlying from option key
        return tradeSymbol === symbol || t.symbol === symbol
      })
      .slice(-20) // Last 20 trades
      .map((t) => {
        const isBuy = t.side === 'BUY'
        const isOption = t.isOption

        let text = isBuy ? 'B' : 'S'
        if (isOption) {
          text = t.optionType === 'CALL' ? 'C' : 'P'
        }

        // Find the candle timestamp for this bar
        const candleIdx = Math.min(t.barIndex, candles.length - 1)
        if (candleIdx < 0) return null

        return {
          time: candles[candleIdx]?.time,
          position: isBuy ? ('belowBar' as const) : ('aboveBar' as const),
          color: isBuy ? '#10b981' : '#ef4444',
          shape: isBuy ? ('arrowUp' as const) : ('arrowDown' as const),
          text,
        }
      })
      .filter(Boolean)

    if (markers.length > 0) {
      seriesRef.current.setMarkers(markers as any[])
    }
  }, [trades, candles, symbol])

  return (
    <div className="rounded-lg bg-gray-800 overflow-hidden">
      <div className="border-b border-gray-700 px-4 py-2.5 flex items-center justify-between">
        <h3 className="text-xs font-medium text-gray-400 uppercase tracking-wider">
          {symbol} Price
        </h3>
        {candles.length > 0 && (
          <span className="text-sm font-medium text-white tabular-nums">
            ${candles[candles.length - 1].close.toFixed(2)}
          </span>
        )}
      </div>
      <div ref={containerRef} />
    </div>
  )
}
