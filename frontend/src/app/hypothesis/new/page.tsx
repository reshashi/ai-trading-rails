'use client'

import { useState } from 'react'
import { useRouter } from 'next/navigation'
import Link from 'next/link'
import { clsx } from 'clsx'
import { useCreateExperiment } from '@/lib/api'

// ===== Types =====

interface FormData {
  name: string
  hypothesis: string
  strategyType: string
  symbol: string
  capitalAllocation: number
  riskPerTrade: number
  customConfig: string
}

// ===== Strategy Options =====

const strategyOptions = [
  { value: 'options-selling', label: 'Options Selling', description: 'Sell premium on puts/calls' },
  { value: 'iron-condor', label: 'Iron Condor', description: 'Range-bound neutral strategy' },
  { value: 'momentum', label: 'Momentum', description: 'Follow price trends and breakouts' },
  { value: 'mean-reversion', label: 'Mean Reversion', description: 'Fade oversold/overbought conditions' },
  { value: 'technical-analysis', label: 'Technical Analysis', description: 'Pattern-based trading' },
  { value: 'custom', label: 'Custom', description: 'Define your own strategy parameters' },
]

// ===== Form Input Component =====

function FormInput({
  label,
  type = 'text',
  value,
  onChange,
  placeholder,
  required = false,
  error,
  helpText,
}: {
  label: string
  type?: 'text' | 'number' | 'textarea'
  value: string | number
  onChange: (value: string) => void
  placeholder?: string
  required?: boolean
  error?: string
  helpText?: string
}) {
  const inputClasses = clsx(
    'mt-1 block w-full rounded-lg border bg-gray-800 px-4 py-2 text-white placeholder-gray-500 focus:outline-none focus:ring-1',
    error
      ? 'border-red-500 focus:border-red-500 focus:ring-red-500'
      : 'border-gray-700 focus:border-emerald-500 focus:ring-emerald-500'
  )

  return (
    <div>
      <label className="block text-sm font-medium text-gray-300">
        {label}
        {required && <span className="text-red-400"> *</span>}
      </label>
      {type === 'textarea' ? (
        <textarea
          value={value}
          onChange={(e) => onChange(e.target.value)}
          placeholder={placeholder}
          rows={4}
          className={inputClasses}
        />
      ) : (
        <input
          type={type}
          value={value}
          onChange={(e) => onChange(e.target.value)}
          placeholder={placeholder}
          className={inputClasses}
        />
      )}
      {helpText && !error && <p className="mt-1 text-xs text-gray-500">{helpText}</p>}
      {error && <p className="mt-1 text-xs text-red-400">{error}</p>}
    </div>
  )
}

// ===== Main Page Component =====

