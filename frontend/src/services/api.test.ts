import { AxiosError, AxiosHeaders } from 'axios'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import apiClient, {
  API_TIMEOUTS,
  calculateResumeAtsScore,
  deleteResumeVersion,
  exportSavedVersionPdf,
  exportTailoredResumePdf,
  extractApiErrorMessage,
  extractBlobApiErrorMessage,
  getApiErrorHeading,
  getResumeVersion,
  listResumeVersions,
  saveResumeVersion,
  tailorResumeById,
  updateResumeVersion,
  uploadResumePdf,
} from './api'

function makeAxiosError(
  status: number | undefined,
  data: unknown,
  message = 'Request failed',
  code = 'ERR_BAD_REQUEST',
  responseHeaders: Record<string, string> = {},
): AxiosError {
  const headers = new AxiosHeaders(responseHeaders)
  return new AxiosError(
    message,
    code,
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
      {
        headers: { 'Content-Type': 'multipart/form-data' },
        timeout: API_TIMEOUTS.upload,
      },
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
      {
        responseType: 'blob',
        timeout: API_TIMEOUTS.pdfExport,
      },
    )

    getSpy.mockResolvedValueOnce({ data: blob })
    await exportSavedVersionPdf('r1', 'v1')
    expect(getSpy).toHaveBeenCalledWith('/resumes/r1/versions/v1/export-pdf', {
      responseType: 'blob',
      timeout: API_TIMEOUTS.pdfExport,
    })

    postSpy.mockResolvedValueOnce({ data: { success: true, data: { overall_score: 88.5 } } })
    await expect(calculateResumeAtsScore('r1', 'Python')).resolves.toBe(88.5)

    // Unexpected response shape returns null cleanly
    postSpy.mockResolvedValueOnce({ data: { success: true, data: null } })
    await expect(calculateResumeAtsScore('r1', 'Python')).resolves.toBeNull()
  })

  it('uses standard client timeout globally and longer endpoint timeout for tailoring', async () => {
    expect(apiClient.defaults.timeout).toBe(API_TIMEOUTS.standard)
    expect(API_TIMEOUTS.tailor).toBeGreaterThan(API_TIMEOUTS.standard)
    expect(API_TIMEOUTS.upload).toBeGreaterThan(API_TIMEOUTS.standard)
    expect(API_TIMEOUTS.pdfExport).toBeGreaterThan(API_TIMEOUTS.standard)

    const postSpy = vi.spyOn(apiClient, 'post')
    const getSpy = vi.spyOn(apiClient, 'get')
    const putSpy = vi.spyOn(apiClient, 'put')
    const deleteSpy = vi.spyOn(apiClient, 'delete')

    postSpy.mockResolvedValueOnce({ data: { success: true, data: { resume_id: 'r1' } } })
    await tailorResumeById('resume/1', 'Python FastAPI')
    expect(postSpy).toHaveBeenCalledWith(
      '/resumes/resume%2F1/tailor',
      { job_description_text: 'Python FastAPI' },
      { timeout: API_TIMEOUTS.tailor },
    )

    const versionPayload = {
      draft: {
        summary: 'Summary',
        technical_skills: ['Python'],
        soft_skills: [],
        work_experience: [],
        internships: [],
        projects: [],
        education: null,
        certifications: null,
      },
      job_title: 'Backend Engineer',
      company_name: 'Acme',
      job_description_snapshot: 'Python',
      ats_score: 82,
      review_status: 'pending_user_review' as const,
    }
    postSpy.mockResolvedValueOnce({ data: { success: true, data: { id: 'v1' } } })
    await saveResumeVersion('r1', versionPayload)
    expect(postSpy).toHaveBeenCalledWith('/resumes/r1/versions', versionPayload)

    getSpy.mockResolvedValueOnce({ data: { success: true, data: { versions: [] } } })
    await listResumeVersions('r1')
    expect(getSpy).toHaveBeenCalledWith('/resumes/r1/versions')

    getSpy.mockResolvedValueOnce({ data: { success: true, data: { id: 'v1' } } })
    await getResumeVersion('r1', 'v1')
    expect(getSpy).toHaveBeenCalledWith('/resumes/r1/versions/v1')

    putSpy.mockResolvedValueOnce({ data: { success: true, data: { id: 'v1' } } })
    await updateResumeVersion('r1', 'v1', versionPayload)
    expect(putSpy).toHaveBeenCalledWith('/resumes/r1/versions/v1', versionPayload)

    deleteSpy.mockResolvedValueOnce({ data: { success: true, data: { deleted_version_id: 'v1' } } })
    await deleteResumeVersion('r1', 'v1')
    expect(deleteSpy).toHaveBeenCalledWith('/resumes/r1/versions/v1')
  })

  it.each(['abc', '15abc', '1.5', '', '0', '-10'])(
    'ignores invalid or non-positive Retry-After value %s on 429 responses',
    (badRetryHeader) => {
      const errWithSafeDetail = makeAxiosError(
        429,
        { detail: 'Upload rate quota reached.' },
        'Request failed with status code 429',
        'ERR_BAD_REQUEST',
        { 'retry-after': badRetryHeader },
      )
      expect(extractApiErrorMessage(errWithSafeDetail)).toEqual({
        message: 'Upload rate quota reached.',
        statusCode: 429,
      })

      const errWithoutDetail = makeAxiosError(
        429,
        undefined,
        'Request failed with status code 429',
        'ERR_BAD_REQUEST',
        { 'retry-after': badRetryHeader },
      )
      expect(extractApiErrorMessage(errWithoutDetail)).toEqual({
        message: 'Rate limit exceeded. Please wait before trying again.',
        statusCode: 429,
      })
    },
  )

  it('handles 429 missing Retry-After, singular 1s, and unsafe detail sanitization', () => {
    const missingHeaderSafe = makeAxiosError(429, {
      detail: 'Rate limit exceeded. Please wait before trying again.',
    })
    expect(extractApiErrorMessage(missingHeaderSafe)).toEqual({
      message: 'Rate limit exceeded. Please wait before trying again.',
      statusCode: 429,
    })

    const unsafe429 = makeAxiosError(
      429,
      { detail: '<html><body>Traceback (most recent call last)</body></html>' },
      'Request failed with status code 429',
    )
    expect(extractApiErrorMessage(unsafe429)).toEqual({
      message: 'Rate limit exceeded. Please wait before trying again.',
      statusCode: 429,
    })

    const oneSecond429 = makeAxiosError(
      429,
      undefined,
      'Request failed with status code 429',
      'ERR_BAD_REQUEST',
      { 'retry-after': ' 1 ' },
    )
    expect(extractApiErrorMessage(oneSecond429)).toEqual({
      message:
        'Rate limit exceeded. Please wait before trying again. Retry in about 1 second.',
      statusCode: 429,
    })
  })

  it('distinguishes timeout, network, 413, 429, 503, and HTML/secret errors safely', () => {
    const abortedTimeout = makeAxiosError(
      undefined,
      undefined,
      'timeout of 45000ms exceeded',
      'ECONNABORTED',
    )
    const parsedTimeout = extractApiErrorMessage(abortedTimeout)
    expect(parsedTimeout).toEqual({
      message:
        'The request timed out while waiting for the server. Please try again in a moment.',
      isTimeout: true,
    })
    expect(
      getApiErrorHeading(parsedTimeout, { defaultTitle: 'Fallback Title' }),
    ).toBe('Request timed out')

    const networkErr = makeAxiosError(undefined, undefined, 'Network Error', 'ERR_NETWORK')
    const parsedNetwork = extractApiErrorMessage(networkErr)
    expect(parsedNetwork.isTimeout).toBeUndefined()
    expect(parsedNetwork.message).toBe(
      'Unable to reach the backend server. Ensure the FastAPI server is running.',
    )

    const rateLimitWithRetry = makeAxiosError(
      429,
      { detail: 'Rate limit exceeded. Please wait before trying again.' },
      'Request failed with status code 429',
      'ERR_BAD_REQUEST',
      { 'retry-after': '45' },
    )
    const parsed429 = extractApiErrorMessage(rateLimitWithRetry)
    expect(parsed429).toEqual({
      message:
        'Rate limit exceeded. Please wait before trying again. Retry in about 45 seconds.',
      statusCode: 429,
    })
    expect(
      getApiErrorHeading(parsed429, { defaultTitle: 'Fallback Title' }),
    ).toBe('Too many requests')

    const serviceUnavailable = makeAxiosError(
      503,
      { detail: 'Service is temporarily unavailable. Please try again later.' },
      'Request failed with status code 503',
    )
    const parsed503 = extractApiErrorMessage(serviceUnavailable)
    expect(parsed503).toEqual({
      message: 'Service is temporarily unavailable. Please try again later.',
      statusCode: 503,
    })
    expect(
      getApiErrorHeading(parsed503, { defaultTitle: 'Fallback Title' }),
    ).toBe('Service temporarily unavailable')

    const proxyHtml413 = makeAxiosError(
      413,
      '<html><body>413 Entity Too Large</body></html>',
      'Request failed with status code 413',
    )
    expect(extractApiErrorMessage(proxyHtml413)).toEqual({
      message: 'The uploaded file or request exceeds the allowed size limit.',
      statusCode: 413,
    })

    const unsafeServerLeak = makeAxiosError(
      500,
      { detail: 'Traceback (most recent call last): sqlite:///secret.db' },
      'Request failed with status code 500',
    )
    expect(extractApiErrorMessage(unsafeServerLeak, 'Safe fallback.')).toEqual({
      message: 'Safe fallback.',
      statusCode: 500,
    })
  })

  it('never automatically retries failed upload, tailor, or save calls', async () => {
    const postSpy = vi.spyOn(apiClient, 'post')
    const timeoutErr = makeAxiosError(
      undefined,
      undefined,
      'timeout of 45000ms exceeded',
      'ECONNABORTED',
    )
    const rateErr = makeAxiosError(429, { detail: 'Too many requests.' })
    const unavailableErr = makeAxiosError(503, { detail: 'Unavailable' })

    postSpy.mockRejectedValueOnce(timeoutErr)
    await expect(tailorResumeById('r1', 'Python developer')).rejects.toBe(
      timeoutErr,
    )
    expect(postSpy).toHaveBeenCalledTimes(1)

    postSpy.mockRejectedValueOnce(rateErr)
    await expect(
      uploadResumePdf(new File(['%PDF-1.4'], 'cv.pdf', { type: 'application/pdf' })),
    ).rejects.toBe(rateErr)
    expect(postSpy).toHaveBeenCalledTimes(2)

    postSpy.mockRejectedValueOnce(unavailableErr)
    await expect(
      saveResumeVersion('r1', {
        draft: {
          summary: 'Summary',
          technical_skills: [],
          soft_skills: [],
          work_experience: [],
          internships: [],
          projects: [],
          education: null,
          certifications: null,
        },
        job_title: null,
        company_name: null,
        job_description_snapshot: null,
        ats_score: null,
        review_status: 'pending_user_review',
      }),
    ).rejects.toBe(unavailableErr)
    expect(postSpy).toHaveBeenCalledTimes(3)
  })
})
