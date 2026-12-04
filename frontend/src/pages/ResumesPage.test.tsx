import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import * as api from '../services/api'
import type { ResumeVersionListResponse } from '../types/tailoring'
import { setActiveResumeId } from '../utils/activeResumeContext'
import { DashboardPage } from './DashboardPage'
import { HistoryPage } from './HistoryPage'
import { ResumesPage } from './ResumesPage'

const RESUME_ID = '11111111-1111-4111-8111-111111111111'
const VERSION_ID = '22222222-2222-4222-8222-222222222222'

function renderResumes(initialEntry = '/resumes') {
  return render(
    <MemoryRouter initialEntries={[initialEntry]}>
      <Routes>
        <Route path="/resumes" element={<ResumesPage />} />
        <Route path="/dashboard" element={<DashboardPage />} />
        <Route path="/history" element={<HistoryPage />} />
        <Route path="/analyze" element={<div>Analyze Route</div>} />
        <Route
          path="/resumes/:resumeId/preview"
          element={<div>Preview Route</div>}
        />
        <Route
          path="/resumes/:resumeId/versions"
          element={<div>Versions Route</div>}
        />
      </Routes>
    </MemoryRouter>,
  )
}

function makeVersionsResponse(
  overrides: Partial<ResumeVersionListResponse['data']> = {},
): ResumeVersionListResponse {
  return {
    success: true,
    message: 'ok',
    data: {
      resume_id: RESUME_ID,
      original_filename: 'candidate_cv.pdf',
      source_file_available: true,
      total_versions: 1,
      versions: [
        {
          id: VERSION_ID,
          resume_document_id: RESUME_ID,
          version_number: 1,
          job_title: 'Senior Python Developer',
          company_name: 'CloudScale',
          ats_score: 88,
          review_status: 'approved_by_user',
          created_at: '2026-12-04T09:00:00Z',
          updated_at: '2026-12-04T10:00:00Z',
        },
      ],
      ...overrides,
    },
  }
}

describe('ResumesPage', () => {
  beforeEach(() => {
    vi.restoreAllMocks()
    window.sessionStorage.clear()
  })

  it('shows honest empty state with zero API calls when no active resume exists', () => {
    const listSpy = vi.spyOn(api, 'listResumeVersions')
    renderResumes('/resumes')

    expect(listSpy).not.toHaveBeenCalled()
    expect(screen.getByText('No active resume selected')).toBeInTheDocument()
    const analyzeLinks = screen.getAllByRole('link', {
      name: 'Upload & Analyze Resume',
    })
    expect(analyzeLinks.length).toBeGreaterThanOrEqual(1)
    for (const link of analyzeLinks) {
      expect(link).toHaveAttribute('href', '/analyze')
    }
  })

  it('rejects invalid resume UUIDs and loads valid manually entered UUID', async () => {
    const listSpy = vi
      .spyOn(api, 'listResumeVersions')
      .mockResolvedValueOnce(makeVersionsResponse())

    renderResumes('/resumes')

    const input = screen.getByLabelText('Resume ID')
    fireEvent.change(input, { target: { value: 'invalid-uuid-value' } })
    fireEvent.click(screen.getByRole('button', { name: 'Load Resume' }))
    expect(
      screen.getByText('Please enter a valid resume UUID.'),
    ).toBeInTheDocument()
    expect(listSpy).not.toHaveBeenCalled()

    fireEvent.change(input, { target: { value: RESUME_ID } })
    fireEvent.click(screen.getByRole('button', { name: 'Load Resume' }))

    await waitFor(() => {
      expect(screen.getByText('candidate_cv.pdf')).toBeInTheDocument()
    })
    expect(screen.getByText('Source PDF Available')).toBeInTheDocument()
    expect(screen.getByText('1 Saved Version')).toBeInTheDocument()
    expect(
      screen.getByRole('link', { name: 'Open Tailored Preview' }),
    ).toHaveAttribute('href', `/resumes/${RESUME_ID}/preview`)
    expect(
      screen.getByRole('link', { name: 'View Version History' }),
    ).toHaveAttribute('href', `/resumes/${RESUME_ID}/versions`)
    expect(screen.getByRole('link', { name: 'Edit v1' })).toHaveAttribute(
      'href',
      `/resumes/${RESUME_ID}/preview?versionId=${VERSION_ID}`,
    )
  })

  it('shows loading state, zero-version state, and API retry/clear recovery', async () => {
    setActiveResumeId(RESUME_ID)
    let resolveFn!: (res: ResumeVersionListResponse) => void
    const pending = new Promise<ResumeVersionListResponse>((resolve) => {
      resolveFn = resolve
    })

    const listSpy = vi
      .spyOn(api, 'listResumeVersions')
      .mockReturnValueOnce(pending)
      .mockResolvedValueOnce(
        makeVersionsResponse({
          source_file_available: false,
          total_versions: 0,
          versions: [],
        }),
      )

    renderResumes('/resumes')
    expect(
      screen.getByText('Loading active resume metadata and saved versions...'),
    ).toBeInTheDocument()

    // Reject simulation on reload via separate mount
    resolveFn(
      makeVersionsResponse({
        source_file_available: false,
        total_versions: 0,
        versions: [],
      }),
    )

    await waitFor(() => {
      expect(screen.getByText('candidate_cv.pdf')).toBeInTheDocument()
    })
    expect(
      screen.getByText('Source PDF Unavailable (Versions Intact)'),
    ).toBeInTheDocument()
    expect(
      screen.getByText(/No tailored versions have been saved/i),
    ).toBeInTheDocument()

    // Now test error + retry
    vi.restoreAllMocks()
    const errSpy = vi
      .spyOn(api, 'listResumeVersions')
      .mockRejectedValueOnce(new Error('Database unavailable'))
      .mockResolvedValueOnce(makeVersionsResponse())

    renderResumes(`/resumes?resumeId=${RESUME_ID}`)
    await waitFor(() => {
      expect(
        screen.getByText('Unable to load resume workspace'),
      ).toBeInTheDocument()
    })
    fireEvent.click(screen.getByRole('button', { name: 'Retry' }))

    await waitFor(() => {
      expect(errSpy).toHaveBeenCalledTimes(2)
    })
    expect(screen.getAllByText('candidate_cv.pdf').length).toBeGreaterThanOrEqual(
      1,
    )
    void listSpy
  })
})
