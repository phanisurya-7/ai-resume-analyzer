import { describe, expect, it } from 'vitest'
import type {
  ResumeVersionDetailData,
  TailoredResumeData,
} from '../types/tailoring'
import {
  buildPdfExportPayload,
  buildSavedVersionComparison,
  createDraftFromSavedVersion,
  createEditableDraft,
  hasDraftEdits,
  hasRenderableExportContent,
  hasSavedDraftEdits,
} from './tailoringPreviewState'

function makeTailoredData(
  overrides?: Partial<TailoredResumeData>,
): TailoredResumeData {
  return {
    resume_id: '11111111-1111-4111-8111-111111111111',
    filename: 'alex.pdf',
    review_required: true,
    review_status: 'pending_user_review',
    summary: {
      original_text: 'Original summary.',
      tailored_text: 'Tailored backend summary.',
      status: 'rewritten',
      source_sections: ['professional_summary'],
      change_explanation: 'Tailored summary.',
      requires_user_review: true,
    },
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
      prioritized_soft_skills: [
        {
          name: 'Communication',
          category: 'soft_skills',
          is_jd_match: true,
          requirement_level: 'required',
          source_sections: ['soft_skills'],
        },
      ],
      excluded_missing_jd_skills: ['Kubernetes'],
      status: 'rewritten',
      source_sections: ['technical_skills'],
      change_explanation: 'Prioritized skills.',
      requires_user_review: true,
    },
    experience_status: 'rewritten',
    experience_entries: [
      {
        header: 'Acme Corp — Backend Engineer | Acme Corp — Backend Engineer',
        source_section: 'work_experience',
        matched_jd_skills: ['Python'],
        requires_user_review: true,
        bullets: [
          {
            original_text: 'Responsible for building APIs',
            tailored_text: 'Built APIs',
            status: 'rewritten',
            source_section: 'work_experience',
            matched_jd_skills: ['Python'],
            change_explanation: 'Active verb.',
            requires_user_review: true,
          },
        ],
      },
      {
        header: 'Startup Intern',
        source_section: 'internships',
        matched_jd_skills: [],
        requires_user_review: true,
        bullets: [
          {
            original_text: 'Wrote tests',
            tailored_text: 'Wrote tests',
            status: 'retained',
            source_section: 'internships',
            matched_jd_skills: [],
            change_explanation: 'Retained.',
            requires_user_review: true,
          },
        ],
      },
    ],
    projects_status: 'retained',
    projects: [
      {
        project_title: 'Gateway',
        original_text: 'Gateway\nFastAPI proxy.',
        tailored_text: 'Gateway\nFastAPI proxy.',
        technologies_mentioned: ['FastAPI'],
        matched_jd_skills: [],
        status: 'retained',
        source_section: 'projects',
        change_explanation: 'Retained.',
        requires_user_review: true,
      },
    ],
    education: {
      section_name: 'education',
      original_content: 'B.S. Computer Science',
      tailored_content: 'B.S. Computer Science',
      status: 'retained',
      source_section: 'education',
      change_explanation: 'Preserved.',
      requires_user_review: true,
    },
    certifications: {
      section_name: 'certifications',
      original_content: null,
      tailored_content: null,
      status: 'insufficient_evidence',
      source_section: null,
      change_explanation: 'None found.',
      requires_user_review: true,
    },
    change_explanations: ['Summary rewritten'],
    source_evidence_sections: ['professional_summary'],
    disclaimer: 'Review required.',
    ...overrides,
  }
}

function makeSavedVersion(
  overrides?: Partial<ResumeVersionDetailData>,
): ResumeVersionDetailData {
  return {
    id: 'aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa',
    resume_document_id: '11111111-1111-4111-8111-111111111111',
    version_number: 1,
    job_title: 'Backend Engineer',
    company_name: 'Acme Corp',
    job_description_snapshot: 'Python FastAPI',
    ats_score: 85.0,
    review_status: 'approved_by_user',
    draft: {
      summary: 'Saved backend summary.',
      technical_skills: ['Python', 'FastAPI'],
      soft_skills: ['Communication'],
      work_experience: [
        { header: 'Acme Corp — Engineer', bullets: ['Built REST APIs'] },
      ],
      internships: [],
      projects: [
        {
          title: 'Gateway',
          description: 'API proxy',
          technologies: ['Python', 'FastAPI'],
        },
      ],
      education: 'B.S. Computer Science',
      certifications: 'AWS Developer',
    },
    created_at: '2026-12-03T10:00:00Z',
    updated_at: '2026-12-03T10:00:00Z',
    ...overrides,
  }
}

