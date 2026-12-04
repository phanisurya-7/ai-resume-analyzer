import axios from 'axios'
import type {
  ResumeUploadResponse,
  ResumeVersionDeleteResponse,
  ResumeVersionDetailResponse,
  ResumeVersionListResponse,
  ResumeVersionSavePayload,
  TailoredResumePdfExportPayload,
  TailoredResumeResponse,
} from '../types/tailoring'

const API_BASE_URL =
  import.meta.env.VITE_API_BASE_URL || 'http://localhost:8000/api/v1'

export const API_TIMEOUTS = {
  /** Standard JSON CRUD, ATS scoring, and version management calls. */
  standard: 15_000,
  /** 5 MB PDF upload transfer plus PyMuPDF inspection and DB persistence. */
  upload: 30_000,
  /** PDF extraction, matching, and up to two sequential Gemini calls (15s each). */
  tailor: 45_000,
  /** In-memory ReportLab A4 PDF rendering and binary stream download. */
  pdfExport: 30_000,
} as const

export interface ParsedApiError {
  message: string
  statusCode?: number
  isTimeout?: boolean
}

export const apiClient = axios.create({
  baseURL: API_BASE_URL,
  timeout: API_TIMEOUTS.standard,
  headers: {
    'Content-Type': 'application/json',
  },
})

export async function uploadResumePdf(file: File): Promise<ResumeUploadResponse> {
  const formData = new FormData()
  formData.append('file', file)
  const response = await apiClient.post<ResumeUploadResponse>(
    '/resumes/upload',
    formData,
    {
      headers: {
        'Content-Type': 'multipart/form-data',
      },
      timeout: API_TIMEOUTS.upload,
    },
  )
  return response.data
}

export async function tailorResumeById(
  resumeId: string,
  jobDescriptionText: string,
): Promise<TailoredResumeResponse> {
  const response = await apiClient.post<TailoredResumeResponse>(
    `/resumes/${encodeURIComponent(resumeId)}/tailor`,
    {
      job_description_text: jobDescriptionText,
    },
    {
      timeout: API_TIMEOUTS.tailor,
    },
  )
  return response.data
}

export async function exportTailoredResumePdf(
  resumeId: string,
  payload: TailoredResumePdfExportPayload,
): Promise<Blob> {
  const response = await apiClient.post<Blob>(
    `/resumes/${encodeURIComponent(resumeId)}/export-pdf`,
    payload,
    {
      responseType: 'blob',
      timeout: API_TIMEOUTS.pdfExport,
    },
  )
  return response.data
}

export async function calculateResumeAtsScore(
  resumeId: string,
  jobDescriptionText: string,
): Promise<number | null> {
  const response = await apiClient.post<{
    success?: boolean
    data?: { overall_score?: number }
  }>(`/resumes/${encodeURIComponent(resumeId)}/ats-score`, {
    job_description_text: jobDescriptionText,
  })
  const score = response.data?.data?.overall_score
  return typeof score === 'number' ? score : null
}

export async function saveResumeVersion(
  resumeId: string,
  payload: ResumeVersionSavePayload,
): Promise<ResumeVersionDetailResponse> {
  const response = await apiClient.post<ResumeVersionDetailResponse>(
    `/resumes/${encodeURIComponent(resumeId)}/versions`,
    payload,
  )
  return response.data
}

export async function listResumeVersions(
  resumeId: string,
): Promise<ResumeVersionListResponse> {
  const response = await apiClient.get<ResumeVersionListResponse>(
    `/resumes/${encodeURIComponent(resumeId)}/versions`,
  )
  return response.data
}

export async function getResumeVersion(
  resumeId: string,
  versionId: string,
): Promise<ResumeVersionDetailResponse> {
  const response = await apiClient.get<ResumeVersionDetailResponse>(
    `/resumes/${encodeURIComponent(resumeId)}/versions/${encodeURIComponent(versionId)}`,
  )
  return response.data
}

