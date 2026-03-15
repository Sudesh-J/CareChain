'use client'

import { useState } from 'react'
import { ProtectedRoute } from '@/components/ProtectedRoute'
import { DashboardLayout } from '@/components/DashboardLayout'
import { ChatInterface } from '@/components/ChatInterface'
import type { ChatMessage, ChatSource } from '@/components/ChatInterface'
import { useAuth } from '@/hooks/useAuth'

interface AskAiResponse {
  answer: string
  sources: ChatSource[]
  grounding_score: number
}

export default function ChatPage() {
  const { token } = useAuth()
  const [messages, setMessages] = useState<ChatMessage[]>([])
  const [isLoading, setIsLoading] = useState(false)
  const [queryError, setQueryError] = useState<string | null>(null)

  const handleSend = async (question: string) => {
    const userMessage: ChatMessage = {
      id: crypto.randomUUID(),
      role: 'user',
      text: question,
      timestamp: new Date().toISOString(),
    }

    setMessages((prev) => [...prev, userMessage])
    setIsLoading(true)
    setQueryError(null)

    try {
      const res = await fetch(`${process.env.NEXT_PUBLIC_API_URL}/ask-ai`, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          Authorization: `Bearer ${token}`,
        },
        body: JSON.stringify({ question }),
      })

      if (!res.ok) {
        const err = new Error('Request failed') as Error & { status: number }
        err.status = res.status
        throw err
      }

      const data: AskAiResponse = await res.json()

      const assistantMessage: ChatMessage = {
        id: crypto.randomUUID(),
        role: 'assistant',
        text: data.answer,
        timestamp: new Date().toISOString(),
        sources: data.sources,
        grounding_score: data.grounding_score,
      }

      setMessages((prev) => [...prev, assistantMessage])
    } catch (error) {
      const status = (error as Error & { status?: number }).status
      if (status === 401 || status === 403) {
        setQueryError('Your session has expired. Please log in again.')
      } else if (status === 404) {
        setQueryError('No relevant information found in your medical records for this question.')
      } else if (status === 503 || status === 502) {
        setQueryError('The AI service is temporarily unavailable. Please try again in a moment.')
      } else if (!status) {
        setQueryError('Unable to connect. Please check your connection and try again.')
      } else {
        setQueryError('Something went wrong processing your question. Please try again.')
      }
    } finally {
      setIsLoading(false)
    }
  }

  return (
    <ProtectedRoute>
      <DashboardLayout>
        <div className="flex flex-col h-screen md:h-[calc(100vh)] p-6">
          <div className="mb-4">
            <h1 className="text-2xl font-bold text-gray-900">AI Health Assistant</h1>
            <p className="mt-1 text-sm text-gray-500">
              Ask questions about your medical records and get AI-powered answers.
            </p>
          </div>
          <div className="flex-1 min-h-0">
            <ChatInterface
              messages={messages}
              onSend={handleSend}
              isLoading={isLoading}
              error={queryError}
              onDismissError={() => setQueryError(null)}
            />
          </div>
        </div>
      </DashboardLayout>
    </ProtectedRoute>
  )
}
