'use client'

import { useEffect, useRef, useState } from 'react'
import {
  createChart,
  ColorType,
  LineStyle,
  type IChartApi,
  type CandlestickData,
  type Time,
} from 'lightweight-charts'

// ===== Types =====

export interface CandleData {
  time: string // ISO date string or YYYY-MM-DD
  open: number
  high: number
  low: number
  close: number
  volume?: number
}

export interface Overlay {
  type: 'sma' | 'ema' | 'bb' | 'line'
  period?: number
  color?: string
  data?: { time: string; value: number }[]
}

export interface Marker {
  time: string
  position: 'aboveBar' | 'belowBar' | 'inBar'
  color: string
  shape: 'circle' | 'square' | 'arrowUp' | 'arrowDown'
  text: string
}

interface PriceChartProps {
  data: CandleData[]
  overlays?: Overlay[]
  markers?: Marker[]
  height?: number
  showVolume?: boolean
  symbol?: string
  className?: string
}

// ===== Helper Functions =====

// Simple Moving Average
function calculateSMA(data: CandleData[], period: number): { time: string; value: number }[] {
  const result: { time: string; value: number }[] = []

  for (let i = period - 1; i < data.length; i++) {
    let sum = 0
    for (let j = 0; j < period; j++) {
      sum += data[i - j].close
    }
    result.push({
      time: data[i].time,
      value: sum / period,
    })
  }

  return result
}

// Exponential Moving Average
function calculateEMA(data: CandleData[], period: number): { time: string; value: number }[] {
  const result: { time: string; value: number }[] = []
  const multiplier = 2 / (period + 1)

  // First EMA is SMA
  let sum = 0
  for (let i = 0; i < period; i++) {
    sum += data[i].close
  }
  let ema = sum / period
  result.push({ time: data[period - 1].time, value: ema })

  // Calculate remaining EMAs
  for (let i = period; i < data.length; i++) {
    ema = (data[i].close - ema) * multiplier + ema
    result.push({ time: data[i].time, value: ema })
  }

  return result
}

// Bollinger Bands
function calculateBB(
  data: CandleData[],
  period: number
): { upper: { time: string; value: number }[]; lower: { time: string; value: number }[] } {
  const upper: { time: string; value: number }[] = []
  const lower: { time: string; value: number }[] = []

  for (let i = period - 1; i < data.length; i++) {
    const slice = data.slice(i - period + 1, i + 1)
    const mean = slice.reduce((sum, d) => sum + d.close, 0) / period
    const variance =
      slice.reduce((sum, d) => sum + Math.pow(d.close - mean, 2), 0) / period
    const stdDev = Math.sqrt(variance)

    upper.push({ time: data[i].time, value: mean + stdDev * 2 })
    lower.push({ time: data[i].time, value: mean - stdDev * 2 })
  }

  return { upper, lower }
}

// ===== Component =====

