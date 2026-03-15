'use client'

import { useState, useEffect, type FormEvent } from 'react'
import api from '@/lib/api'

// Types
export interface EmergencyContact {
  name: string
  phone: string
  relationship: string
}

export interface EmergencyProfileData {
  blood_group: string
  allergies: string[]
  current_medications: string[]
  emergency_contacts: EmergencyContact[]
}

interface QrData {
  qrCodeUrl: string
  accessToken: string
  expiresAt: string
}

interface EmergencyProfileFormProps {
  onQrGenerated?: (qrCodeUrl: string, accessToken: string, expiresAt: string) => void
}

const BLOOD_GROUPS = ['A+', 'A-', 'B+', 'B-', 'AB+', 'AB-', 'O+', 'O-']

function DynamicList({
  label,
  items,
  placeholder,
  onAdd,
  onRemove,
  onChange,
}: {
  label: string
  items: string[]
  placeholder: string
  onAdd: () => void
  onRemove: (i: number) => void
  onChange: (i: number, val: string) => void
}) {
  return (
    <div>
      <div className="flex items-center justify-between mb-2">
        <label className="text-sm font-medium text-gray-700">{label}</label>
        <button
          type="button"
          onClick={onAdd}
          className="text-xs text-primary-600 hover:text-primary-700 font-medium flex items-center gap-1"
        >
          <svg className="w-3.5 h-3.5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
            <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M12 4v16m8-8H4" />
          </svg>
          Add
        </button>
      </div>
      {items.length === 0 && (
        <p className="text-xs text-gray-400 italic">None added yet.</p>
      )}
      <div className="space-y-2">
        {items.map((item, i) => (
          <div key={i} className="flex items-center gap-2">
            <input
              type="text"
              value={item}
              onChange={(e) => onChange(i, e.target.value)}
              placeholder={placeholder}
              className="flex-1 text-sm border border-gray-200 rounded-lg px-3 py-2 text-gray-900 focus:outline-none focus:ring-2 focus:ring-primary-300"
            />
            <button
              type="button"
              onClick={() => onRemove(i)}
              aria-label="Remove item"
              className="text-gray-400 hover:text-red-500 transition-colors"
            >
              <svg className="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M6 18L18 6M6 6l12 12" />
              </svg>
            </button>
          </div>
        ))}
      </div>
    </div>
  )
}

function ContactsSection({
  contacts,
  onAdd,
  onRemove,
  onChange,
}: {
  contacts: EmergencyContact[]
  onAdd: () => void
  onRemove: (i: number) => void
  onChange: (i: number, field: keyof EmergencyContact, val: string) => void
}) {
  return (
    <div>
      <div className="flex items-center justify-between mb-2">
        <label className="text-sm font-medium text-gray-700">Emergency Contacts</label>
        <button
          type="button"
          onClick={onAdd}
          className="text-xs text-primary-600 hover:text-primary-700 font-medium flex items-center gap-1"
        >
          <svg className="w-3.5 h-3.5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
            <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M12 4v16m8-8H4" />
          </svg>
          Add Contact
        </button>
      </div>
      {contacts.length === 0 && (
        <p className="text-xs text-gray-400 italic">No contacts added yet.</p>
      )}
      <div className="space-y-3">
        {contacts.map((contact, i) => (
          <div key={i} className="p-3 bg-gray-50 rounded-lg border border-gray-200 space-y-2">
            <div className="flex items-center justify-between">
              <span className="text-xs font-medium text-gray-500">Contact {i + 1}</span>
              <button
                type="button"
                onClick={() => onRemove(i)}
                aria-label="Remove contact"
                className="text-gray-400 hover:text-red-500 transition-colors"
              >
                <svg className="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                  <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M6 18L18 6M6 6l12 12" />
                </svg>
              </button>
            </div>
            <div className="grid grid-cols-1 sm:grid-cols-3 gap-2">
              <input
                type="text"
                value={contact.name}
                onChange={(e) => onChange(i, 'name', e.target.value)}
                placeholder="Full name"
                className="text-sm border border-gray-200 rounded-lg px-3 py-2 text-gray-900 focus:outline-none focus:ring-2 focus:ring-primary-300"
              />
              <input
                type="tel"
                value={contact.phone}
                onChange={(e) => onChange(i, 'phone', e.target.value)}
                placeholder="Phone number"
                className="text-sm border border-gray-200 rounded-lg px-3 py-2 text-gray-900 focus:outline-none focus:ring-2 focus:ring-primary-300"
              />
              <input
                type="text"
                value={contact.relationship}
                onChange={(e) => onChange(i, 'relationship', e.target.value)}
                placeholder="Relationship (e.g. Spouse)"
                className="text-sm border border-gray-200 rounded-lg px-3 py-2 text-gray-900 focus:outline-none focus:ring-2 focus:ring-primary-300"
              />
            </div>
          </div>
        ))}
      </div>
    </div>
  )
}

