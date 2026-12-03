import { ArrowLeftRight, Minus, Plus } from 'lucide-react'
import type { ResumeVersionDetailData } from '../../types/tailoring'
import {
  buildSavedVersionComparison,
  type DiffStatus,
} from '../../utils/tailoringPreviewState'
import { Badge } from '../ui/Badge'
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from '../ui/Card'

export interface VersionComparisonPanelProps {
  leftVersion: ResumeVersionDetailData
  rightVersion: ResumeVersionDetailData
}

function getDiffBadgeTone(
  status: DiffStatus,
): 'success' | 'error' | 'warning' | 'neutral' {
  if (status === 'added') return 'success'
  if (status === 'removed') return 'error'
  if (status === 'modified') return 'warning'
  return 'neutral'
}

function formatDiffLabel(status: DiffStatus): string {
  if (status === 'added') return 'Added'
  if (status === 'removed') return 'Removed'
  if (status === 'modified') return 'Modified'
  return 'Unchanged'
}

export function VersionComparisonPanel({
  leftVersion,
  rightVersion,
}: VersionComparisonPanelProps) {
  const comparison = buildSavedVersionComparison(leftVersion, rightVersion)

  const leftLabel = `v${leftVersion.version_number}${
    leftVersion.job_title ? ` · ${leftVersion.job_title}` : ''
  }`
  const rightLabel = `v${rightVersion.version_number}${
    rightVersion.job_title ? ` · ${rightVersion.job_title}` : ''
  }`

  const renderStructuredGroup = (
    title: string,
    items: ReturnType<typeof buildSavedVersionComparison>['experienceDiffs'],
  ) => {
    if (items.length === 0) return null
    return (
      <div className="space-y-3">
        <h3 className="text-xs font-semibold uppercase tracking-wider text-ink-muted">
          {title}
        </h3>
        <div className="space-y-3">
          {items.map((item, idx) => (
            <div
              key={`${title}-${idx}`}
              className="rounded-xl border border-line bg-canvas p-4 space-y-2.5"
            >
              <div className="flex flex-wrap items-center justify-between gap-2">
                <p className="text-sm font-semibold text-ink">{item.label}</p>
                <Badge tone={getDiffBadgeTone(item.status)}>
                  {formatDiffLabel(item.status)}
                </Badge>
              </div>

              {(item.addedBullets.length > 0 || item.removedBullets.length > 0) && (
                <div className="grid gap-3 md:grid-cols-2">
                  <div className="space-y-1.5 rounded-lg border border-error/25 bg-error-soft/40 p-3">
                    <p className="text-[11px] font-semibold uppercase tracking-wider text-error">
                      Removed / Only in {leftLabel}
                    </p>
                    {item.removedBullets.length > 0 ? (
                      <ul className="space-y-1 text-xs text-ink">
                        {item.removedBullets.map((line, lineIdx) => (
                          <li key={`rem-${lineIdx}`} className="flex items-start gap-1.5">
                            <Minus className="mt-0.5 h-3.5 w-3.5 shrink-0 text-error" />
                            <span>{line}</span>
                          </li>
                        ))}
                      </ul>
                    ) : (
                      <p className="text-xs italic text-ink-muted">None</p>
                    )}
                  </div>

                  <div className="space-y-1.5 rounded-lg border border-success/25 bg-success-soft/40 p-3">
                    <p className="text-[11px] font-semibold uppercase tracking-wider text-success">
                      Added / Only in {rightLabel}
                    </p>
                    {item.addedBullets.length > 0 ? (
                      <ul className="space-y-1 text-xs text-ink">
                        {item.addedBullets.map((line, lineIdx) => (
                          <li key={`add-${lineIdx}`} className="flex items-start gap-1.5">
                            <Plus className="mt-0.5 h-3.5 w-3.5 shrink-0 text-success" />
                            <span>{line}</span>
                          </li>
                        ))}
                      </ul>
                    ) : (
                      <p className="text-xs italic text-ink-muted">None</p>
                    )}
                  </div>
                </div>
              )}

              {item.status === 'unchanged' && (
                <p className="text-xs text-ink-muted">
                  Identical content in both versions.
                </p>
              )}
            </div>
          ))}
        </div>
      </div>
    )
  }

  return (
    <Card padding="lg" aria-label="Version Comparison">
      <CardHeader>
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2">
            <ArrowLeftRight className="h-4 w-4 text-brand" />
            <CardTitle>
              Comparing {leftLabel} vs. {rightLabel}
            </CardTitle>
          </div>
          <Badge tone="neutral">Deterministic Diff</Badge>
        </div>
        <CardDescription>
          Highlights added, removed, and modified resume content without altering saved
          versions.
        </CardDescription>
      </CardHeader>

      <CardContent className="space-y-6">
        {/* Summary, Education, Certifications */}
        <div className="space-y-4">
          <h3 className="text-xs font-semibold uppercase tracking-wider text-ink-muted">
            Text Sections
          </h3>
          {comparison.textSections.map((sec) => (
            <div
              key={sec.section}
              className="rounded-xl border border-line bg-canvas p-4 space-y-2.5"
            >
              <div className="flex flex-wrap items-center justify-between gap-2">
                <p className="text-sm font-semibold text-ink">{sec.section}</p>
                <Badge tone={getDiffBadgeTone(sec.status)}>
                  {formatDiffLabel(sec.status)}
                </Badge>
              </div>
              {sec.status === 'unchanged' ? (
                <p className="text-xs text-ink-muted">
                  {sec.rightText || 'Empty in both versions.'}
                </p>
              ) : (
                <div className="grid gap-3 md:grid-cols-2">
                  <div className="rounded-lg border border-line bg-surface p-3">
                    <p className="mb-1 text-[11px] font-semibold uppercase tracking-wider text-ink-muted">
                      {leftLabel}
                    </p>
                    <p className="whitespace-pre-line text-xs leading-relaxed text-ink-muted">
                      {sec.leftText || 'Not present'}
                    </p>
                  </div>
                  <div className="rounded-lg border border-brand/25 bg-brand-soft/30 p-3">
                    <p className="mb-1 text-[11px] font-semibold uppercase tracking-wider text-brand">
                      {rightLabel}
                    </p>
                    <p className="whitespace-pre-line text-xs leading-relaxed text-ink">
                      {sec.rightText || 'Not present'}
                    </p>
                  </div>
                </div>
              )}
            </div>
          ))}
        </div>

        {/* Technical & Soft Skills */}
        <div className="space-y-4">
          <h3 className="text-xs font-semibold uppercase tracking-wider text-ink-muted">
            Skills Differences
          </h3>
          <div className="grid gap-4 md:grid-cols-2">
            {comparison.skillsSections.map((skillDiff) => (
              <div
                key={skillDiff.section}
                className="rounded-xl border border-line bg-canvas p-4 space-y-3"
              >
                <div className="flex items-center justify-between gap-2">
                  <p className="text-sm font-semibold text-ink">
                    {skillDiff.section}
                  </p>
                  <Badge tone={getDiffBadgeTone(skillDiff.status)}>
                    {formatDiffLabel(skillDiff.status)}
                  </Badge>
                </div>

                {skillDiff.added.length > 0 && (
                  <div className="space-y-1">
                    <p className="text-[11px] font-semibold uppercase tracking-wider text-success">
                      Added in {rightLabel}
                    </p>
                    <div className="flex flex-wrap gap-1.5">
                      {skillDiff.added.map((s) => (
                        <Badge key={`add-${s}`} tone="success">
                          + {s}
                        </Badge>
                      ))}
                    </div>
                  </div>
                )}

                {skillDiff.removed.length > 0 && (
                  <div className="space-y-1">
                    <p className="text-[11px] font-semibold uppercase tracking-wider text-error">
                      Removed from {leftLabel}
                    </p>
                    <div className="flex flex-wrap gap-1.5">
                      {skillDiff.removed.map((s) => (
                        <Badge key={`rem-${s}`} tone="error">
                          - {s}
                        </Badge>
                      ))}
                    </div>
                  </div>
                )}

                {skillDiff.unchanged.length > 0 && (
                  <div className="space-y-1">
                    <p className="text-[11px] font-semibold uppercase tracking-wider text-ink-muted">
                      Unchanged
                    </p>
                    <div className="flex flex-wrap gap-1.5">
                      {skillDiff.unchanged.map((s) => (
                        <Badge key={`same-${s}`} tone="neutral">
                          {s}
                        </Badge>
                      ))}
                    </div>
                  </div>
                )}

                {skillDiff.added.length === 0 &&
                  skillDiff.removed.length === 0 &&
                  skillDiff.unchanged.length === 0 && (
                    <p className="text-xs text-ink-muted">Empty in both versions.</p>
                  )}
              </div>
            ))}
          </div>
        </div>

        {/* Work Experience, Internships, Projects */}
        {renderStructuredGroup('Work Experience', comparison.experienceDiffs)}
        {renderStructuredGroup('Internships', comparison.internshipDiffs)}
        {renderStructuredGroup('Projects', comparison.projectDiffs)}
      </CardContent>
    </Card>
  )
}
