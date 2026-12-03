import { AxiosError, AxiosHeaders } from 'axios'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import apiClient, {
  calculateResumeAtsScore,
  exportSavedVersionPdf,
  exportTailoredResumePdf,
  extractApiErrorMessage,
  extractBlobApiErrorMessage,
  uploadResumePdf,
} from './api'

function makeAxiosError(
  status: number | undefined,
  data: unknown,
  message = 'Request failed',
): AxiosError {
  const headers = new AxiosHeaders()
  return new AxiosError(
    message,
    'ERR_BAD_REQUEST',
    undefined,
    undefined,
    status === undefined
      ? undefined
      : {
          status,
          statusText: 'Error',
          headers,
          config: { headers },
          data,
        },
  )
}

function makeJsonBlob(payload: unknown): Blob {
  const jsonText = JSON.stringify(payload)
  const blob = new Blob([jsonText], { type: 'application/json' })
  if (typeof blob.text !== 'function') {
    Object.defineProperty(blob, 'text', {
      value: async () => jsonText,
    })
  }
  return blob
}

describe('api utilities', () => {
  beforeEach(() => {
    vi.restoreAllMocks()
  })

  it('extracts string details and formatted Pydantic validation locations from Axios errors', () => {
    const stringErr = makeAxiosError(404, { detail: 'Resume not found.' })
    expect(extractApiErrorMessage(stringErr)).toEqual({
      message: 'Resume not found.',
      statusCode: 404,
    })

    const validationErr = makeAxiosError(422, {
      detail: [
        {
          loc: ['body', 'work_experience', 0, 'header'],
          msg: 'String should have at most 1000 characters',
        },
      ],
    })
    expect(extractApiErrorMessage(validationErr)).toEqual({
      message:
        'Work Experience #1 Header: String should have at most 1000 characters',
      statusCode: 422,
    })

    const topLevelValidation = makeAxiosError(422, {
      detail: [{ loc: ['body'], msg: 'Invalid payload.' }],
    })
    expect(extractApiErrorMessage(topLevelValidation)).toEqual({
      message: 'Invalid payload.',
      statusCode: 422,
    })
  })

  it('handles network failures, malformed server payloads, and generic unknown errors safely', () => {
    const networkErr = makeAxiosError(undefined, undefined, 'Network Error')
    expect(extractApiErrorMessage(networkErr)).toEqual({
      message:
        'Unable to reach the backend server. Ensure the FastAPI server is running.',
    })

    const malformedData = makeAxiosError(
      502,
      { detail: { unexpected: true } },
      '',
    )
    expect(extractApiErrorMessage(malformedData, 'Fallback message')).toEqual({
      message: 'Fallback message',
      statusCode: 502,
    })

    expect(extractApiErrorMessage(new Error('Explicit boom'))).toEqual({
      message: 'Explicit boom',
    })
    expect(extractApiErrorMessage({ weird: true }, 'Unknown fallback')).toEqual({
      message: 'Unknown fallback',
    })
  })

  it('extracts JSON details from Blob errors and falls back cleanly on non-JSON blobs', async () => {
    const blobStringErr = makeAxiosError(
      404,
      makeJsonBlob({ detail: 'Resume version not found for this resume.' }),
    )
    await expect(extractBlobApiErrorMessage(blobStringErr)).resolves.toEqual({
      message: 'Resume version not found for this resume.',
      statusCode: 404,
    })

    const blobValidationErr = makeAxiosError(
      422,
      makeJsonBlob({
        detail: [
          {
            loc: ['body', 'technical_skills', 1],
            msg: 'Skill exceeds max length',
          },
        ],
      }),
    )
    await expect(extractBlobApiErrorMessage(blobValidationErr)).resolves.toEqual({
      message: 'Technical Skills #2: Skill exceeds max length',
      statusCode: 422,
    })

    const htmlBlob = new Blob(['<html>Bad Gateway</html>'], { type: 'text/html' })
    Object.defineProperty(htmlBlob, 'text', {
      value: async () => '<html>Bad Gateway</html>',
    })
    const malformedBlobErr = makeAxiosError(502, htmlBlob, '')
    await expect(
      extractBlobApiErrorMessage(malformedBlobErr, 'PDF download failed.'),
    ).resolves.toEqual({
      message: 'PDF download failed.',
      statusCode: 502,
    })
  })

  it('configures upload, PDF blob requests, and unexpected ATS score responses safely', async () => {
    const postSpy = vi.spyOn(apiClient, 'post')
    const getSpy = vi.spyOn(apiClient, 'get')

    postSpy.mockResolvedValueOnce({ data: { success: true, data: { resume_id: 'r1' } } })
    const file = new File(['%PDF-1.4'], 'cv.pdf', { type: 'application/pdf' })
    await uploadResumePdf(file)
    expect(postSpy).toHaveBeenCalledWith(
      '/resumes/upload',
      expect.any(FormData),
      { headers: { 'Content-Type': 'multipart/form-data' } },
    )

    const blob = new Blob(['%PDF'], { type: 'application/pdf' })
    postSpy.mockResolvedValueOnce({ data: blob })
    await exportTailoredResumePdf('resume/1', {
      summary: 'Summary',
      technical_skills: ['Python'],
      soft_skills: [],
      work_experience: [],
      internships: [],
      projects: [],
      education: null,
      certifications: null,
    })
    expect(postSpy).toHaveBeenCalledWith(
      '/resumes/resume%2F1/export-pdf',
      expect.objectContaining({ summary: 'Summary' }),
      { responseType: 'blob' },
    )

    getSpy.mockResolvedValueOnce({ data: blob })
    await exportSavedVersionPdf('r1', 'v1')
    expect(getSpy).toHaveBeenCalledWith('/resumes/r1/versions/v1/export-pdf', {
      responseType: 'blob',
    })

    postSpy.mockResolvedValueOnce({ data: { success: true, data: { overall_score: 88.5 } } })
    await expect(calculateResumeAtsScore('r1', 'Python')).resolves.toBe(88.5)

    // Unexpected response shape returns null cleanly
    postSpy.mockResolvedValueOnce({ data: { success: true, data: null } })
    await expect(calculateResumeAtsScore('r1', 'Python')).resolves.toBeNull()
  })
})
