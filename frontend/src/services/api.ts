import axios from 'axios'
import type {
  ResumeUploadResponse,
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
    if (Array.isArray(detail) && detail.length > 0) {
      const firstMsg = detail[0]?.msg
      if (typeof firstMsg === 'string' && firstMsg.trim()) {
        return { message: firstMsg, statusCode }
      }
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
