import type {
  PreservedStatus,
  RequirementLevel,
  ReviewStatus,
  TailoredResumeData,
  TailoringStatus,
} from '../types/tailoring'

export interface EditableSkillItem {
  id: string
  name: string
  category: string
  isJdMatch: boolean
  requirementLevel: RequirementLevel | null
  sourceSections: string[]
  isUserAdded: boolean
  isEdited: boolean
}

export interface EditableBullet {
  id: string
  originalText: string
  text: string
  status: 'rewritten' | 'retained'
  sourceSection: string
  matchedJdSkills: string[]
  changeExplanation: string
  requiresUserVerification: boolean
  isUserAdded: boolean
  isEdited: boolean
}

export interface EditableExperienceEntry {
  id: string
  originalHeader: string | null
  header: string
  sourceSection: 'work_experience' | 'internships'
  matchedJdSkills: string[]
  bullets: EditableBullet[]
  requiresUserVerification: boolean
  isUserAdded: boolean
  isEdited: boolean
}

export interface EditableProjectItem {
  id: string
  originalTitle: string
  title: string
  originalText: string
  description: string
  technologies: string[]
  matchedJdSkills: string[]
  status: 'rewritten' | 'retained'
  sourceSection: string
  changeExplanation: string
  requiresUserVerification: boolean
  isUserAdded: boolean
  isEdited: boolean
}

export interface EditablePreservedSection {
  sectionName: string
  originalContent: string | null
  content: string
  status: PreservedStatus
  sourceSection: string | null
  changeExplanation: string
  requiresUserVerification: boolean
  isEdited: boolean
}

export interface EditableTailoredResume {
  resumeId: string
  filename: string
  reviewRequired: boolean
  reviewStatus: ReviewStatus
  summary: {
    originalText: string | null
    text: string
    status: TailoringStatus
    sourceSections: string[]
    changeExplanation: string
    requiresUserVerification: boolean
    isEdited: boolean
  }
  technicalSkills: EditableSkillItem[]
  softSkills: EditableSkillItem[]
  excludedMissingJdSkills: string[]
  skillsStatus: TailoringStatus
  skillsSourceSections: string[]
  skillsChangeExplanation: string
  workExperience: EditableExperienceEntry[]
  internships: EditableExperienceEntry[]
  projects: EditableProjectItem[]
  projectsStatus: TailoringStatus
  education: EditablePreservedSection
  certifications: EditablePreservedSection
  changeExplanations: string[]
  sourceEvidenceSections: string[]
  disclaimer: string
}

