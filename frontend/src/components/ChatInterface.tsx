'use client'

import { useEffect, useRef, useState, KeyboardEvent, ChangeEvent } from 'react'

export interface ChatSource {
  report_id: string
  report_date: string
  relevance_score: number
}

export interface ChatMessage {
  id: string
  role: 'user' | 'assistant'
  text: string
  timestamp: string
  sources?: ChatSource[]
  grounding_score?: number
}

interface ChatInterfaceProps {
  messages: ChatMessage[]
  onSend: (question: string) => void
  isLoading?: boolean
  error?: string | null
  onDismissError?: () => void
}

function formatTime(iso: string): string {
  return new Date(iso).toLocaleTimeString('en-US', {
    hour: '2-digit',
    minute: '2-digit',
  })
}

function formatDate(iso: string): string {
  return new Date(iso).toLocaleDateString('en-US', {
    month: 'short',
    day: 'numeric',
    year: 'numeric',
  })
}

function UserMessage({ message }: { message: ChatMessage }) {
  return (
    <div className="flex justify-end">
      <div className="max-w-[75%]">
        <div className="bg-primary-600 text-white rounded-2xl rounded-tr-sm px-4 py-3">
          <p className="text-sm leading-relaxed">{message.text}</p>
        </div>
        <p className="text-xs text-gray-400 mt-1 text-right">{formatTime(message.timestamp)}</p>
      </div>
    </div>
  )
}

function SourceCitation({ source }: { source: ChatSource }) {
  return (
    <div className="flex items-center gap-2 px-3 py-1.5 bg-white border border-gray-200 rounded-lg text-xs text-gray-600">
      <svg className="w-3.5 h-3.5 text-primary-500 shrink-0" fill="none" stroke="currentColor" viewBox="0 0 24 24">
        <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M9 12h6m-6 4h6m2 5H7a2 2 0 01-2-2V5a2 2 0 012-2h5.586a1 1 0 01.707.293l5.414 5.414a1 1 0 01.293.707V19a2 2 0 01-2 2z" />
      </svg>
      <span className="truncate font-mono text-gray-500">{source.report_id.slice(0, 8)}…</span>
      <span className="text-gray-400">·</span>
      <span>{formatDate(source.report_date)}</span>
      <span className="text-gray-400">·</span>
      <span className="text-primary-600 font-medium">{Math.round(source.relevance_score * 100)}%</span>
    </div>
  )
}

function AssistantMessage({ message }: { message: ChatMessage }) {
  const hasSources = message.sources && message.sources.length > 0

  return (
    <div className="flex justify-start">
      <div className="max-w-[80%]">
        <div className="flex items-start gap-2.5">
          {/* Avatar */}
          <div className="w-7 h-7 rounded-full bg-primary-100 flex items-center justify-center shrink-0 mt-0.5">
            <svg className="w-4 h-4 text-primary-600" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M9.663 17h4.673M12 3v1m6.364 1.636l-.707.707M21 12h-1M4 12H3m3.343-5.657l-.707-.707m2.828 9.9a5 5 0 117.072 0l-.548.547A3.374 3.374 0 0014 18.469V19a2 2 0 11-4 0v-.531c0-.895-.356-1.754-.988-2.386l-.548-.547z" />
            </svg>
          </div>

          <div className="flex-1 min-w-0">
            <div className="bg-white border border-gray-200 rounded-2xl rounded-tl-sm px-4 py-3 shadow-sm">
              <p className="text-sm text-gray-800 leading-relaxed whitespace-pre-wrap">{message.text}</p>
            </div>

            {/* Sources */}
            {hasSources && (
              <div className="mt-2">
                <p className="text-xs text-gray-400 mb-1.5 ml-1">Sources</p>
                <div className="flex flex-wrap gap-1.5">
                  {message.sources!.map((source) => (
                    <div key={source.report_id}><SourceCitation source={source} /></div>
                  ))}
                </div>
              </div>
            )}

            <p className="text-xs text-gray-400 mt-1 ml-1">{formatTime(message.timestamp)}</p>
          </div>
        </div>
      </div>
    </div>
  )
}

