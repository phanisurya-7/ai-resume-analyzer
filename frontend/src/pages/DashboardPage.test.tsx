import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import * as api from '../services/api'
import type { ResumeVersionListResponse } from '../types/tailoring'
import { setActiveResumeId } from '../utils/activeResumeContext'
import { DashboardPage } from './DashboardPage'

const RESUME_ID = '11111111-1111-4111-8111-111111111111'
const VERSION_ID = '22222222-2222-4222-8222-222222222222'

function renderDashboard(
  initialEntry: string | { pathname: string; state?: { resumeId?: string } } = '/dashboard',
) {
  return render(
    <MemoryRouter initialEntries={[initialEntry]}>
      <Routes>
        <Route path="/dashboard" element={<DashboardPage />} />
        <Route path="/analyze" element={<div>Analyze Workspace Route</div>} />
        <Route
          path="/resumes/:resumeId/preview"
          element={<div>Preview Workspace Route</div>}
        />
        <Route
          path="/resumes/:resumeId/versions"
          element={<div>Versions Workspace Route</div>}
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
      original_filename: 'jane_doe_cv.pdf',
      source_file_available: true,
      total_versions: 1,
      versions: [
        {
          id: VERSION_ID,
          resume_document_id: RESUME_ID,
          version_number: 1,
          job_title: 'Backend Engineer',
          company_name: 'Acme Systems',
          ats_score: 84,
          review_status: 'approved_by_user',
          created_at: '2026-12-04T10:00:00Z',
          updated_at: '2026-12-04T11:30:00Z',
        },
      ],
      ...overrides,
    },
  }
}

