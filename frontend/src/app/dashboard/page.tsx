'use client'

import { useEffect, useState } from 'react'
import { ProtectedRoute } from '@/components/ProtectedRoute'
import { DashboardLayout } from '@/components/DashboardLayout'
import { TimelineComponent } from '@/components/TimelineComponent'
import { useAuth } from '@/hooks/useAuth'
import api from '@/lib/api'
import Link from 'next/link'

interface Stats {
  reports: number
  timeline: number
}

export default function DashboardPage() {
  const { user } = useAuth()
  const [stats, setStats] = useState<Stats>({ reports: 0, timeline: 0 })

  useEffect(() => {
    async function loadStats() {
      try {
        const [reportsRes, timelineRes] = await Promise.allSettled([
          api.get('/reports', { params: { limit: 1, offset: 0 } }),
          api.get('/timeline'),
        ])
        setStats({
          reports: reportsRes.status === 'fulfilled' ? (reportsRes.value.data.total ?? 0) : 0,
          timeline: timelineRes.status === 'fulfilled' ? (timelineRes.value.data.events?.length ?? 0) : 0,
        })
      } catch {
        // silently fail — stats are non-critical
      }
    }
    loadStats()
  }, [])

  return (
    <ProtectedRoute>
      <DashboardLayout>
        <div className="p-6">
          {/* Header */}
          <div className="mb-8">
            <h1 className="text-2xl font-bold text-gray-900">Dashboard</h1>
            <p className="mt-1 text-sm text-gray-500">
              Welcome back{user?.role ? ` — ${user.role}` : ''}. Here&apos;s your health overview.
            </p>
          </div>

          {/* Stats */}
          <div className="grid grid-cols-2 lg:grid-cols-4 gap-4 mb-8">
            <div className="bg-white rounded-xl border border-gray-200 p-5">
              <p className="text-xs font-medium text-gray-500 uppercase tracking-wide">Reports</p>
              <p className="mt-2 text-3xl font-bold text-gray-900">{stats.reports}</p>
              <p className="mt-1 text-xs text-gray-400">uploaded</p>
            </div>
            <div className="bg-white rounded-xl border border-gray-200 p-5">
              <p className="text-xs font-medium text-gray-500 uppercase tracking-wide">Timeline</p>
              <p className="mt-2 text-3xl font-bold text-gray-900">{stats.timeline}</p>
              <p className="mt-1 text-xs text-gray-400">events</p>
            </div>
            <div className="bg-white rounded-xl border border-gray-200 p-5">
              <p className="text-xs font-medium text-gray-500 uppercase tracking-wide">AI Chat</p>
              <div className="mt-2 flex items-center gap-1.5">
                <span className="w-2 h-2 rounded-full bg-green-400" />
                <p className="text-sm font-semibold text-gray-700">Ready</p>
              </div>
              <p className="mt-1 text-xs text-gray-400">ask anything</p>
            </div>
            <div className="bg-white rounded-xl border border-gray-200 p-5">
              <p className="text-xs font-medium text-gray-500 uppercase tracking-wide">Emergency QR</p>
              <div className="mt-2 flex items-center gap-1.5">
                <span className="w-2 h-2 rounded-full bg-blue-400" />
                <p className="text-sm font-semibold text-gray-700">Active</p>
              </div>
              <p className="mt-1 text-xs text-gray-400">profile set</p>
            </div>
          </div>

          {/* Quick Actions */}
          <div className="bg-white rounded-xl border border-gray-200 p-6 mb-8">
            <h2 className="text-sm font-semibold text-gray-900 mb-4">Quick Actions</h2>
            <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
              <Link
                href="/dashboard/upload"
                className="flex items-center gap-3 p-4 rounded-xl border border-gray-200 hover:border-primary-300 hover:bg-primary-50 transition-colors group"
              >
                <div className="w-10 h-10 rounded-lg bg-primary-100 flex items-center justify-center text-primary-600 group-hover:bg-primary-200 transition-colors shrink-0">
                  <svg className="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                    <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M4 16v1a3 3 0 003 3h10a3 3 0 003-3v-1m-4-8l-4-4m0 0L8 8m4-4v12" />
                  </svg>
                </div>
                <div>
                  <p className="text-sm font-medium text-gray-900">Upload Report</p>
                  <p className="text-xs text-gray-500">Add a medical document</p>
                </div>
              </Link>

              <Link
                href="/dashboard/chat"
                className="flex items-center gap-3 p-4 rounded-xl border border-gray-200 hover:border-primary-300 hover:bg-primary-50 transition-colors group"
              >
                <div className="w-10 h-10 rounded-lg bg-primary-100 flex items-center justify-center text-primary-600 group-hover:bg-primary-200 transition-colors shrink-0">
                  <svg className="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                    <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M8 10h.01M12 10h.01M16 10h.01M9 16H5a2 2 0 01-2-2V6a2 2 0 012-2h14a2 2 0 012 2v8a2 2 0 01-2 2h-5l-5 5v-5z" />
                  </svg>
                </div>
                <div>
                  <p className="text-sm font-medium text-gray-900">Ask AI</p>
                  <p className="text-xs text-gray-500">Chat about your records</p>
                </div>
              </Link>

              <Link
                href="/dashboard/emergency-qr"
                className="flex items-center gap-3 p-4 rounded-xl border border-gray-200 hover:border-primary-300 hover:bg-primary-50 transition-colors group"
              >
                <div className="w-10 h-10 rounded-lg bg-primary-100 flex items-center justify-center text-primary-600 group-hover:bg-primary-200 transition-colors shrink-0">
                  <svg className="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                    <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M12 4v1m6 11h2m-6 0h-2v4m0-11v3m0 0h.01M12 12h4.01M16 20h4M4 12h4m12 0h.01M5 8h2a1 1 0 001-1V5a1 1 0 00-1-1H5a1 1 0 00-1 1v2a1 1 0 001 1zm12 0h2a1 1 0 001-1V5a1 1 0 00-1-1h-2a1 1 0 00-1 1v2a1 1 0 001 1zM5 20h2a1 1 0 001-1v-2a1 1 0 00-1-1H5a1 1 0 00-1 1v2a1 1 0 001 1z" />
                  </svg>
                </div>
                <div>
                  <p className="text-sm font-medium text-gray-900">Emergency QR</p>
                  <p className="text-xs text-gray-500">Generate emergency access</p>
                </div>
              </Link>
            </div>
          </div>

          {/* Health Timeline */}
          <TimelineComponent />
        </div>
      </DashboardLayout>
    </ProtectedRoute>
  )
}
