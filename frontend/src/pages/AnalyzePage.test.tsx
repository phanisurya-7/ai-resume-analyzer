import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter, Route, Routes, useLocation } from 'react-router-dom'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import * as api from '../services/api'
import type { ResumeUploadResponse } from '../types/tailoring'
import { AnalyzePage } from './AnalyzePage'

function PreviewRouteEcho() {
  const location = useLocation()
  return (
    <div>
      <p>Preview Destination Reached</p>
      <pre data-testid="nav-state">{JSON.stringify(location.state)}</pre>
    </div>
  )
}

function renderAnalyzeRoute() {
  return render(
    <MemoryRouter initialEntries={['/analyze']}>
      <Routes>
        <Route path="/analyze" element={<AnalyzePage />} />
        <Route path="/resumes/:resumeId/preview" element={<PreviewRouteEcho />} />
      </Routes>
    </MemoryRouter>,
  )
}

const VALID_JD =
  'Looking for a Backend Engineer experienced with Python, FastAPI, PostgreSQL, and automated Pytest test suites.'

describe('AnalyzePage', () => {
  beforeEach(() => {
    vi.restoreAllMocks()
  })

  it('rejects invalid non-PDF, empty, and oversized files while keeping valid PDF selection intact', () => {
    renderAnalyzeRoute()

    const fileInput = screen.getByLabelText('Upload PDF resume') as HTMLInputElement

    // 1. Non-PDF rejected
    const txtFile = new File(['hello'], 'notes.txt', { type: 'text/plain' })
    fireEvent.change(fileInput, { target: { files: [txtFile] } })
    expect(
      screen.getByText('Please select a valid PDF document (.pdf).'),
    ).toBeInTheDocument()

    // 2. Empty 0-byte PDF rejected
    const emptyPdf = new File([], 'empty.pdf', { type: 'application/pdf' })
    fireEvent.change(fileInput, { target: { files: [emptyPdf] } })
    expect(
      screen.getByText(
        'The selected file is empty. Please choose a valid PDF resume.',
      ),
    ).toBeInTheDocument()

    // 3. Oversized > 5 MB PDF rejected
    const bigPdf = new File(['x'], 'oversized.pdf', { type: 'application/pdf' })
    Object.defineProperty(bigPdf, 'size', { value: 5 * 1024 * 1024 + 1 })
    fireEvent.change(fileInput, { target: { files: [bigPdf] } })
    expect(
      screen.getByText(
        'File exceeds the 5 MB size limit. Please choose a smaller PDF.',
      ),
    ).toBeInTheDocument()

    // 4. Valid PDF accepted & removable
    const validPdf = new File(['%PDF-1.4 content'], 'resume.pdf', {
      type: 'application/pdf',
    })
    fireEvent.change(fileInput, { target: { files: [validPdf] } })
    expect(screen.getByText('resume.pdf')).toBeInTheDocument()

    fireEvent.click(screen.getByRole('button', { name: 'Remove selected file' }))
    expect(screen.queryByText('resume.pdf')).not.toBeInTheDocument()
  })

  it('validates missing required fields without invoking upload API', () => {
    const uploadSpy = vi.spyOn(api, 'uploadResumePdf')
    renderAnalyzeRoute()

    fireEvent.click(
      screen.getByRole('button', { name: 'Generate Tailored Preview' }),
    )

    expect(
      screen.getByText('Please upload a PDF resume before continuing.'),
    ).toBeInTheDocument()
    expect(
      screen.getByText('Please enter the target job title.'),
    ).toBeInTheDocument()
    expect(
      screen.getByText(
        'Please paste at least 50 characters from the job description.',
      ),
    ).toBeInTheDocument()
    expect(uploadSpy).not.toHaveBeenCalled()
  })

  it('uploads PDF, shows loading state, prevents duplicate submissions, and navigates to preview with JD state', async () => {
    let resolveUpload: ((value: ResumeUploadResponse) => void) | null = null
    const uploadSpy = vi.spyOn(api, 'uploadResumePdf').mockImplementation(
      () =>
        new Promise((resolve) => {
          resolveUpload = resolve
        }),
    )

    renderAnalyzeRoute()

    const fileInput = screen.getByLabelText('Upload PDF resume')
    const validPdf = new File(['%PDF-1.4 resume'], 'candidate.pdf', {
      type: 'application/pdf',
    })
    fireEvent.change(fileInput, { target: { files: [validPdf] } })

    fireEvent.change(screen.getByLabelText('Job Title'), {
      target: { value: '  Backend Engineer  ' },
    })
    fireEvent.change(screen.getByLabelText('Company Name (Optional)'), {
      target: { value: '  Acme Corp  ' },
    })
    fireEvent.change(screen.getByLabelText('Job Description'), {
      target: { value: VALID_JD },
    })

    const submitBtn = screen.getByRole('button', {
      name: 'Generate Tailored Preview',
    })
    fireEvent.click(submitBtn)

    // Loading indicator + disabled button prevents duplicate submissions
    const loadingBtn = screen.getByRole('button', { name: 'Uploading Resume...' })
    expect(loadingBtn).toBeDisabled()
    expect(
      screen.getByText('Uploading PDF and preparing tailored preview...'),
    ).toBeInTheDocument()
    fireEvent.click(loadingBtn)
    expect(uploadSpy).toHaveBeenCalledTimes(1)
    expect(uploadSpy).toHaveBeenCalledWith(validPdf)

    resolveUpload!({
      success: true,
      message: 'Resume uploaded successfully',
      data: {
        resume_id: '11111111-1111-4111-8111-111111111111',
        filename: 'candidate.pdf',
        file_size: validPdf.size,
        content_type: 'application/pdf',
        status: 'uploaded',
      },
    })

    expect(
      await screen.findByText('Preview Destination Reached'),
    ).toBeInTheDocument()
    const navStateText = screen.getByTestId('nav-state').textContent || ''
    const parsedState = JSON.parse(navStateText) as Record<string, string>
    expect(parsedState).toEqual({
      jobDescriptionText: VALID_JD,
      jobTitle: 'Backend Engineer',
      companyName: 'Acme Corp',
    })
  })

  it('displays server upload errors and re-enables submission without navigating', async () => {
    vi.spyOn(api, 'uploadResumePdf').mockRejectedValueOnce(
      new Error('Encrypted or password-protected PDF files cannot be processed.'),
    )

    renderAnalyzeRoute()

    const fileInput = screen.getByLabelText('Upload PDF resume')
    const validPdf = new File(['%PDF-1.4 locked'], 'locked.pdf', {
      type: 'application/pdf',
    })
    fireEvent.change(fileInput, { target: { files: [validPdf] } })
    fireEvent.change(screen.getByLabelText('Job Title'), {
      target: { value: 'Platform Engineer' },
    })
    fireEvent.change(screen.getByLabelText('Job Description'), {
      target: { value: VALID_JD },
    })

    fireEvent.click(
      screen.getByRole('button', { name: 'Generate Tailored Preview' }),
    )

    const alert = await screen.findByRole('alert')
    expect(alert).toHaveTextContent(
      'Encrypted or password-protected PDF files cannot be processed.',
    )
    expect(
      screen.queryByText('Preview Destination Reached'),
    ).not.toBeInTheDocument()
    await waitFor(() => {
      expect(
        screen.getByRole('button', { name: 'Generate Tailored Preview' }),
      ).toBeEnabled()
    })
  })
})
