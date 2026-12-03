import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import * as api from '../services/api'
import type {
  ResumeVersionDetailData,
  ResumeVersionListData,
} from '../types/tailoring'
import { ResumeVersionsPage } from './ResumeVersionsPage'

const VALID_RESUME_ID = '11111111-1111-4111-8111-111111111111'
const V1_ID = 'aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa'
const V2_ID = 'bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb'

function makeListData(
  overrides?: Partial<ResumeVersionListData>,
): ResumeVersionListData {
  return {
    resume_id: VALID_RESUME_ID,
    original_filename: 'alex_resume.pdf',
    source_file_available: true,
    total_versions: 2,
    versions: [
      {
        id: V2_ID,
        resume_document_id: VALID_RESUME_ID,
        version_number: 2,
        job_title: 'Platform Engineer',
        company_name: 'Nimbus Corp',
        ats_score: 91.5,
        review_status: 'approved_by_user',
        created_at: '2026-12-03T10:15:00Z',
        updated_at: '2026-12-03T10:20:00Z',
      },
      {
        id: V1_ID,
        resume_document_id: VALID_RESUME_ID,
        version_number: 1,
        job_title: 'Backend Developer',
        company_name: 'Acme Inc',
        ats_score: 78.0,
        review_status: 'pending_user_review',
        created_at: '2026-12-03T09:00:00Z',
        updated_at: '2026-12-03T09:00:00Z',
      },
    ],
    ...overrides,
  }
}

function makeVersionDetail(
  id: string,
  versionNumber: number,
  summary: string,
  skills: string[],
  bullet: string,
  education: string,
): ResumeVersionDetailData {
  return {
    id,
    resume_document_id: VALID_RESUME_ID,
    version_number: versionNumber,
    job_title: versionNumber === 2 ? 'Platform Engineer' : 'Backend Developer',
    company_name: versionNumber === 2 ? 'Nimbus Corp' : 'Acme Inc',
    job_description_snapshot: 'Python FastAPI',
    ats_score: versionNumber === 2 ? 91.5 : 78.0,
    review_status: versionNumber === 2 ? 'approved_by_user' : 'pending_user_review',
    draft: {
      summary,
      technical_skills: skills,
      soft_skills: versionNumber === 2 ? ['Leadership', 'Communication'] : ['Communication'],
      work_experience: [
        {
          header: 'Acme Inc — Backend Developer (2022 - 2025)',
          bullets: [bullet],
        },
      ],
      internships: [],
      projects: [
        {
          title: 'API Gateway',
          description:
            versionNumber === 2
              ? 'Scaled FastAPI service with Redis caching.'
              : 'Built FastAPI service.',
          technologies: versionNumber === 2 ? ['Python', 'FastAPI', 'Redis'] : ['Python', 'FastAPI'],
        },
      ],
      education,
      certifications: versionNumber === 2 ? 'AWS Solutions Architect' : null,
    },
    created_at: '2026-12-03T09:00:00Z',
    updated_at: '2026-12-03T10:20:00Z',
  }
}

function renderVersionsRoute(resumeId = VALID_RESUME_ID) {
  return render(
    <MemoryRouter initialEntries={[`/resumes/${resumeId}/versions`]}>
      <Routes>
        <Route path="/resumes/:resumeId/versions" element={<ResumeVersionsPage />} />
        <Route
          path="/resumes/:resumeId/preview"
          element={<div>Preview Editor Route</div>}
        />
      </Routes>
    </MemoryRouter>,
  )
}

