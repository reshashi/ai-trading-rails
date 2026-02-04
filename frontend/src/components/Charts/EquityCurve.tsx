'use client'

import { useEffect, useRef, useState } from 'react'
import { createChart, ColorType, LineStyle, type IChartApi } from 'lightweight-charts'
import type { EquityPoint } from '@/lib/api'

interface EquityCurveProps {
  data: EquityPoint[]
  height?: number
  showLegend?: boolean
  showPnL?: boolean
  className?: string
}

export function EquityCurve({
  data,
  height = 300,
  showLegend = true,
  showPnL = false,
  className,
}: EquityCurveProps) {
  const chartContainerRef = useRef<HTMLDivElement>(null)
  const chartRef = useRef<IChartApi | null>(null)
  const [hoveredData, setHoveredData] = useState<{
    time: string
    equity: number
    pnl: number
  } | null>(null)

  useEffect(() => {
    if (!chartContainerRef.current || data.length === 0) return

    // Create chart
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
      height,
      rightPriceScale: {
        borderColor: '#374151',
        scaleMargins: {
          top: 0.1,
          bottom: 0.1,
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

    // Prepare data for chart
    const chartData = data.map((point) => ({
      time: point.timestamp.split('T')[0] as string,
      value: point.equity,
    }))

    // Create equity line series
    const equitySeries = chart.addLineSeries({
      color: '#10b981',
      lineWidth: 2,
      crosshairMarkerVisible: true,
      crosshairMarkerRadius: 4,
      crosshairMarkerBackgroundColor: '#10b981',
      priceFormat: {
        type: 'price',
        precision: 2,
        minMove: 0.01,
      },
    })

    equitySeries.setData(chartData)

    // Add area below the line
    const areaSeries = chart.addAreaSeries({
      topColor: 'rgba(16, 185, 129, 0.3)',
      bottomColor: 'rgba(16, 185, 129, 0.0)',
      lineColor: 'transparent',
    })

    areaSeries.setData(chartData)

    // Add P&L line if enabled
    if (showPnL) {
      const pnlData = data.map((point) => ({
        time: point.timestamp.split('T')[0] as string,
        value: point.pnl,
      }))

      const pnlSeries = chart.addLineSeries({
        color: '#6366f1',
        lineWidth: 1,
        lineStyle: LineStyle.Dashed,
        priceFormat: {
          type: 'price',
          precision: 2,
          minMove: 0.01,
        },
      })

      pnlSeries.setData(pnlData)
    }

    // Subscribe to crosshair move
    chart.subscribeCrosshairMove((param) => {
      if (param.time) {
        const timeStr = param.time as string
        const point = data.find((p) => p.timestamp.split('T')[0] === timeStr)
        if (point) {
          setHoveredData({
            time: timeStr,
            equity: point.equity,
            pnl: point.pnl,
          })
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
  }, [data, height, showPnL])

  if (data.length === 0) {
    return (
      <div
        className={`flex items-center justify-center rounded-lg bg-gray-800 ${className}`}
        style={{ height }}
      >
        <p className="text-gray-400">No equity data available</p>
      </div>
    )
  }

  // Calculate stats
  const startEquity = data[0].equity
  const endEquity = data[data.length - 1].equity
  const totalReturn = ((endEquity - startEquity) / startEquity) * 100
  const maxEquity = Math.max(...data.map((d) => d.equity))
  const minEquity = Math.min(...data.map((d) => d.equity))

  return (
    <div className={className}>
      {showLegend && (
        <div className="mb-3 flex items-center justify-between">
          <div className="flex items-center gap-4">
            <div className="flex items-center gap-2">
              <div className="h-0.5 w-4 bg-profit" />
              <span className="text-xs text-gray-400">Equity</span>
            </div>
            {showPnL && (
              <div className="flex items-center gap-2">
                <div className="h-0.5 w-4 border-b border-dashed border-indigo-500" />
                <span className="text-xs text-gray-400">P&L</span>
              </div>
            )}
          </div>

          {hoveredData ? (
            <div className="flex items-center gap-4 text-sm">
              <span className="text-gray-400">{hoveredData.time}</span>
              <span className="text-white">
                ${hoveredData.equity.toLocaleString('en-US', { minimumFractionDigits: 2 })}
              </span>
              <span className={hoveredData.pnl >= 0 ? 'text-profit' : 'text-loss'}>
                {hoveredData.pnl >= 0 ? '+' : ''}$
                {hoveredData.pnl.toLocaleString('en-US', { minimumFractionDigits: 2 })}
              </span>
            </div>
          ) : (
            <div className="flex items-center gap-4 text-sm">
              <span className={totalReturn >= 0 ? 'text-profit' : 'text-loss'}>
                {totalReturn >= 0 ? '+' : ''}
                {totalReturn.toFixed(2)}%
              </span>
              <span className="text-gray-400">
                High: ${maxEquity.toLocaleString('en-US', { maximumFractionDigits: 0 })}
              </span>
              <span className="text-gray-400">
                Low: ${minEquity.toLocaleString('en-US', { maximumFractionDigits: 0 })}
              </span>
            </div>
          )}
        </div>
      )}

      <div ref={chartContainerRef} className="rounded-lg bg-gray-800/50" />
    </div>
  )
}
