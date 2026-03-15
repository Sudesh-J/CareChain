'use client'

import { useEffect, useState } from 'react'
import { useSearchParams } from 'next/navigation'

const API_URL = process.env.NEXT_PUBLIC_API_URL || 'http://localhost:8000'

interface EmergencyContact {
  name: string
  phone: string
  relationship: string
}

interface EmergencyProfile {
  blood_group: string | null
  allergies: string[]
  current_medications: string[]
  emergency_contacts: EmergencyContact[]
}

export default function EmergencyPage() {
  const searchParams = useSearchParams()
  const token = searchParams.get('token')

  const [profile, setProfile] = useState<EmergencyProfile | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    if (!token) {
      setError('No access token provided.')
      setLoading(false)
      return
    }

    async function fetchProfile() {
      try {
        const res = await fetch(`${API_URL}/emergency/profile?token=${encodeURIComponent(token!)}`)
        if (res.status === 401) {
          setError('This emergency access link is invalid or has expired.')
          return
        }
        if (!res.ok) {
          setError('Unable to load emergency profile. Please try again.')
          return
        }
        const data: EmergencyProfile = await res.json()
        setProfile(data)
      } catch {
        setError('Unable to connect to the server. Please check your connection.')
      } finally {
        setLoading(false)
      }
    }

    fetchProfile()
  }, [token])

  if (loading) {
    return (
      <div className="min-h-screen bg-gray-50 flex items-center justify-center">
        <div className="text-center">
          <svg
            className="w-10 h-10 animate-spin text-red-600 mx-auto mb-4"
            fill="none"
            viewBox="0 0 24 24"
          >
            <circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4" />
            <path className="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4z" />
          </svg>
          <p className="text-lg text-gray-600 font-medium">Loading emergency profile...</p>
        </div>
      </div>
    )
  }

  if (error) {
    return (
      <div className="min-h-screen bg-gray-50 flex items-center justify-center p-4">
        <div className="max-w-md w-full bg-white rounded-2xl border-2 border-red-200 p-8 text-center shadow-sm">
          <div className="w-16 h-16 bg-red-100 rounded-full flex items-center justify-center mx-auto mb-4">
            <svg className="w-8 h-8 text-red-600" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M12 9v2m0 4h.01M10.29 3.86L1.82 18a2 2 0 001.71 3h16.94a2 2 0 001.71-3L13.71 3.86a2 2 0 00-3.42 0z" />
            </svg>
          </div>
          <h1 className="text-2xl font-bold text-gray-900 mb-2">Access Denied</h1>
          <p className="text-gray-600 text-lg">{error}</p>
        </div>
      </div>
    )
  }

  const hasData =
    profile &&
    (profile.blood_group ||
      profile.allergies.length > 0 ||
      profile.current_medications.length > 0 ||
      profile.emergency_contacts.length > 0)

  return (
    <div className="min-h-screen bg-red-50 p-4 sm:p-8">
      <div className="max-w-2xl mx-auto">
        {/* Header */}
        <div className="bg-red-600 text-white rounded-2xl p-6 mb-6 text-center shadow">
          <div className="flex items-center justify-center gap-3 mb-2">
            <svg className="w-8 h-8" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M4.318 6.318a4.5 4.5 0 000 6.364L12 20.364l7.682-7.682a4.5 4.5 0 00-6.364-6.364L12 7.636l-1.318-1.318a4.5 4.5 0 00-6.364 0z" />
            </svg>
            <h1 className="text-3xl font-bold tracking-wide">EMERGENCY PROFILE</h1>
          </div>
          <p className="text-red-100 text-sm">For emergency responders — critical health information</p>
        </div>

        {!hasData ? (
          <div className="bg-white rounded-2xl border border-gray-200 p-8 text-center shadow-sm">
            <p className="text-gray-500 text-lg">No emergency profile information has been set up yet.</p>
          </div>
        ) : (
          <div className="space-y-4">
            {/* Blood Group */}
            {profile!.blood_group && (
              <div className="bg-white rounded-2xl border-2 border-red-200 p-6 shadow-sm">
                <h2 className="text-sm font-semibold text-red-600 uppercase tracking-widest mb-2">Blood Group</h2>
                <p className="text-5xl font-black text-gray-900">{profile!.blood_group}</p>
              </div>
            )}

            {/* Allergies */}
            {profile!.allergies.length > 0 && (
              <div className="bg-white rounded-2xl border-2 border-orange-200 p-6 shadow-sm">
                <h2 className="text-sm font-semibold text-orange-600 uppercase tracking-widest mb-3">
                  ⚠ Allergies
                </h2>
                <ul className="space-y-2">
                  {profile!.allergies.map((allergy, i) => (
                    <li key={i} className="text-xl font-semibold text-gray-900 flex items-center gap-2">
                      <span className="w-2 h-2 rounded-full bg-orange-400 shrink-0" />
                      {allergy}
                    </li>
                  ))}
                </ul>
              </div>
            )}

            {/* Current Medications */}
            {profile!.current_medications.length > 0 && (
              <div className="bg-white rounded-2xl border-2 border-blue-200 p-6 shadow-sm">
                <h2 className="text-sm font-semibold text-blue-600 uppercase tracking-widest mb-3">
                  Current Medications
                </h2>
                <ul className="space-y-2">
                  {profile!.current_medications.map((med, i) => (
                    <li key={i} className="text-xl font-semibold text-gray-900 flex items-center gap-2">
                      <span className="w-2 h-2 rounded-full bg-blue-400 shrink-0" />
                      {med}
                    </li>
                  ))}
                </ul>
              </div>
            )}

            {/* Emergency Contacts */}
            {profile!.emergency_contacts.length > 0 && (
              <div className="bg-white rounded-2xl border-2 border-green-200 p-6 shadow-sm">
                <h2 className="text-sm font-semibold text-green-600 uppercase tracking-widest mb-4">
                  Emergency Contacts
                </h2>
                <div className="space-y-4">
                  {profile!.emergency_contacts.map((contact, i) => (
                    <div key={i} className="flex items-start gap-4 p-4 bg-green-50 rounded-xl">
                      <div className="w-10 h-10 rounded-full bg-green-200 flex items-center justify-center shrink-0">
                        <svg className="w-5 h-5 text-green-700" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                          <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M16 7a4 4 0 11-8 0 4 4 0 018 0zM12 14a7 7 0 00-7 7h14a7 7 0 00-7-7z" />
                        </svg>
                      </div>
                      <div>
                        <p className="text-xl font-bold text-gray-900">{contact.name}</p>
                        <p className="text-base text-gray-600">{contact.relationship}</p>
                        <a
                          href={`tel:${contact.phone}`}
                          className="text-xl font-semibold text-green-700 hover:text-green-800 mt-1 block"
                        >
                          {contact.phone}
                        </a>
                      </div>
                    </div>
                  ))}
                </div>
              </div>
            )}
          </div>
        )}

        <p className="text-center text-xs text-gray-400 mt-6">
          This page is for emergency use only. Information is provided by the patient.
        </p>
      </div>
    </div>
  )
}
