export interface User {
  id: string
  name: string
  email: string
  role: 'Patient' | 'Doctor'
}

export interface Report {
  report_id: string
  upload_date: string
  report_type: string
  summary: string
  processing_status: 'processing' | 'completed' | 'failed'
}

export interface TimelineEvent {
  event_id: string
  event_date: string
  event_type: 'blood_test' | 'imaging' | 'surgery' | 'medication' | 'visit'
  description: string
  report_id: string
}

export interface AIResponse {
  answer: string
  sources: Array<{
    report_id: string
    report_date: string
    relevance_score: number
  }>
  grounding_score: number
}
