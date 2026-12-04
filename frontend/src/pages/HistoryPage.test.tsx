import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter, Route, Routes, Link } from 'react-router-dom'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import * as api from '../services/api'
import type { ResumeVersionListResponse } from '../types/tailoring'
import { setActiveResumeId } from '../utils/activeResumeContext'
import { DashboardPage } from './DashboardPage'
import { HistoryPage } from './HistoryPage'
import { ResumesPage } from './ResumesPage'

const RESUME_ID = '11111111-1111-4111-8111-111111111111'
const V1_ID = 'aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa'
const V2_ID = 'bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb'

function renderWorkspaceRoutes(initialEntry = '/history') {
  return render(
    <MemoryRouter initialEntries={[initialEntry]}>
      <nav aria-label="Workspace test nav">
        <Link to="/dashboard">Nav Dashboard</Link>
        <Link to="/resumes">Nav Resumes</Link>
        <Link to="/history">Nav History</Link>
      </nav>
      <Routes>
        <Route path="/history" element={<HistoryPage />} />
        <Route path="/resumes" element={<ResumesPage />} />
        <Route path="/dashboard" element={<DashboardPage />} />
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
      original_filename: 'alex_cv.pdf',
      source_file_available: true,
      total_versions: 2,
      versions: [
        {
          id: V2_ID,
          resume_document_id: RESUME_ID,
          version_number: 2,
          job_title: 'Staff API Engineer',
          company_name: 'FastCloud',
          ats_score: 92,
          review_status: 'approved_by_user',
          created_at: '2026-12-04T11:00:00Z',
          updated_at: '2026-12-04T12:00:00Z',
        },
        {
          id: V1_ID,
          resume_document_id: RESUME_ID,
          version_number: 1,
          job_title: 'Backend Developer',
          company_name: null,
          ats_score: null,
          review_status: 'pending_user_review',
          created_at: '2026-12-04T09:00:00Z',
          updated_at: '2026-12-04T09:30:00Z',
        },
      ],
      ...overrides,
    },
  }
}

describe('HistoryPage', () => {
  beforeEach(() => {
    vi.restoreAllMocks()
    window.sessionStorage.clear()
  })

  it('renders empty state without API calls when no resume context exists and validates manual UUIDs', async () => {
    const listSpy = vi.spyOn(api, 'listResumeVersions')
    renderWorkspaceRoutes('/history')

    expect(listSpy).not.toHaveBeenCalled()
    expect(screen.getByText('No active resume selected')).toBeInTheDocument()

    fireEvent.change(screen.getByLabelText('Resume ID'), {
      target: { value: 'bad-id' },
    })
    fireEvent.click(screen.getByRole('button', { name: 'Load Resume' }))
    expect(
      screen.getByText('Please enter a valid resume UUID.'),
    ).toBeInTheDocument()
    expect(listSpy).not.toHaveBeenCalled()

    listSpy.mockResolvedValueOnce(makeVersionsResponse())
    fireEvent.change(screen.getByLabelText('Resume ID'), {
      target: { value: RESUME_ID },
    })
    fireEvent.click(screen.getByRole('button', { name: 'Load Resume' }))

    await waitFor(() => {
      expect(screen.getByText('Staff API Engineer')).toBeInTheDocument()
    })
    expect(screen.getByText('92%')).toBeInTheDocument()
    expect(screen.getByText('Not recorded')).toBeInTheDocument()
  })

  it('displays versions, supports preview links and PDF export, and handles empty versions', async () => {
    setActiveResumeId(RESUME_ID)
    vi.spyOn(api, 'listResumeVersions').mockResolvedValueOnce(
      makeVersionsResponse(),
    )
    const exportSpy = vi
      .spyOn(api, 'exportSavedVersionPdf')
      .mockResolvedValueOnce(new Blob(['%PDF-1.4'], { type: 'application/pdf' }))

    const createUrlSpy = vi
      .spyOn(URL, 'createObjectURL')
      .mockReturnValue('blob:test-url')
    const revokeSpy = vi
      .spyOn(URL, 'revokeObjectURL')
      .mockImplementation(() => undefined)
    vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(
      () => undefined,
    )

    renderWorkspaceRoutes('/history')

    await waitFor(() => {
      expect(screen.getByText('Staff API Engineer')).toBeInTheDocument()
    })

    const viewLinks = screen.getAllByRole('link', { name: 'View Version' })
    expect(viewLinks[0]).toHaveAttribute(
      'href',
      `/resumes/${RESUME_ID}/preview?versionId=${V2_ID}`,
    )

    // Filter versions client-side
    fireEvent.change(screen.getByLabelText('Filter saved versions'), {
      target: { value: 'FastCloud' },
    })
    expect(screen.getByText('Staff API Engineer')).toBeInTheDocument()
    expect(screen.queryByText('Backend Developer')).not.toBeInTheDocument()

    // Download saved PDF
    fireEvent.click(screen.getByRole('button', { name: 'Download PDF' }))
    await waitFor(() => {
      expect(exportSpy).toHaveBeenCalledWith(RESUME_ID, V2_ID)
    })
    createUrlSpy.mockRestore()
    revokeSpy.mockRestore()
  })

  it('handles empty version list, API errors, retry recovery, and shared navigation across Dashboard/Resumes/History', async () => {
    setActiveResumeId(RESUME_ID)
    const listSpy = vi
      .spyOn(api, 'listResumeVersions')
      .mockRejectedValueOnce(new Error('Network error'))
      .mockResolvedValueOnce(
        makeVersionsResponse({ total_versions: 0, versions: [] }),
      )
      .mockResolvedValue(makeVersionsResponse())

    renderWorkspaceRoutes('/history')

    await waitFor(() => {
      expect(
        screen.getByText('Unable to load saved version history'),
      ).toBeInTheDocument()
    })

    fireEvent.click(screen.getByRole('button', { name: 'Retry' }))

    await waitFor(() => {
      expect(
        screen.getByText('No saved versions for this resume yet'),
      ).toBeInTheDocument()
    })

    // Switch between Dashboard, Resumes, and History retaining activeResumeContext seamlessly
    fireEvent.click(screen.getByRole('link', { name: 'Nav Dashboard' }))
    await waitFor(() => {
      expect(screen.getByText('alex_cv.pdf')).toBeInTheDocument()
    })

    fireEvent.click(screen.getByRole('link', { name: 'Nav Resumes' }))
    await waitFor(() => {
      expect(screen.getByText('Active Resume Workspace')).toBeInTheDocument()
    })
    expect(screen.getByText('2 Saved Versions')).toBeInTheDocument()

    fireEvent.click(screen.getByRole('link', { name: 'Nav History' }))
    await waitFor(() => {
      expect(screen.getByText('Staff API Engineer')).toBeInTheDocument()
    })
    expect(listSpy).toHaveBeenCalledWith(RESUME_ID)
  })
})