export function PriceChart({
  data,
  overlays = [],
  markers = [],
  height = 400,
  showVolume = true,
  symbol,
  className,
}: PriceChartProps) {
  const chartContainerRef = useRef<HTMLDivElement>(null)
  const chartRef = useRef<IChartApi | null>(null)
  const [hoveredData, setHoveredData] = useState<CandleData | null>(null)

  useEffect(() => {
    if (!chartContainerRef.current || data.length === 0) return

    const chart = createChart(chartContainerRef.current, {
      layout: {
        background: { type: ColorType.Solid, color: 'transparent' },
        textColor: '#9ca3af',
      },
      grid: {
        vertLines: { color: '#374151', style: LineStyle.Dotted },
        horzLines: { color: '#374151', style: LineStyle.Dotted },
      },
      width: chartContainerRef.current.clientWidth,
      height: showVolume ? height - 80 : height,
      rightPriceScale: {
        borderColor: '#374151',
        scaleMargins: {
          top: 0.1,
          bottom: showVolume ? 0.2 : 0.1,
        },
      },
      timeScale: {
        borderColor: '#374151',
        timeVisible: true,
        secondsVisible: false,
      },
      crosshair: {
        vertLine: {
          color: '#6b7280',
          labelBackgroundColor: '#1f2937',
        },
        horzLine: {
          color: '#6b7280',
          labelBackgroundColor: '#1f2937',
        },
      },
    })

    chartRef.current = chart

    // Format data for chart
    const candleData: CandlestickData<Time>[] = data.map((d) => ({
      time: d.time.split('T')[0] as Time,
      open: d.open,
      high: d.high,
      low: d.low,
      close: d.close,
    }))

    // Create candlestick series
    const candlestickSeries = chart.addCandlestickSeries({
      upColor: '#10b981',
      downColor: '#ef4444',
      borderUpColor: '#10b981',
      borderDownColor: '#ef4444',
      wickUpColor: '#10b981',
      wickDownColor: '#ef4444',
    })

    candlestickSeries.setData(candleData)

    // Add markers
    if (markers.length > 0) {
      candlestickSeries.setMarkers(
        markers.map((m) => ({
          time: m.time.split('T')[0] as Time,
          position: m.position,
          color: m.color,
          shape: m.shape,
          text: m.text,
        }))
      )
    }

    // Add overlays
    overlays.forEach((overlay, index) => {
      const defaultColors = ['#6366f1', '#f59e0b', '#ec4899', '#8b5cf6']
      const color = overlay.color || defaultColors[index % defaultColors.length]

      if (overlay.type === 'sma' && overlay.period) {
        const smaData = calculateSMA(data, overlay.period)
        const smaSeries = chart.addLineSeries({
          color,
          lineWidth: 1,
          crosshairMarkerVisible: false,
        })
        smaSeries.setData(
          smaData.map((d) => ({ time: d.time.split('T')[0] as Time, value: d.value }))
        )
      }

      if (overlay.type === 'ema' && overlay.period) {
        const emaData = calculateEMA(data, overlay.period)
        const emaSeries = chart.addLineSeries({
          color,
          lineWidth: 1,
          crosshairMarkerVisible: false,
        })
        emaSeries.setData(
          emaData.map((d) => ({ time: d.time.split('T')[0] as Time, value: d.value }))
        )
      }

      if (overlay.type === 'bb' && overlay.period) {
        const { upper, lower } = calculateBB(data, overlay.period)

        const upperSeries = chart.addLineSeries({
          color,
          lineWidth: 1,
          lineStyle: LineStyle.Dashed,
          crosshairMarkerVisible: false,
        })
        upperSeries.setData(
          upper.map((d) => ({ time: d.time.split('T')[0] as Time, value: d.value }))
        )

        const lowerSeries = chart.addLineSeries({
          color,
          lineWidth: 1,
          lineStyle: LineStyle.Dashed,
          crosshairMarkerVisible: false,
        })
        lowerSeries.setData(
          lower.map((d) => ({ time: d.time.split('T')[0] as Time, value: d.value }))
        )
      }

      if (overlay.type === 'line' && overlay.data) {
        const lineSeries = chart.addLineSeries({
          color,
          lineWidth: 1,
          crosshairMarkerVisible: false,
        })
        lineSeries.setData(
          overlay.data.map((d) => ({ time: d.time.split('T')[0] as Time, value: d.value }))
        )
      }
    })

    // Add volume histogram if enabled
    if (showVolume) {
      const volumeData = data.map((d) => ({
        time: d.time.split('T')[0] as Time,
        value: d.volume || 0,
        color: d.close >= d.open ? 'rgba(16, 185, 129, 0.5)' : 'rgba(239, 68, 68, 0.5)',
      }))

      const volumeSeries = chart.addHistogramSeries({
        priceFormat: {
          type: 'volume',
        },
        priceScaleId: 'volume',
      })

      chart.priceScale('volume').applyOptions({
        scaleMargins: {
          top: 0.8,
          bottom: 0,
        },
      })

      volumeSeries.setData(volumeData)
    }

    // Subscribe to crosshair move
    chart.subscribeCrosshairMove((param) => {
      if (param.time) {
        const timeStr = param.time as string
        const point = data.find((d) => d.time.split('T')[0] === timeStr)
        if (point) {
          setHoveredData(point)
        }
      } else {
        setHoveredData(null)
      }
    })

    // Fit content
    chart.timeScale().fitContent()

    // Handle resize
    const handleResize = () => {
      if (chartContainerRef.current) {
        chart.applyOptions({ width: chartContainerRef.current.clientWidth })
      }
    }

    window.addEventListener('resize', handleResize)

    return () => {
      window.removeEventListener('resize', handleResize)
      chart.remove()
    }
  }, [data, overlays, markers, height, showVolume])

  if (data.length === 0) {
    return (
      <div
        className={`flex items-center justify-center rounded-lg bg-gray-800 ${className}`}
        style={{ height }}
      >
        <p className="text-gray-400">No price data available</p>
      </div>
    )
  }

  // Calculate summary stats
  const latestData = hoveredData || data[data.length - 1]
  const priceChange = latestData.close - latestData.open
  const priceChangePercent = (priceChange / latestData.open) * 100

  return (
    <div className={className}>
      {/* Header */}
      <div className="mb-3 flex items-center justify-between">
        <div className="flex items-center gap-4">
          {symbol && <span className="text-lg font-semibold text-white">{symbol}</span>}
          <span className="text-2xl font-bold text-white">
            ${latestData.close.toFixed(2)}
          </span>
          <span className={priceChange >= 0 ? 'text-profit' : 'text-loss'}>
            {priceChange >= 0 ? '+' : ''}
            {priceChange.toFixed(2)} ({priceChangePercent >= 0 ? '+' : ''}
            {priceChangePercent.toFixed(2)}%)
          </span>
        </div>

        <div className="flex items-center gap-4 text-sm text-gray-400">
          <span>O: {latestData.open.toFixed(2)}</span>
          <span>H: {latestData.high.toFixed(2)}</span>
          <span>L: {latestData.low.toFixed(2)}</span>
          <span>C: {latestData.close.toFixed(2)}</span>
          {latestData.volume && (
            <span>V: {(latestData.volume / 1000000).toFixed(2)}M</span>
          )}
        </div>
      </div>

      {/* Chart */}
      <div ref={chartContainerRef} className="rounded-lg bg-gray-800/50" />

      {/* Overlay Legend */}
      {overlays.length > 0 && (
        <div className="mt-2 flex items-center gap-4">
          {overlays.map((overlay, index) => {
            const defaultColors = ['#6366f1', '#f59e0b', '#ec4899', '#8b5cf6']
            const color = overlay.color || defaultColors[index % defaultColors.length]
            const label =
              overlay.type === 'sma'
                ? `SMA(${overlay.period})`
                : overlay.type === 'ema'
                  ? `EMA(${overlay.period})`
                  : overlay.type === 'bb'
                    ? `BB(${overlay.period})`
                    : 'Line'

            return (
              <div key={index} className="flex items-center gap-2">
                <div
                  className="h-0.5 w-4"
                  style={{
                    backgroundColor: color,
                    borderStyle: overlay.type === 'bb' ? 'dashed' : 'solid',
                  }}
                />
                <span className="text-xs text-gray-400">{label}</span>
              </div>
            )
          })}
        </div>
      )}
    </div>
  )
}

// Generate sample candle data for testing
export function generateSampleCandleData(days: number = 60): CandleData[] {
  const data: CandleData[] = []
  let price = 450 // Starting price (e.g., SPY)

  for (let i = days; i >= 0; i--) {
    const date = new Date()
    date.setDate(date.getDate() - i)

    const volatility = 0.02
    const drift = 0.0003

    const change = (Math.random() - 0.5) * 2 * volatility + drift
    const open = price
    const close = price * (1 + change)
    const high = Math.max(open, close) * (1 + Math.random() * 0.01)
    const low = Math.min(open, close) * (1 - Math.random() * 0.01)
    const volume = Math.floor(Math.random() * 50000000 + 20000000)

    data.push({
      time: date.toISOString().split('T')[0],
      open: Math.round(open * 100) / 100,
      high: Math.round(high * 100) / 100,
      low: Math.round(low * 100) / 100,
      close: Math.round(close * 100) / 100,
      volume,
    })

    price = close
  }

  return data
}
