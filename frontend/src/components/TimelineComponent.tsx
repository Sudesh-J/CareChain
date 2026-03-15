'use client'

import { useEffect, useState } from 'react'
import api from '@/lib/api'
import type { TimelineEvent } from '@/types'
import { TimelineEventDetail } from '@/components/TimelineEventDetail'

const EVENT_TYPES = ['blood_test', 'imaging', 'surgery', 'medication', 'visit'] as const

const EVENT_TYPE_CONFIG: Record<
  TimelineEvent['event_type'],
  { label: string; color: string; bg: string; icon: string }
> = {
  blood_test: { label: 'Blood Test', color: 'text-red-700', bg: 'bg-red-100', icon: '🩸' },
  imaging: { label: 'Imaging', color: 'text-blue-700', bg: 'bg-blue-100', icon: '🔬' },
  surgery: { label: 'Surgery', color: 'text-purple-700', bg: 'bg-purple-100', icon: '🏥' },
  medication: { label: 'Medication', color: 'text-green-700', bg: 'bg-green-100', icon: '💊' },
  visit: { label: 'Visit', color: 'text-orange-700', bg: 'bg-orange-100', icon: '👨‍⚕️' },
}

function formatDate(isoDate: string): string {
  try {
    return new Date(isoDate).toLocaleDateString('en-US', {
      year: 'numeric',
      month: 'long',
      day: 'numeric',
    })
  } catch {
    return isoDate
  }
}