function QrCodeDisplay({
  qrData,
  onRegenerate,
  isRegenerating,
}: {
  qrData: QrData
  onRegenerate: () => void
  isRegenerating: boolean
}) {
  const expiresFormatted = new Date(qrData.expiresAt).toLocaleDateString('en-US', {
    year: 'numeric',
    month: 'long',
    day: 'numeric',
  })

  return (
    <div
      role="region"
      aria-label="Generated QR Code"
      className="mt-6 p-5 bg-green-50 border border-green-200 rounded-xl"
    >
      <div className="flex items-center gap-2 mb-4">
        <svg className="w-5 h-5 text-green-600 shrink-0" fill="none" stroke="currentColor" viewBox="0 0 24 24">
          <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M5 13l4 4L19 7" />
        </svg>
        <h3 className="text-sm font-semibold text-green-800">Emergency QR Code Generated</h3>
      </div>

      <div className="flex flex-col sm:flex-row items-center gap-6">
        {/* QR image */}
        <div className="shrink-0">
          <img
            src={qrData.qrCodeUrl}
            alt="Emergency QR Code — scan to access emergency health profile"
            className="w-44 h-44 rounded-lg border border-green-300 bg-white p-1"
          />
        </div>

        {/* Details */}
        <div className="flex-1 space-y-3 w-full">
          <div>
            <p className="text-xs font-medium text-gray-500 mb-1">Access Token (preview)</p>
            <p className="text-xs font-mono text-gray-700 break-all bg-white border border-gray-200 rounded px-2 py-1.5">
              {qrData.accessToken.slice(0, 48)}…
            </p>
          </div>
          <div>
            <p className="text-xs font-medium text-gray-500 mb-1">Expires</p>
            <p className="text-sm text-gray-800 font-medium">{expiresFormatted}</p>
          </div>
          <p className="text-xs text-gray-500">
            Print or save this QR code. Emergency responders can scan it to view your critical
            health information without needing an account.
          </p>
          <button
            type="button"
            onClick={() => {
              const a = document.createElement('a')
              a.href = qrData.qrCodeUrl
              a.download = 'emergency-qr-code.png'
              a.click()
            }}
            className="flex items-center gap-2 text-xs text-primary-600 hover:text-primary-700 font-medium transition-colors"
          >
            <svg className="w-3.5 h-3.5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M4 16v1a3 3 0 003 3h10a3 3 0 003-3v-1m-4-4l-4 4m0 0l-4-4m4 4V4" />
            </svg>
            Download QR Code
          </button>
          <button
            type="button"
            onClick={onRegenerate}
            disabled={isRegenerating}
            className={`flex items-center gap-2 text-xs text-primary-600 hover:text-primary-700 font-medium transition-colors ${
              isRegenerating ? 'opacity-50 cursor-not-allowed' : ''
            }`}
          >
            {isRegenerating ? (
              <>
                <svg className="w-3.5 h-3.5 animate-spin" fill="none" viewBox="0 0 24 24">
                  <circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4" />
                  <path className="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4z" />
                </svg>
                Regenerating…
              </>
            ) : (
              <>
                <svg className="w-3.5 h-3.5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                  <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M4 4v5h.582m15.356 2A8.001 8.001 0 004.582 9m0 0H9m11 11v-5h-.581m0 0a8.003 8.003 0 01-15.357-2m15.357 2H15" />
                </svg>
                Regenerate QR Code
              </>
            )}
          </button>
        </div>
      </div>
    </div>
  )
}