function TypingIndicator() {
  return (
    <div className="flex justify-start">
      <div className="flex items-start gap-2.5">
        <div className="w-7 h-7 rounded-full bg-primary-100 flex items-center justify-center shrink-0 mt-0.5">
          <svg className="w-4 h-4 text-primary-600" fill="none" stroke="currentColor" viewBox="0 0 24 24">
            <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M9.663 17h4.673M12 3v1m6.364 1.636l-.707.707M21 12h-1M4 12H3m3.343-5.657l-.707-.707m2.828 9.9a5 5 0 117.072 0l-.548.547A3.374 3.374 0 0014 18.469V19a2 2 0 11-4 0v-.531c0-.895-.356-1.754-.988-2.386l-.548-.547z" />
          </svg>
        </div>
        <div className="bg-white border border-gray-200 rounded-2xl rounded-tl-sm px-4 py-3 shadow-sm">
          <div className="flex items-center gap-1.5" aria-label="AI is thinking">
            <span className="w-2 h-2 rounded-full bg-primary-400 animate-bounce" style={{ animationDelay: '0ms' }} />
            <span className="w-2 h-2 rounded-full bg-primary-400 animate-bounce" style={{ animationDelay: '150ms' }} />
            <span className="w-2 h-2 rounded-full bg-primary-400 animate-bounce" style={{ animationDelay: '300ms' }} />
          </div>
        </div>
      </div>
    </div>
  )
}

function EmptyState() {
  return (
    <div className="flex flex-col items-center justify-center h-full py-16 text-center px-6">
      <div className="w-14 h-14 rounded-full bg-primary-100 flex items-center justify-center mb-4">
        <svg className="w-7 h-7 text-primary-600" fill="none" stroke="currentColor" viewBox="0 0 24 24">
          <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M8 10h.01M12 10h.01M16 10h.01M9 16H5a2 2 0 01-2-2V6a2 2 0 012-2h14a2 2 0 012 2v8a2 2 0 01-2 2h-5l-5 5v-5z" />
        </svg>
      </div>
      <h3 className="text-sm font-semibold text-gray-900 mb-1">Ask about your records</h3>
      <p className="text-xs text-gray-500 max-w-xs">
        Ask questions about your medical reports and get AI-powered explanations grounded in your documents.
      </p>
    </div>
  )
}

const MAX_CHARS = 500
const WARN_CHARS = 450
const MIN_CHARS = 3

function validateQuestion(value: string): string | null {
  const trimmed = value.trim()
  if (!trimmed) return 'Please enter a question'
  if (trimmed.length < MIN_CHARS) return 'Question must be at least 3 characters'
  if (value.length > MAX_CHARS) return 'Question must be 500 characters or less'
  return null
}

function QuestionInput({
  onSend,
  isLoading = false,
}: {
  onSend: (question: string) => void
  isLoading?: boolean
}) {
  const [value, setValue] = useState('')
  const [error, setError] = useState<string | null>(null)
  const textareaRef = useRef<HTMLTextAreaElement>(null)

  // Auto-grow textarea up to ~4 rows
  useEffect(() => {
    const el = textareaRef.current
    if (!el) return
    el.style.height = 'auto'
    const lineHeight = 24
    const maxHeight = lineHeight * 4 + 24 // 4 rows + padding
    el.style.height = Math.min(el.scrollHeight, maxHeight) + 'px'
  }, [value])

  const handleSubmit = () => {
    const validationError = validateQuestion(value)
    if (validationError) {
      setError(validationError)
      return
    }
    onSend(value.trim())
    setValue('')
    setError(null)
  }

  const handleKeyDown = (e: KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault()
      handleSubmit()
    }
  }

  const handleChange = (e: ChangeEvent<HTMLTextAreaElement>) => {
    setValue(e.target.value)
    if (error) setError(null)
  }

  const charCount = value.length
  const charCountClass = charCount > WARN_CHARS ? 'text-red-500' : 'text-gray-400'

  return (
    <div className="px-4 py-3">
      {error && (
        <p className="text-red-500 text-xs mb-2">{error}</p>
      )}
      <div className="flex items-end gap-2">
        <textarea
          ref={textareaRef}
          value={value}
          onChange={handleChange}
          onKeyDown={handleKeyDown}
          disabled={isLoading}
          placeholder="Ask a question about your medical records…"
          rows={1}
          className={`flex-1 resize-none rounded-xl border border-gray-200 px-4 py-2.5 text-sm text-gray-900 placeholder-gray-400 focus:outline-none focus:ring-2 focus:ring-primary-500 focus:border-transparent transition-colors ${
            isLoading ? 'opacity-50 cursor-not-allowed bg-gray-50' : 'bg-white'
          }`}
          style={{ minHeight: '44px', maxHeight: '120px', overflowY: 'auto' }}
        />
        <button
          onClick={handleSubmit}
          disabled={isLoading}
          className={`shrink-0 flex items-center justify-center w-10 h-10 rounded-xl bg-primary-600 hover:bg-primary-700 text-white transition-colors ${
            isLoading ? 'opacity-50 cursor-not-allowed' : ''
          }`}
          aria-label="Send"
        >
          {isLoading ? (
            <svg className="w-4 h-4 animate-spin" fill="none" viewBox="0 0 24 24">
              <circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4" />
              <path className="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4z" />
            </svg>
          ) : (
            <svg className="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M12 19l9 2-9-18-9 18 9-2zm0 0v-8" />
            </svg>
          )}
        </button>
      </div>
      <p className={`text-xs mt-1.5 text-right ${charCountClass}`}>
        {charCount} / {MAX_CHARS}
      </p>
    </div>
  )
}