describe('DashboardPage', () => {
  beforeEach(() => {
    vi.restoreAllMocks()
    window.sessionStorage.clear()
  })

  it('renders honest empty state with no fabricated totals or scores when no resume context exists', () => {
    const listSpy = vi.spyOn(api, 'listResumeVersions')
    renderDashboard('/dashboard')

    expect(listSpy).not.toHaveBeenCalled()
    expect(
      screen.getByText('No active resume in this session'),
    ).toBeInTheDocument()
    expect(
      screen.queryByText('Total Resumes Analyzed'),
    ).not.toBeInTheDocument()
    expect(screen.queryByText('Average ATS Score')).not.toBeInTheDocument()
    expect(screen.queryByText('Highest Match Score')).not.toBeInTheDocument()
  })

  it('navigates directly to /analyze from the primary action', () => {
    renderDashboard('/dashboard')

    fireEvent.click(screen.getByRole('link', { name: 'Analyze Resume' }))
    expect(screen.getByText('Analyze Workspace Route')).toBeInTheDocument()
  })

  it('loads and displays real saved versions from session resume context after loading state', async () => {
    setActiveResumeId(RESUME_ID)

    let resolvePromise!: (value: ResumeVersionListResponse) => void
    const pending = new Promise<ResumeVersionListResponse>((resolve) => {
      resolvePromise = resolve
    })
    const listSpy = vi.spyOn(api, 'listResumeVersions').mockReturnValueOnce(pending)

    renderDashboard('/dashboard')

    expect(listSpy).toHaveBeenCalledWith(RESUME_ID)
    expect(
      screen.getByText('Loading workspace status and saved versions...'),
    ).toBeInTheDocument()

    resolvePromise(makeVersionsResponse())

    await waitFor(() => {
      expect(screen.getByText('jane_doe_cv.pdf')).toBeInTheDocument()
    })
    expect(screen.getByText('Backend Engineer · Acme Systems')).toBeInTheDocument()
    expect(screen.getByText('84%')).toBeInTheDocument()
    expect(screen.getByText('Approved by User')).toBeInTheDocument()
    expect(
      screen.getByRole('link', { name: /Tailored Preview/i }),
    ).toHaveAttribute('href', `/resumes/${RESUME_ID}/preview`)
    expect(
      screen.getByRole('link', { name: /Version History/i }),
    ).toHaveAttribute('href', `/resumes/${RESUME_ID}/versions`)
    expect(
      screen.getByRole('link', { name: /Open in Preview/i }),
    ).toHaveAttribute(
      'href',
      `/resumes/${RESUME_ID}/preview?versionId=${VERSION_ID}`,
    )
  })

  it('does not fabricate ATS score when saved version has null ats_score', async () => {
    vi.spyOn(api, 'listResumeVersions').mockResolvedValueOnce(
      makeVersionsResponse({
        total_versions: 1,
        versions: [
          {
            id: VERSION_ID,
            resume_document_id: RESUME_ID,
            version_number: 1,
            job_title: 'Platform Engineer',
            company_name: null,
            ats_score: null,
            review_status: 'pending_user_review',
            created_at: '2026-12-04T10:00:00Z',
            updated_at: '2026-12-04T11:30:00Z',
          },
        ],
      }),
    )

    renderDashboard({ pathname: '/dashboard', state: { resumeId: RESUME_ID } })

    await waitFor(() => {
      expect(screen.getByText('Not recorded')).toBeInTheDocument()
    })
    expect(screen.getByText('Platform Engineer')).toBeInTheDocument()
    expect(screen.getAllByText('Pending Review')).toHaveLength(2)
  })

  it('shows empty saved-versions guidance when uploaded resume has zero versions', async () => {
    vi.spyOn(api, 'listResumeVersions').mockResolvedValueOnce(
      makeVersionsResponse({
        total_versions: 0,
        versions: [],
      }),
    )

    renderDashboard(`/dashboard?resumeId=${RESUME_ID}`)

    await waitFor(() => {
      expect(
        screen.getByText('No saved versions for this resume yet'),
      ).toBeInTheDocument()
    })
    expect(screen.getByText('No saved versions')).toBeInTheDocument()
    expect(screen.getByText('Not recorded')).toBeInTheDocument()
  })

  it('handles API failure with retry and clear selection recovery', async () => {
    setActiveResumeId(RESUME_ID)
    const listSpy = vi
      .spyOn(api, 'listResumeVersions')
      .mockRejectedValueOnce(new Error('Service temporarily unavailable'))
      .mockResolvedValueOnce(makeVersionsResponse())

    renderDashboard('/dashboard')

    await waitFor(() => {
      expect(
        screen.getByText('Unable to load resume workspace'),
      ).toBeInTheDocument()
    })
    expect(
      screen.getByText('Service temporarily unavailable'),
    ).toBeInTheDocument()

    fireEvent.click(screen.getByRole('button', { name: 'Retry' }))

    await waitFor(() => {
      expect(screen.getByText('jane_doe_cv.pdf')).toBeInTheDocument()
    })
    expect(listSpy).toHaveBeenCalledTimes(2)

    fireEvent.click(screen.getByRole('button', { name: 'Switch Resume' }))
    expect(
      screen.getByText('No active resume in this session'),
    ).toBeInTheDocument()
  })

  it('validates and loads an existing resume UUID entered manually', async () => {
    const listSpy = vi
      .spyOn(api, 'listResumeVersions')
      .mockResolvedValueOnce(makeVersionsResponse())

    renderDashboard('/dashboard')

    const input = screen.getByLabelText('Resume ID')
    fireEvent.change(input, { target: { value: 'not-a-uuid' } })
    fireEvent.click(screen.getByRole('button', { name: 'Load Resume' }))
    expect(
      screen.getByText('Please enter a valid resume UUID.'),
    ).toBeInTheDocument()
    expect(listSpy).not.toHaveBeenCalled()

    fireEvent.change(input, { target: { value: RESUME_ID } })
    fireEvent.click(screen.getByRole('button', { name: 'Load Resume' }))

    await waitFor(() => {
      expect(screen.getByText('jane_doe_cv.pdf')).toBeInTheDocument()
    })
    expect(listSpy).toHaveBeenCalledWith(RESUME_ID)
  })
})
