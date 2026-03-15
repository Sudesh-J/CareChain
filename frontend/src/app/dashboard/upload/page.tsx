'use client'

import { useState } from 'react'
import { ProtectedRoute } from '@/components/ProtectedRoute'
import { DashboardLayout } from '@/components/DashboardLayout'
import { FileUpload } from '@/components/FileUpload'
import { ReportsList } from '@/components/ReportsList'

export default function UploadPage() {
  const [refreshTrigger, setRefreshTrigger] = useState(0)

  return (
    <ProtectedRoute>
      <DashboardLayout>
        <div className="p-6">
          <div className="mb-6">
            <h1 className="text-2xl font-bold text-gray-900">Upload Report</h1>
            <p className="mt-1 text-sm text-gray-500">
              Upload your medical documents for AI-powered analysis and timeline tracking.
            </p>
          </div>

          <div className="bg-white rounded-xl border border-gray-200 p-8">
            <FileUpload onSuccess={() => setRefreshTrigger((n) => n + 1)} />
          </div>

          <ReportsList refreshTrigger={refreshTrigger} />
        </div>
      </DashboardLayout>
    </ProtectedRoute>
  )
}
