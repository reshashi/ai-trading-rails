'use client'

import { useState, useEffect } from 'react'

interface Agent {
  id: string
  name: string
  status: string
  totalReturn: number
  sharpeRatio: number
  maxDrawdown: number
  winRate: number
  dailyPnL: number
  hypothesis: string
}

// Mock data for initial development
const mockAgents: Agent[] = [
  {
    id: '1',
    name: 'SPY Put Seller',
    status: 'active',
    totalReturn: 12.5,
    sharpeRatio: 1.8,
    maxDrawdown: -5.2,
    winRate: 72,
    dailyPnL: 245.50,
    hypothesis: 'Sell 0.16 delta puts on SPY weekly',
  },
  {
    id: '2',
    name: 'Iron Condor Bot',
    status: 'active',
    totalReturn: 8.3,
    sharpeRatio: 2.1,
    maxDrawdown: -3.8,
    winRate: 68,
    dailyPnL: -120.00,
    hypothesis: 'Iron condors on QQQ at 1 SD',
  },
  {
    id: '3',
    name: 'Elliott Wave Trader',
    status: 'paused',
    totalReturn: -2.1,
    sharpeRatio: 0.4,
    maxDrawdown: -12.5,
    winRate: 45,
    dailyPnL: 0,
    hypothesis: 'Trade wave 3 extensions on tech stocks',
  },
]

function formatPnL(value: number): string {
  const prefix = value >= 0 ? '+' : ''
  return `${prefix}$${value.toFixed(2)}`
}

function formatPercent(value: number): string {
  const prefix = value >= 0 ? '+' : ''
  return `${prefix}${value.toFixed(1)}%`
}

export default function LeaderboardPage() {
  const [agents, setAgents] = useState<Agent[]>(mockAgents)
  const [sortBy, setSortBy] = useState<keyof Agent>('totalReturn')

  const sortedAgents = [...agents].sort((a, b) => {
    const aVal = a[sortBy]
    const bVal = b[sortBy]
    if (typeof aVal === 'number' && typeof bVal === 'number') {
      return bVal - aVal
    }
    return 0
  })

  return (
    <div className="mx-auto max-w-7xl px-4 py-8 sm:px-6 lg:px-8">
      <div className="mb-8">
        <h1 className="text-3xl font-bold">Agent Leaderboard</h1>
        <p className="mt-2 text-gray-400">
          Real-time performance metrics for all trading agents
        </p>
      </div>

      {/* Summary Cards */}
      <div className="mb-8 grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <div className="rounded-lg bg-gray-800 p-4">
          <p className="text-sm text-gray-400">Active Agents</p>
          <p className="text-2xl font-bold">{agents.filter(a => a.status === 'active').length}</p>
        </div>
        <div className="rounded-lg bg-gray-800 p-4">
          <p className="text-sm text-gray-400">Total P&L Today</p>
          <p className="text-2xl font-bold text-profit">
            {formatPnL(agents.reduce((sum, a) => sum + a.dailyPnL, 0))}
          </p>
        </div>
        <div className="rounded-lg bg-gray-800 p-4">
          <p className="text-sm text-gray-400">Best Performer</p>
          <p className="text-2xl font-bold text-profit">
            {formatPercent(Math.max(...agents.map(a => a.totalReturn)))}
          </p>
        </div>
        <div className="rounded-lg bg-gray-800 p-4">
          <p className="text-sm text-gray-400">Avg Win Rate</p>
          <p className="text-2xl font-bold">
            {(agents.reduce((sum, a) => sum + a.winRate, 0) / agents.length).toFixed(0)}%
          </p>
        </div>
      </div>

      {/* Leaderboard Table */}
      <div className="overflow-hidden rounded-lg bg-gray-800">
        <table className="min-w-full divide-y divide-gray-700">
          <thead className="bg-gray-900">
            <tr>
              <th className="px-6 py-3 text-left text-xs font-medium uppercase tracking-wider text-gray-400">
                Rank
              </th>
              <th className="px-6 py-3 text-left text-xs font-medium uppercase tracking-wider text-gray-400">
                Agent
              </th>
              <th className="px-6 py-3 text-left text-xs font-medium uppercase tracking-wider text-gray-400">
                Status
              </th>
              <th
                className="px-6 py-3 text-left text-xs font-medium uppercase tracking-wider text-gray-400 cursor-pointer hover:text-white"
                onClick={() => setSortBy('totalReturn')}
              >
                Total Return
              </th>
              <th
                className="px-6 py-3 text-left text-xs font-medium uppercase tracking-wider text-gray-400 cursor-pointer hover:text-white"
                onClick={() => setSortBy('sharpeRatio')}
              >
                Sharpe
              </th>
              <th
                className="px-6 py-3 text-left text-xs font-medium uppercase tracking-wider text-gray-400 cursor-pointer hover:text-white"
                onClick={() => setSortBy('maxDrawdown')}
              >
                Max DD
              </th>
              <th
                className="px-6 py-3 text-left text-xs font-medium uppercase tracking-wider text-gray-400 cursor-pointer hover:text-white"
                onClick={() => setSortBy('winRate')}
              >
                Win Rate
              </th>
              <th
                className="px-6 py-3 text-left text-xs font-medium uppercase tracking-wider text-gray-400 cursor-pointer hover:text-white"
                onClick={() => setSortBy('dailyPnL')}
              >
                Today P&L
              </th>
            </tr>
          </thead>
          <tbody className="divide-y divide-gray-700">
            {sortedAgents.map((agent, index) => (
              <tr key={agent.id} className="hover:bg-gray-750">
                <td className="whitespace-nowrap px-6 py-4 text-sm font-medium">
                  {index + 1}
                </td>
                <td className="px-6 py-4">
                  <div>
                    <p className="font-medium">{agent.name}</p>
                    <p className="text-sm text-gray-400">{agent.hypothesis}</p>
                  </div>
                </td>
                <td className="whitespace-nowrap px-6 py-4">
                  <span className={`inline-flex rounded-full px-2 py-1 text-xs font-semibold ${
                    agent.status === 'active'
                      ? 'bg-green-900 text-green-300'
                      : 'bg-yellow-900 text-yellow-300'
                  }`}>
                    {agent.status}
                  </span>
                </td>
                <td className={`whitespace-nowrap px-6 py-4 text-sm font-medium ${
                  agent.totalReturn >= 0 ? 'text-profit' : 'text-loss'
                }`}>
                  {formatPercent(agent.totalReturn)}
                </td>
                <td className="whitespace-nowrap px-6 py-4 text-sm">
                  {agent.sharpeRatio.toFixed(2)}
                </td>
                <td className="whitespace-nowrap px-6 py-4 text-sm text-loss">
                  {formatPercent(agent.maxDrawdown)}
                </td>
                <td className="whitespace-nowrap px-6 py-4 text-sm">
                  {agent.winRate}%
                </td>
                <td className={`whitespace-nowrap px-6 py-4 text-sm font-medium ${
                  agent.dailyPnL >= 0 ? 'text-profit' : 'text-loss'
                }`}>
                  {formatPnL(agent.dailyPnL)}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  )
}