describe('ResumeVersionsPage', () => {
  beforeEach(() => {
    vi.restoreAllMocks()
  })

  it('renders loading, empty, invalid UUID, and API error states cleanly', async () => {
    // 1. Invalid UUID renders 422 without calling API
    const listSpy = vi.spyOn(api, 'listResumeVersions')
    renderVersionsRoute('not-a-valid-uuid')
    expect(screen.getByText('Invalid resume version request')).toBeInTheDocument()
    expect(listSpy).not.toHaveBeenCalled()

    // 2. Empty state when 0 versions exist & source PDF unavailable banner
    listSpy.mockResolvedValueOnce({
      success: true,
      message: 'ok',
      data: makeListData({
        source_file_available: false,
        total_versions: 0,
        versions: [],
      }),
    })
    renderVersionsRoute()
    expect(screen.getByText(/Loading persisted resume versions/i)).toBeInTheDocument()
    expect(await screen.findByText('No saved versions yet')).toBeInTheDocument()
    expect(
      screen.getByText(/temporary source PDF upload file is no longer available/i),
    ).toBeInTheDocument()

    // 3. Error state when backend returns failure
    listSpy.mockRejectedValueOnce(new Error('Database persistence is not configured.'))
    renderVersionsRoute()
    expect(await screen.findByText('Unable to load version history')).toBeInTheDocument()
    expect(
      screen.getByText('Database persistence is not configured.'),
    ).toBeInTheDocument()
  })

  it('renders version history, requires confirmation before deleting, and downloads saved version PDF', async () => {
    const initialList = makeListData()
    const listSpy = vi.spyOn(api, 'listResumeVersions').mockResolvedValueOnce({
      success: true,
      message: 'ok',
      data: initialList,
    })

    const deleteSpy = vi.spyOn(api, 'deleteResumeVersion').mockResolvedValueOnce({
      success: true,
      message: 'Deleted resume version v1',
      data: {
        resume_id: VALID_RESUME_ID,
        deleted_version_id: V1_ID,
        deleted_version_number: 1,
      },
    })

    const exportSpy = vi
      .spyOn(api, 'exportSavedVersionPdf')
      .mockResolvedValueOnce(new Blob(['%PDF-1.4 v2'], { type: 'application/pdf' }))

    const origCreate = URL.createObjectURL
    const origRevoke = URL.revokeObjectURL
    Object.defineProperty(URL, 'createObjectURL', {
      writable: true,
      configurable: true,
      value: vi.fn(() => 'blob:http://localhost/v2'),
    })
    Object.defineProperty(URL, 'revokeObjectURL', {
      writable: true,
      configurable: true,
      value: vi.fn(),
    })
    const clickSpy = vi
      .spyOn(HTMLAnchorElement.prototype, 'click')
      .mockImplementation(() => {})

    try {
      renderVersionsRoute()

      expect(await screen.findByText('Platform Engineer')).toBeInTheDocument()
      expect(screen.getByText('v2')).toBeInTheDocument()
      expect(screen.getByText('v1')).toBeInTheDocument()
      expect(screen.getByText('91.5 / 100')).toBeInTheDocument()
      expect(screen.getByText('Review Confirmed')).toBeInTheDocument()
      expect(screen.getByText('Pending Review')).toBeInTheDocument()

      // Download PDF uses selected saved version (v2)
      const downloadButtons = screen.getAllByRole('button', { name: 'Download PDF' })
      fireEvent.click(downloadButtons[0])
      await waitFor(() => {
        expect(exportSpy).toHaveBeenCalledWith(VALID_RESUME_ID, V2_ID)
      })
      expect(clickSpy).toHaveBeenCalledTimes(1)

      // Delete requires confirmation modal
      listSpy.mockResolvedValueOnce({
        success: true,
        message: 'ok',
        data: makeListData({
          total_versions: 1,
          versions: [initialList.versions[0]],
        }),
      })
      fireEvent.click(screen.getByRole('button', { name: 'Delete version v1' }))
      expect(screen.getByRole('dialog')).toBeInTheDocument()
      fireEvent.click(screen.getByRole('button', { name: 'Confirm Delete' }))

      await waitFor(() => {
        expect(deleteSpy).toHaveBeenCalledWith(VALID_RESUME_ID, V1_ID)
      })
      await waitFor(() => {
        expect(screen.queryByText('Backend Developer')).not.toBeInTheDocument()
      })
      // Remaining v2 preserves number
      expect(screen.getByText('v2')).toBeInTheDocument()
    } finally {
      Object.defineProperty(URL, 'createObjectURL', {
        writable: true,
        configurable: true,
        value: origCreate,
      })
      Object.defineProperty(URL, 'revokeObjectURL', {
        writable: true,
        configurable: true,
        value: origRevoke,
      })
    }
  })

  it('compares two selected saved versions deterministically across all sections', async () => {
    vi.spyOn(api, 'listResumeVersions').mockResolvedValueOnce({
      success: true,
      message: 'ok',
      data: makeListData(),
    })

    const v1Detail = makeVersionDetail(
      V1_ID,
      1,
      'Original v1 backend summary.',
      ['Python', 'FastAPI', 'Flask'],
      'Built v1 Flask endpoints',
      'B.S. Computer Science',
    )
    const v2Detail = makeVersionDetail(
      V2_ID,
      2,
      'Updated v2 platform summary.',
      ['Python', 'FastAPI', 'PostgreSQL'],
      'Scaled v2 FastAPI services',
      'B.S. Computer Science',
    )

    vi.spyOn(api, 'getResumeVersion').mockImplementation(
      async (_resumeId, versionId) => ({
        success: true,
        message: 'ok',
        data: versionId === V1_ID ? v1Detail : v2Detail,
      }),
    )

    renderVersionsRoute()

    await screen.findByText('Compare Two Versions')
    fireEvent.click(screen.getByRole('button', { name: 'Compare Versions' }))

    const compRegion = await screen.findByLabelText('Version Comparison')
    expect(within(compRegion).getByText('Updated v2 platform summary.')).toBeInTheDocument()
    expect(within(compRegion).getByText('+ PostgreSQL')).toBeInTheDocument()
    expect(within(compRegion).getByText('- Flask')).toBeInTheDocument()
    expect(within(compRegion).getByText('+ Leadership')).toBeInTheDocument()
    expect(within(compRegion).getByText('Scaled v2 FastAPI services')).toBeInTheDocument()
    expect(within(compRegion).getByText('AWS Solutions Architect')).toBeInTheDocument()
  })
})
