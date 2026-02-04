'use client'

import { clsx } from 'clsx'

interface MetricCardProps {
  label: string
  value: string | number
  change?: number
  changeLabel?: string
  format?: 'number' | 'percent' | 'currency' | 'text'
  size?: 'sm' | 'md' | 'lg'
  variant?: 'default' | 'profit' | 'loss' | 'neutral'
  icon?: React.ReactNode
  className?: string
}

function formatValue(value: string | number, format: MetricCardProps['format']): string {
  if (typeof value === 'string') return value

  switch (format) {
    case 'percent':
      return `${value >= 0 ? '+' : ''}${value.toFixed(1)}%`
    case 'currency':
      return `${value >= 0 ? '+' : ''}$${Math.abs(value).toLocaleString('en-US', {
        minimumFractionDigits: 2,
        maximumFractionDigits: 2,
      })}`
    case 'number':
      return value.toLocaleString('en-US')
    default:
      return String(value)
  }
}

const sizeClasses = {
  sm: {
    container: 'p-3',
    label: 'text-xs',
    value: 'text-lg font-bold',
    change: 'text-xs',
  },
  md: {
    container: 'p-4',
    label: 'text-sm',
    value: 'text-2xl font-bold',
    change: 'text-sm',
  },
  lg: {
    container: 'p-6',
    label: 'text-base',
    value: 'text-3xl font-bold',
    change: 'text-base',
  },
}

const variantClasses = {
  default: 'text-white',
  profit: 'text-profit',
  loss: 'text-loss',
  neutral: 'text-gray-400',
}

export function MetricCard({
  label,
  value,
  change,
  changeLabel,
  format = 'text',
  size = 'md',
  variant = 'default',
  icon,
  className,
}: MetricCardProps) {
  const sizes = sizeClasses[size]
  const formattedValue = formatValue(value, format)

  // Auto-detect variant based on value if not specified
  const autoVariant =
    variant === 'default' && typeof value === 'number'
      ? value > 0
        ? 'profit'
        : value < 0
          ? 'loss'
          : 'neutral'
      : variant

  return (
    <div
      className={clsx(
        'rounded-lg bg-gray-800 transition-colors hover:bg-gray-750',
        sizes.container,
        className
      )}
    >
      <div className="flex items-center justify-between">
        <p className={clsx('text-gray-400', sizes.label)}>{label}</p>
        {icon && <span className="text-gray-500">{icon}</span>}
      </div>

      <p className={clsx(sizes.value, variantClasses[autoVariant], 'mt-1')}>
        {formattedValue}
      </p>

      {change !== undefined && (
        <p
          className={clsx(
            sizes.change,
            'mt-1',
            change > 0 ? 'text-profit' : change < 0 ? 'text-loss' : 'text-gray-400'
          )}
        >
          {change > 0 ? '+' : ''}
          {change.toFixed(1)}%{changeLabel && ` ${changeLabel}`}
        </p>
      )}
    </div>
  )
}

// Variant for displaying multiple metrics in a row
interface MetricRowProps {
  metrics: Array<{
    label: string
    value: string | number
    format?: MetricCardProps['format']
  }>
  className?: string
}

export function MetricRow({ metrics, className }: MetricRowProps) {
  return (
    <div className={clsx('flex items-center gap-6', className)}>
      {metrics.map((metric, index) => (
        <div key={index} className="text-center">
          <p className="text-xs text-gray-400">{metric.label}</p>
          <p className="text-sm font-medium">
            {formatValue(metric.value, metric.format)}
          </p>
        </div>
      ))}
    </div>
  )
}
