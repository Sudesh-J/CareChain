'use client'

import { useState, useEffect, useCallback } from 'react'
import api from '@/lib/api'

interface Report {
  report_id: string
  upload_date: string
  report_type: string
  summary: string
  processing_status: 'completed' | 'processing' | 'failed' | 'manual_review'
}

interface ReportsListProps {
  refreshTrigger?: number
}

function formatDate(iso: string): string {
  return new Date(iso).toLocaleDateString('en-US', { month: 'short', day: 'numeric', year: 'numeric' })
}

function StatusBadge({ status }: { status: Report['processing_status'] }) {
  const styles: Record<string, string> = {
    completed: 'bg-green-100 text-green-700',
    processing: 'bg-amber-100 text-amber-700',
    failed: 'bg-red-100 text-red-700',
    manual_review: 'bg-orange-100 text-orange-700',
  }
  return (
    <span className={`inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-medium capitalize ${styles[status] ?? 'bg-gray-100 text-gray-600'}`}>
      {status.replace('_', ' ')}
    </span>
  )
}

export function ReportsList({ refreshTrigger }: ReportsListProps) {
  const [reports, setReports] = useState<Report[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [deleting, setDeleting] = useState<string | null>(null)

  const fetchReports = useCallback(async () => {
    setLoading(true)
    setError(null)
    try {
      const res = await api.get('/reports', { params: { limit: 20, offset: 0 } })
      setReports(res.data.reports ?? [])
    } catch {
      setError('Failed to load reports. Please try again.')
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    fetchReports()
  }, [fetchReports, refreshTrigger])

  const handleDelete = async (reportId: string) => {
    if (!confirm('Delete this report? This cannot be undone.')) return
    setDeleting(reportId)
    try {
      await api.delete(`/reports/${reportId}`)
      setReports((prev) => prev.filter((r) => r.report_id !== reportId))
    } catch {
      alert('Failed to delete report. Please try again.')
    } finally {
      setDeleting(null)
    }
  }

  if (loading) {
    return (
      <div className="mt-6 bg-white rounded-xl border border-gray-200 p-6 animate-pulse">
        <div className="h-4 bg-gray-200 rounded w-32 mb-4" />
        {[...Array(3)].map((_, i) => (
          <div key={i} className="flex gap-4 py-3 border-t border-gray-100">
            <div className="h-4 bg-gray-200 rounded w-1/4" />
            <div className="h-4 bg-gray-200 rounded w-1/4" />
            <div className="h-4 bg-gray-200 rounded w-16" />
          </div>
        ))}
      </div>
    )
  }

  if (error) {
    return (
      <div className="mt-6 bg-white rounded-xl border border-gray-200 p-6 text-center">
        <p className="text-sm text-red-600 mb-3">{error}</p>
        <button onClick={fetchReports} className="text-sm text-primary-600 hover:text-primary-700 font-medium">
          Retry
        </button>
      </div>
    )
  }

  if (reports.length === 0) {
    return (
      <div className="mt-6 bg-white rounded-xl border border-gray-200 p-8 text-center">
        <p className="text-sm text-gray-500">No reports uploaded yet.</p>
      </div>
    )
  }

  return (
    <div className="mt-6 bg-white rounded-xl border border-gray-200 overflow-hidden">
      <div className="px-6 py-4 border-b border-gray-100">
        <h2 className="text-base font-semibold text-gray-900">Uploaded Reports</h2>
      </div>
      <div className="divide-y divide-gray-100">
        {reports.map((report) => (
          <div key={report.report_id} className="px-6 py-4 flex items-center justify-between gap-4">
            <div className="min-w-0 flex-1">
              <p className="text-sm font-medium text-gray-900 truncate">{report.report_type || 'Unknown Type'}</p>
              {report.summary && (
                <p className="text-xs text-gray-500 mt-0.5 truncate">{report.summary}</p>
              )}
            </div>
            <div className="flex items-center gap-3 shrink-0">
              <span className="text-xs text-gray-400">{formatDate(report.upload_date)}</span>
              <StatusBadge status={report.processing_status} />
              <button
                onClick={() => handleDelete(report.report_id)}
                disabled={deleting === report.report_id}
                aria-label="Delete report"
                className="p-1.5 rounded-lg text-gray-400 hover:text-red-500 hover:bg-red-50 transition-colors disabled:opacity-40"
              >
                {deleting === report.report_id ? (
                  <svg className="w-4 h-4 animate-spin" fill="none" viewBox="0 0 24 24">
                    <circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4" />
                    <path className="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4z" />
                  </svg>
                ) : (
                  <svg className="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                    <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M19 7l-.867 12.142A2 2 0 0116.138 21H7.862a2 2 0 01-1.995-1.858L5 7m5 4v6m4-6v6m1-10V4a1 1 0 00-1-1h-4a1 1 0 00-1 1v3M4 7h16" />
                  </svg>
                )}
              </button>
            </div>
          </div>
        ))}
      </div>
    </div>
  )
}