export function TimelineComponent() {
  const [events, setEvents] = useState<TimelineEvent[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [selectedEvent, setSelectedEvent] = useState<TimelineEvent | null>(null)

  // Filter state
  const [startDate, setStartDate] = useState('')
  const [endDate, setEndDate] = useState('')
  const [eventType, setEventType] = useState('')

  useEffect(() => {
    async function fetchTimeline() {
      try {
        setLoading(true)
        setError(null)
        const params: Record<string, string> = {}
        if (startDate) params.start_date = startDate
        if (endDate) params.end_date = endDate
        if (eventType) params.event_type = eventType

        const response = await api.get<{ events: TimelineEvent[] }>('/timeline', { params })
        setEvents(response.data.events ?? [])
      } catch {
        setError('Failed to load timeline. Please try again.')
      } finally {
        setLoading(false)
      }
    }

    fetchTimeline()
  }, [startDate, endDate, eventType])

  function handleClearFilters() {
    setStartDate('')
    setEndDate('')
    setEventType('')
  }

  const hasActiveFilters = startDate || endDate || eventType

  return (
    <div className="bg-white rounded-xl border border-gray-200 p-6">
      <div className="flex flex-wrap items-center justify-between gap-3 mb-4">
        <h2 className="text-base font-semibold text-gray-900">Health Timeline</h2>
        {hasActiveFilters && (
          <button
            onClick={handleClearFilters}
            className="text-xs text-gray-500 hover:text-gray-700 underline"
          >
            Clear filters
          </button>
        )}
      </div>

      {/* Filters */}
      <div className="grid grid-cols-1 sm:grid-cols-3 gap-3 mb-6">
        <div className="flex flex-col gap-1 w-full">
          <label htmlFor="timeline-start-date" className="text-xs text-gray-500">
            From
          </label>
          <input
            id="timeline-start-date"
            type="date"
            value={startDate}
            onChange={(e) => setStartDate(e.target.value)}
            className="w-full text-sm border border-gray-200 rounded-lg px-3 py-1.5 text-gray-700 focus:outline-none focus:ring-2 focus:ring-primary-300"
          />
        </div>

        <div className="flex flex-col gap-1 w-full">
          <label htmlFor="timeline-end-date" className="text-xs text-gray-500">
            To
          </label>
          <input
            id="timeline-end-date"
            type="date"
            value={endDate}
            onChange={(e) => setEndDate(e.target.value)}
            className="w-full text-sm border border-gray-200 rounded-lg px-3 py-1.5 text-gray-700 focus:outline-none focus:ring-2 focus:ring-primary-300"
          />
        </div>

        <div className="flex flex-col gap-1 w-full">
          <label htmlFor="timeline-event-type" className="text-xs text-gray-500">
            Event type
          </label>
          <select
            id="timeline-event-type"
            value={eventType}
            onChange={(e) => setEventType(e.target.value)}
            className="w-full text-sm border border-gray-200 rounded-lg px-3 py-1.5 text-gray-700 focus:outline-none focus:ring-2 focus:ring-primary-300"
          >
            <option value="">All types</option>
            {EVENT_TYPES.map((t) => (
              <option key={t} value={t}>
                {EVENT_TYPE_CONFIG[t].icon} {EVENT_TYPE_CONFIG[t].label}
              </option>
            ))}
          </select>
        </div>
      </div>

      {loading && (
        <div className="flex items-center justify-center py-12">
          <div className="flex items-center gap-3 text-gray-500">
            <svg className="w-5 h-5 animate-spin" fill="none" viewBox="0 0 24 24">
              <circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4" />
              <path className="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4z" />
            </svg>
            <span className="text-sm">Loading timeline...</span>
          </div>
        </div>
      )}

      {!loading && error && (
        <div className="flex items-center gap-3 p-4 bg-red-50 border border-red-200 rounded-lg text-sm text-red-700">
          <svg className="w-5 h-5 flex-shrink-0" fill="none" stroke="currentColor" viewBox="0 0 24 24">
            <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M12 8v4m0 4h.01M21 12a9 9 0 11-18 0 9 9 0 0118 0z" />
          </svg>
          {error}
        </div>
      )}

      {!loading && !error && events.length === 0 && (
        <div className="flex flex-col items-center justify-center py-12 text-center">
          <div className="w-12 h-12 rounded-full bg-gray-100 flex items-center justify-center mb-3">
            <svg className="w-6 h-6 text-gray-400" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M9 5H7a2 2 0 00-2 2v12a2 2 0 002 2h10a2 2 0 002-2V7a2 2 0 00-2-2h-2M9 5a2 2 0 002 2h2a2 2 0 002-2M9 5a2 2 0 012-2h2a2 2 0 012 2" />
            </svg>
          </div>
          <p className="text-sm font-medium text-gray-900">
            {hasActiveFilters ? 'No events match your filters' : 'No timeline events yet'}
          </p>
          <p className="mt-1 text-xs text-gray-500">
            {hasActiveFilters
              ? 'Try adjusting the date range or event type.'
              : 'Upload a medical report to start building your health timeline.'}
          </p>
        </div>
      )}

      {!loading && !error && events.length > 0 && (
        <ol className="relative border-l border-gray-200 ml-3 space-y-6">
          {events.map((event: TimelineEvent, index: number) => {
            const config = EVENT_TYPE_CONFIG[event.event_type] ?? {
              label: event.event_type,
              color: 'text-gray-700',
              bg: 'bg-gray-100',
              icon: '📋',
            }
            return (
              <li key={event.event_id ?? index} className="ml-6">
                <span className="absolute -left-3 flex items-center justify-center w-6 h-6 rounded-full bg-white border-2 border-primary-400 text-xs">
                  {config.icon}
                </span>
                <button
                  type="button"
                  onClick={() => setSelectedEvent(event)}
                  className="w-full text-left p-4 bg-gray-50 rounded-lg border border-gray-100 hover:border-primary-200 hover:bg-primary-50 transition-colors cursor-pointer focus:outline-none focus:ring-2 focus:ring-primary-300"
                >
                  <div className="flex flex-wrap items-center gap-2 mb-1">
                    <span className={`inline-flex items-center px-2 py-0.5 rounded-full text-xs font-medium ${config.bg} ${config.color}`}>
                      {config.label}
                    </span>
                    <time className="text-xs text-gray-500">{formatDate(event.event_date)}</time>
                    <svg className="w-3.5 h-3.5 text-gray-400 ml-auto" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                      <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M9 5l7 7-7 7" />
                    </svg>
                  </div>
                  <p className="text-sm text-gray-700 line-clamp-2">{event.description}</p>
                </button>
              </li>
            )
          })}
        </ol>
      )}

      <TimelineEventDetail event={selectedEvent} onClose={() => setSelectedEvent(null)} />
    </div>
  )
}
