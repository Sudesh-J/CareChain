'use client'

import { useState, useRef, useCallback, useEffect, type DragEvent, type ChangeEvent } from 'react'
import api from '@/lib/api'
import type { AxiosProgressEvent } from 'axios'

const ACCEPTED_TYPES = ['application/pdf', 'image/jpeg', 'image/png', 'image/dicom', 'application/dicom']
const ACCEPTED_EXTENSIONS = ['.pdf', '.jpg', '.jpeg', '.png', '.dcm']
const MAX_SIZE_MB = 50

function isAcceptedType(file: File): boolean {
  const ext = '.' + file.name.split('.').pop()?.toLowerCase()
  return ACCEPTED_TYPES.includes(file.type) || ACCEPTED_EXTENSIONS.includes(ext)
}

interface UploadState {
  status: 'idle' | 'uploading' | 'success' | 'error'
  message?: string
  reportId?: string
}

interface FileUploadProps {
  onSuccess?: () => void
}

export function FileUpload({ onSuccess }: FileUploadProps) {
  const [dragActive, setDragActive] = useState(false)
  const [selectedFile, setSelectedFile] = useState<File | null>(null)
  const [uploadState, setUploadState] = useState<UploadState>({ status: 'idle' })
  const [uploadProgress, setUploadProgress] = useState(0)
  const inputRef = useRef<HTMLInputElement>(null)

  const validateFile = (file: File): string | null => {
    if (!isAcceptedType(file)) {
      return 'Unsupported file type. Please upload PDF, JPG, PNG, or DICOM.'
    }
    if (file.size > MAX_SIZE_MB * 1024 * 1024) {
      return `File exceeds ${MAX_SIZE_MB}MB limit.`
    }
    return null
  }

  const handleFile = (file: File) => {
    const error = validateFile(file)
    if (error) {
      setUploadState({ status: 'error', message: error })
      setSelectedFile(null)
      return
    }
    setSelectedFile(file)
    setUploadState({ status: 'idle' })
  }

  const handleDrop = useCallback(
    (e: DragEvent<HTMLDivElement>) => {
      e.preventDefault()
      setDragActive(false)
      const file = e.dataTransfer.files?.[0]
      if (file) handleFile(file)
    },
    // eslint-disable-next-line react-hooks/exhaustive-deps
    []
  )

  const handleDragOver = useCallback((e: DragEvent<HTMLDivElement>) => {
    e.preventDefault()
    setDragActive(true)
  }, [])

  const handleDragLeave = useCallback(() => setDragActive(false), [])

  const handleInputChange = (e: ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0]
    if (file) handleFile(file)
  }

  const handleUpload = async () => {
    if (!selectedFile) return

    setUploadState({ status: 'uploading' })
    setUploadProgress(0)

    const formData = new FormData()
    formData.append('file', selectedFile)

    try {
      const response = await api.post('/upload-report', formData, {
        headers: { 'Content-Type': 'multipart/form-data' },
        onUploadProgress: (progressEvent: AxiosProgressEvent) => {
          const percent = progressEvent.total
            ? Math.round((progressEvent.loaded * 100) / progressEvent.total)
            : 0
          setUploadProgress(percent)
        },
      })
      setUploadProgress(0)
      setUploadState({
        status: 'success',
        message: 'Report uploaded successfully. Processing has started.',
        reportId: response.data.report_id,
      })
      setSelectedFile(null)
      if (inputRef.current) inputRef.current.value = ''
      onSuccess?.()
    } catch (err: unknown) {
      setUploadProgress(0)
      const axiosErr = err as { response?: { status?: number; data?: { detail?: string } }; message?: string }
      const status = axiosErr?.response?.status
      const detail = axiosErr?.response?.data?.detail

      let message: string
      if (!axiosErr?.response) {
        message = 'Network error. Please check your connection and try again.'
      } else if (status === 400) {
        message = detail || 'Invalid request. Please check the file and try again.'
      } else if (status === 401) {
        message = 'Session expired. Please log in again.'
      } else if (status === 413) {
        message = `File is too large. Maximum allowed size is ${MAX_SIZE_MB}MB.`
      } else if (status === 422) {
        message = detail || 'Unsupported file format. Please upload PDF, JPG, PNG, or DICOM.'
      } else if (status && status >= 500) {
        message = 'Server error. Please try again later.'
      } else {
        message = detail || 'Upload failed. Please try again.'
      }

      setUploadState({ status: 'error', message })
    }
  }

  const reset = () => {
    setSelectedFile(null)
    setUploadState({ status: 'idle' })
    setUploadProgress(0)
    if (inputRef.current) inputRef.current.value = ''
  }

  const dismissMessage = () => setUploadState({ status: 'idle' })

  // Auto-dismiss success after 6s, error after 10s
  useEffect(() => {
    if (uploadState.status !== 'success' && uploadState.status !== 'error') return
    const timeout = uploadState.status === 'success' ? 6000 : 10000
    const timer = setTimeout(dismissMessage, timeout)
    return () => clearTimeout(timer)
  }, [uploadState.status])

  return (
    <div className="w-full max-w-xl mx-auto">
      {/* Drop zone */}
      <div
        role="button"
        tabIndex={0}
        aria-label="File upload drop zone"
        onDrop={handleDrop}
        onDragOver={handleDragOver}
        onDragLeave={handleDragLeave}
        onClick={() => inputRef.current?.click()}
        onKeyDown={(e) => e.key === 'Enter' && inputRef.current?.click()}
        className={`relative flex flex-col items-center justify-center gap-3 rounded-xl border-2 border-dashed p-10 cursor-pointer transition-colors
          ${dragActive ? 'border-primary-500 bg-primary-50' : 'border-gray-300 bg-white hover:border-primary-400 hover:bg-gray-50'}
          ${uploadState.status === 'uploading' ? 'pointer-events-none opacity-60' : ''}
        `}
      >
        <input
          ref={inputRef}
          type="file"
          accept=".pdf,.jpg,.jpeg,.png,.dcm"
          className="hidden"
          onChange={handleInputChange}
          aria-hidden="true"
        />

        <div className="w-12 h-12 rounded-full bg-primary-100 flex items-center justify-center text-primary-600">
          <svg className="w-6 h-6" fill="none" stroke="currentColor" viewBox="0 0 24 24">
            <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M4 16v1a3 3 0 003 3h10a3 3 0 003-3v-1m-4-8l-4-4m0 0L8 8m4-4v12" />
          </svg>
        </div>

        {selectedFile ? (
          <div className="text-center">
            <p className="text-sm font-medium text-gray-900">{selectedFile.name}</p>
            <p className="text-xs text-gray-500 mt-0.5">{(selectedFile.size / 1024 / 1024).toFixed(2)} MB</p>
          </div>
        ) : (
          <div className="text-center">
            <p className="text-sm font-medium text-gray-700">
              {dragActive ? 'Drop your file here' : 'Drag & drop or click to select'}
            </p>
            <p className="text-xs text-gray-400 mt-1">PDF, JPG, PNG, DICOM — up to {MAX_SIZE_MB}MB</p>
          </div>
        )}
      </div>

      {/* Status messages */}
      {uploadState.status === 'error' && (
        <div
          role="alert"
          className="mt-3 flex items-start gap-2 text-sm text-red-600 bg-red-50 border border-red-200 rounded-lg px-4 py-3"
        >
          <svg className="w-4 h-4 mt-0.5 shrink-0" fill="none" stroke="currentColor" viewBox="0 0 24 24">
            <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M12 8v4m0 4h.01M21 12a9 9 0 11-18 0 9 9 0 0118 0z" />
          </svg>
          <span className="flex-1">{uploadState.message}</span>
          <button
            onClick={dismissMessage}
            aria-label="Dismiss error message"
            className="ml-auto shrink-0 text-red-400 hover:text-red-600 transition-colors"
          >
            <svg className="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M6 18L18 6M6 6l12 12" />
            </svg>
          </button>
        </div>
      )}

      {uploadState.status === 'success' && (
        <div
          role="status"
          aria-live="polite"
          className="mt-3 flex items-start gap-2 text-sm text-green-700 bg-green-50 border border-green-200 rounded-lg px-4 py-3"
        >
          <svg className="w-4 h-4 mt-0.5 shrink-0" fill="none" stroke="currentColor" viewBox="0 0 24 24">
            <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M5 13l4 4L19 7" />
          </svg>
          <span className="flex-1">{uploadState.message}</span>
          <button
            onClick={dismissMessage}
            aria-label="Dismiss success message"
            className="ml-auto shrink-0 text-green-500 hover:text-green-700 transition-colors"
          >
            <svg className="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M6 18L18 6M6 6l12 12" />
            </svg>
          </button>
        </div>
      )}

      {/* Action buttons */}
      <div className="mt-4 flex gap-3">
        {selectedFile && uploadState.status !== 'uploading' && (
          <>
            <button
              onClick={handleUpload}
              className="flex-1 py-2.5 px-4 rounded-lg bg-primary-600 text-white text-sm font-medium hover:bg-primary-700 transition-colors"
            >
              Upload Report
            </button>
            <button
              onClick={reset}
              className="py-2.5 px-4 rounded-lg border border-gray-300 text-gray-600 text-sm font-medium hover:bg-gray-50 transition-colors"
            >
              Clear
            </button>
          </>
        )}

        {uploadState.status === 'uploading' && (
          <div className="flex-1 flex flex-col gap-2 py-2.5 px-4 rounded-lg bg-primary-100 text-primary-700 text-sm font-medium">
            <div className="flex items-center justify-between">
              <div className="flex items-center gap-2">
                <svg className="w-4 h-4 animate-spin" fill="none" viewBox="0 0 24 24">
                  <circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4" />
                  <path className="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8v8H4z" />
                </svg>
                Uploading...
              </div>
              <span>{uploadProgress}%</span>
            </div>
            <div className="w-full bg-primary-200 rounded-full h-2" role="progressbar" aria-valuenow={uploadProgress} aria-valuemin={0} aria-valuemax={100}>
              <div
                className="bg-primary-600 h-2 rounded-full transition-all duration-200"
                style={{ width: `${uploadProgress}%` }}
              />
            </div>
          </div>
        )}

        {uploadState.status === 'success' && (
          <button
            onClick={reset}
            className="flex-1 py-2.5 px-4 rounded-lg border border-gray-300 text-gray-700 text-sm font-medium hover:bg-gray-50 transition-colors"
          >
            Upload Another
          </button>
        )}
      </div>
    </div>
  )
}