export default function NewExperimentPage() {
  const router = useRouter()
  const createExperiment = useCreateExperiment()

  const [formData, setFormData] = useState<FormData>({
    name: '',
    hypothesis: '',
    strategyType: '',
    symbol: '',
    capitalAllocation: 10000,
    riskPerTrade: 2,
    customConfig: '',
  })

  const [errors, setErrors] = useState<Partial<Record<keyof FormData, string>>>({})
  const [isSubmitting, setIsSubmitting] = useState(false)

  // Update form field
  const updateField = (field: keyof FormData, value: string | number) => {
    setFormData((prev) => ({ ...prev, [field]: value }))
    // Clear error when field is updated
    if (errors[field]) {
      setErrors((prev) => ({ ...prev, [field]: undefined }))
    }
  }

  // Validate form
  const validateForm = (): boolean => {
    const newErrors: Partial<Record<keyof FormData, string>> = {}

    if (!formData.name.trim()) {
      newErrors.name = 'Experiment name is required'
    }

    if (!formData.hypothesis.trim()) {
      newErrors.hypothesis = 'Hypothesis is required'
    } else if (formData.hypothesis.length < 20) {
      newErrors.hypothesis = 'Hypothesis should be more detailed (at least 20 characters)'
    }

    if (!formData.strategyType) {
      newErrors.strategyType = 'Please select a strategy type'
    }

    if (!formData.symbol.trim()) {
      newErrors.symbol = 'Symbol is required'
    }

    if (formData.capitalAllocation < 1000) {
      newErrors.capitalAllocation = 'Minimum capital allocation is $1,000'
    }

    if (formData.riskPerTrade < 0.5 || formData.riskPerTrade > 10) {
      newErrors.riskPerTrade = 'Risk per trade must be between 0.5% and 10%'
    }

    if (formData.strategyType === 'custom' && !formData.customConfig.trim()) {
      newErrors.customConfig = 'Custom configuration is required for custom strategies'
    }

    setErrors(newErrors)
    return Object.keys(newErrors).length === 0
  }

  // Handle form submission
  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault()

    if (!validateForm()) return

    setIsSubmitting(true)

    try {
      await createExperiment.mutateAsync({
        name: formData.name,
        hypothesis: formData.hypothesis,
        strategyConfig: {
          type: formData.strategyType,
          symbol: formData.symbol,
          capitalAllocation: formData.capitalAllocation,
          riskPerTrade: formData.riskPerTrade,
          ...(formData.customConfig ? { custom: JSON.parse(formData.customConfig) } : {}),
        },
      })

      router.push('/hypothesis')
    } catch (error) {
      console.error('Failed to create experiment:', error)
      // In a real app, show error toast
    } finally {
      setIsSubmitting(false)
    }
  }

  return (
    <div className="mx-auto max-w-3xl px-4 py-8 sm:px-6 lg:px-8">
      {/* Breadcrumb */}
      <nav className="mb-6 flex items-center gap-2 text-sm text-gray-400">
        <Link href="/hypothesis" className="hover:text-white">
          Hypothesis Lab
        </Link>
        <span>/</span>
        <span className="text-white">New Experiment</span>
      </nav>

      {/* Header */}
      <div className="mb-8">
        <h1 className="text-3xl font-bold text-white">Create New Experiment</h1>
        <p className="mt-2 text-gray-400">
          Define your trading hypothesis and configure the experiment parameters
        </p>
      </div>

      {/* Form */}
      <form onSubmit={handleSubmit} className="space-y-8">
        {/* Basic Info */}
        <div className="rounded-lg bg-gray-800 p-6">
          <h2 className="mb-4 text-lg font-semibold text-white">Basic Information</h2>
          <div className="space-y-4">
            <FormInput
              label="Experiment Name"
              value={formData.name}
              onChange={(v) => updateField('name', v)}
              placeholder="e.g., Weekly SPY Put Selling"
              required
              error={errors.name}
            />

            <FormInput
              label="Hypothesis"
              type="textarea"
              value={formData.hypothesis}
              onChange={(v) => updateField('hypothesis', v)}
              placeholder="Describe what you're trying to prove or disprove..."
              required
              error={errors.hypothesis}
              helpText="Be specific about your expected outcomes and conditions"
            />
          </div>
        </div>

        {/* Strategy Configuration */}
        <div className="rounded-lg bg-gray-800 p-6">
          <h2 className="mb-4 text-lg font-semibold text-white">Strategy Configuration</h2>

          {/* Strategy Type Selection */}
          <div className="mb-6">
            <label className="mb-2 block text-sm font-medium text-gray-300">
              Strategy Type <span className="text-red-400">*</span>
            </label>
            <div className="grid gap-3 sm:grid-cols-2">
              {strategyOptions.map((option) => (
                <button
                  key={option.value}
                  type="button"
                  onClick={() => updateField('strategyType', option.value)}
                  className={clsx(
                    'rounded-lg border p-3 text-left transition-colors',
                    formData.strategyType === option.value
                      ? 'border-emerald-500 bg-emerald-900/20'
                      : 'border-gray-700 hover:border-gray-600'
                  )}
                >
                  <p className="font-medium text-white">{option.label}</p>
                  <p className="text-xs text-gray-400">{option.description}</p>
                </button>
              ))}
            </div>
            {errors.strategyType && (
              <p className="mt-1 text-xs text-red-400">{errors.strategyType}</p>
            )}
          </div>

          {/* Symbol */}
          <FormInput
            label="Symbol"
            value={formData.symbol}
            onChange={(v) => updateField('symbol', v.toUpperCase())}
            placeholder="e.g., SPY, QQQ, AAPL"
            required
            error={errors.symbol}
            helpText="The primary instrument to trade"
          />

          {/* Custom Config (only for custom strategy) */}
          {formData.strategyType === 'custom' && (
            <div className="mt-4">
              <FormInput
                label="Custom Configuration (JSON)"
                type="textarea"
                value={formData.customConfig}
                onChange={(v) => updateField('customConfig', v)}
                placeholder='{"entry_condition": "RSI < 30", "exit_condition": "RSI > 70"}'
                error={errors.customConfig}
                helpText="Define custom strategy parameters in JSON format"
              />
            </div>
          )}
        </div>

        {/* Risk Parameters */}
        <div className="rounded-lg bg-gray-800 p-6">
          <h2 className="mb-4 text-lg font-semibold text-white">Risk Parameters</h2>
          <div className="grid gap-4 sm:grid-cols-2">
            <FormInput
              label="Capital Allocation ($)"
              type="number"
              value={formData.capitalAllocation}
              onChange={(v) => updateField('capitalAllocation', parseInt(v) || 0)}
              placeholder="10000"
              error={errors.capitalAllocation}
              helpText="Virtual capital for this experiment"
            />

            <FormInput
              label="Risk Per Trade (%)"
              type="number"
              value={formData.riskPerTrade}
              onChange={(v) => updateField('riskPerTrade', parseFloat(v) || 0)}
              placeholder="2"
              error={errors.riskPerTrade}
              helpText="Maximum risk per trade (0.5% - 10%)"
            />
          </div>
        </div>

        {/* Preview */}
        {formData.name && formData.hypothesis && (
          <div className="rounded-lg border border-gray-700 bg-gray-800/50 p-6">
            <h3 className="mb-3 text-sm font-medium text-gray-400">Experiment Preview</h3>
            <div className="space-y-2">
              <p className="text-lg font-semibold text-white">{formData.name}</p>
              <p className="text-gray-400">{formData.hypothesis}</p>
              <div className="flex flex-wrap gap-2 pt-2">
                {formData.strategyType && (
                  <span className="rounded bg-gray-700 px-2 py-1 text-xs text-gray-300">
                    {strategyOptions.find((s) => s.value === formData.strategyType)?.label}
                  </span>
                )}
                {formData.symbol && (
                  <span className="rounded bg-gray-700 px-2 py-1 text-xs text-gray-300">
                    {formData.symbol}
                  </span>
                )}
                <span className="rounded bg-gray-700 px-2 py-1 text-xs text-gray-300">
                  ${formData.capitalAllocation.toLocaleString()}
                </span>
                <span className="rounded bg-gray-700 px-2 py-1 text-xs text-gray-300">
                  {formData.riskPerTrade}% risk
                </span>
              </div>
            </div>
          </div>
        )}

        {/* Actions */}
        <div className="flex items-center justify-between border-t border-gray-700 pt-6">
          <Link
            href="/hypothesis"
            className="rounded-lg border border-gray-600 px-4 py-2 font-medium text-gray-300 transition-colors hover:border-gray-500 hover:text-white"
          >
            Cancel
          </Link>

          <div className="flex gap-3">
            <button
              type="button"
              className="rounded-lg border border-gray-600 px-4 py-2 font-medium text-gray-300 transition-colors hover:border-gray-500 hover:text-white"
            >
              Save as Draft
            </button>
            <button
              type="submit"
              disabled={isSubmitting}
              className={clsx(
                'rounded-lg bg-emerald-600 px-6 py-2 font-medium text-white transition-colors',
                isSubmitting
                  ? 'cursor-not-allowed opacity-50'
                  : 'hover:bg-emerald-700'
              )}
            >
              {isSubmitting ? 'Creating...' : 'Create & Start Experiment'}
            </button>
          </div>
        </div>
      </form>
    </div>
  )
}
