import { AxiosError, AxiosHeaders } from 'axios'
import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import * as api from '../services/api'
import type {
  ResumeVersionDetailResponse,
  TailoredResumeData,
} from '../types/tailoring'
import { TailoredResumePreviewPage } from './TailoredResumePreviewPage'

const VALID_RESUME_ID = '11111111-1111-4111-8111-111111111111'

function createSampleTailoringData(
  overrides?: Partial<TailoredResumeData>,
): TailoredResumeData {
  return {
    resume_id: VALID_RESUME_ID,
    filename: 'alex_sample.pdf',
    review_required: true,
    review_status: 'pending_user_review',
    summary: {
      original_text: 'Software engineer building web APIs.',
      tailored_text:
        'Software engineer building web APIs. Verified job-aligned capabilities include Python, FastAPI.',
      status: 'rewritten',
      source_sections: ['professional_summary', 'technical_skills'],
      change_explanation:
        'Appended verified job-matching skills without inventing years or metrics.',
      requires_user_review: true,
    },
    skills: {
      prioritized_technical_skills: [
        {
          name: 'Python',
          category: 'programming_languages',
          is_jd_match: true,
          requirement_level: 'required',
          source_sections: ['technical_skills', 'work_experience'],
        },
        {
          name: 'FastAPI',
          category: 'backend',
          is_jd_match: true,
          requirement_level: 'required',
          source_sections: ['technical_skills'],
        },
      ],
      prioritized_soft_skills: [
        {
          name: 'Communication',
          category: 'soft_skills',
          is_jd_match: true,
          requirement_level: 'required',
          source_sections: ['soft_skills'],
        },
      ],
      excluded_missing_jd_skills: ['Docker', 'Kubernetes'],
      status: 'rewritten',
      source_sections: ['technical_skills', 'soft_skills'],
      change_explanation: 'Prioritized matched resume skills; missing JD skills excluded.',
      requires_user_review: true,
    },
    experience_status: 'rewritten',
    experience_entries: [
      {
        header: 'Acme Systems — Backend Engineer (2022 - 2025)',
        source_section: 'work_experience',
        matched_jd_skills: ['Python'],
        requires_user_review: true,
        bullets: [
          {
            original_text: 'Responsible for building Python APIs',
            tailored_text: 'Built Python APIs',
            status: 'rewritten',
            source_section: 'work_experience',
            matched_jd_skills: ['Python'],
            change_explanation: 'Replaced passive opening with direct action verb.',
            requires_user_review: true,
          },
          {
            original_text: 'Maintained PostgreSQL backups',
            tailored_text: 'Maintained PostgreSQL backups',
            status: 'retained',
            source_section: 'work_experience',
            matched_jd_skills: [],
            change_explanation: 'Retained original wording.',
            requires_user_review: true,
          },
        ],
      },
      {
        header: 'CloudLabs — Backend Intern (Summer 2021)',
        source_section: 'internships',
        matched_jd_skills: ['FastAPI'],
        requires_user_review: true,
        bullets: [
          {
            original_text: 'Automated FastAPI test scripts',
            tailored_text: 'Automated FastAPI test scripts',
            status: 'retained',
            source_section: 'internships',
            matched_jd_skills: ['FastAPI'],
            change_explanation: 'Retained original wording.',
            requires_user_review: true,
          },
        ],
      },
    ],
    projects_status: 'retained',
    projects: [
      {
        project_title: 'API Gateway',
        original_text: 'API Gateway\nBuilt FastAPI microservice',
        tailored_text: 'API Gateway\nBuilt FastAPI microservice',
        technologies_mentioned: ['Python', 'FastAPI'],
        matched_jd_skills: ['Python', 'FastAPI'],
        status: 'retained',
        source_section: 'projects',
        change_explanation: 'Retained original project details.',
        requires_user_review: true,
      },
    ],
    education: {
      section_name: 'education',
      original_content: 'B.S. in Computer Science (2021)',
      tailored_content: 'B.S. in Computer Science (2021)',
      status: 'retained',
      source_section: 'education',
      change_explanation: 'Preserved original education details verbatim.',
      requires_user_review: true,
    },
    certifications: {
      section_name: 'certifications',
      original_content: 'AWS Certified Developer',
      tailored_content: 'AWS Certified Developer',
      status: 'retained',
      source_section: 'certifications',
      change_explanation: 'Preserved original certification details verbatim.',
      requires_user_review: true,
    },
    change_explanations: [
      'Summary (rewritten): Appended verified job-matching skills.',
      'Skills (rewritten): Prioritized existing matched skills.',
    ],
    source_evidence_sections: [
      'professional_summary',
      'technical_skills',
      'soft_skills',
      'work_experience',
      'internships',
      'projects',
      'education',
      'certifications',
    ],
    disclaimer:
      'Generated deterministically without adding missing skills. User review is required.',
    ...overrides,
  }
}

