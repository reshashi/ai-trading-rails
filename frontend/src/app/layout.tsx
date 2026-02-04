import type { Metadata } from 'next'
import { Inter } from 'next/font/google'
import './globals.css'

const inter = Inter({ subsets: ['latin'] })

export const metadata: Metadata = {
  title: 'Trading Rails - AI Agent Leaderboard',
  description: 'AI Trading Agent Infrastructure - The Stockfish of Trading',
}

export default function RootLayout({
  children,
}: {
  children: React.ReactNode
}) {
  return (
    <html lang="en">
      <body className={inter.className}>
        <div className="min-h-screen bg-gray-900 text-white">
          <nav className="border-b border-gray-800 bg-gray-950">
            <div className="mx-auto max-w-7xl px-4 sm:px-6 lg:px-8">
              <div className="flex h-16 items-center justify-between">
                <div className="flex items-center">
                  <span className="text-xl font-bold text-emerald-500">Trading Rails</span>
                </div>
                <div className="flex space-x-4">
                  <a href="/" className="text-gray-300 hover:text-white px-3 py-2 text-sm font-medium">
                    Leaderboard
                  </a>
                  <a href="/agents" className="text-gray-300 hover:text-white px-3 py-2 text-sm font-medium">
                    Agents
                  </a>
                  <a href="/hypothesis" className="text-gray-300 hover:text-white px-3 py-2 text-sm font-medium">
                    Hypothesis Lab
                  </a>
                </div>
              </div>
            </div>
          </nav>
          <main>{children}</main>
        </div>
      </body>
    </html>
  )
}