describe('tailoringPreviewState utilities', () => {
  it('creates initial editable draft, tracks edits across sections, and resets cleanly', () => {
    const original = makeTailoredData()
    const draft = createEditableDraft(original)

    expect(draft.reviewStatus).toBe('pending_user_review')
    expect(draft.summary.text).toBe('Tailored backend summary.')
    expect(draft.technicalSkills.map((s) => s.name)).toEqual(['Python'])
    expect(draft.softSkills.map((s) => s.name)).toEqual(['Communication'])
    expect(draft.excludedMissingJdSkills).toEqual(['Kubernetes'])
    expect(draft.workExperience).toHaveLength(1)
    expect(draft.internships).toHaveLength(1)
    expect(draft.projects[0].title).toBe('Gateway')
    expect(draft.projects[0].description).toBe('FastAPI proxy.')
    expect(draft.certifications.content).toBe('')
    expect(hasDraftEdits(original, draft)).toBe(false)

    // Modify summary, skills, bullets, projects, education
    const edited = {
      ...draft,
      summary: { ...draft.summary, text: 'Edited summary', isEdited: true },
      technicalSkills: [
        ...draft.technicalSkills,
        {
          id: 'added-1',
          name: 'PostgreSQL',
          category: 'user_added',
          isJdMatch: false,
          requirementLevel: null,
          sourceSections: ['user_input'],
          isUserAdded: true,
          isEdited: true,
        },
      ],
      workExperience: [
        {
          ...draft.workExperience[0],
          bullets: [
            ...draft.workExperience[0].bullets,
            {
              id: 'b-added',
              originalText: '',
              text: '  Added bullet item  ',
              status: 'retained' as const,
              sourceSection: 'work_experience',
              matchedJdSkills: [],
              changeExplanation: 'Added',
              requiresUserVerification: true,
              isUserAdded: true,
              isEdited: true,
            },
          ],
        },
      ],
    }

    expect(hasDraftEdits(original, edited)).toBe(true)

    const payload = buildPdfExportPayload(edited)
    expect(payload.summary).toBe('Edited summary')
    expect(payload.technical_skills).toEqual(['Python', 'PostgreSQL'])
    expect(payload.technical_skills).not.toContain('Kubernetes')
    expect(payload.work_experience[0].header).toBe('Acme Corp — Backend Engineer')
    expect(payload.work_experience[0].bullets).toEqual([
      'Built APIs',
      'Added bullet item',
    ])

    // Resetting restores original equality
    const reset = createEditableDraft(original)
    expect(hasDraftEdits(original, reset)).toBe(false)
  })

  it('handles missing or null tailored sections without throwing', () => {
    const emptyTailoring = makeTailoredData({
      summary: {
        original_text: null,
        tailored_text: null,
        status: 'insufficient_evidence',
        source_sections: [],
        change_explanation: 'Insufficient evidence',
        requires_user_review: true,
      },
      skills: {
        prioritized_technical_skills: [],
        prioritized_soft_skills: [],
        excluded_missing_jd_skills: [],
        status: 'insufficient_evidence',
        source_sections: [],
        change_explanation: 'None',
        requires_user_review: true,
      },
      experience_entries: [],
      projects: [],
      education: {
        section_name: 'education',
        original_content: null,
        tailored_content: null,
        status: 'insufficient_evidence',
        source_section: null,
        change_explanation: 'None',
        requires_user_review: true,
      },
    })

    const draft = createEditableDraft(emptyTailoring)
    expect(draft.summary.text).toBe('')
    expect(draft.technicalSkills).toEqual([])
    expect(draft.workExperience).toEqual([])
    expect(draft.projects).toEqual([])
    expect(buildPdfExportPayload(draft)).toEqual({
      summary: null,
      technical_skills: [],
      soft_skills: [],
      work_experience: [],
      internships: [],
      projects: [],
      education: null,
      certifications: null,
    })
  })

  it('restores saved versions, detects edits against saved baselines, and handles empty stored drafts safely', () => {
    const saved = makeSavedVersion()
    const restored = createDraftFromSavedVersion(
      saved.resume_document_id,
      'tailored_resume_v1.pdf',
      saved,
    )

    expect(restored.reviewStatus).toBe('approved_by_user')
    expect(restored.summary.text).toBe('Saved backend summary.')
    expect(restored.technicalSkills.map((s) => s.name)).toEqual([
      'Python',
      'FastAPI',
    ])
    expect(restored.workExperience[0].bullets[0].text).toBe('Built REST APIs')
    expect(hasSavedDraftEdits(saved, restored)).toBe(false)

    // Changing review status or removing a skill marks draft dirty
    expect(
      hasSavedDraftEdits(saved, {
        ...restored,
        reviewStatus: 'pending_user_review',
      }),
    ).toBe(true)

    const removedSkill = {
      ...restored,
      technicalSkills: restored.technicalSkills.filter((s) => s.name !== 'FastAPI'),
    }
    expect(hasSavedDraftEdits(saved, removedSkill)).toBe(true)

    // Null/empty saved fields restore safely
    const sparseSaved = makeSavedVersion({
      review_status: 'pending_user_review',
      draft: {
        summary: null,
        technical_skills: [],
        soft_skills: [],
        work_experience: [],
        internships: [],
        projects: [],
        education: null,
        certifications: null,
      },
    })
    const sparseRestored = createDraftFromSavedVersion(
      sparseSaved.resume_document_id,
      'v1.pdf',
      sparseSaved,
    )
    expect(sparseRestored.summary.text).toBe('')
    expect(sparseRestored.education.content).toBe('')
    expect(hasSavedDraftEdits(sparseSaved, sparseRestored)).toBe(false)
  })

  it('computes deterministic diffs for added, removed, and modified content across versions', () => {
    const left = makeSavedVersion({ version_number: 1 })
    const right = makeSavedVersion({
      id: 'bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb',
      version_number: 2,
      draft: {
        summary: 'Modified platform summary.',
        technical_skills: ['Python', 'PostgreSQL'], // FastAPI removed, PostgreSQL added
        soft_skills: ['Communication', 'Leadership'], // Leadership added
        work_experience: [
          {
            header: 'Acme Corp — Engineer',
            bullets: ['Built REST APIs', 'Led database migrations'],
          },
        ],
        internships: [],
        projects: [
          {
            title: 'Gateway',
            description: 'API proxy',
            technologies: ['Python', 'FastAPI'],
          },
        ],
        education: 'B.S. Computer Science',
        certifications: null, // removed
      },
    })

    const diff = buildSavedVersionComparison(left, right)

    const summaryDiff = diff.textSections.find(
      (s) => s.section === 'Professional Summary',
    )
    expect(summaryDiff?.status).toBe('modified')

    const eduDiff = diff.textSections.find((s) => s.section === 'Education')
    expect(eduDiff?.status).toBe('unchanged')

    const certDiff = diff.textSections.find((s) => s.section === 'Certifications')
    expect(certDiff?.status).toBe('removed')

    const techDiff = diff.skillsSections.find(
      (s) => s.section === 'Technical Skills',
    )
    expect(techDiff?.added).toEqual(['PostgreSQL'])
    expect(techDiff?.removed).toEqual(['FastAPI'])
    expect(techDiff?.unchanged).toEqual(['Python'])

    const softDiff = diff.skillsSections.find((s) => s.section === 'Soft Skills')
    expect(softDiff?.added).toEqual(['Leadership'])

    expect(diff.experienceDiffs[0].status).toBe('modified')
    expect(diff.experienceDiffs[0].addedBullets).toEqual([
      'Led database migrations',
    ])
    expect(diff.projectDiffs[0].status).toBe('unchanged')
  })
})