export function createEditableDraft(
  data: TailoredResumeData,
): EditableTailoredResume {
  const technicalSkills: EditableSkillItem[] =
    data.skills.prioritized_technical_skills.map((skill, idx) => ({
      id: `tech-${idx}-${skill.name}`,
      name: skill.name,
      category: skill.category,
      isJdMatch: skill.is_jd_match,
      requirementLevel: skill.requirement_level,
      sourceSections: [...skill.source_sections],
      isUserAdded: false,
      isEdited: false,
    }))

  const softSkills: EditableSkillItem[] =
    data.skills.prioritized_soft_skills.map((skill, idx) => ({
      id: `soft-${idx}-${skill.name}`,
      name: skill.name,
      category: skill.category,
      isJdMatch: skill.is_jd_match,
      requirementLevel: skill.requirement_level,
      sourceSections: [...skill.source_sections],
      isUserAdded: false,
      isEdited: false,
    }))

  const mapExperience = (
    entries: TailoredResumeData['experience_entries'],
    targetSection: 'work_experience' | 'internships',
  ): EditableExperienceEntry[] =>
    entries
      .filter((entry) => entry.source_section === targetSection)
      .map((entry, entryIdx) => ({
        id: `${targetSection}-${entryIdx}`,
        originalHeader: entry.header,
        header: entry.header ?? '',
        sourceSection: targetSection,
        matchedJdSkills: [...entry.matched_jd_skills],
        requiresUserVerification: entry.requires_user_review,
        isUserAdded: false,
        isEdited: false,
        bullets: entry.bullets.map((bullet, bulletIdx) => ({
          id: `${targetSection}-${entryIdx}-b-${bulletIdx}`,
          originalText: bullet.original_text,
          text: bullet.tailored_text,
          status: bullet.status,
          sourceSection: bullet.source_section,
          matchedJdSkills: [...bullet.matched_jd_skills],
          changeExplanation: bullet.change_explanation,
          requiresUserVerification: bullet.requires_user_review,
          isUserAdded: false,
          isEdited: false,
        })),
      }))

  const projects: EditableProjectItem[] = data.projects.map((proj, idx) => {
    const lines = proj.tailored_text.split('\n')
    const hasTitleLine =
      lines.length > 0 && lines[0].trim() === proj.project_title.trim()
    const bodyText = (hasTitleLine ? lines.slice(1) : lines).join('\n').trim()

    return {
      id: `proj-${idx}`,
      originalTitle: proj.project_title,
      title: proj.project_title,
      originalText: proj.original_text,
      description: bodyText,
      technologies: [...proj.technologies_mentioned],
      matchedJdSkills: [...proj.matched_jd_skills],
      status: proj.status,
      sourceSection: proj.source_section,
      changeExplanation: proj.change_explanation,
      requiresUserVerification: proj.requires_user_review,
      isUserAdded: false,
      isEdited: false,
    }
  })

  return {
    resumeId: data.resume_id,
    filename: data.filename,
    reviewRequired: data.review_required,
    reviewStatus: 'pending_user_review',
    summary: {
      originalText: data.summary.original_text,
      text: data.summary.tailored_text ?? '',
      status: data.summary.status,
      sourceSections: [...data.summary.source_sections],
      changeExplanation: data.summary.change_explanation,
      requiresUserVerification: data.summary.requires_user_review,
      isEdited: false,
    },
    technicalSkills,
    softSkills,
    excludedMissingJdSkills: [...data.skills.excluded_missing_jd_skills],
    skillsStatus: data.skills.status,
    skillsSourceSections: [...data.skills.source_sections],
    skillsChangeExplanation: data.skills.change_explanation,
    workExperience: mapExperience(data.experience_entries, 'work_experience'),
    internships: mapExperience(data.experience_entries, 'internships'),
    projects,
    projectsStatus: data.projects_status,
    education: {
      sectionName: data.education.section_name,
      originalContent: data.education.original_content,
      content: data.education.tailored_content ?? '',
      status: data.education.status,
      sourceSection: data.education.source_section,
      changeExplanation: data.education.change_explanation,
      requiresUserVerification: data.education.requires_user_review,
      isEdited: false,
    },
    certifications: {
      sectionName: data.certifications.section_name,
      originalContent: data.certifications.original_content,
      content: data.certifications.tailored_content ?? '',
      status: data.certifications.status,
      sourceSection: data.certifications.source_section,
      changeExplanation: data.certifications.change_explanation,
      requiresUserVerification: data.certifications.requires_user_review,
      isEdited: false,
    },
    changeExplanations: [...data.change_explanations],
    sourceEvidenceSections: [...data.source_evidence_sections],
    disclaimer: data.disclaimer,
  }
}

export function hasDraftEdits(
  original: TailoredResumeData,
  draft: EditableTailoredResume,
): boolean {
  const baseline = createEditableDraft(original)

  if (draft.summary.text !== baseline.summary.text) return true
  if (draft.education.content !== baseline.education.content) return true
  if (draft.certifications.content !== baseline.certifications.content) {
    return true
  }

  if (
    JSON.stringify(draft.technicalSkills.map((s) => s.name)) !==
    JSON.stringify(baseline.technicalSkills.map((s) => s.name))
  ) {
    return true
  }
  if (
    JSON.stringify(draft.softSkills.map((s) => s.name)) !==
    JSON.stringify(baseline.softSkills.map((s) => s.name))
  ) {
    return true
  }

  const serializeExp = (entries: EditableExperienceEntry[]) =>
    entries.map((e) => ({
      header: e.header,
      bullets: e.bullets.map((b) => b.text),
    }))
  if (
    JSON.stringify(serializeExp(draft.workExperience)) !==
    JSON.stringify(serializeExp(baseline.workExperience))
  ) {
    return true
  }
  if (
    JSON.stringify(serializeExp(draft.internships)) !==
    JSON.stringify(serializeExp(baseline.internships))
  ) {
    return true
  }

  const serializeProjects = (items: EditableProjectItem[]) =>
    items.map((p) => ({
      title: p.title,
      description: p.description,
      technologies: p.technologies,
    }))
  if (
    JSON.stringify(serializeProjects(draft.projects)) !==
    JSON.stringify(serializeProjects(baseline.projects))
  ) {
    return true
  }

  return false
}
