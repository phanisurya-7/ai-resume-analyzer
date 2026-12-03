import type {
  PreservedStatus,
  RequirementLevel,
  ResumeVersionDetailData,
  ReviewStatus,
  TailoredResumeData,
  TailoredResumePdfExportPayload,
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

function normalizeExperienceHeader(header: string): string {
  const trimmed = header.trim()
  if (!trimmed.includes('|')) return trimmed
  const uniqueParts: string[] = []
  const seen = new Set<string>()
  for (const rawPart of trimmed.split('|')) {
    const part = rawPart.trim()
    if (!part) continue
    const key = part.toLowerCase()
    if (!seen.has(key)) {
      seen.add(key)
      uniqueParts.push(part)
    }
  }
  return uniqueParts.join(' | ')
}

export function buildPdfExportPayload(
  draft: EditableTailoredResume,
): TailoredResumePdfExportPayload {
  const mapEntries = (entries: EditableExperienceEntry[]) =>
    entries
      .map((entry) => ({
        header: normalizeExperienceHeader(entry.header),
        bullets: entry.bullets.map((b) => b.text.trim()).filter(Boolean),
      }))
      .filter((entry) => Boolean(entry.header) || entry.bullets.length > 0)

  return {
    summary: draft.summary.text.trim() || null,
    technical_skills: draft.technicalSkills
      .map((skill) => skill.name.trim())
      .filter(Boolean),
    soft_skills: draft.softSkills
      .map((skill) => skill.name.trim())
      .filter(Boolean),
    work_experience: mapEntries(draft.workExperience),
    internships: mapEntries(draft.internships),
    projects: draft.projects
      .map((proj) => ({
        title: proj.title.trim(),
        description: proj.description.trim(),
        technologies: proj.technologies.map((t) => t.trim()).filter(Boolean),
      }))
      .filter(
        (proj) =>
          Boolean(proj.title) ||
          Boolean(proj.description) ||
          proj.technologies.length > 0,
      ),
    education: draft.education.content.trim() || null,
    certifications: draft.certifications.content.trim() || null,
  }
}

export function createDraftFromSavedVersion(
  resumeId: string,
  filename: string,
  version: ResumeVersionDetailData,
): EditableTailoredResume {
  const saved = version.draft

  const mapExperience = (
    entries: TailoredResumePdfExportPayload['work_experience'],
    sourceSection: 'work_experience' | 'internships',
  ): EditableExperienceEntry[] =>
    entries.map((entry, entryIdx) => ({
      id: `saved-${sourceSection}-${entryIdx}`,
      originalHeader: entry.header,
      header: entry.header,
      sourceSection,
      matchedJdSkills: [],
      requiresUserVerification: version.review_status !== 'approved_by_user',
      isUserAdded: false,
      isEdited: false,
      bullets: entry.bullets.map((bulletText, bIdx) => ({
        id: `saved-${sourceSection}-${entryIdx}-b-${bIdx}`,
        originalText: bulletText,
        text: bulletText,
        status: 'retained',
        sourceSection,
        matchedJdSkills: [],
        changeExplanation: `Loaded from saved version v${version.version_number}.`,
        requiresUserVerification: version.review_status !== 'approved_by_user',
        isUserAdded: false,
        isEdited: false,
      })),
    }))

  const hasContent = (val: string | null | undefined) => Boolean(val && val.trim())

  return {
    resumeId,
    filename,
    reviewRequired: true,
    reviewStatus: version.review_status,
    summary: {
      originalText: saved.summary ?? null,
      text: saved.summary ?? '',
      status: hasContent(saved.summary) ? 'retained' : 'insufficient_evidence',
      sourceSections: hasContent(saved.summary) ? ['saved_version'] : [],
      changeExplanation: `Loaded from saved version v${version.version_number}.`,
      requiresUserVerification: version.review_status !== 'approved_by_user',
      isEdited: false,
    },
    technicalSkills: saved.technical_skills.map((name, idx) => ({
      id: `saved-tech-${idx}-${name}`,
      name,
      category: 'technical_skills',
      isJdMatch: false,
      requirementLevel: null,
      sourceSections: ['saved_version'],
      isUserAdded: false,
      isEdited: false,
    })),
    softSkills: saved.soft_skills.map((name, idx) => ({
      id: `saved-soft-${idx}-${name}`,
      name,
      category: 'soft_skills',
      isJdMatch: false,
      requirementLevel: null,
      sourceSections: ['saved_version'],
      isUserAdded: false,
      isEdited: false,
    })),
    excludedMissingJdSkills: [],
    skillsStatus:
      saved.technical_skills.length > 0 || saved.soft_skills.length > 0
        ? 'retained'
        : 'insufficient_evidence',
    skillsSourceSections: ['saved_version'],
    skillsChangeExplanation: `Loaded from saved version v${version.version_number}.`,
    workExperience: mapExperience(saved.work_experience, 'work_experience'),
    internships: mapExperience(saved.internships, 'internships'),
    projects: saved.projects.map((proj, idx) => ({
      id: `saved-proj-${idx}`,
      originalTitle: proj.title,
      title: proj.title,
      originalText: proj.description
        ? `${proj.title}\n${proj.description}`
        : proj.title,
      description: proj.description,
      technologies: [...proj.technologies],
      matchedJdSkills: [],
      status: 'retained',
      sourceSection: 'projects',
      changeExplanation: `Loaded from saved version v${version.version_number}.`,
      requiresUserVerification: version.review_status !== 'approved_by_user',
      isUserAdded: false,
      isEdited: false,
    })),
    projectsStatus: saved.projects.length > 0 ? 'retained' : 'insufficient_evidence',
    education: {
      sectionName: 'education',
      originalContent: saved.education ?? null,
      content: saved.education ?? '',
      status: hasContent(saved.education) ? 'retained' : 'insufficient_evidence',
      sourceSection: hasContent(saved.education) ? 'education' : null,
      changeExplanation: `Loaded from saved version v${version.version_number}.`,
      requiresUserVerification: version.review_status !== 'approved_by_user',
      isEdited: false,
    },
    certifications: {
      sectionName: 'certifications',
      originalContent: saved.certifications ?? null,
      content: saved.certifications ?? '',
      status: hasContent(saved.certifications) ? 'retained' : 'insufficient_evidence',
      sourceSection: hasContent(saved.certifications) ? 'certifications' : null,
      changeExplanation: `Loaded from saved version v${version.version_number}.`,
      requiresUserVerification: version.review_status !== 'approved_by_user',
      isEdited: false,
    },
    changeExplanations: [
      `Loaded saved version v${version.version_number} from persistent storage.`,
    ],
    sourceEvidenceSections: ['saved_version'],
    disclaimer:
      'Loaded from a persisted resume version. Review all edits carefully before updating or exporting.',
  }
}

export function hasSavedDraftEdits(
  baselineVersion: ResumeVersionDetailData,
  draft: EditableTailoredResume,
): boolean {
  const current = buildPdfExportPayload(draft)
  const normalizeSaved = (payload: TailoredResumePdfExportPayload) => ({
    summary: (payload.summary ?? '').trim() || null,
    technical_skills: payload.technical_skills.map((s) => s.trim()).filter(Boolean),
    soft_skills: payload.soft_skills.map((s) => s.trim()).filter(Boolean),
    work_experience: payload.work_experience.map((e) => ({
      header: normalizeExperienceHeader(e.header),
      bullets: e.bullets.map((b) => b.trim()).filter(Boolean),
    })),
    internships: payload.internships.map((e) => ({
      header: normalizeExperienceHeader(e.header),
      bullets: e.bullets.map((b) => b.trim()).filter(Boolean),
    })),
    projects: payload.projects.map((p) => ({
      title: p.title.trim(),
      description: p.description.trim(),
      technologies: p.technologies.map((t) => t.trim()).filter(Boolean),
    })),
    education: (payload.education ?? '').trim() || null,
    certifications: (payload.certifications ?? '').trim() || null,
  })

  if (
    JSON.stringify(normalizeSaved(current)) !==
    JSON.stringify(normalizeSaved(baselineVersion.draft))
  ) {
    return true
  }

  return draft.reviewStatus !== baselineVersion.review_status
}

export type DiffStatus = 'added' | 'removed' | 'modified' | 'unchanged'

export interface TextSectionDiff {
  section: string
  status: DiffStatus
  leftText: string
  rightText: string
}

export interface SkillsSectionDiff {
  section: string
  status: DiffStatus
  added: string[]
  removed: string[]
  unchanged: string[]
}

export interface ExperienceItemDiff {
  label: string
  status: DiffStatus
  leftSummary: string
  rightSummary: string
  addedBullets: string[]
  removedBullets: string[]
}

export interface SavedVersionComparison {
  textSections: TextSectionDiff[]
  skillsSections: SkillsSectionDiff[]
  experienceDiffs: ExperienceItemDiff[]
  internshipDiffs: ExperienceItemDiff[]
  projectDiffs: ExperienceItemDiff[]
}

function comparePlainSection(
  section: string,
  leftVal: string | null | undefined,
  rightVal: string | null | undefined,
): TextSectionDiff {
  const leftText = (leftVal ?? '').trim()
  const rightText = (rightVal ?? '').trim()
  let status: DiffStatus = 'unchanged'
  if (!leftText && rightText) status = 'added'
  else if (leftText && !rightText) status = 'removed'
  else if (leftText !== rightText) status = 'modified'
  return { section, status, leftText, rightText }
}

function compareSkillList(
  section: string,
  leftList: string[],
  rightList: string[],
): SkillsSectionDiff {
  const leftMap = new Map(leftList.map((s) => [s.trim().toLowerCase(), s.trim()]))
  const rightMap = new Map(rightList.map((s) => [s.trim().toLowerCase(), s.trim()]))

  const added: string[] = []
  const removed: string[] = []
  const unchanged: string[] = []

  for (const [key, val] of rightMap.entries()) {
    if (!key) continue
    if (leftMap.has(key)) unchanged.push(val)
    else added.push(val)
  }
  for (const [key, val] of leftMap.entries()) {
    if (!key) continue
    if (!rightMap.has(key)) removed.push(val)
  }

  let status: DiffStatus = 'unchanged'
  if (leftMap.size === 0 && rightMap.size > 0) status = 'added'
  else if (leftMap.size > 0 && rightMap.size === 0) status = 'removed'
  else if (added.length > 0 || removed.length > 0) status = 'modified'

  return { section, status, added, removed, unchanged }
}

function compareStructuredEntries(
  leftEntries: { key: string; lines: string[]; display: string }[],
  rightEntries: { key: string; lines: string[]; display: string }[],
): ExperienceItemDiff[] {
  const maxLen = Math.max(leftEntries.length, rightEntries.length)
  const diffs: ExperienceItemDiff[] = []

  for (let i = 0; i < maxLen; i++) {
    const left = leftEntries[i]
    const right = rightEntries[i]
    if (!left && right) {
      diffs.push({
        label: right.key || `Entry #${i + 1}`,
        status: 'added',
        leftSummary: '',
        rightSummary: right.display,
        addedBullets: right.lines,
        removedBullets: [],
      })
    } else if (left && !right) {
      diffs.push({
        label: left.key || `Entry #${i + 1}`,
        status: 'removed',
        leftSummary: left.display,
        rightSummary: '',
        addedBullets: [],
        removedBullets: left.lines,
      })
    } else if (left && right) {
      const leftSet = new Set(left.lines)
      const rightSet = new Set(right.lines)
      const addedBullets = right.lines.filter((line) => !leftSet.has(line))
      const removedBullets = left.lines.filter((line) => !rightSet.has(line))
      const changed =
        left.display !== right.display ||
        addedBullets.length > 0 ||
        removedBullets.length > 0
      diffs.push({
        label: right.key || left.key || `Entry #${i + 1}`,
        status: changed ? 'modified' : 'unchanged',
        leftSummary: left.display,
        rightSummary: right.display,
        addedBullets,
        removedBullets,
      })
    }
  }

  return diffs
}

export function buildSavedVersionComparison(
  leftVersion: ResumeVersionDetailData,
  rightVersion: ResumeVersionDetailData,
): SavedVersionComparison {
  const left = leftVersion.draft
  const right = rightVersion.draft

  const formatExp = (entries: TailoredResumePdfExportPayload['work_experience']) =>
    entries.map((entry) => ({
      key: entry.header,
      lines: entry.bullets,
      display: [entry.header, ...entry.bullets].filter(Boolean).join('\n'),
    }))

  const formatProjects = (projects: TailoredResumePdfExportPayload['projects']) =>
    projects.map((proj) => ({
      key: proj.title,
      lines: [
        ...(proj.description ? proj.description.split('\n').filter(Boolean) : []),
        ...(proj.technologies.length > 0
          ? [`Technologies: ${proj.technologies.join(', ')}`]
          : []),
      ],
      display: [
        proj.title,
        proj.description,
        proj.technologies.length > 0 ? `Technologies: ${proj.technologies.join(', ')}` : '',
      ]
        .filter(Boolean)
        .join('\n'),
    }))

  return {
    textSections: [
      comparePlainSection('Professional Summary', left.summary, right.summary),
      comparePlainSection('Education', left.education, right.education),
      comparePlainSection('Certifications', left.certifications, right.certifications),
    ],
    skillsSections: [
      compareSkillList('Technical Skills', left.technical_skills, right.technical_skills),
      compareSkillList('Soft Skills', left.soft_skills, right.soft_skills),
    ],
    experienceDiffs: compareStructuredEntries(
      formatExp(left.work_experience),
      formatExp(right.work_experience),
    ),
    internshipDiffs: compareStructuredEntries(
      formatExp(left.internships),
      formatExp(right.internships),
    ),
    projectDiffs: compareStructuredEntries(
      formatProjects(left.projects),
      formatProjects(right.projects),
    ),
  }
}
