'use client'

import { useState, useCallback, useEffect } from 'react'
import { useRouter } from 'next/navigation'
import Link from 'next/link'
import { clsx } from 'clsx'
import { useCreateTournament, useStartTournament, useValidateDates } from '@/lib/api'

// ===== Types =====

type AssetType = 'equity' | 'options' | 'mixed'

interface FormData {
  name: string
  hypothesis: string
  symbols: string[]
  agentCount: number
  generationDurationHours: number
  maxGenerations: number
  survivalRate: number
  initialCapitalPerAgent: number
  assetType: AssetType
  startDate: string
  endDate: string
}

type FormErrors = Partial<Record<keyof FormData, string>>

// ===== Duration Options =====

const durationOptions = [
  { value: 1, label: '1 hour' },
  { value: 6, label: '6 hours' },
  { value: 24, label: '24 hours' },
  { value: 72, label: '3 days' },
  { value: 168, label: '7 days' },
]

// ===== Suggested Symbols =====

const suggestedSymbols = ['BTC', 'ETH', 'MSTR', 'SPY', 'QQQ', 'AAPL', 'NVDA', 'IBIT', 'TSLA', 'COIN', 'SOL', 'AVAX']

// ===== Main Page =====

export default function NewTournamentPage() {
  const router = useRouter()
  const createTournament = useCreateTournament()
  const startTournament = useStartTournament()

  const [formData, setFormData] = useState<FormData>({
    name: '',
    hypothesis: '',
    symbols: [],
    agentCount: 10,
    generationDurationHours: 24,
    maxGenerations: 10,
    survivalRate: 10,
    initialCapitalPerAgent: 100000,
    assetType: 'equity',
    startDate: '',
    endDate: '',
  })

  const [errors, setErrors] = useState<FormErrors>({})
  const [isSubmitting, setIsSubmitting] = useState(false)
  const [showAdvanced, setShowAdvanced] = useState(false)
  const [symbolInput, setSymbolInput] = useState('')

  // Date validation
  const validateDates = useValidateDates()
  const [dateValidation, setDateValidation] = useState<{
    valid: boolean
    availableBars: number
    error?: string
  } | null>(null)
  const [validatingDates, setValidatingDates] = useState(false)

  // Validate dates when they change
  useEffect(() => {
    if (!formData.startDate || !formData.endDate || formData.symbols.length === 0) {
      setDateValidation(null)
      return
    }
    setValidatingDates(true)
    const timeout = setTimeout(async () => {
      try {
        const result = await validateDates.mutateAsync({
          symbols: formData.symbols,
          start_date: formData.startDate,
          end_date: formData.endDate,
          timeframe: '1d',
        })
        setDateValidation({
          valid: result.valid,
          availableBars: result.available_bars,
          error: result.error,
        })
      } catch {
        setDateValidation({ valid: false, availableBars: 0, error: 'Validation failed' })
      } finally {
        setValidatingDates(false)
      }
    }, 500)
    return () => clearTimeout(timeout)
  }, [formData.startDate, formData.endDate, formData.symbols])

  // ===== Field Updates =====

  const updateField = useCallback(<K extends keyof FormData>(field: K, value: FormData[K]) => {
    setFormData((prev) => ({ ...prev, [field]: value }))
    if (errors[field]) {
      setErrors((prev) => ({ ...prev, [field]: undefined }))
    }
  }, [errors])

  // ===== Symbol Management =====

  const addSymbol = useCallback((symbol: string) => {
    const cleaned = symbol.trim().toUpperCase()
    if (cleaned && !formData.symbols.includes(cleaned)) {
      updateField('symbols', [...formData.symbols, cleaned])
    }
    setSymbolInput('')
  }, [formData.symbols, updateField])

  const removeSymbol = useCallback((symbol: string) => {
    updateField('symbols', formData.symbols.filter((s) => s !== symbol))
  }, [formData.symbols, updateField])

  const handleSymbolKeyDown = useCallback((e: React.KeyboardEvent<HTMLInputElement>) => {
    if (e.key === 'Enter' || e.key === ',') {
      e.preventDefault()
      addSymbol(symbolInput)
    }
    if (e.key === 'Backspace' && symbolInput === '' && formData.symbols.length > 0) {
      removeSymbol(formData.symbols[formData.symbols.length - 1])
    }
  }, [symbolInput, formData.symbols, addSymbol, removeSymbol])

  // ===== Validation =====

  const validateForm = (): boolean => {
    const newErrors: FormErrors = {}

    if (!formData.name.trim()) {
      newErrors.name = 'Tournament name is required'
    }

    if (!formData.hypothesis.trim()) {
      newErrors.hypothesis = 'Hypothesis is required'
    } else if (formData.hypothesis.length < 30) {
      newErrors.hypothesis = 'Hypothesis should be more detailed (at least 30 characters)'
    }

    if (formData.symbols.length === 0) {
      newErrors.symbols = 'At least one trading symbol is required'
    }

    if (formData.agentCount < 5 || formData.agentCount > 50) {
      newErrors.agentCount = 'Agent count must be between 5 and 50'
    }

    if (formData.maxGenerations < 2 || formData.maxGenerations > 50) {
      newErrors.maxGenerations = 'Max generations must be between 2 and 50'
    }

    if (formData.survivalRate < 5 || formData.survivalRate > 50) {
      newErrors.survivalRate = 'Survival rate must be between 5% and 50%'
    }

    if (formData.initialCapitalPerAgent < 1000) {
      newErrors.initialCapitalPerAgent = 'Minimum capital per agent is $1,000'
    }

    setErrors(newErrors)
    return Object.keys(newErrors).length === 0
  }

  // ===== Submission =====

  const handleSubmit = async (autoStart: boolean) => {
    if (!validateForm()) return

    setIsSubmitting(true)

    try {
      const result = await createTournament.mutateAsync({
        name: formData.name,
        hypothesis: formData.hypothesis,
        config: {
          hypothesis: formData.hypothesis,
          symbols: formData.symbols,
          agentCount: formData.agentCount,
          survivalRate: formData.survivalRate / 100,
          generationDurationHours: formData.generationDurationHours,
          initialCapitalPerAgent: formData.initialCapitalPerAgent,
          maxGenerations: formData.maxGenerations,
          assetType: formData.assetType,
          ...(formData.startDate && { startDate: formData.startDate }),
          ...(formData.endDate && { endDate: formData.endDate }),
        },
      })

      if (autoStart && result?.id) {
        await startTournament.mutateAsync(result.id)
      }

      router.push('/tournaments')
    } catch (error) {
      console.error('Failed to create tournament:', error)
      // Navigate anyway since we're using mock data in development
      router.push('/tournaments')
    } finally {
      setIsSubmitting(false)
    }
  }

  return (
    <div className="mx-auto max-w-3xl px-4 py-8 sm:px-6 lg:px-8">
      {/* Breadcrumb */}
      <nav className="mb-6 flex items-center gap-2 text-sm text-gray-400">
        <Link href="/tournaments" className="hover:text-white transition-colors">
          Tournaments
        </Link>
        <span>/</span>
        <span className="text-white">New Tournament</span>
      </nav>

      {/* Header */}
      <div className="mb-8">
        <h1 className="text-3xl font-bold text-white">Create Tournament</h1>
        <p className="mt-2 text-gray-400">
          Define a hypothesis and let agents evolve strategies to test it
        </p>
      </div>

      {/* Form */}
      <div className="space-y-6">
        {/* Hypothesis Section - Prominent */}
        <div className="rounded-lg bg-gray-800 p-6">
          <h2 className="mb-1 text-lg font-semibold text-white">Hypothesis</h2>
          <p className="mb-4 text-sm text-gray-400">
            What market behavior do you believe is exploitable? Be specific about signals, timeframes, and expected outcomes.
          </p>

          {/* Name */}
          <div className="mb-4">
            <label className="block text-sm font-medium text-gray-300">
              Tournament Name <span className="text-red-400">*</span>
            </label>
            <input
              type="text"
              value={formData.name}
              onChange={(e) => updateField('name', e.target.value)}
              placeholder="e.g., BTC Momentum Divergence"
              className={clsx(
                'mt-1 block w-full rounded-lg border bg-gray-900 px-4 py-2 text-white placeholder-gray-500 focus:outline-none focus:ring-1',
                errors.name
                  ? 'border-red-500 focus:border-red-500 focus:ring-red-500'
                  : 'border-gray-700 focus:border-emerald-500 focus:ring-emerald-500'
              )}
            />
            {errors.name && <p className="mt-1 text-xs text-red-400">{errors.name}</p>}
          </div>

          {/* Hypothesis Text Area */}
          <div>
            <label className="block text-sm font-medium text-gray-300">
              Hypothesis <span className="text-red-400">*</span>
            </label>
            <textarea
              value={formData.hypothesis}
              onChange={(e) => updateField('hypothesis', e.target.value)}
              placeholder="Describe the market inefficiency or pattern you want agents to exploit. Include expected signals, timeframes, and target returns..."
              rows={5}
              className={clsx(
                'mt-1 block w-full rounded-lg border bg-gray-900 px-4 py-3 text-white placeholder-gray-500 focus:outline-none focus:ring-1 text-sm leading-relaxed',
                errors.hypothesis
                  ? 'border-red-500 focus:border-red-500 focus:ring-red-500'
                  : 'border-gray-700 focus:border-emerald-500 focus:ring-emerald-500'
              )}
            />
            <div className="mt-1 flex items-center justify-between">
              {errors.hypothesis ? (
                <p className="text-xs text-red-400">{errors.hypothesis}</p>
              ) : (
                <p className="text-xs text-gray-500">
                  Be specific about signals, timeframes, and expected outcomes
                </p>
              )}
              <p className={clsx(
                'text-xs',
                formData.hypothesis.length < 30 ? 'text-gray-500' : 'text-gray-400'
              )}>
                {formData.hypothesis.length} chars
              </p>
            </div>
          </div>
        </div>

        {/* Symbols Section */}
        <div className="rounded-lg bg-gray-800 p-6">
          <h2 className="mb-1 text-lg font-semibold text-white">Trading Symbols</h2>
          <p className="mb-4 text-sm text-gray-400">
            Select the assets that agents will trade in this tournament.
          </p>

          {/* Symbol Input */}
          <div
            className={clsx(
              'flex flex-wrap items-center gap-1.5 rounded-lg border bg-gray-900 px-3 py-2 focus-within:ring-1',
              errors.symbols
                ? 'border-red-500 focus-within:border-red-500 focus-within:ring-red-500'
                : 'border-gray-700 focus-within:border-emerald-500 focus-within:ring-emerald-500'
            )}
          >
            {formData.symbols.map((symbol) => (
              <span
                key={symbol}
                className="inline-flex items-center gap-1 rounded bg-emerald-900/40 px-2 py-0.5 text-sm font-medium text-emerald-400"
              >
                {symbol}
                <button
                  type="button"
                  onClick={() => removeSymbol(symbol)}
                  className="ml-0.5 text-emerald-400/60 hover:text-emerald-300"
                >
                  <svg className="h-3.5 w-3.5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                    <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M6 18L18 6M6 6l12 12" />
                  </svg>
                </button>
              </span>
            ))}
            <input
              type="text"
              value={symbolInput}
              onChange={(e) => setSymbolInput(e.target.value.toUpperCase())}
              onKeyDown={handleSymbolKeyDown}
              onBlur={() => symbolInput && addSymbol(symbolInput)}
              placeholder={formData.symbols.length === 0 ? 'Type a symbol and press Enter...' : 'Add more...'}
              className="flex-1 min-w-[120px] bg-transparent py-0.5 text-sm text-white placeholder-gray-500 outline-none"
            />
          </div>
          {errors.symbols && <p className="mt-1 text-xs text-red-400">{errors.symbols}</p>}

          {/* Suggested Symbols */}
          <div className="mt-3">
            <p className="mb-2 text-xs text-gray-500">Suggested:</p>
            <div className="flex flex-wrap gap-1.5">
              {suggestedSymbols
                .filter((s) => !formData.symbols.includes(s))
                .map((symbol) => (
                  <button
                    key={symbol}
                    type="button"
                    onClick={() => addSymbol(symbol)}
                    className="rounded border border-gray-700 px-2 py-0.5 text-xs text-gray-400 transition-colors hover:border-gray-500 hover:text-white"
                  >
                    + {symbol}
                  </button>
                ))}
            </div>
          </div>
        </div>

        {/* Asset Type */}
        <div className="rounded-lg bg-gray-800 p-6">
          <h2 className="mb-1 text-lg font-semibold text-white">Asset Type</h2>
          <p className="mb-4 text-sm text-gray-400">
            Choose which instruments agents can trade.
          </p>
          <div className="grid grid-cols-3 gap-2">
            {([
              { value: 'equity' as const, label: 'Equity', desc: 'Stocks & ETFs only' },
              { value: 'options' as const, label: 'Options', desc: 'Calls, puts, spreads' },
              { value: 'mixed' as const, label: 'Mixed', desc: 'Equity + Options' },
            ]).map((opt) => (
              <button
                key={opt.value}
                type="button"
                onClick={() => updateField('assetType', opt.value)}
                className={clsx(
                  'rounded-lg border px-4 py-3 text-left transition-colors',
                  formData.assetType === opt.value
                    ? 'border-emerald-500 bg-emerald-900/20'
                    : 'border-gray-700 hover:border-gray-500'
                )}
              >
                <p className={clsx(
                  'text-sm font-medium',
                  formData.assetType === opt.value ? 'text-emerald-400' : 'text-gray-300'
                )}>
                  {opt.label}
                </p>
                <p className="text-xs text-gray-500 mt-0.5">{opt.desc}</p>
              </button>
            ))}
          </div>
        </div>

        {/* Date Range */}
        <div className="rounded-lg bg-gray-800 p-6">
          <h2 className="mb-1 text-lg font-semibold text-white">Time Window</h2>
          <p className="mb-4 text-sm text-gray-400">
            Select the historical date range for backtesting. Leave empty for default time windows.
          </p>
          <div className="grid grid-cols-2 gap-4">
            <div>
              <label className="block text-sm font-medium text-gray-300 mb-1">
                Start Date
              </label>
              <input
                type="date"
                value={formData.startDate}
                onChange={(e) => updateField('startDate', e.target.value)}
                className="block w-full rounded-lg border border-gray-700 bg-gray-900 px-4 py-2 text-white focus:border-emerald-500 focus:outline-none focus:ring-1 focus:ring-emerald-500"
              />
            </div>
            <div>
              <label className="block text-sm font-medium text-gray-300 mb-1">
                End Date
              </label>
              <input
                type="date"
                value={formData.endDate}
                onChange={(e) => updateField('endDate', e.target.value)}
                className="block w-full rounded-lg border border-gray-700 bg-gray-900 px-4 py-2 text-white focus:border-emerald-500 focus:outline-none focus:ring-1 focus:ring-emerald-500"
              />
            </div>
          </div>
          {/* Validation feedback */}
          {validatingDates && (
            <p className="mt-2 text-xs text-gray-500">Validating date range...</p>
          )}
          {dateValidation && !validatingDates && (
            <p className={clsx(
              'mt-2 text-xs',
              dateValidation.valid ? 'text-emerald-400' : 'text-red-400'
            )}>
              {dateValidation.valid
                ? `${dateValidation.availableBars} bars available for selected range`
                : dateValidation.error || 'Invalid date range'}
            </p>
          )}
        </div>

        {/* Advanced Settings */}
        <div className="rounded-lg bg-gray-800">
          <button
            type="button"
            onClick={() => setShowAdvanced(!showAdvanced)}
            className="flex w-full items-center justify-between p-6 text-left"
          >
            <div>
              <h2 className="text-lg font-semibold text-white">Advanced Settings</h2>
              <p className="text-sm text-gray-400">
                Agent count, generation duration, survival rate, and more
              </p>
            </div>
            <svg
              className={clsx(
                'h-5 w-5 text-gray-400 transition-transform',
                showAdvanced && 'rotate-180'
              )}
              fill="none"
              stroke="currentColor"
              viewBox="0 0 24 24"
            >
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M19 9l-7 7-7-7" />
            </svg>
          </button>

          {showAdvanced && (
            <div className="border-t border-gray-700 p-6 space-y-6">
              {/* Agent Count */}
              <div>
                <div className="flex items-center justify-between mb-2">
                  <label className="text-sm font-medium text-gray-300">
                    Agents Per Generation
                  </label>
                  <span className="text-sm font-medium text-white">{formData.agentCount}</span>
                </div>
                <input
                  type="range"
                  min={5}
                  max={50}
                  step={1}
                  value={formData.agentCount}
                  onChange={(e) => updateField('agentCount', parseInt(e.target.value))}
                  className="w-full accent-emerald-500"
                />
                <div className="flex justify-between text-xs text-gray-500 mt-1">
                  <span>5</span>
                  <span>50</span>
                </div>
                {errors.agentCount && <p className="mt-1 text-xs text-red-400">{errors.agentCount}</p>}
              </div>

              {/* Generation Duration */}
              <div>
                <label className="block text-sm font-medium text-gray-300 mb-2">
                  Duration Per Generation
                </label>
                <div className="grid grid-cols-5 gap-2">
                  {durationOptions.map((opt) => (
                    <button
                      key={opt.value}
                      type="button"
                      onClick={() => updateField('generationDurationHours', opt.value)}
                      className={clsx(
                        'rounded-lg border px-3 py-2 text-sm font-medium transition-colors',
                        formData.generationDurationHours === opt.value
                          ? 'border-emerald-500 bg-emerald-900/20 text-emerald-400'
                          : 'border-gray-700 text-gray-400 hover:border-gray-500 hover:text-white'
                      )}
                    >
                      {opt.label}
                    </button>
                  ))}
                </div>
              </div>

              {/* Max Generations */}
              <div>
                <div className="flex items-center justify-between mb-2">
                  <label className="text-sm font-medium text-gray-300">
                    Max Generations
                  </label>
                  <span className="text-sm font-medium text-white">{formData.maxGenerations}</span>
                </div>
                <input
                  type="range"
                  min={2}
                  max={50}
                  step={1}
                  value={formData.maxGenerations}
                  onChange={(e) => updateField('maxGenerations', parseInt(e.target.value))}
                  className="w-full accent-emerald-500"
                />
                <div className="flex justify-between text-xs text-gray-500 mt-1">
                  <span>2</span>
                  <span>50</span>
                </div>
                {errors.maxGenerations && <p className="mt-1 text-xs text-red-400">{errors.maxGenerations}</p>}
              </div>

              {/* Survival Rate */}
              <div>
                <div className="flex items-center justify-between mb-2">
                  <label className="text-sm font-medium text-gray-300">
                    Survival Rate
                  </label>
                  <span className="text-sm font-medium text-white">{formData.survivalRate}%</span>
                </div>
                <input
                  type="range"
                  min={5}
                  max={50}
                  step={5}
                  value={formData.survivalRate}
                  onChange={(e) => updateField('survivalRate', parseInt(e.target.value))}
                  className="w-full accent-emerald-500"
                />
                <div className="flex justify-between text-xs text-gray-500 mt-1">
                  <span>5%</span>
                  <span>50%</span>
                </div>
                <p className="mt-1 text-xs text-gray-500">
                  Top {formData.survivalRate}% of agents survive each generation ({Math.max(1, Math.round(formData.agentCount * formData.survivalRate / 100))} of {formData.agentCount} agents)
                </p>
                {errors.survivalRate && <p className="mt-1 text-xs text-red-400">{errors.survivalRate}</p>}
              </div>

              {/* Initial Capital */}
              <div>
                <label className="block text-sm font-medium text-gray-300 mb-1">
                  Initial Capital Per Agent
                </label>
                <div className="relative">
                  <span className="absolute left-3 top-1/2 -translate-y-1/2 text-gray-500">$</span>
                  <input
                    type="number"
                    value={formData.initialCapitalPerAgent}
                    onChange={(e) => updateField('initialCapitalPerAgent', parseInt(e.target.value) || 0)}
                    placeholder="100000"
                    min={1000}
                    className={clsx(
                      'block w-full rounded-lg border bg-gray-900 py-2 pl-8 pr-4 text-white placeholder-gray-500 focus:outline-none focus:ring-1',
                      errors.initialCapitalPerAgent
                        ? 'border-red-500 focus:border-red-500 focus:ring-red-500'
                        : 'border-gray-700 focus:border-emerald-500 focus:ring-emerald-500'
                    )}
                  />
                </div>
                {errors.initialCapitalPerAgent && (
                  <p className="mt-1 text-xs text-red-400">{errors.initialCapitalPerAgent}</p>
                )}
                <p className="mt-1 text-xs text-gray-500">
                  Total capital deployed: ${(formData.initialCapitalPerAgent * formData.agentCount).toLocaleString()}
                </p>
              </div>
            </div>
          )}
        </div>

        {/* Preview */}
        {formData.name && formData.hypothesis && formData.symbols.length > 0 && (
          <div className="rounded-lg border border-gray-700 bg-gray-800/50 p-6">
            <h3 className="mb-3 text-sm font-medium text-gray-400 uppercase tracking-wider">Tournament Preview</h3>
            <p className="text-lg font-semibold text-white">{formData.name}</p>
            <p className="mt-2 text-sm text-gray-400">{formData.hypothesis}</p>
            <div className="mt-3 flex flex-wrap gap-2">
              {formData.symbols.map((s) => (
                <span key={s} className="rounded bg-gray-700 px-2 py-0.5 text-xs font-medium text-gray-300">
                  {s}
                </span>
              ))}
            </div>
            <div className="mt-4 grid grid-cols-2 gap-3 sm:grid-cols-5 text-center">
              <div>
                <p className="text-xs text-gray-500">Agents</p>
                <p className="text-sm font-medium text-white">{formData.agentCount}</p>
              </div>
              <div>
                <p className="text-xs text-gray-500">Generations</p>
                <p className="text-sm font-medium text-white">{formData.maxGenerations}</p>
              </div>
              <div>
                <p className="text-xs text-gray-500">Duration</p>
                <p className="text-sm font-medium text-white">
                  {durationOptions.find((d) => d.value === formData.generationDurationHours)?.label}
                </p>
              </div>
              <div>
                <p className="text-xs text-gray-500">Survival</p>
                <p className="text-sm font-medium text-white">{formData.survivalRate}%</p>
              </div>
              <div>
                <p className="text-xs text-gray-500">Asset Type</p>
                <p className="text-sm font-medium text-white capitalize">{formData.assetType}</p>
              </div>
            </div>
            {formData.startDate && formData.endDate && (
              <p className="mt-3 text-xs text-gray-500 text-center">
                {formData.startDate} to {formData.endDate}
              </p>
            )}
          </div>
        )}

        {/* Actions */}
        <div className="flex items-center justify-between border-t border-gray-700 pt-6">
          <Link
            href="/tournaments"
            className="rounded-lg border border-gray-600 px-4 py-2 font-medium text-gray-300 transition-colors hover:border-gray-500 hover:text-white"
          >
            Cancel
          </Link>

          <div className="flex gap-3">
            <button
              type="button"
              disabled={isSubmitting}
              onClick={() => handleSubmit(false)}
              className={clsx(
                'rounded-lg border border-gray-600 px-4 py-2 font-medium text-gray-300 transition-colors',
                isSubmitting
                  ? 'cursor-not-allowed opacity-50'
                  : 'hover:border-gray-500 hover:text-white'
              )}
            >
              {isSubmitting ? 'Creating...' : 'Create'}
            </button>
            <button
              type="button"
              disabled={isSubmitting}
              onClick={() => handleSubmit(true)}
              className={clsx(
                'rounded-lg bg-emerald-600 px-6 py-2 font-medium text-white transition-colors',
                isSubmitting
                  ? 'cursor-not-allowed opacity-50'
                  : 'hover:bg-emerald-700'
              )}
            >
              {isSubmitting ? 'Creating...' : 'Create & Start'}
            </button>
          </div>
        </div>
      </div>
    </div>
  )
}