describe('hasRenderableExportContent', () => {
  it('returns false when every export section is empty and true if any section is populated', () => {
    const emptyPayload = {
      summary: null,
      technical_skills: [],
      soft_skills: [],
      work_experience: [],
      internships: [],
      projects: [],
      education: null,
      certifications: null,
    }

    expect(hasRenderableExportContent(emptyPayload)).toBe(false)
    expect(
      hasRenderableExportContent({
        ...emptyPayload,
        summary: 'Backend engineer',
      }),
    ).toBe(true)
    expect(
      hasRenderableExportContent({
        ...emptyPayload,
        technical_skills: ['Python'],
      }),
    ).toBe(true)
  })
})

describe('generationMetadata mapping and saved-version compatibility', () => {
  it('maps generation_metadata when present and stays compatible with legacy and saved payloads', () => {
    const withMeta = createEditableDraft(
      makeTailoredData({
        generation_metadata: {
          mode: 'mixed',
          summary: 'ai_assisted',
          experience_bullets: 'deterministic_fallback',
          deterministic_sections: ['skills', 'projects', 'education', 'certifications'],
        },
        disclaimer: 'Mixed generation disclaimer.',
      }),
    )
    expect(withMeta.generationMetadata).toEqual({
      mode: 'mixed',
      summary: 'ai_assisted',
      experience_bullets: 'deterministic_fallback',
      deterministic_sections: ['skills', 'projects', 'education', 'certifications'],
    })

    const legacyWithoutMeta = createEditableDraft(makeTailoredData())
    expect(legacyWithoutMeta.generationMetadata).toBeUndefined()
    expect(legacyWithoutMeta.disclaimer).toBe('Review required.')

    const savedRecord = makeSavedVersion()
    const saved = createDraftFromSavedVersion(
      savedRecord.resume_document_id,
      'alex.pdf',
      savedRecord,
    )
    expect(saved.generationMetadata).toBeUndefined()
    expect(saved.disclaimer).toContain('Loaded from a persisted resume version')
  })
})
