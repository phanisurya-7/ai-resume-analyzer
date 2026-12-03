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

export const apiClient = axios.create({
  baseURL: API_BASE_URL,
  timeout: 15000,
  headers: {
    'Content-Type': 'application/json',
  },
})

export interface HealthStatus {
  status: string
  application: string
  version: string
}

export async function getHealthStatus(): Promise<HealthStatus> {
  const response = await apiClient.get<HealthStatus>('/health')
  return response.data
}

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

export async function extractBlobApiErrorMessage(
  error: unknown,
  fallback = 'Unable to generate PDF download.',
): Promise<{ message: string; statusCode?: number }> {
  if (axios.isAxiosError(error) && error.response?.data instanceof Blob) {
    const statusCode = error.response.status
    try {
      const text = await error.response.data.text()
      const parsed = JSON.parse(text) as { detail?: unknown }
      if (typeof parsed.detail === 'string' && parsed.detail.trim()) {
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
): { message: string; statusCode?: number } {
  if (axios.isAxiosError(error)) {
    const statusCode = error.response?.status
    const detail = error.response?.data?.detail
    if (typeof detail === 'string' && detail.trim()) {
      return { message: detail, statusCode }
    }
    const formatted = formatPydanticDetailList(detail)
    if (formatted) {
      return { message: formatted, statusCode }
    }
    if (!error.response) {
      return {
        message:
          'Unable to reach the backend server. Ensure the FastAPI server is running.',
      }
    }
    return { message: error.message || fallback, statusCode }
  }

  if (error instanceof Error && error.message.trim()) {
    return { message: error.message }
  }

  return { message: fallback }
}

export default apiClient
