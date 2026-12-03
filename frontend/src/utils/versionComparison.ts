import type {
  ResumeVersionDetailData,
  TailoredResumePdfExportPayload,
} from '../types/tailoring'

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
