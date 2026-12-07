import { FileDiff, ShieldAlert } from 'lucide-react'
import type { TailoringGenerationMetadata } from '../../types/tailoring'
import type { EditableTailoredResume } from '../../utils/tailoringPreviewState'
import { Badge } from '../ui/Badge'
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from '../ui/Card'

export interface ChangeExplanationsPanelProps {
  draft: EditableTailoredResume
}

interface ComparisonEntry {
  id: string
  sectionLabel: string
  statusLabel: string
  statusTone: 'brand' | 'neutral' | 'warning' | 'success'
  originalText: string | null
  tailoredText: string | null
  explanation: string
  sourceEvidence: string
  requiresVerification: boolean
}

interface GenerationFooterStatus {
  label: string
  tone: 'brand' | 'neutral' | 'warning'
}

function getGenerationFooterStatus(
  metadata?: TailoringGenerationMetadata,
): GenerationFooterStatus | null {
  if (!metadata) return null
  if (metadata.mode === 'ai_assisted') {
    return {
      label: 'AI-Assisted + Deterministic',
      tone: 'brand',
    }
  }
  if (metadata.mode === 'mixed') {
    return {
      label: 'Mixed: AI + Deterministic',
      tone: 'warning',
    }
  }
  return {
    label: 'Deterministic',
    tone: 'neutral',
  }
}