export function ChatInterface({ messages, onSend, isLoading = false, error, onDismissError }: ChatInterfaceProps) {
  const bottomRef = useRef<HTMLDivElement>(null)

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: 'smooth' })
  }, [messages])

  return (
    <div className="bg-white rounded-xl border border-gray-200 flex flex-col overflow-hidden" style={{ minHeight: '400px' }}>
      {/* Header */}
      <div className="px-6 py-4 border-b border-gray-100 flex items-center gap-3">
        <div className="w-8 h-8 rounded-full bg-primary-100 flex items-center justify-center">
          <svg className="w-4 h-4 text-primary-600" fill="none" stroke="currentColor" viewBox="0 0 24 24">
            <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M9.663 17h4.673M12 3v1m6.364 1.636l-.707.707M21 12h-1M4 12H3m3.343-5.657l-.707-.707m2.828 9.9a5 5 0 117.072 0l-.548.547A3.374 3.374 0 0014 18.469V19a2 2 0 11-4 0v-.531c0-.895-.356-1.754-.988-2.386l-.548-.547z" />
          </svg>
        </div>
        <div>
          <h2 className="text-base font-semibold text-gray-900">AI Health Assistant</h2>
          <p className="text-xs text-gray-500">Ask questions about your medical records</p>
        </div>
      </div>

      {/* Message history */}
      <div className="flex-1 overflow-y-auto px-6 py-4 space-y-4">
        {messages.length === 0 ? (
          <EmptyState />
        ) : (
          messages.map((message) =>
            message.role === 'user' ? (
              <div key={message.id}><UserMessage message={message} /></div>
            ) : (
              <div key={message.id}><AssistantMessage message={message} /></div>
            )
          )
        )}
        {isLoading && <TypingIndicator />}
        <div ref={bottomRef} />
      </div>

      {/* Error banner */}
      {error && (
        <div className="mx-4 mb-2 flex items-start gap-2 rounded-lg bg-rose-50 border border-rose-200 px-3 py-2.5">
          <svg className="w-4 h-4 text-rose-500 shrink-0 mt-0.5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
            <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M12 8v4m0 4h.01M21 12a9 9 0 11-18 0 9 9 0 0118 0z" />
          </svg>
          <p className="flex-1 text-xs text-rose-700">{error}</p>
          <button
            onClick={onDismissError}
            className="shrink-0 text-rose-400 hover:text-rose-600 transition-colors"
            aria-label="Dismiss error"
          >
            <svg className="w-3.5 h-3.5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M6 18L18 6M6 6l12 12" />
            </svg>
          </button>
        </div>
      )}

      {/* Input area */}
      <div className="border-t border-gray-100">
        <QuestionInput onSend={onSend} isLoading={isLoading} />
      </div>
    </div>
  )
}