function renderPreviewRoute(
  resumeId: string,
  state?: Record<string, unknown>,
) {
  return render(
    <MemoryRouter initialEntries={[{ pathname: `/resumes/${resumeId}/preview`, state }]}>
      <Routes>
        <Route path="/resumes/:resumeId/preview" element={<TailoredResumePreviewPage />} />
        <Route path="/analyze" element={<div>Analyze Page Route</div>} />
      </Routes>
    </MemoryRouter>,
  )
}

describe('TailoredResumePreviewPage', () => {
  beforeEach(() => {
    vi.restoreAllMocks()
  })

  it('renders all supported sections and keeps missing skills separate', async () => {
    const sample = createSampleTailoringData()
    vi.spyOn(api, 'tailorResumeById').mockResolvedValue({
      success: true,
      message: 'ok',
      data: sample,
    })

    renderPreviewRoute(VALID_RESUME_ID, {
      jobDescriptionText: 'Required Skills: Python, FastAPI, Docker, Kubernetes',
      jobTitle: 'Backend Engineer',
      companyName: 'Acme Corp',
    })

    expect(
      await screen.findByRole('heading', { name: 'Tailored Resume Preview' }),
    ).toBeInTheDocument()

    expect(screen.getByText('Backend Engineer · Acme Corp')).toBeInTheDocument()
    expect(screen.getByRole('region', { name: 'Professional Summary' })).toBeInTheDocument()
    expect(screen.getByRole('region', { name: 'Technical Skills' })).toBeInTheDocument()
    expect(screen.getByRole('region', { name: 'Soft Skills' })).toBeInTheDocument()
    expect(screen.getByRole('region', { name: 'Work Experience' })).toBeInTheDocument()
    expect(screen.getByRole('region', { name: 'Internships' })).toBeInTheDocument()
    expect(screen.getByRole('region', { name: 'Projects' })).toBeInTheDocument()
    expect(screen.getByRole('region', { name: 'Education' })).toBeInTheDocument()
    expect(screen.getByRole('region', { name: 'Certifications' })).toBeInTheDocument()

    // Missing JD skills must appear in the Missing Skills panel and NOT inside candidate skills.
    const missingPanel = screen.getByRole('region', {
      name: 'Missing Job Description Skills',
    })
    expect(within(missingPanel).getByText('Docker')).toBeInTheDocument()
    expect(within(missingPanel).getByText('Kubernetes')).toBeInTheDocument()
    expect(
      within(missingPanel).getByText(/Add them only if you genuinely have these skills/i),
    ).toBeInTheDocument()

    const techSection = screen.getByRole('region', { name: 'Technical Skills' })
    expect(within(techSection).queryByText('Docker')).not.toBeInTheDocument()
    expect(within(techSection).queryByText('Kubernetes')).not.toBeInTheDocument()

    // Review status starts pending and is never auto-approved.
    expect(screen.getByText('Pending User Review')).toBeInTheDocument()
    expect(
      screen.getByText(/Review all generated content carefully before using this resume/i),
    ).toBeInTheDocument()
  })

  it('hides empty sections such as soft skills, internships, and certifications', async () => {
    const minimal = createSampleTailoringData({
      skills: {
        prioritized_technical_skills: [
          {
            name: 'Python',
            category: 'programming_languages',
            is_jd_match: true,
            requirement_level: 'required',
            source_sections: ['technical_skills'],
          },
        ],
        prioritized_soft_skills: [],
        excluded_missing_jd_skills: [],
        status: 'retained',
        source_sections: ['technical_skills'],
        change_explanation: 'Retained.',
        requires_user_review: true,
      },
      experience_entries: [
        {
          header: 'Acme — Engineer',
          source_section: 'work_experience',
          matched_jd_skills: ['Python'],
          requires_user_review: true,
          bullets: [
            {
              original_text: 'Built Python services',
              tailored_text: 'Built Python services',
              status: 'retained',
              source_section: 'work_experience',
              matched_jd_skills: ['Python'],
              change_explanation: 'Retained.',
              requires_user_review: true,
            },
          ],
        },
      ],
      certifications: {
        section_name: 'certifications',
        original_content: null,
        tailored_content: null,
        status: 'insufficient_evidence',
        source_section: null,
        change_explanation: 'None found.',
        requires_user_review: true,
      },
    })

    vi.spyOn(api, 'tailorResumeById').mockResolvedValue({
      success: true,
      message: 'ok',
      data: minimal,
    })

    renderPreviewRoute(VALID_RESUME_ID, {
      jobDescriptionText: 'Required Skills: Python',
    })

    await screen.findByRole('region', { name: 'Technical Skills' })
    expect(screen.queryByRole('region', { name: 'Soft Skills' })).not.toBeInTheDocument()
    expect(screen.queryByRole('region', { name: 'Internships' })).not.toBeInTheDocument()
    expect(screen.queryByRole('region', { name: 'Certifications' })).not.toBeInTheDocument()
  })

  it('supports editing summary, adding/removing skills, editing/removing bullets, editing projects, and resetting changes', async () => {
    const sample = createSampleTailoringData()
    vi.spyOn(api, 'tailorResumeById').mockResolvedValue({
      success: true,
      message: 'ok',
      data: sample,
    })

    renderPreviewRoute(VALID_RESUME_ID, {
      jobDescriptionText: 'Required Skills: Python, FastAPI',
    })

    await screen.findByRole('region', { name: 'Professional Summary' })

    // 1. Edit Professional Summary
    fireEvent.click(screen.getByRole('button', { name: 'Edit Professional Summary' }))
    const summaryInput = screen.getByLabelText('Edit Professional Summary')
    fireEvent.change(summaryInput, {
      target: { value: 'Updated custom backend summary.' },
    })
    fireEvent.click(screen.getByRole('button', { name: 'Done editing Professional Summary' }))
    expect(
      within(screen.getByRole('region', { name: 'Professional Summary' })).getByText(
        'Updated custom backend summary.',
      ),
    ).toBeInTheDocument()

    // 2. Add & remove Technical Skills
    fireEvent.click(screen.getByRole('button', { name: 'Edit Technical Skills' }))
    fireEvent.change(screen.getByLabelText('Add Technical Skills skill'), {
      target: { value: 'PostgreSQL' },
    })
    fireEvent.click(screen.getByRole('button', { name: 'Add Skill' }))
    fireEvent.click(screen.getByRole('button', { name: 'Remove FastAPI' }))
    fireEvent.click(screen.getByRole('button', { name: 'Done editing Technical Skills' }))

    const techSection = screen.getByRole('region', { name: 'Technical Skills' })
    expect(within(techSection).getByText('PostgreSQL')).toBeInTheDocument()
    expect(within(techSection).queryByText('FastAPI')).not.toBeInTheDocument()

    // 3. Edit & remove Work Experience bullet
    fireEvent.click(screen.getByRole('button', { name: 'Edit Work Experience' }))
    const bulletInput = screen.getByLabelText('Work Experience entry 1 bullet 1')
    fireEvent.change(bulletInput, {
      target: { value: 'Engineered scalable Python REST services' },
    })
    fireEvent.click(screen.getByRole('button', { name: 'Remove bullet 2' }))
    fireEvent.click(screen.getByRole('button', { name: 'Done editing Work Experience' }))

    const expSection = screen.getByRole('region', { name: 'Work Experience' })
    expect(within(expSection).getByText('Engineered scalable Python REST services')).toBeInTheDocument()
    expect(within(expSection).queryByText('Maintained PostgreSQL backups')).not.toBeInTheDocument()

    // 4. Edit Project
    fireEvent.click(screen.getByRole('button', { name: 'Edit Projects' }))
    fireEvent.change(screen.getByLabelText('Project Title (#1)'), {
      target: { value: 'Core API Gateway' },
    })
    fireEvent.click(screen.getByRole('button', { name: 'Done editing Projects' }))
    expect(screen.getByText('Core API Gateway')).toBeInTheDocument()

    // Review status must still remain pending until explicit confirmation.
    expect(screen.getByText('Pending User Review')).toBeInTheDocument()

    // 5. Reset restores original content after confirmation modal
    fireEvent.click(screen.getByRole('button', { name: 'Reset Changes' }))
    expect(screen.getByRole('dialog')).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: 'Confirm Reset' }))

    expect(screen.queryByText('Updated custom backend summary.')).not.toBeInTheDocument()
    expect(
      within(screen.getByRole('region', { name: 'Professional Summary' })).getByText(
        sample.summary.tailored_text!,
      ),
    ).toBeInTheDocument()
    expect(within(screen.getByRole('region', { name: 'Technical Skills' })).getByText('FastAPI')).toBeInTheDocument()
    expect(within(screen.getByRole('region', { name: 'Work Experience' })).getByText('Maintained PostgreSQL backups')).toBeInTheDocument()
    expect(screen.getByText('API Gateway')).toBeInTheDocument()
  })

  it('requires explicit confirmation to mark review status as confirmed', async () => {
    const sample = createSampleTailoringData()
    vi.spyOn(api, 'tailorResumeById').mockResolvedValue({
      success: true,
      message: 'ok',
      data: sample,
    })

    renderPreviewRoute(VALID_RESUME_ID, {
      jobDescriptionText: 'Required Skills: Python',
    })

    await screen.findByText('Pending User Review')
    fireEvent.click(screen.getByRole('button', { name: 'Confirm Review' }))

    expect(screen.getByRole('button', { name: 'Review Confirmed' })).toBeInTheDocument()
    expect(screen.getByText('Confirmed by You')).toBeInTheDocument()
  })

  it('renders loading state and API / invalid resume ID error states cleanly', async () => {
    // 1. Invalid UUID renders 422 error state immediately without calling API
    const spy = vi.spyOn(api, 'tailorResumeById')
    renderPreviewRoute('not-a-valid-uuid', {
      jobDescriptionText: 'Required Skills: Python',
    })
    expect(screen.getByText('Invalid preview request')).toBeInTheDocument()
    expect(spy).not.toHaveBeenCalled()

    // 2. Loading state then 404 expired/missing error state
    spy.mockRejectedValueOnce(new Error('Resume not found.'))
    renderPreviewRoute(VALID_RESUME_ID, {
      jobDescriptionText: 'Required Skills: Python',
    })
    expect(
      screen.getByText(/Generating tailored resume preview/i),
    ).toBeInTheDocument()

    await waitFor(() => {
      expect(
        screen.getByText('Unable to load tailored resume preview'),
      ).toBeInTheDocument()
    })
  })

  it('supports mobile viewport width cleanly without structural breaks', async () => {
    Object.defineProperty(window, 'innerWidth', {
      writable: true,
      configurable: true,
      value: 390,
    })
    const sample = createSampleTailoringData()
    vi.spyOn(api, 'tailorResumeById').mockResolvedValue({
      success: true,
      message: 'ok',
      data: sample,
    })

    renderPreviewRoute(VALID_RESUME_ID, {
      jobDescriptionText: 'Required Skills: Python',
    })

    await screen.findByRole('heading', { name: 'Tailored Resume Preview' })
    expect(screen.getByRole('button', { name: 'Confirm Review' })).toBeVisible()
    expect(screen.getByRole('button', { name: 'Download PDF' })).toBeVisible()
    expect(screen.getByRole('button', { name: 'Back to Analyze' })).toBeVisible()
  })

  it('exports the current edited draft as a PDF, shows loading state, prevents repeated clicks, and keeps review pending', async () => {
    const sample = createSampleTailoringData()
    vi.spyOn(api, 'tailorResumeById').mockResolvedValue({
      success: true,
      message: 'ok',
      data: sample,
    })

    let resolveExport: ((blob: Blob) => void) | null = null
    const exportSpy = vi
      .spyOn(api, 'exportTailoredResumePdf')
      .mockImplementation(
        () =>
          new Promise<Blob>((resolve) => {
            resolveExport = resolve
          }),
      )

    const originalCreateObjectURL = URL.createObjectURL
    const originalRevokeObjectURL = URL.revokeObjectURL
    const createObjectUrlMock = vi.fn(() => 'blob:http://localhost/tailored-123')
    const revokeObjectUrlMock = vi.fn()
    Object.defineProperty(URL, 'createObjectURL', {
      writable: true,
      configurable: true,
      value: createObjectUrlMock,
    })
    Object.defineProperty(URL, 'revokeObjectURL', {
      writable: true,
      configurable: true,
      value: revokeObjectUrlMock,
    })
    const anchorClickSpy = vi
      .spyOn(HTMLAnchorElement.prototype, 'click')
      .mockImplementation(() => {})

    try {
      renderPreviewRoute(VALID_RESUME_ID, {
        jobDescriptionText: 'Required Skills: Python, FastAPI',
      })

      await screen.findByRole('region', { name: 'Professional Summary' })

      // Edit summary & add a skill so export verifies latest draft state
      fireEvent.click(screen.getByRole('button', { name: 'Edit Professional Summary' }))
      fireEvent.change(screen.getByLabelText('Edit Professional Summary'), {
        target: { value: 'Edited export summary text.' },
      })
      fireEvent.click(screen.getByRole('button', { name: 'Done editing Professional Summary' }))

      fireEvent.click(screen.getByRole('button', { name: 'Edit Technical Skills' }))
      fireEvent.change(screen.getByLabelText('Add Technical Skills skill'), {
        target: { value: 'Redis' },
      })
      fireEvent.click(screen.getByRole('button', { name: 'Add Skill' }))
      fireEvent.click(screen.getByRole('button', { name: 'Done editing Technical Skills' }))

      const downloadBtn = screen.getByRole('button', { name: 'Download PDF' })
      fireEvent.click(downloadBtn)

      // Loading state & repeated click prevention
      const loadingBtn = screen.getByRole('button', { name: 'Generating PDF...' })
      expect(loadingBtn).toBeDisabled()
      fireEvent.click(loadingBtn)
      expect(exportSpy).toHaveBeenCalledTimes(1)

      expect(exportSpy).toHaveBeenCalledWith(
        VALID_RESUME_ID,
        expect.objectContaining({
          summary: 'Edited export summary text.',
          technical_skills: ['Python', 'FastAPI', 'Redis'],
        }),
      )

      const fakePdfBlob = new Blob(['%PDF-1.4 mock content'], {
        type: 'application/pdf',
      })
      resolveExport!(fakePdfBlob)

      await waitFor(() => {
        expect(screen.getByRole('button', { name: 'Download PDF' })).toBeEnabled()
      })

      expect(createObjectUrlMock).toHaveBeenCalledWith(fakePdfBlob)
      expect(anchorClickSpy).toHaveBeenCalledTimes(1)
      expect(revokeObjectUrlMock).toHaveBeenCalledWith(
        'blob:http://localhost/tailored-123',
      )

      // Export must preserve user edits and leave review status pending.
      expect(
        within(
          screen.getByRole('region', { name: 'Professional Summary' }),
        ).getByText('Edited export summary text.'),
      ).toBeInTheDocument()
      expect(screen.getByText('Pending User Review')).toBeInTheDocument()
    } finally {
      Object.defineProperty(URL, 'createObjectURL', {
        writable: true,
        configurable: true,
        value: originalCreateObjectURL,
      })
      Object.defineProperty(URL, 'revokeObjectURL', {
        writable: true,
        configurable: true,
        value: originalRevokeObjectURL,
      })
    }
  })

  it('displays an error banner and preserves draft when PDF export fails', async () => {
    const sample = createSampleTailoringData()
    vi.spyOn(api, 'tailorResumeById').mockResolvedValue({
      success: true,
      message: 'ok',
      data: sample,
    })
    vi.spyOn(api, 'exportTailoredResumePdf').mockRejectedValueOnce(
      new Error('Failed to render PDF document.'),
    )

    renderPreviewRoute(VALID_RESUME_ID, {
      jobDescriptionText: 'Required Skills: Python',
    })

    await screen.findByRole('region', { name: 'Professional Summary' })

    fireEvent.click(screen.getByRole('button', { name: 'Edit Professional Summary' }))
    fireEvent.change(screen.getByLabelText('Edit Professional Summary'), {
      target: { value: 'Preserved summary after failed export.' },
    })
    fireEvent.click(screen.getByRole('button', { name: 'Done editing Professional Summary' }))

    fireEvent.click(screen.getByRole('button', { name: 'Download PDF' }))

    const alert = await screen.findByRole('alert')
    expect(within(alert).getByText('Failed to render PDF document.')).toBeInTheDocument()

    // Draft must remain intact and review must remain pending.
    expect(
      within(
        screen.getByRole('region', { name: 'Professional Summary' }),
      ).getByText('Preserved summary after failed export.'),
    ).toBeInTheDocument()
    expect(screen.getByText('Pending User Review')).toBeInTheDocument()
  })

  it('deduplicates repeated combined experience header parts and surfaces field location on 422 validation errors', async () => {
    const longCombinedHeader =
      'Senior Backend Engineer | CloudScale Technologies Inc. | CloudScale Technologies Inc. | ' +
      'Distributed Platform & Core API Architecture Division | San Francisco, CA (Hybrid) | ' +
      'January 2021 - Present | Leading Multi-Region Microservices & Telemetry Ingestion'
    expect(longCombinedHeader.length).toBeGreaterThan(250)

    const sample = createSampleTailoringData({
      experience_entries: [
        {
          header: longCombinedHeader,
          source_section: 'work_experience',
          matched_jd_skills: ['Python'],
          requires_user_review: true,
          bullets: [
            {
              original_text: 'Built Python APIs',
              tailored_text: 'Built Python APIs',
              status: 'retained',
              source_section: 'work_experience',
              matched_jd_skills: ['Python'],
              change_explanation: 'Retained.',
              requires_user_review: true,
            },
          ],
        },
      ],
    })

    vi.spyOn(api, 'tailorResumeById').mockResolvedValue({
      success: true,
      message: 'ok',
      data: sample,
    })

    const validationBlob = new Blob(
      [
        JSON.stringify({
          detail: [
            {
              type: 'string_too_long',
              loc: ['body', 'work_experience', 0, 'header'],
              msg: 'String should have at most 1000 characters',
            },
          ],
        }),
      ],
      { type: 'application/json' },
    )
    // Ensure Blob.text() exists reliably in jsdom
    if (typeof validationBlob.text !== 'function') {
      Object.defineProperty(validationBlob, 'text', {
        value: async () =>
          JSON.stringify({
            detail: [
              {
                type: 'string_too_long',
                loc: ['body', 'work_experience', 0, 'header'],
                msg: 'String should have at most 1000 characters',
              },
            ],
          }),
      })
    }

    const axios422 = new AxiosError(
      'Request failed with status code 422',
      'ERR_BAD_REQUEST',
      undefined,
      undefined,
      {
        status: 422,
        statusText: 'Unprocessable Entity',
        headers: new AxiosHeaders(),
        config: { headers: new AxiosHeaders() },
        data: validationBlob,
      },
    )

    const exportSpy = vi
      .spyOn(api, 'exportTailoredResumePdf')
      .mockRejectedValueOnce(axios422)

    renderPreviewRoute(VALID_RESUME_ID, {
      jobDescriptionText: 'Required Skills: Python',
    })

    await screen.findByRole('region', { name: 'Work Experience' })

    fireEvent.click(screen.getByRole('button', { name: 'Download PDF' }))

    expect(exportSpy).toHaveBeenCalledWith(
      VALID_RESUME_ID,
      expect.objectContaining({
        work_experience: [
          expect.objectContaining({
            header:
              'Senior Backend Engineer | CloudScale Technologies Inc. | ' +
              'Distributed Platform & Core API Architecture Division | San Francisco, CA (Hybrid) | ' +
              'January 2021 - Present | Leading Multi-Region Microservices & Telemetry Ingestion',
            bullets: ['Built Python APIs'],
          }),
        ],
      }),
    )

    const alert = await screen.findByRole('alert')
    expect(
      within(alert).getByText(
        'Work Experience #1 Header: String should have at most 1000 characters',
      ),
    ).toBeInTheDocument()
  })

  it('saves a new version without resetting draft or confirming review, and prevents duplicate save clicks', async () => {
    const sample = createSampleTailoringData()
    vi.spyOn(api, 'tailorResumeById').mockResolvedValue({
      success: true,
      message: 'ok',
      data: sample,
    })

    let resolveSave: ((res: ResumeVersionDetailResponse) => void) | null = null
    const saveSpy = vi.spyOn(api, 'saveResumeVersion').mockImplementation(
      () =>
        new Promise((resolve) => {
          resolveSave = resolve
        }),
    )

    renderPreviewRoute(VALID_RESUME_ID, {
      jobDescriptionText: 'Required Skills: Python, FastAPI',
      jobTitle: 'Backend Engineer',
      companyName: 'Acme Corp',
      atsScore: 86.5,
    })

    await screen.findByRole('region', { name: 'Professional Summary' })

    fireEvent.click(screen.getByRole('button', { name: 'Edit Professional Summary' }))
    fireEvent.change(screen.getByLabelText('Edit Professional Summary'), {
      target: { value: 'Saved session summary draft.' },
    })
    fireEvent.click(
      screen.getByRole('button', { name: 'Done editing Professional Summary' }),
    )

    const saveBtn = screen.getByRole('button', { name: 'Save Version' })
    fireEvent.click(saveBtn)

    const savingBtn = screen.getByRole('button', { name: 'Saving Version...' })
    expect(savingBtn).toBeDisabled()
    fireEvent.click(savingBtn)
    expect(saveSpy).toHaveBeenCalledTimes(1)

    expect(saveSpy).toHaveBeenCalledWith(
      VALID_RESUME_ID,
      expect.objectContaining({
        job_title: 'Backend Engineer',
        company_name: 'Acme Corp',
        ats_score: 86.5,
        review_status: 'pending_user_review',
        draft: expect.objectContaining({
          summary: 'Saved session summary draft.',
        }),
      }),
    )

    resolveSave!({
      success: true,
      message: 'Saved',
      data: {
        id: 'aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa',
        resume_document_id: VALID_RESUME_ID,
        version_number: 1,
        job_title: 'Backend Engineer',
        company_name: 'Acme Corp',
        job_description_snapshot: 'Required Skills: Python, FastAPI',
        ats_score: 86.5,
        review_status: 'pending_user_review',
        draft: {
          summary: 'Saved session summary draft.',
          technical_skills: ['Python', 'FastAPI'],
          soft_skills: ['Communication'],
          work_experience: [],
          internships: [],
          projects: [],
          education: null,
          certifications: null,
        },
        created_at: '2026-12-03T10:00:00Z',
        updated_at: '2026-12-03T10:00:00Z',
      },
    })

    expect(await screen.findByText('Saved as Version v1.')).toBeInTheDocument()
    expect(
      screen.getByText(/Review status remains Pending User Review/i),
    ).toBeInTheDocument()
    // Draft stays intact
    expect(
      within(
        screen.getByRole('region', { name: 'Professional Summary' }),
      ).getByText('Saved session summary draft.'),
    ).toBeInTheDocument()
  })

  it('loads a saved version, edits it, updates in place preserving version number, and warns on unsaved leave', async () => {
    const versionId = 'aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa'
    vi.spyOn(api, 'getResumeVersion').mockResolvedValueOnce({
      success: true,
      message: 'ok',
      data: {
        id: versionId,
        resume_document_id: VALID_RESUME_ID,
        version_number: 2,
        job_title: 'Platform Engineer',
        company_name: 'Nimbus Labs',
        job_description_snapshot: 'Python FastAPI',
        ats_score: 90.0,
        review_status: 'pending_user_review',
        draft: {
          summary: 'Restored v2 summary.',
          technical_skills: ['Python', 'FastAPI'],
          soft_skills: [],
          work_experience: [
            {
              header: 'Nimbus Labs — Engineer',
              bullets: ['Built distributed APIs'],
            },
          ],
          internships: [],
          projects: [],
          education: 'B.S. CS',
          certifications: null,
        },
        created_at: '2026-12-03T09:00:00Z',
        updated_at: '2026-12-03T09:00:00Z',
      },
    })

    const updateSpy = vi.spyOn(api, 'updateResumeVersion').mockResolvedValueOnce({
      success: true,
      message: 'Updated',
      data: {
        id: versionId,
        resume_document_id: VALID_RESUME_ID,
        version_number: 2,
        job_title: 'Platform Engineer',
        company_name: 'Nimbus Labs',
        job_description_snapshot: 'Python FastAPI',
        ats_score: 90.0,
        review_status: 'pending_user_review',
        draft: {
          summary: 'Updated v2 summary in place.',
          technical_skills: ['Python', 'FastAPI'],
          soft_skills: [],
          work_experience: [
            {
              header: 'Nimbus Labs — Engineer',
              bullets: ['Built distributed APIs'],
            },
          ],
          internships: [],
          projects: [],
          education: 'B.S. CS',
          certifications: null,
        },
        created_at: '2026-12-03T09:00:00Z',
        updated_at: '2026-12-03T10:05:00Z',
      },
    })

    render(
      <MemoryRouter
        initialEntries={[`/resumes/${VALID_RESUME_ID}/preview?versionId=${versionId}`]}
      >
        <Routes>
          <Route
            path="/resumes/:resumeId/preview"
            element={<TailoredResumePreviewPage />}
          />
          <Route path="/analyze" element={<div>Analyze Page Route</div>} />
        </Routes>
      </MemoryRouter>,
    )

    expect(
      await screen.findByText(/Version v2 · Platform Engineer · Nimbus Labs/i),
    ).toBeInTheDocument()
    expect(
      within(
        screen.getByRole('region', { name: 'Professional Summary' }),
      ).getByText('Restored v2 summary.'),
    ).toBeInTheDocument()

    // Edit summary -> unsaved warning check on Back to Analyze
    fireEvent.click(screen.getByRole('button', { name: 'Edit Professional Summary' }))
    fireEvent.change(screen.getByLabelText('Edit Professional Summary'), {
      target: { value: 'Updated v2 summary in place.' },
    })
    fireEvent.click(
      screen.getByRole('button', { name: 'Done editing Professional Summary' }),
    )

    fireEvent.click(screen.getByRole('button', { name: 'Back to Analyze' }))
    expect(screen.getByText('Leave with unsaved edits?')).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: 'Stay on Preview' }))

    // Explicit update calls PUT preserving version 2
    fireEvent.click(screen.getByRole('button', { name: 'Update Version v2' }))
    await waitFor(() => {
      expect(updateSpy).toHaveBeenCalledWith(
        VALID_RESUME_ID,
        versionId,
        expect.objectContaining({
          draft: expect.objectContaining({
            summary: 'Updated v2 summary in place.',
          }),
        }),
      )
    })
    expect(
      await screen.findByText('Updated Version v2 successfully.'),
    ).toBeInTheDocument()
    expect(
      screen.getByText(/Loaded from a persisted resume version/i),
    ).toBeInTheDocument()
    expect(screen.queryByText('Generation Method')).not.toBeInTheDocument()
  })

  it.each([
    {
      label: 'Deterministic',
      mode: 'deterministic' as const,
      summary: 'deterministic' as const,
      experience: 'deterministic' as const,
      disclaimer:
        'This tailored draft was generated deterministically from verified resume evidence.',
    },
    {
      label: 'AI-Assisted + Deterministic',
      mode: 'ai_assisted' as const,
      summary: 'ai_assisted' as const,
      experience: 'ai_assisted' as const,
      disclaimer:
        'This tailored draft used AI-assisted generation for the Professional Summary and Experience bullets, combined with deterministic processing for skills, projects, education, and certifications.',
    },
    {
      label: 'Mixed: AI + Deterministic',
      mode: 'mixed' as const,
      summary: 'ai_assisted' as const,
      experience: 'deterministic_fallback' as const,
      disclaimer:
        'This tailored draft used mixed generation: the Professional Summary was generated with AI assistance, while Experience bullets used deterministic fallback.',
    },
  ])(
    'displays accurate footer status badge and disclaimer for $mode generation',
    async ({ label, mode, summary, experience, disclaimer }) => {
      const sample = createSampleTailoringData({
        generation_metadata: {
          mode,
          summary,
          experience_bullets: experience,
          deterministic_sections: [
            'skills',
            'projects',
            'education',
            'certifications',
          ],
        },
        disclaimer,
      })

      vi.spyOn(api, 'tailorResumeById').mockResolvedValue({
        success: true,
        message: 'ok',
        data: sample,
      })

      renderPreviewRoute(VALID_RESUME_ID, {
        jobDescriptionText: 'Python FastAPI',
      })

      expect(await screen.findByText(disclaimer)).toBeInTheDocument()
      expect(screen.getByText('Generation Method')).toBeInTheDocument()
      expect(screen.getByText(label)).toBeInTheDocument()
    },
  )
})
