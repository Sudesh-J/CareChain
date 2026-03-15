'use client'

import { useState, useEffect, useCallback } from 'react'
import api from '@/lib/api'

interface AccessLogEntry {
  id: string
  timestamp: string
  status: string
  ip_address: string | null
  user_agent: string | null
}

export function EmergencyAccessLogs() {
  const [logs, setLogs] = useState<AccessLogEntry[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  const fetchLogs = useCallback(async () => {
    setLoading(true)
    setError(null)
    try {
      const res = await api.get<AccessLogEntry[]>('/emergency/access-logs')
      setLogs(res.data)
    } catch {
      setError('Failed to load access logs.')
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    fetchLogs()
  }, [fetchLogs])

  return (
    <div className="bg-white rounded-xl border border-gray-200 p-6">
      <div className="flex items-center justify-between mb-4">
        <div>
          <h2 className="text-base font-semibold text-gray-900">Emergency Access Log</h2>
          <p className="text-xs text-gray-500 mt-0.5">
            Each time your emergency QR code is scanned, it appears here.
          </p>
        </div>
        <button
          type="button"
          onClick={fetchLogs}
          aria-label="Refresh access logs"
          className="text-gray-400 hover:text-gray-600 transition-colors"
        >
          <svg className="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
            <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M4 4v5h.582m15.356 2A8.001 8.001 0 004.582 9m0 0H9m11 11v-5h-.581m0 0a8.003 8.003 0 01-15.357-2m15.357 2H15" />
          </svg>
        </button>
      </div>

      {loading && (
        <div className="flex items-center gap-2 py-6 justify-center text-gray-400">
          <svg className="w-4 h-4 animate-spin" fill="none" viewBox="0 0 24 24">
            <circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4" />
            <path className="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4z" />
          </svg>
          <span className="text-sm">Loading...</span>
        </div>
      )}

      {!loading && error && (
        <p className="text-sm text-red-600 py-4 text-center">{error}</p>
      )}

      {!loading && !error && logs.length === 0 && (
        <div className="py-8 text-center">
          <svg className="w-8 h-8 text-gray-300 mx-auto mb-2" fill="none" stroke="currentColor" viewBox="0 0 24 24">
            <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={1.5} d="M9 5H7a2 2 0 00-2 2v12a2 2 0 002 2h10a2 2 0 002-2V7a2 2 0 00-2-2h-2M9 5a2 2 0 002 2h2a2 2 0 002-2M9 5a2 2 0 012-2h2a2 2 0 012 2" />
          </svg>
          <p className="text-sm text-gray-400">No access events recorded yet.</p>
        </div>
      )}

      {!loading && !error && logs.length > 0 && (
        <ul className="divide-y divide-gray-100" role="list" aria-label="Emergency access log entries">
          {logs.map((entry) => (
            <li key={entry.id} className="py-3 flex items-start gap-3">
              <span
                className={`mt-0.5 w-2 h-2 rounded-full shrink-0 ${
                  entry.status === 'success' ? 'bg-green-400' : 'bg-red-400'
                }`}
                aria-label={entry.status === 'success' ? 'Successful access' : 'Failed access'}
              />
              <div className="flex-1 min-w-0">
                <div className="flex items-center gap-2 flex-wrap">
                  <time
                    dateTime={entry.timestamp}
                    className="text-sm font-medium text-gray-900"
                  >
                    {new Date(entry.timestamp).toLocaleString('en-US', {
                      year: 'numeric',
                      month: 'short',
                      day: 'numeric',
                      hour: '2-digit',
                      minute: '2-digit',
                    })}
                  </time>
                  <span
                    className={`text-xs px-1.5 py-0.5 rounded font-medium ${
                      entry.status === 'success'
                        ? 'bg-green-50 text-green-700'
                        : 'bg-red-50 text-red-700'
                    }`}
                  >
                    {entry.status}
                  </span>
                </div>
                {entry.ip_address && (
                  <p className="text-xs text-gray-500 mt-0.5">IP: {entry.ip_address}</p>
                )}
                {entry.user_agent && (
                  <p className="text-xs text-gray-400 mt-0.5 truncate" title={entry.user_agent}>
                    {entry.user_agent}
                  </p>
                )}
              </div>
            </li>
          ))}
        </ul>
      )}
    </div>
  )
}