export function ChangeExplanationsPanel({
  draft,
}: ChangeExplanationsPanelProps) {
  const generationFooterStatus = getGenerationFooterStatus(draft.generationMetadata)
  const comparisons: ComparisonEntry[] = []

  if (draft.summary.text || draft.summary.originalText) {
    comparisons.push({
      id: 'comp-summary',
      sectionLabel: 'Professional Summary',
      statusLabel: draft.summary.isEdited
        ? 'User Edited'
        : draft.summary.status === 'rewritten'
          ? 'Tailored'
          : 'Retained',
      statusTone: draft.summary.isEdited
        ? 'success'
        : draft.summary.status === 'rewritten'
          ? 'brand'
          : 'neutral',
      originalText: draft.summary.originalText,
      tailoredText: draft.summary.text,
      explanation: draft.summary.isEdited
        ? 'Modified by you during this preview session.'
        : draft.summary.changeExplanation,
      sourceEvidence:
        draft.summary.sourceSections.join(', ') || 'No source section',
      requiresVerification: draft.summary.requiresUserVerification,
    })
  }

  for (const entry of [...draft.workExperience, ...draft.internships]) {
    for (const bullet of entry.bullets) {
      if (bullet.status === 'rewritten' || bullet.isEdited || bullet.isUserAdded) {
        comparisons.push({
          id: `comp-${bullet.id}`,
          sectionLabel: entry.header
            ? `${entry.sourceSection === 'internships' ? 'Internship' : 'Experience'}: ${entry.header}`
            : 'Experience Bullet',
          statusLabel: bullet.isUserAdded
            ? 'User Added'
            : bullet.isEdited
              ? 'User Edited'
              : 'Rewritten',
          statusTone:
            bullet.isUserAdded || bullet.isEdited ? 'success' : 'brand',
          originalText: bullet.isUserAdded ? null : bullet.originalText,
          tailoredText: bullet.text,
          explanation: bullet.isUserAdded
            ? 'Added by you during this preview session.'
            : bullet.isEdited
              ? 'Edited by you during this preview session.'
              : bullet.changeExplanation,
          sourceEvidence: bullet.sourceSection,
          requiresVerification: bullet.requiresUserVerification,
        })
      }
    }
  }

  for (const proj of draft.projects) {
    if (proj.status === 'rewritten' || proj.isEdited || proj.isUserAdded) {
      comparisons.push({
        id: `comp-${proj.id}`,
        sectionLabel: `Project: ${proj.title}`,
        statusLabel: proj.isUserAdded
          ? 'User Added'
          : proj.isEdited
            ? 'User Edited'
            : 'Rewritten',
        statusTone: proj.isUserAdded || proj.isEdited ? 'success' : 'brand',
        originalText: proj.isUserAdded ? null : proj.originalText,
        tailoredText: proj.description
          ? `${proj.title}\n${proj.description}`
          : proj.title,
        explanation: proj.isUserAdded
          ? 'Added by you during this preview session.'
          : proj.isEdited
            ? 'Edited by you during this preview session.'
            : proj.changeExplanation,
        sourceEvidence: proj.sourceSection,
        requiresVerification: proj.requiresUserVerification,
      })
    }
  }

  return (
    <Card padding="md" aria-labelledby="change-explanations-heading">
      <CardHeader className="mb-3">
        <div className="flex items-center justify-between gap-2">
          <CardTitle id="change-explanations-heading">
            Change Explanations &amp; Provenance
          </CardTitle>
          <FileDiff className="h-4 w-4 text-brand" />
        </div>
        <CardDescription>
          Inspect original vs. tailored wording, source sections, and items
          requiring verification.
        </CardDescription>
      </CardHeader>

      <CardContent className="space-y-4">
        {/* High-level Tailoring Summary */}
        <div className="space-y-2">
          <p className="text-[11px] font-semibold uppercase tracking-wider text-ink-muted">
            Section Summary
          </p>
          <ul className="space-y-1.5">
            {draft.changeExplanations.map((note, idx) => (
              <li
                key={`summary-note-${idx}`}
                className="rounded-xl border border-line bg-canvas px-3 py-2 text-xs leading-relaxed text-ink-muted"
              >
                {note}
              </li>
            ))}
          </ul>
        </div>

        {/* Original vs Tailored Comparisons */}
        {comparisons.length > 0 && (
          <div className="space-y-3 border-t border-line pt-4">
            <p className="text-[11px] font-semibold uppercase tracking-wider text-ink-muted">
              Original vs. Tailored Details
            </p>
            <div className="space-y-3">
              {comparisons.map((item) => (
                <div
                  key={item.id}
                  className="space-y-2 rounded-xl border border-line bg-canvas p-3.5"
                >
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span className="text-xs font-semibold text-ink">
                      {item.sectionLabel}
                    </span>
                    <div className="flex flex-wrap items-center gap-1.5">
                      <Badge tone={item.statusTone}>{item.statusLabel}</Badge>
                      {item.requiresVerification && (
                        <Badge tone="warning">
                          <ShieldAlert className="h-3 w-3" />
                          Verify
                        </Badge>
                      )}
                    </div>
                  </div>

                  {item.originalText && (
                    <div className="rounded-lg border border-line bg-surface-secondary/50 px-2.5 py-2">
                      <p className="text-[10px] font-semibold uppercase tracking-wider text-ink-muted">
                        Original
                      </p>
                      <p className="mt-0.5 whitespace-pre-line text-xs text-ink-muted">
                        {item.originalText}
                      </p>
                    </div>
                  )}

                  {item.tailoredText && (
                    <div className="rounded-lg border border-brand/25 bg-brand-soft/40 px-2.5 py-2">
                      <p className="text-[10px] font-semibold uppercase tracking-wider text-brand">
                        Current Tailored
                      </p>
                      <p className="mt-0.5 whitespace-pre-line text-xs text-ink">
                        {item.tailoredText}
                      </p>
                    </div>
                  )}

                  <p className="text-[11px] leading-relaxed text-ink-muted">
                    {item.explanation}
                  </p>
                  <p className="text-[11px] text-ink-muted">
                    <span className="font-medium text-ink">Source:</span>{' '}
                    {item.sourceEvidence}
                  </p>
                </div>
              ))}
            </div>
          </div>
        )}

        <div className="space-y-2 border-t border-line pt-3 text-[11px] leading-relaxed text-ink-muted">
          {generationFooterStatus && (
            <div className="flex items-center justify-between gap-2">
              <span className="text-[10px] font-semibold uppercase tracking-wider text-ink-muted">
                Generation Method
              </span>
              <Badge tone={generationFooterStatus.tone}>
                {generationFooterStatus.label}
              </Badge>
            </div>
          )}
          <p>{draft.disclaimer}</p>
        </div>
      </CardContent>
    </Card>
  )
}