export async function updateResumeVersion(
  resumeId: string,
  versionId: string,
  payload: ResumeVersionSavePayload,
): Promise<ResumeVersionDetailResponse> {
  const response = await apiClient.put<ResumeVersionDetailResponse>(
    `/resumes/${encodeURIComponent(resumeId)}/versions/${encodeURIComponent(versionId)}`,
    payload,
  )
  return response.data
}

export async function deleteResumeVersion(
  resumeId: string,
  versionId: string,
): Promise<ResumeVersionDeleteResponse> {
  const response = await apiClient.delete<ResumeVersionDeleteResponse>(
    `/resumes/${encodeURIComponent(resumeId)}/versions/${encodeURIComponent(versionId)}`,
  )
  return response.data
}

export async function exportSavedVersionPdf(
  resumeId: string,
  versionId: string,
): Promise<Blob> {
  const response = await apiClient.get<Blob>(
    `/resumes/${encodeURIComponent(resumeId)}/versions/${encodeURIComponent(versionId)}/export-pdf`,
    {
      responseType: 'blob',
      timeout: API_TIMEOUTS.pdfExport,
    },
  )
  return response.data
}

function formatValidationLocLabel(loc: unknown): string {
  if (!Array.isArray(loc)) return ''
  const parts = loc
    .filter((segment) => segment !== 'body')
    .map((segment) => {
      if (typeof segment === 'number') {
        return `#${segment + 1}`
      }
      if (typeof segment === 'string') {
        return segment
          .split('_')
          .map((word) => word.charAt(0).toUpperCase() + word.slice(1))
          .join(' ')
      }
      return String(segment)
    })
  return parts.join(' ').replace(/\s+#/g, ' #').trim()
}

function formatPydanticDetailList(detail: unknown): string | null {
  if (!Array.isArray(detail) || detail.length === 0) return null
  const first = detail[0] as { msg?: unknown; loc?: unknown }
  if (typeof first?.msg !== 'string' || !first.msg.trim()) return null
  const fieldLabel = formatValidationLocLabel(first.loc)
  return fieldLabel ? `${fieldLabel}: ${first.msg}` : first.msg
}

function isSafeServerDetail(value: string): boolean {
  const lower = value.toLowerCase()
  if (/<[a-z!/]/i.test(value)) return false
  if (
    lower.includes('traceback (most recent') ||
    lower.includes('postgresql+') ||
    lower.includes('sqlite://') ||
    lower.includes('gemini_api_key')
  ) {
    return false
  }
  return true
}

function readRetryAfterSeconds(headers: unknown): number | null {
  if (!headers || typeof headers !== 'object') return null
  const maybeHeaders = headers as {
    get?: (name: string) => unknown
    ['retry-after']?: unknown
    ['Retry-After']?: unknown
  }
  const raw =
    typeof maybeHeaders.get === 'function'
      ? maybeHeaders.get('retry-after')
      : (maybeHeaders['retry-after'] ?? maybeHeaders['Retry-After'])
  if (typeof raw === 'number') {
    return Number.isSafeInteger(raw) && raw > 0 ? raw : null
  }
  if (typeof raw !== 'string') return null
  const trimmed = raw.trim()
  if (!/^\d+$/.test(trimmed)) return null
  const parsed = Number.parseInt(trimmed, 10)
  return Number.isSafeInteger(parsed) && parsed > 0 ? parsed : null
}

function formatRateLimitMessage(
  detail: string | null,
  headers: unknown,
): string {
  const retryAfter = readRetryAfterSeconds(headers)
  const base =
    detail ||
    'Rate limit exceeded. Please wait before trying again.'
  if (retryAfter !== null && !/\b\d+\s*seconds?\b/i.test(base)) {
    const unit = retryAfter === 1 ? 'second' : 'seconds'
    return `${base} Retry in about ${retryAfter} ${unit}.`
  }
  return base
}

export async function extractBlobApiErrorMessage(
  error: unknown,
  fallback = 'Unable to generate PDF download.',
): Promise<ParsedApiError> {
  if (axios.isAxiosError(error) && error.response?.data instanceof Blob) {
    const statusCode = error.response.status
    try {
      const text = await error.response.data.text()
      const parsed = JSON.parse(text) as { detail?: unknown }
      if (
        typeof parsed.detail === 'string' &&
        parsed.detail.trim() &&
        isSafeServerDetail(parsed.detail)
      ) {
        if (statusCode === 429) {
          return {
            message: formatRateLimitMessage(
              parsed.detail.trim(),
              error.response.headers,
            ),
            statusCode,
          }
        }
        return { message: parsed.detail, statusCode }
      }
      const formatted = formatPydanticDetailList(parsed.detail)
      if (formatted) {
        return { message: formatted, statusCode }
      }
    } catch {
      // Fall back to standard extractor if blob body is not JSON.
    }
  }
  return extractApiErrorMessage(error, fallback)
}

export function extractApiErrorMessage(
  error: unknown,
  fallback = 'An unexpected request error occurred.',
): ParsedApiError {
  if (axios.isAxiosError(error)) {
    if (!error.response) {
      if (
        error.code === 'ECONNABORTED' ||
        error.code === 'ETIMEDOUT' ||
        /\btimeout\b/i.test(error.message)
      ) {
        return {
          message:
            'The request timed out while waiting for the server. Please try again in a moment.',
          isTimeout: true,
        }
      }
      return {
        message:
          'Unable to reach the backend server. Ensure the FastAPI server is running.',
      }
    }

    const statusCode = error.response.status
    const detail = (error.response.data as { detail?: unknown } | undefined)?.detail
    if (
      typeof detail === 'string' &&
      detail.trim() &&
      isSafeServerDetail(detail)
    ) {
      if (statusCode === 429) {
        return {
          message: formatRateLimitMessage(detail.trim(), error.response.headers),
          statusCode,
        }
      }
      return { message: detail, statusCode }
    }
    const formatted = formatPydanticDetailList(detail)
    if (formatted) {
      return { message: formatted, statusCode }
    }

    if (statusCode === 413) {
      return {
        message: 'The uploaded file or request exceeds the allowed size limit.',
        statusCode,
      }
    }
    if (statusCode === 429) {
      return {
        message: formatRateLimitMessage(null, error.response.headers),
        statusCode,
      }
    }
    if (statusCode === 503) {
      return {
        message: 'The service is temporarily unavailable. Please try again shortly.',
        statusCode,
      }
    }
    if (statusCode === 504) {
      return {
        message:
          'The server took too long to respond. Please try again in a moment.',
        statusCode,
        isTimeout: true,
      }
    }

    const cleanAxiosMessage =
      error.message &&
      !/^Request failed with status code \d+$/i.test(error.message) &&
      isSafeServerDetail(error.message)
        ? error.message
        : ''
    return { message: cleanAxiosMessage || fallback, statusCode }
  }

  if (
    error instanceof Error &&
    error.message.trim() &&
    isSafeServerDetail(error.message)
  ) {
    return { message: error.message }
  }

  return { message: fallback }
}

export function getApiErrorHeading(
  error: ParsedApiError,
  options: {
    defaultTitle: string
    notFoundTitle?: string
    validationTitle?: string
  },
): string {
  if (error.isTimeout) return 'Request timed out'
  if (error.statusCode === 404) {
    return options.notFoundTitle ?? 'Resource not found'
  }
  if (error.statusCode === 422) {
    return options.validationTitle ?? 'Invalid request'
  }
  if (error.statusCode === 429) return 'Too many requests'
  if (error.statusCode === 503) return 'Service temporarily unavailable'
  return options.defaultTitle
}

export default apiClient