export function EmergencyProfileForm({ onQrGenerated }: EmergencyProfileFormProps) {
  const [bloodGroup, setBloodGroup] = useState('')
  const [allergies, setAllergies] = useState<string[]>([])
  const [medications, setMedications] = useState<string[]>([])
  const [contacts, setContacts] = useState<EmergencyContact[]>([])

  const [isLoading, setIsLoading] = useState(false)
  const [isFetching, setIsFetching] = useState(true)
  const [isRegenerating, setIsRegenerating] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [success, setSuccess] = useState(false)
  const [qrData, setQrData] = useState<QrData | null>(null)

  // Load existing profile on mount
  useEffect(() => {
    async function loadProfile() {
      try {
        const res = await api.get<EmergencyProfileData>('/emergency/my-profile')
        const data = res.data
        setBloodGroup(data.blood_group ?? '')
        setAllergies(data.allergies ?? [])
        setMedications(data.current_medications ?? [])
        setContacts(data.emergency_contacts ?? [])
      } catch {
        // No existing profile — start fresh
      } finally {
        setIsFetching(false)
      }
    }
    loadProfile()
  }, [])

  // Allergies helpers
  const addAllergy = () => setAllergies((prev: string[]) => [...prev, ''])
  const removeAllergy = (i: number) => setAllergies((prev: string[]) => prev.filter((_: string, idx: number) => idx !== i))
  const changeAllergy = (i: number, val: string) =>
    setAllergies((prev: string[]) => prev.map((v: string, idx: number) => (idx === i ? val : v)))

  // Medications helpers
  const addMedication = () => setMedications((prev: string[]) => [...prev, ''])
  const removeMedication = (i: number) => setMedications((prev: string[]) => prev.filter((_: string, idx: number) => idx !== i))
  const changeMedication = (i: number, val: string) =>
    setMedications((prev: string[]) => prev.map((v: string, idx: number) => (idx === i ? val : v)))

  // Contacts helpers
  const addContact = () => setContacts((prev: EmergencyContact[]) => [...prev, { name: '', phone: '', relationship: '' }])
  const removeContact = (i: number) => setContacts((prev: EmergencyContact[]) => prev.filter((_: EmergencyContact, idx: number) => idx !== i))
  const changeContact = (i: number, field: keyof EmergencyContact, val: string) =>
    setContacts((prev: EmergencyContact[]) => prev.map((c: EmergencyContact, idx: number) => (idx === i ? { ...c, [field]: val } : c)))

  const generateQr = async (): Promise<QrData> => {
    const res = await api.post<{ qr_code_url: string; access_token: string; expires_at: string }>(
      '/emergency/generate-qr'
    )
    return {
      qrCodeUrl: res.data.qr_code_url,
      accessToken: res.data.access_token,
      expiresAt: res.data.expires_at,
    }
  }

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault()
    setError(null)
    setSuccess(false)
    setIsLoading(true)

    // Filter out empty strings
    const payload = {
      blood_group: bloodGroup || null,
      allergies: allergies.filter((a: string) => a.trim()),
      current_medications: medications.filter((m: string) => m.trim()),
      emergency_contacts: contacts.filter((c: EmergencyContact) => c.name.trim() || c.phone.trim()),
    }

    try {
      // Step 1: Save profile data
      await api.put('/emergency/profile', payload)
      // Step 2: Generate QR code
      const result = await generateQr()
      setQrData(result)
      setSuccess(true)
      onQrGenerated?.(result.qrCodeUrl, result.accessToken, result.expiresAt)
    } catch (err: unknown) {
      const axiosErr = err as { response?: { data?: { detail?: string } } }
      setError(axiosErr?.response?.data?.detail ?? 'Failed to save profile. Please try again.')
    } finally {
      setIsLoading(false)
    }
  }

  const handleRegenerate = async () => {
    setError(null)
    setIsRegenerating(true)
    try {
      const result = await generateQr()
      setQrData(result)
      onQrGenerated?.(result.qrCodeUrl, result.accessToken, result.expiresAt)
    } catch (err: unknown) {
      const axiosErr = err as { response?: { data?: { detail?: string } } }
      setError(axiosErr?.response?.data?.detail ?? 'Failed to regenerate QR code. Please try again.')
    } finally {
      setIsRegenerating(false)
    }
  }

  if (isFetching) {
    return (
      <div className="flex items-center justify-center py-12">
        <svg className="w-5 h-5 animate-spin text-primary-600" fill="none" viewBox="0 0 24 24">
          <circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4" />
          <path className="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4z" />
        </svg>
        <span className="ml-2 text-sm text-gray-500">Loading profile...</span>
      </div>
    )
  }

  return (
    <form onSubmit={handleSubmit} className="space-y-6">
      {/* Blood Group */}
      <div>
        <label htmlFor="blood-group" className="block text-sm font-medium text-gray-700 mb-1">
          Blood Group
        </label>
        <select
          id="blood-group"
          value={bloodGroup}
          onChange={(e) => setBloodGroup(e.target.value)}
          className="w-full sm:w-48 text-sm border border-gray-200 rounded-lg px-3 py-2 text-gray-900 focus:outline-none focus:ring-2 focus:ring-primary-300"
        >
          <option value="">Select blood group</option>
          {BLOOD_GROUPS.map((bg) => (
            <option key={bg} value={bg}>{bg}</option>
          ))}
        </select>
      </div>

      {/* Allergies */}
      <DynamicList
        label="Allergies"
        items={allergies}
        placeholder="e.g. Penicillin, Peanuts"
        onAdd={addAllergy}
        onRemove={removeAllergy}
        onChange={changeAllergy}
      />

      {/* Medications */}
      <DynamicList
        label="Current Medications"
        items={medications}
        placeholder="e.g. Metformin 500mg"
        onAdd={addMedication}
        onRemove={removeMedication}
        onChange={changeMedication}
      />

      {/* Emergency Contacts */}
      <ContactsSection
        contacts={contacts}
        onAdd={addContact}
        onRemove={removeContact}
        onChange={changeContact}
      />

      {/* Error */}
      {error && (
        <div role="alert" className="flex items-start gap-2 text-sm text-red-700 bg-red-50 border border-red-200 rounded-lg px-4 py-3">
          <svg className="w-4 h-4 mt-0.5 shrink-0" fill="none" stroke="currentColor" viewBox="0 0 24 24">
            <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M12 8v4m0 4h.01M21 12a9 9 0 11-18 0 9 9 0 0118 0z" />
          </svg>
          <span>{error}</span>
        </div>
      )}

      {/* Submit */}
      <button
        type="submit"
        disabled={isLoading}
        className={`flex items-center gap-2 px-5 py-2.5 rounded-lg bg-primary-600 text-white text-sm font-medium hover:bg-primary-700 transition-colors ${
          isLoading ? 'opacity-60 cursor-not-allowed' : ''
        }`}
      >
        {isLoading ? (
          <>
            <svg className="w-4 h-4 animate-spin" fill="none" viewBox="0 0 24 24">
              <circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4" />
              <path className="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4z" />
            </svg>
            Saving...
          </>
        ) : (
          <>
            <svg className="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M12 4v1m6 11h2m-6 0h-2v4m0-11v3m0 0h.01M12 12h4.01M16 20h4M4 12h4m12 0h.01M5 8h2a1 1 0 001-1V5a1 1 0 00-1-1H5a1 1 0 00-1 1v2a1 1 0 001 1zm12 0h2a1 1 0 001-1V5a1 1 0 00-1-1h-2a1 1 0 00-1 1v2a1 1 0 001 1zM5 20h2a1 1 0 001-1v-2a1 1 0 00-1-1H5a1 1 0 00-1 1v2a1 1 0 001 1z" />
            </svg>
            Save & Generate QR
          </>
        )}
      </button>

      {/* QR Code display — shown inline after generation */}
      {success && qrData && (
        <QrCodeDisplay
          qrData={qrData}
          onRegenerate={handleRegenerate}
          isRegenerating={isRegenerating}
        />
      )}
    </form>
  )
}
