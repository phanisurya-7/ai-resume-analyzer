import { useState, type Dispatch, type SetStateAction } from 'react'
import {
  Check,
  Pencil,
  Plus,
  ShieldAlert,
  Trash2,
} from 'lucide-react'
import type {
  EditableExperienceEntry,
  EditableSkillItem,
  EditableTailoredResume,
} from '../../utils/tailoringPreviewState'
import { Badge } from '../ui/Badge'
import { Button } from '../ui/Button'
import { Card } from '../ui/Card'
import { Input, Textarea } from '../ui/FormControls'

export interface ResumeDocumentPreviewProps {
  draft: EditableTailoredResume
  setDraft: Dispatch<SetStateAction<EditableTailoredResume | null>>
  jobTitle?: string
  companyName?: string
}

type SectionKey =
  | 'summary'
  | 'technicalSkills'
  | 'softSkills'
  | 'workExperience'
  | 'internships'
  | 'projects'
  | 'education'
  | 'certifications'

export function ResumeDocumentPreview({
  draft,
  setDraft,
  jobTitle,
  companyName,
}: ResumeDocumentPreviewProps) {
  const [editingSections, setEditingSections] = useState<
    Partial<Record<SectionKey, boolean>>
  >({})
  const [newTechSkill, setNewTechSkill] = useState('')
  const [newSoftSkill, setNewSoftSkill] = useState('')
  const [newProjectTechMap, setNewProjectTechMap] = useState<
    Record<string, string>
  >({})

  const toggleSectionEdit = (key: SectionKey) => {
    setEditingSections((prev) => ({ ...prev, [key]: !prev[key] }))
  }

  const allEditableKeys: SectionKey[] = [
    'summary',
    'technicalSkills',
    'softSkills',
    'workExperience',
    'internships',
    'projects',
    'education',
    'certifications',
  ]
  const anyEditing = allEditableKeys.some((key) => Boolean(editingSections[key]))

  const toggleEditAll = () => {
    const nextState = !anyEditing
    const mapped: Partial<Record<SectionKey, boolean>> = {}
    for (const key of allEditableKeys) {
      mapped[key] = nextState
    }
    setEditingSections(mapped)
  }

  const updateSummary = (text: string) => {
    setDraft((prev) =>
      prev
        ? {
            ...prev,
            summary: {
              ...prev.summary,
              text,
              isEdited: true,
            },
          }
        : prev,
    )
  }

  const handleAddSkill = (type: 'technical' | 'soft') => {
    const rawValue = (type === 'technical' ? newTechSkill : newSoftSkill).trim()
    if (!rawValue) return

    setDraft((prev) => {
      if (!prev) return prev
      const targetKey = type === 'technical' ? 'technicalSkills' : 'softSkills'
      const existing = prev[targetKey]
      if (
        existing.some(
          (item) => item.name.toLowerCase() === rawValue.toLowerCase(),
        )
      ) {
        return prev
      }
      const nextSkill: EditableSkillItem = {
        id: `user-${type}-${Date.now()}`,
        name: rawValue,
        category: type === 'technical' ? 'user_added' : 'soft_skills',
        isJdMatch: false,
        requirementLevel: null,
        sourceSections: ['user_input'],
        isUserAdded: true,
        isEdited: true,
      }
      return {
        ...prev,
        [targetKey]: [...existing, nextSkill],
      }
    })

    if (type === 'technical') {
      setNewTechSkill('')
    } else {
      setNewSoftSkill('')
    }
  }

  const handleEditSkillName = (
    type: 'technical' | 'soft',
    skillId: string,
    name: string,
  ) => {
    const targetKey = type === 'technical' ? 'technicalSkills' : 'softSkills'
    setDraft((prev) => {
      if (!prev) return prev
      return {
        ...prev,
        [targetKey]: prev[targetKey].map((item) =>
          item.id === skillId ? { ...item, name, isEdited: true } : item,
        ),
      }
    })
  }

  const handleRemoveSkill = (type: 'technical' | 'soft', skillId: string) => {
    const targetKey = type === 'technical' ? 'technicalSkills' : 'softSkills'
    setDraft((prev) => {
      if (!prev) return prev
      return {
        ...prev,
        [targetKey]: prev[targetKey].filter((item) => item.id !== skillId),
      }
    })
  }

  const updateExperienceEntryHeader = (
    sectionKey: 'workExperience' | 'internships',
    entryId: string,
    header: string,
  ) => {
    setDraft((prev) => {
      if (!prev) return prev
      return {
        ...prev,
        [sectionKey]: prev[sectionKey].map((entry) =>
          entry.id === entryId ? { ...entry, header, isEdited: true } : entry,
        ),
      }
    })
  }

  const handleAddExperienceEntry = (
    sectionKey: 'workExperience' | 'internships',
  ) => {
    const sourceSection =
      sectionKey === 'internships' ? 'internships' : 'work_experience'
    setDraft((prev) => {
      if (!prev) return prev
      const newEntry: EditableExperienceEntry = {
        id: `user-${sectionKey}-${Date.now()}`,
        originalHeader: null,
        header: '',
        sourceSection,
        matchedJdSkills: [],
        requiresUserVerification: true,
        isUserAdded: true,
        isEdited: true,
        bullets: [
          {
            id: `user-${sectionKey}-b-${Date.now()}`,
            originalText: '',
            text: '',
            status: 'retained',
            sourceSection,
            matchedJdSkills: [],
            changeExplanation: 'Added by user in preview.',
            requiresUserVerification: true,
            isUserAdded: true,
            isEdited: true,
          },
        ],
      }
      return {
        ...prev,
        [sectionKey]: [...prev[sectionKey], newEntry],
      }
    })
  }

  const handleRemoveExperienceEntry = (
    sectionKey: 'workExperience' | 'internships',
    entryId: string,
  ) => {
    setDraft((prev) => {
      if (!prev) return prev
      return {
        ...prev,
        [sectionKey]: prev[sectionKey].filter((entry) => entry.id !== entryId),
      }
    })
  }

  const updateExperienceBullet = (
    sectionKey: 'workExperience' | 'internships',
    entryId: string,
    bulletId: string,
    text: string,
  ) => {
    setDraft((prev) => {
      if (!prev) return prev
      return {
        ...prev,
        [sectionKey]: prev[sectionKey].map((entry) =>
          entry.id === entryId
            ? {
                ...entry,
                bullets: entry.bullets.map((b) =>
                  b.id === bulletId ? { ...b, text, isEdited: true } : b,
                ),
              }
            : entry,
        ),
      }
    })
  }

  const addExperienceBullet = (
    sectionKey: 'workExperience' | 'internships',
    entryId: string,
  ) => {
    const sourceSection =
      sectionKey === 'internships' ? 'internships' : 'work_experience'
    setDraft((prev) => {
      if (!prev) return prev
      return {
        ...prev,
        [sectionKey]: prev[sectionKey].map((entry) =>
          entry.id === entryId
            ? {
                ...entry,
                bullets: [
                  ...entry.bullets,
                  {
                    id: `user-b-${Date.now()}`,
                    originalText: '',
                    text: '',
                    status: 'retained',
                    sourceSection,
                    matchedJdSkills: [],
                    changeExplanation: 'Added by user in preview.',
                    requiresUserVerification: true,
                    isUserAdded: true,
                    isEdited: true,
                  },
                ],
              }
            : entry,
        ),
      }
    })
  }

  const removeExperienceBullet = (
    sectionKey: 'workExperience' | 'internships',
    entryId: string,
    bulletId: string,
  ) => {
    setDraft((prev) => {
      if (!prev) return prev
      return {
        ...prev,
        [sectionKey]: prev[sectionKey].map((entry) =>
          entry.id === entryId
            ? {
                ...entry,
                bullets: entry.bullets.filter((b) => b.id !== bulletId),
              }
            : entry,
        ),
      }
    })
  }

  const handleUpdateProject = (
    projectId: string,
    field: 'title' | 'description',
    value: string,
  ) => {
    setDraft((prev) => {
      if (!prev) return prev
      return {
        ...prev,
        projects: prev.projects.map((p) =>
          p.id === projectId ? { ...p, [field]: value, isEdited: true } : p,
        ),
      }
    })
  }

  const handleAddProject = () => {
    setDraft((prev) => {
      if (!prev) return prev
      return {
        ...prev,
        projects: [
          ...prev.projects,
          {
            id: `user-proj-${Date.now()}`,
            originalTitle: '',
            title: '',
            originalText: '',
            description: '',
            technologies: [],
            matchedJdSkills: [],
            status: 'retained',
            sourceSection: 'projects',
            changeExplanation: 'Added by user in preview.',
            requiresUserVerification: true,
            isUserAdded: true,
            isEdited: true,
          },
        ],
      }
    })
  }

  const handleRemoveProject = (projectId: string) => {
    setDraft((prev) => {
      if (!prev) return prev
      return {
        ...prev,
        projects: prev.projects.filter((p) => p.id !== projectId),
      }
    })
  }

  const handleAddProjectTech = (projectId: string) => {
    const value = (newProjectTechMap[projectId] ?? '').trim()
    if (!value) return
    setDraft((prev) => {
      if (!prev) return prev
      return {
        ...prev,
        projects: prev.projects.map((p) =>
          p.id === projectId && !p.technologies.includes(value)
            ? { ...p, technologies: [...p.technologies, value], isEdited: true }
            : p,
        ),
      }
    })
    setNewProjectTechMap((prev) => ({ ...prev, [projectId]: '' }))
  }

  const handleRemoveProjectTech = (projectId: string, techName: string) => {
    setDraft((prev) => {
      if (!prev) return prev
      return {
        ...prev,
        projects: prev.projects.map((p) =>
          p.id === projectId
            ? {
                ...p,
                technologies: p.technologies.filter((t) => t !== techName),
                isEdited: true,
              }
            : p,
        ),
      }
    })
  }

  const updatePreservedSection = (
    key: 'education' | 'certifications',
    content: string,
  ) => {
    setDraft((prev) =>
      prev
        ? {
            ...prev,
            [key]: {
              ...prev[key],
              content,
              isEdited: true,
            },
          }
        : prev,
    )
  }

  const renderSectionHeader = (
    title: string,
    sectionKey: SectionKey,
    badgeLabel?: string,
    isUserModified?: boolean,
    needsReview?: boolean,
  ) => {
    const isEditing = Boolean(editingSections[sectionKey])
    return (
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-line pb-2.5">
        <div className="flex flex-wrap items-center gap-2">
          <h2 className="text-[16px] font-semibold uppercase tracking-wide text-ink">
            {title}
          </h2>
          {badgeLabel && <Badge tone="brand">{badgeLabel}</Badge>}
          {isUserModified && <Badge tone="success">Edited</Badge>}
          {needsReview && (
            <Badge tone="warning">
              <ShieldAlert className="h-3 w-3" />
              Needs Verification
            </Badge>
          )}
        </div>

        <Button
          variant={isEditing ? 'secondary' : 'ghost'}
          size="sm"
          leftIcon={
            isEditing ? (
              <Check className="h-3.5 w-3.5" />
            ) : (
              <Pencil className="h-3.5 w-3.5" />
            )
          }
          onClick={() => toggleSectionEdit(sectionKey)}
          aria-label={isEditing ? `Done editing ${title}` : `Edit ${title}`}
        >
          {isEditing ? 'Done' : 'Edit'}
        </Button>
      </div>
    )
  }

  const renderExperienceBlock = (
    title: string,
    sectionKey: 'workExperience' | 'internships',
    entries: EditableExperienceEntry[],
  ) => {
    const isEditing = Boolean(editingSections[sectionKey])
    if (entries.length === 0 && !isEditing) return null

    const anyEdited = entries.some(
      (e) =>
        e.isEdited ||
        e.isUserAdded ||
        e.bullets.some((b) => b.isEdited || b.isUserAdded),
    )

    return (
      <section aria-label={title} className="space-y-4">
        {renderSectionHeader(title, sectionKey, undefined, anyEdited, true)}

        {isEditing ? (
          <div className="space-y-4">
            {entries.map((entry, entryIdx) => (
              <div
                key={entry.id}
                className="space-y-3 rounded-xl border border-line bg-canvas p-4"
              >
                <div className="flex items-start justify-between gap-3">
                  <div className="flex-1">
                    <Input
                      id={`${entry.id}-header`}
                      label={`Role / Company / Dates (#${entryIdx + 1})`}
                      value={entry.header}
                      placeholder="e.g. Acme Corp — Software Engineer (2022 - 2025)"
                      onChange={(e) =>
                        updateExperienceEntryHeader(
                          sectionKey,
                          entry.id,
                          e.target.value,
                        )
                      }
                    />
                  </div>
                  <button
                    type="button"
                    onClick={() =>
                      handleRemoveExperienceEntry(sectionKey, entry.id)
                    }
                    aria-label={`Remove ${title.toLowerCase()} entry ${entryIdx + 1}`}
                    className="mt-6 inline-flex h-9 w-9 shrink-0 items-center justify-center rounded-xl text-ink-muted transition-colors hover:bg-error-soft hover:text-error cursor-pointer"
                  >
                    <Trash2 className="h-4 w-4" />
                  </button>
                </div>

                <div className="space-y-2.5">
                  <p className="text-xs font-medium text-ink-muted">
                    Bullet Points
                  </p>
                  {entry.bullets.map((bullet, bulletIdx) => (
                    <div
                      key={bullet.id}
                      className="flex items-start gap-2"
                    >
                      <div className="flex-1">
                        <Textarea
                          id={bullet.id}
                          rows={2}
                          value={bullet.text}
                          aria-label={`${title} entry ${entryIdx + 1} bullet ${bulletIdx + 1}`}
                          placeholder="Describe factual responsibility or contribution..."
                          onChange={(e) =>
                            updateExperienceBullet(
                              sectionKey,
                              entry.id,
                              bullet.id,
                              e.target.value,
                            )
                          }
                        />
                      </div>
                      <button
                        type="button"
                        onClick={() =>
                          removeExperienceBullet(
                            sectionKey,
                            entry.id,
                            bullet.id,
                          )
                        }
                        aria-label={`Remove bullet ${bulletIdx + 1}`}
                        className="mt-1 inline-flex h-9 w-9 shrink-0 items-center justify-center rounded-xl text-ink-muted transition-colors hover:bg-error-soft hover:text-error cursor-pointer"
                      >
                        <Trash2 className="h-4 w-4" />
                      </button>
                    </div>
                  ))}
                  <Button
                    variant="outline"
                    size="sm"
                    leftIcon={<Plus className="h-3.5 w-3.5" />}
                    onClick={() => addExperienceBullet(sectionKey, entry.id)}
                  >
                    Add Bullet
                  </Button>
                </div>
              </div>
            ))}

            <Button
              variant="secondary"
              size="sm"
              leftIcon={<Plus className="h-3.5 w-3.5" />}
              onClick={() => handleAddExperienceEntry(sectionKey)}
            >
              Add {sectionKey === 'internships' ? 'Internship' : 'Role'}
            </Button>
          </div>
        ) : (
          <div className="space-y-4">
            {entries.map((entry) => {
              const visibleBullets = entry.bullets.filter((b) => b.text.trim())
              if (!entry.header.trim() && visibleBullets.length === 0) {
                return null
              }
              return (
                <div key={entry.id} className="space-y-1.5">
                  {entry.header.trim() && (
                    <h3 className="text-[15px] font-semibold text-ink">
                      {entry.header}
                    </h3>
                  )}
                  {visibleBullets.length > 0 && (
                    <ul className="space-y-1.5 pl-4 text-sm leading-relaxed text-ink">
                      {visibleBullets.map((bullet) => (
                        <li key={bullet.id} className="list-disc">
                          <span>{bullet.text}</span>
                          {(bullet.status === 'rewritten' || bullet.isEdited) && (
                            <span className="ml-2 inline-block align-middle">
                              <Badge
                                tone={bullet.isEdited ? 'success' : 'brand'}
                              >
                                {bullet.isEdited ? 'Edited' : 'Clarified'}
                              </Badge>
                            </span>
                          )}
                        </li>
                      ))}
                    </ul>
                  )}
                </div>
              )
            })}
          </div>
        )}
      </section>
    )
  }

  const renderSkillsBlock = (
    title: string,
    sectionKey: 'technicalSkills' | 'softSkills',
    type: 'technical' | 'soft',
    items: EditableSkillItem[],
  ) => {
    const isEditing = Boolean(editingSections[sectionKey])
    if (items.length === 0 && !isEditing) return null

    const anyEdited = items.some((s) => s.isEdited || s.isUserAdded)
    const inputValue = type === 'technical' ? newTechSkill : newSoftSkill

    return (
      <section aria-label={title} className="space-y-3">
        {renderSectionHeader(title, sectionKey, undefined, anyEdited, true)}

        {isEditing ? (
          <div className="space-y-3">
            <div className="grid gap-2 sm:grid-cols-2">
              {items.map((skill) => (
                <div
                  key={skill.id}
                  className="flex items-center gap-2 rounded-xl border border-line bg-canvas p-2"
                >
                  <input
                    type="text"
                    value={skill.name}
                    aria-label={`Edit ${title} item ${skill.name}`}
                    onChange={(e) =>
                      handleEditSkillName(type, skill.id, e.target.value)
                    }
                    className="min-w-0 flex-1 bg-transparent px-2 py-1 text-sm text-ink focus:outline-none"
                  />
                  <button
                    type="button"
                    onClick={() => handleRemoveSkill(type, skill.id)}
                    aria-label={`Remove ${skill.name}`}
                    className="inline-flex h-7 w-7 shrink-0 items-center justify-center rounded-lg text-ink-muted transition-colors hover:bg-error-soft hover:text-error cursor-pointer"
                  >
                    <Trash2 className="h-3.5 w-3.5" />
                  </button>
                </div>
              ))}
            </div>

            <div className="flex items-center gap-2">
              <input
                type="text"
                value={inputValue}
                onChange={(e) =>
                  type === 'technical'
                    ? setNewTechSkill(e.target.value)
                    : setNewSoftSkill(e.target.value)
                }
                onKeyDown={(e) => {
                  if (e.key === 'Enter') {
                    e.preventDefault()
                    handleAddSkill(type)
                  }
                }}
                placeholder={`Add ${type} skill...`}
                aria-label={`Add ${title} skill`}
                className="h-9 flex-1 rounded-xl border border-line bg-canvas px-3 text-sm text-ink placeholder:text-ink-muted/70 focus:border-brand focus:outline-none"
              />
              <Button
                variant="secondary"
                size="sm"
                leftIcon={<Plus className="h-3.5 w-3.5" />}
                onClick={() => handleAddSkill(type)}
              >
                Add Skill
              </Button>
            </div>
          </div>
        ) : (
          <div className="flex flex-wrap gap-2">
            {items
              .filter((s) => s.name.trim())
              .map((skill) => (
                <span
                  key={skill.id}
                  className={`inline-flex items-center gap-1.5 rounded-lg border px-2.5 py-1 text-xs font-medium ${
                    skill.isJdMatch
                      ? 'border-brand/30 bg-brand-soft text-brand'
                      : 'border-line bg-surface-secondary/60 text-ink'
                  }`}
                >
                  <span>{skill.name}</span>
                  {skill.isJdMatch && (
                    <span className="text-[10px] opacity-80">· JD Match</span>
                  )}
                </span>
              ))}
          </div>
        )}
      </section>
    )
  }

  const showSummary =
    Boolean(draft.summary.text.trim()) || Boolean(editingSections.summary)
  const showProjects =
    draft.projects.length > 0 || Boolean(editingSections.projects)
  const showEducation =
    Boolean(draft.education.content.trim()) || Boolean(editingSections.education)
  const showCertifications =
    Boolean(draft.certifications.content.trim()) ||
    Boolean(editingSections.certifications)

  return (
    <Card padding="lg" className="space-y-7 shadow-sm">
      {/* Document Header */}
      <div className="flex flex-wrap items-start justify-between gap-4 border-b border-line pb-5">
        <div>
          <p className="text-xs font-semibold uppercase tracking-wider text-brand">
            Tailored Resume Draft
          </p>
          <h2 className="mt-1 text-xl font-semibold text-ink">
            {draft.filename}
          </h2>
          {(jobTitle || companyName) && (
            <p className="mt-0.5 text-sm text-ink-muted">
              Target Role:{' '}
              <span className="font-medium text-ink">
                {[jobTitle, companyName].filter(Boolean).join(' · ')}
              </span>
            </p>
          )}
        </div>

        <Button
          variant="outline"
          size="sm"
          leftIcon={
            anyEditing ? (
              <Check className="h-3.5 w-3.5" />
            ) : (
              <Pencil className="h-3.5 w-3.5" />
            )
          }
          onClick={toggleEditAll}
        >
          {anyEditing ? 'Done Editing' : 'Edit All Sections'}
        </Button>
      </div>

      {/* 1. Professional Summary */}
      {showSummary && (
        <section aria-label="Professional Summary" className="space-y-3">
          {renderSectionHeader(
            'Professional Summary',
            'summary',
            draft.summary.status === 'rewritten' ? 'Tailored' : undefined,
            draft.summary.isEdited,
            draft.summary.requiresUserVerification,
          )}

          {editingSections.summary ? (
            <Textarea
              id="tailored-summary-input"
              label="Edit Professional Summary"
              rows={4}
              value={draft.summary.text}
              onChange={(e) => updateSummary(e.target.value)}
            />
          ) : (
            <p className="text-sm leading-relaxed text-ink">
              {draft.summary.text}
            </p>
          )}
        </section>
      )}

      {/* 2. Technical Skills */}
      {renderSkillsBlock(
        'Technical Skills',
        'technicalSkills',
        'technical',
        draft.technicalSkills,
      )}

      {/* 3. Soft Skills (if present) */}
      {renderSkillsBlock(
        'Soft Skills',
        'softSkills',
        'soft',
        draft.softSkills,
      )}

      {/* 4. Work Experience */}
      {renderExperienceBlock(
        'Work Experience',
        'workExperience',
        draft.workExperience,
      )}

      {/* 5. Internships (if present) */}
      {renderExperienceBlock('Internships', 'internships', draft.internships)}

      {/* 6. Projects */}
      {showProjects && (
        <section aria-label="Projects" className="space-y-4">
          {renderSectionHeader(
            'Projects',
            'projects',
            undefined,
            draft.projects.some((p) => p.isEdited || p.isUserAdded),
            true,
          )}

          {editingSections.projects ? (
            <div className="space-y-4">
              {draft.projects.map((project, projIdx) => (
                <div
                  key={project.id}
                  className="space-y-3 rounded-xl border border-line bg-canvas p-4"
                >
                  <div className="flex items-start justify-between gap-3">
                    <div className="flex-1">
                      <Input
                        id={`${project.id}-title`}
                        label={`Project Title (#${projIdx + 1})`}
                        value={project.title}
                        placeholder="e.g. Distributed Task Queue"
                        onChange={(e) =>
                          handleUpdateProject(
                            project.id,
                            'title',
                            e.target.value,
                          )
                        }
                      />
                    </div>
                    <button
                      type="button"
                      onClick={() => handleRemoveProject(project.id)}
                      aria-label={`Remove project ${project.title || projIdx + 1}`}
                      className="mt-6 inline-flex h-9 w-9 shrink-0 items-center justify-center rounded-xl text-ink-muted transition-colors hover:bg-error-soft hover:text-error cursor-pointer"
                    >
                      <Trash2 className="h-4 w-4" />
                    </button>
                  </div>

                  <Textarea
                    id={`${project.id}-desc`}
                    label="Project Description"
                    rows={3}
                    value={project.description}
                    onChange={(e) =>
                      handleUpdateProject(
                        project.id,
                        'description',
                        e.target.value,
                      )
                    }
                  />

                  <div className="space-y-2">
                    <p className="text-xs font-medium text-ink-muted">
                      Technologies Used
                    </p>
                    <div className="flex flex-wrap gap-1.5">
                      {project.technologies.map((tech) => (
                        <span
                          key={tech}
                          className="inline-flex items-center gap-1 rounded-lg border border-line bg-surface px-2.5 py-1 text-xs text-ink"
                        >
                          <span>{tech}</span>
                          <button
                            type="button"
                            onClick={() =>
                              handleRemoveProjectTech(project.id, tech)
                            }
                            aria-label={`Remove technology ${tech}`}
                            className="text-ink-muted hover:text-error cursor-pointer"
                          >
                            ×
                          </button>
                        </span>
                      ))}
                    </div>
                    <div className="flex items-center gap-2">
                      <input
                        type="text"
                        value={newProjectTechMap[project.id] ?? ''}
                        onChange={(e) =>
                          setNewProjectTechMap((prev) => ({
                            ...prev,
                            [project.id]: e.target.value,
                          }))
                        }
                        placeholder="Add technology..."
                        aria-label={`Add technology to ${project.title || 'project'}`}
                        className="h-8 flex-1 rounded-lg border border-line bg-surface px-3 text-xs text-ink focus:border-brand focus:outline-none"
                      />
                      <Button
                        variant="outline"
                        size="sm"
                        onClick={() => handleAddProjectTech(project.id)}
                      >
                        Add Tech
                      </Button>
                    </div>
                  </div>
                </div>
              ))}

              <Button
                variant="secondary"
                size="sm"
                leftIcon={<Plus className="h-3.5 w-3.5" />}
                onClick={handleAddProject}
              >
                Add Project
              </Button>
            </div>
          ) : (
            <div className="space-y-4">
              {draft.projects.map((project) => (
                <div key={project.id} className="space-y-1.5">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <h3 className="text-[15px] font-semibold text-ink">
                      {project.title}
                    </h3>
                    {project.technologies.length > 0 && (
                      <div className="flex flex-wrap gap-1.5">
                        {project.technologies.map((tech) => (
                          <Badge key={tech} tone="neutral">
                            {tech}
                          </Badge>
                        ))}
                      </div>
                    )}
                  </div>
                  {project.description && (
                    <p className="whitespace-pre-line text-sm leading-relaxed text-ink">
                      {project.description}
                    </p>
                  )}
                </div>
              ))}
            </div>
          )}
        </section>
      )}

      {/* 7. Education */}
      {showEducation && (
        <section aria-label="Education" className="space-y-3">
          {renderSectionHeader(
            'Education',
            'education',
            undefined,
            draft.education.isEdited,
            false,
          )}

          {editingSections.education ? (
            <Textarea
              id="tailored-education-input"
              label="Edit Education"
              rows={3}
              value={draft.education.content}
              onChange={(e) =>
                updatePreservedSection('education', e.target.value)
              }
            />
          ) : (
            <p className="whitespace-pre-line text-sm leading-relaxed text-ink">
              {draft.education.content}
            </p>
          )}
        </section>
      )}

      {/* 8. Certifications */}
      {showCertifications && (
        <section aria-label="Certifications" className="space-y-3">
          {renderSectionHeader(
            'Certifications',
            'certifications',
            undefined,
            draft.certifications.isEdited,
            false,
          )}

          {editingSections.certifications ? (
            <Textarea
              id="tailored-certifications-input"
              label="Edit Certifications"
              rows={3}
              value={draft.certifications.content}
              onChange={(e) =>
                updatePreservedSection('certifications', e.target.value)
              }
            />
          ) : (
            <p className="whitespace-pre-line text-sm leading-relaxed text-ink">
              {draft.certifications.content}
            </p>
          )}
        </section>
      )}
    </Card>
  )
}
