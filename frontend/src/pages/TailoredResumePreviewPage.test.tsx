import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import * as api from '../services/api'
import type { TailoredResumeData } from '../types/tailoring'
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
    expect(screen.getByRole('button', { name: 'Back to Analyze' })).toBeVisible()
  })
})
