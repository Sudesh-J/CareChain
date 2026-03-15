'use client'

import { useState } from 'react'
import { ProtectedRoute } from '@/components/ProtectedRoute'
import { DashboardLayout } from '@/components/DashboardLayout'
import { EmergencyProfileForm } from '@/components/EmergencyProfileForm'
import { EmergencyAccessLogs } from '@/components/EmergencyAccessLogs'

interface QrResult {
  qrCodeUrl: string
  accessToken: string
  expiresAt: string
}

export default function EmergencyPage() {
  const [qrResult, setQrResult] = useState<QrResult | null>(null)

  const handleQrGenerated = (qrCodeUrl: string, accessToken: string, expiresAt: string) => {
    setQrResult({ qrCodeUrl, accessToken, expiresAt })
    window.scrollTo({ top: 0, behavior: 'smooth' })
  }

  return (
    <ProtectedRoute>
      <DashboardLayout>
        <div className="p-6 max-w-2xl mx-auto">
          <div className="mb-6">
            <h1 className="text-2xl font-bold text-gray-900">Emergency Profile</h1>
            <p className="mt-1 text-sm text-gray-500">
              Fill in your critical health information. A QR code will be generated that emergency
              responders can scan to access this data.
            </p>
          </div>

          {/* QR Code display */}
          {qrResult && (
            <div className="mb-8 bg-white rounded-xl border border-gray-200 p-6">
              <h2 className="text-base font-semibold text-gray-900 mb-4">Your Emergency QR Code</h2>
              <div className="flex flex-col sm:flex-row items-center gap-6">
                <img
                  src={qrResult.qrCodeUrl}
                  alt="Emergency QR Code"
                  className="w-48 h-48 rounded-lg border border-gray-200"
                />
                <div className="flex-1 space-y-3">
                  <div>
                    <p className="text-xs text-gray-500 mb-1">Access Token</p>
                    <p className="text-xs font-mono text-gray-700 break-all bg-gray-50 rounded px-2 py-1">
                      {qrResult.accessToken.slice(0, 40)}…
                    </p>
                  </div>
                  <div>
                    <p className="text-xs text-gray-500 mb-1">Expires</p>
                    <p className="text-sm text-gray-700">
                      {new Date(qrResult.expiresAt).toLocaleDateString('en-US', {
                        year: 'numeric',
                        month: 'long',
                        day: 'numeric',
                      })}
                    </p>
                  </div>
                  <p className="text-xs text-gray-400">
                    Print or save this QR code. Emergency responders can scan it to view your critical
                    health information without needing an account.
                  </p>
                </div>
              </div>
            </div>
          )}

          {/* Profile form */}
          <div className="bg-white rounded-xl border border-gray-200 p-6">
            <h2 className="text-base font-semibold text-gray-900 mb-6">Health Information</h2>
            <EmergencyProfileForm onQrGenerated={handleQrGenerated} />
          </div>

          {/* Access log */}
          <div className="mt-6">
            <EmergencyAccessLogs />
          </div>
        </div>
      </DashboardLayout>
    </ProtectedRoute>
  )
}
