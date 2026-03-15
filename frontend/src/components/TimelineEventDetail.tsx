'use client'

import type { TimelineEvent } from '@/types'

const EVENT_TYPE_CONFIG: Record<
  TimelineEvent['event_type'],
  { label: string; color: string; bg: string; border: string; icon: string }
> = {
  blood_test: { label: 'Blood Test', color: 'text-red-700', bg: 'bg-red-100', border: 'border-red-200', icon: '🩸' },
  imaging: { label: 'Imaging', color: 'text-blue-700', bg: 'bg-blue-100', border: 'border-blue-200', icon: '🔬' },
  surgery: { label: 'Surgery', color: 'text-purple-700', bg: 'bg-purple-100', border: 'border-purple-200', icon: '🏥' },
  medication: { label: 'Medication', color: 'text-green-700', bg: 'bg-green-100', border: 'border-green-200', icon: '💊' },
  visit: { label: 'Visit', color: 'text-orange-700', bg: 'bg-orange-100', border: 'border-orange-200', icon: '👨‍⚕️' },
}

function formatDate(isoDate: string): string {
  try {
    return new Date(isoDate).toLocaleDateString('en-US', {
      weekday: 'long',
      year: 'numeric',
      month: 'long',
      day: 'numeric',
    })
  } catch {
    return isoDate
  }
}

interface TimelineEventDetailProps {
  event: TimelineEvent | null
  onClose: () => void
}

export function TimelineEventDetail({ event, onClose }: TimelineEventDetailProps) {
  if (!event) return null

  const config = EVENT_TYPE_CONFIG[event.event_type] ?? {
    label: event.event_type,
    color: 'text-gray-700',
    bg: 'bg-gray-100',
    border: 'border-gray-200',
    icon: '📋',
  }

  return (
    <>
      {/* Backdrop */}
      <div
        className="fixed inset-0 z-40 bg-black/40 backdrop-blur-sm"
        onClick={onClose}
        aria-hidden="true"
      />

      {/* Panel */}
      <div
        role="dialog"
        aria-modal="true"
        aria-label="Timeline event details"
        className="fixed z-50 bg-white shadow-xl flex flex-col bottom-0 left-0 right-0 rounded-t-2xl max-h-[85vh] md:inset-y-0 md:left-auto md:right-0 md:bottom-auto md:rounded-none md:max-h-none md:w-full md:max-w-md"
      >
        {/* Drag handle — mobile only */}
        <div className="w-10 h-1 bg-gray-300 rounded-full mx-auto mt-3 mb-1 md:hidden" aria-hidden="true" />
        {/* Header */}
        <div className="flex items-center justify-between px-6 py-4 border-b border-gray-200">
          <h2 className="text-base font-semibold text-gray-900">Event Details</h2>
          <button
            onClick={onClose}
            className="p-2 rounded-lg text-gray-400 hover:text-gray-600 hover:bg-gray-100 transition-colors"
            aria-label="Close panel"
          >
            <svg className="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M6 18L18 6M6 6l12 12" />
            </svg>
          </button>
        </div>

        {/* Content */}
        <div className="flex-1 overflow-y-auto px-6 py-6 space-y-6">
          {/* Event type badge */}
          <div className="flex items-center gap-3">
            <div className={`w-12 h-12 rounded-xl flex items-center justify-center text-2xl ${config.bg} ${config.border} border`}>
              {config.icon}
            </div>
            <div>
              <span className={`inline-flex items-center px-2.5 py-1 rounded-full text-sm font-medium ${config.bg} ${config.color}`}>
                {config.label}
              </span>
            </div>
          </div>

          {/* Date */}
          <div>
            <p className="text-xs font-medium text-gray-500 uppercase tracking-wide mb-1">Date</p>
            <p className="text-sm text-gray-900">{formatDate(event.event_date)}</p>
          </div>

          {/* Description */}
          <div>
            <p className="text-xs font-medium text-gray-500 uppercase tracking-wide mb-1">Description</p>
            <p className="text-sm text-gray-700 leading-relaxed">{event.description}</p>
          </div>

          {/* Source report */}
          {event.report_id && (
            <div>
              <p className="text-xs font-medium text-gray-500 uppercase tracking-wide mb-1">Source Report</p>
              <div className={`flex items-center gap-3 p-3 rounded-lg border ${config.border} ${config.bg}`}>
                <svg className={`w-4 h-4 flex-shrink-0 ${config.color}`} fill="none" stroke="currentColor" viewBox="0 0 24 24">
                  <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M9 12h6m-6 4h6m2 5H7a2 2 0 01-2-2V5a2 2 0 012-2h5.586a1 1 0 01.707.293l5.414 5.414a1 1 0 01.293.707V19a2 2 0 01-2 2z" />
                </svg>
                <span className={`text-xs font-mono ${config.color} break-all`}>{event.report_id}</span>
              </div>
            </div>
          )}

          {/* Event ID */}
          <div>
            <p className="text-xs font-medium text-gray-500 uppercase tracking-wide mb-1">Event ID</p>
            <p className="text-xs font-mono text-gray-400 break-all">{event.event_id}</p>
          </div>
        </div>

        {/* Footer */}
        <div className="px-6 py-4 border-t border-gray-200">
          <button
            onClick={onClose}
            className="w-full px-4 py-2.5 rounded-lg bg-gray-100 text-sm font-medium text-gray-700 hover:bg-gray-200 transition-colors"
          >
            Close
          </button>
        </div>
      </div>
    </>
  )
}
