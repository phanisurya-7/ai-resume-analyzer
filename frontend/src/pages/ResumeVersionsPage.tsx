import { useCallback, useEffect, useState } from 'react'
import {
  AlertCircle,
  ArrowLeft,
  ArrowLeftRight,
  CheckCircle2,
  Download,
  Eye,
  FileWarning,
  History,
  Info,
  Pencil,
  ShieldAlert,
  Trash2,
} from 'lucide-react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { VersionComparisonPanel } from '../components/preview/VersionComparisonPanel'
import { Badge } from '../components/ui/Badge'
import { Button } from '../components/ui/Button'
import { getButtonClassName } from '../components/ui/buttonStyles'
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from '../components/ui/Card'
import { EmptyState } from '../components/ui/EmptyState'
import { Loading } from '../components/ui/Loading'
import { Modal } from '../components/ui/Modal'
import { PageHeader } from '../components/ui/PageHeader'
import {
  deleteResumeVersion,
  exportSavedVersionPdf,
  extractApiErrorMessage,
  extractBlobApiErrorMessage,
  getResumeVersion,
  listResumeVersions,
} from '../services/api'
import type {
  ResumeVersionDetailData,
  ResumeVersionListData,
  ResumeVersionSummary,
} from '../types/tailoring'

const UUID_RE =
  /^[0-9a-f]{8}-[0-9a-f]{4}-[1-5][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/i

function formatTimestamp(iso: string): string {
  const date = new Date(iso)
  if (Number.isNaN(date.getTime())) return iso
  return date.toLocaleString(undefined, {
    year: 'numeric',
    month: 'short',
    day: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
  })
}

export function ResumeVersionsPage() {
  const { resumeId = '' } = useParams<{ resumeId: string }>()
  const navigate = useNavigate()
  const isResumeIdValid = UUID_RE.test(resumeId)

  const [listData, setListData] = useState<ResumeVersionListData | null>(null)
  const [isLoading, setIsLoading] = useState<boolean>(isResumeIdValid)
  const [errorState, setErrorState] = useState<{
    message: string
    statusCode?: number
  } | null>(null)
  const [actionError, setActionError] = useState<string | null>(null)

  const [downloadingVersionId, setDownloadingVersionId] = useState<string | null>(
    null,
  )
  const [deleteTarget, setDeleteTarget] = useState<ResumeVersionSummary | null>(
    null,
  )
  const [isDeleting, setIsDeleting] = useState(false)

  const [inspectedVersion, setInspectedVersion] =
    useState<ResumeVersionDetailData | null>(null)
  const [isInspectLoading, setIsInspectLoading] = useState(false)

  const [leftCompareId, setLeftCompareId] = useState<string>('')
  const [rightCompareId, setRightCompareId] = useState<string>('')
  const [isComparing, setIsComparing] = useState(false)
  const [comparisonPair, setComparisonPair] = useState<{
    left: ResumeVersionDetailData
    right: ResumeVersionDetailData
  } | null>(null)

  const fetchVersions = useCallback(() => {
    if (!isResumeIdValid) return
    setIsLoading(true)
    setErrorState(null)
    listResumeVersions(resumeId)
      .then((res) => {
        setListData(res.data)
        const versions = res.data.versions
        if (versions.length >= 2) {
          setLeftCompareId((prev) =>
            versions.some((v) => v.id === prev) ? prev : versions[1].id,
          )
          setRightCompareId((prev) =>
            versions.some((v) => v.id === prev) ? prev : versions[0].id,
          )
        } else {
          setLeftCompareId('')
          setRightCompareId('')
          setComparisonPair(null)
        }
      })
      .catch((err) => {
        setErrorState(
          extractApiErrorMessage(err, 'Failed to load saved resume versions.'),
        )
      })
      .finally(() => {
        setIsLoading(false)
      })
  }, [isResumeIdValid, resumeId])

  useEffect(() => {
    if (!isResumeIdValid) return
    let active = true
    listResumeVersions(resumeId)
      .then((res) => {
        if (!active) return
        setErrorState(null)
        setListData(res.data)
        const versions = res.data.versions
        if (versions.length >= 2) {
          setLeftCompareId(versions[1].id)
          setRightCompareId(versions[0].id)
        }
      })
      .catch((err) => {
        if (!active) return
        setErrorState(
          extractApiErrorMessage(err, 'Failed to load saved resume versions.'),
        )
      })
      .finally(() => {
        if (active) setIsLoading(false)
      })

    return () => {
      active = false
    }
  }, [isResumeIdValid, resumeId])

  const effectiveError = !isResumeIdValid
    ? {
        message: 'The provided resume ID is not a valid UUID.',
        statusCode: 422,
      }
    : errorState

  const handleViewVersion = async (versionId: string) => {
    setActionError(null)
    setIsInspectLoading(true)
    try {
      const res = await getResumeVersion(resumeId, versionId)
      setInspectedVersion(res.data)
    } catch (err) {
      setActionError(
        extractApiErrorMessage(err, 'Unable to load saved version details.')
          .message,
      )
    } finally {
      setIsInspectLoading(false)
    }
  }

  const handleDownloadVersionPdf = async (version: ResumeVersionSummary) => {
    if (downloadingVersionId) return
    setActionError(null)
    setDownloadingVersionId(version.id)
    try {
      const pdfBlob = await exportSavedVersionPdf(resumeId, version.id)
      if (!(pdfBlob instanceof Blob) || pdfBlob.size === 0) {
        throw new Error('Received an empty PDF document.')
      }
      const objectUrl = URL.createObjectURL(pdfBlob)
      try {
        const anchor = document.createElement('a')
        anchor.href = objectUrl
        anchor.download = `tailored_resume_v${version.version_number}.pdf`
        anchor.rel = 'noopener'
        document.body.appendChild(anchor)
        anchor.click()
        document.body.removeChild(anchor)
      } finally {
        URL.revokeObjectURL(objectUrl)
      }
    } catch (err) {
      const parsed = await extractBlobApiErrorMessage(
        err,
        'Unable to export saved version PDF.',
      )
      setActionError(parsed.message)
    } finally {
      setDownloadingVersionId(null)
    }
  }

  const handleConfirmDelete = async () => {
    if (!deleteTarget || isDeleting) return
    setActionError(null)
    setIsDeleting(true)
    try {
      await deleteResumeVersion(resumeId, deleteTarget.id)
      const deletedId = deleteTarget.id
      setDeleteTarget(null)
      if (inspectedVersion?.id === deletedId) {
        setInspectedVersion(null)
      }
      if (
        comparisonPair &&
        (comparisonPair.left.id === deletedId ||
          comparisonPair.right.id === deletedId)
      ) {
        setComparisonPair(null)
      }
      fetchVersions()
    } catch (err) {
      setActionError(
        extractApiErrorMessage(err, 'Unable to delete resume version.').message,
      )
    } finally {
      setIsDeleting(false)
    }
  }

  const handleCompareVersions = async () => {
    if (!leftCompareId || !rightCompareId || leftCompareId === rightCompareId) {
      setActionError('Select two different versions to compare.')
      return
    }
    setActionError(null)
    setIsComparing(true)
    try {
      const [leftRes, rightRes] = await Promise.all([
        getResumeVersion(resumeId, leftCompareId),
        getResumeVersion(resumeId, rightCompareId),
      ])
      setComparisonPair({ left: leftRes.data, right: rightRes.data })
    } catch (err) {
      setActionError(
        extractApiErrorMessage(err, 'Failed to compare selected versions.')
          .message,
      )
    } finally {
      setIsComparing(false)
    }
  }

  return (
    <div className="space-y-6">
      <PageHeader
        title="Resume Version History"
        badge={
          listData ? `${listData.total_versions} Saved` : undefined
        }
        description={
          listData
            ? `Saved tailored versions for ${listData.original_filename}.`
            : 'Inspect, edit, compare, and export saved tailored resume versions.'
        }
        actions={
          <div className="flex flex-wrap items-center gap-2.5">
            {isResumeIdValid && (
              <Link
                to={`/resumes/${resumeId}/preview`}
                className={getButtonClassName({ variant: 'outline', size: 'md' })}
              >
                <ArrowLeft className="h-4 w-4" />
                <span>Tailored Preview</span>
              </Link>
            )}
            <Link
              to="/analyze"
              className={getButtonClassName({ variant: 'primary', size: 'md' })}
            >
              New Analysis
            </Link>
          </div>
        }
      />

      {isLoading && (
        <Card padding="lg">
          <Loading
            fullPage
            size="lg"
            label="Loading persisted resume versions..."
          />
        </Card>
      )}

      {!isLoading && effectiveError && (
        <Card padding="lg">
          <div className="flex flex-col items-start gap-4 sm:flex-row sm:items-center sm:justify-between">
            <div className="flex items-start gap-3.5">
              <div className="flex h-11 w-11 shrink-0 items-center justify-center rounded-2xl bg-error-soft text-error">
                <FileWarning className="h-5 w-5" />
              </div>
              <div>
                <h2 className="text-base font-semibold text-ink">
                  {effectiveError.statusCode === 404
                    ? 'Resume document not found'
                    : effectiveError.statusCode === 422
                      ? 'Invalid resume version request'
                      : 'Unable to load version history'}
                </h2>
                <p className="mt-1 text-sm text-ink-muted">
                  {effectiveError.message}
                </p>
              </div>
            </div>
            <div className="flex items-center gap-2.5">
              {isResumeIdValid && (
                <Button variant="outline" size="sm" onClick={fetchVersions}>
                  Retry
                </Button>
              )}
              <Link
                to="/analyze"
                className={getButtonClassName({ variant: 'primary', size: 'sm' })}
              >
                Upload Resume
              </Link>
            </div>
          </div>
        </Card>
      )}

      {!isLoading && !effectiveError && listData && (
        <>
          {!listData.source_file_available && (
            <div
              role="note"
              className="flex items-start gap-2.5 rounded-xl border border-warning/30 bg-warning-soft/70 px-4 py-3 text-xs text-ink"
            >
              <Info className="mt-0.5 h-4 w-4 shrink-0 text-warning" />
              <span>
                The temporary source PDF upload file is no longer available on disk.
                Previously saved tailored versions remain stored and can still be
                viewed, edited, compared, and exported as PDF.
              </span>
            </div>
          )}

          {actionError && (
            <div
              role="alert"
              className="flex items-start justify-between gap-3 rounded-xl border border-error/30 bg-error-soft px-4 py-3 text-xs text-ink"
            >
              <div className="flex items-start gap-2.5">
                <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-error" />
                <span>{actionError}</span>
              </div>
              <button
                type="button"
                onClick={() => setActionError(null)}
                aria-label="Dismiss version error"
                className="shrink-0 font-medium text-ink-muted hover:text-ink cursor-pointer"
              >
                Dismiss
              </button>
            </div>
          )}

          {listData.versions.length === 0 ? (
            <Card padding="lg">
              <EmptyState
                icon={<History className="h-6 w-6" />}
                title="No saved versions yet"
                description="Generate a tailored resume preview and click Save Version to persist historical versions for different job descriptions."
                action={
                  <Link
                    to={`/resumes/${resumeId}/preview`}
                    className={getButtonClassName({
                      variant: 'primary',
                      size: 'md',
                    })}
                  >
                    Go to Tailored Preview
                  </Link>
                }
              />
            </Card>
          ) : (
            <>
              <Card padding="none" className="overflow-hidden">
                <div className="overflow-x-auto">
                  <table className="w-full text-left text-sm">
                    <thead className="border-b border-line bg-surface-secondary/60 text-xs font-semibold uppercase tracking-wider text-ink-muted">
                      <tr>
                        <th className="px-5 py-3.5">Version</th>
                        <th className="px-5 py-3.5">Target Role</th>
                        <th className="px-5 py-3.5">ATS Score</th>
                        <th className="px-5 py-3.5">Review Status</th>
                        <th className="px-5 py-3.5">Created</th>
                        <th className="px-5 py-3.5 text-right">Actions</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-line">
                      {listData.versions.map((ver) => (
                        <tr
                          key={ver.id}
                          className="transition-colors hover:bg-surface-secondary/40"
                        >
                          <td className="px-5 py-4 font-semibold text-ink">
                            <Badge tone="brand">v{ver.version_number}</Badge>
                          </td>
                          <td className="px-5 py-4">
                            <p className="font-medium text-ink">
                              {ver.job_title || 'Untitled Role'}
                            </p>
                            <p className="text-xs text-ink-muted">
                              {ver.company_name || 'Company not specified'}
                            </p>
                          </td>
                          <td className="px-5 py-4">
                            {ver.ats_score !== null ? (
                              <Badge
                                tone={
                                  ver.ats_score >= 80
                                    ? 'success'
                                    : ver.ats_score >= 60
                                      ? 'warning'
                                      : 'error'
                                }
                              >
                                {ver.ats_score.toFixed(1)} / 100
                              </Badge>
                            ) : (
                              <span className="text-xs text-ink-muted">—</span>
                            )}
                          </td>
                          <td className="px-5 py-4">
                            {ver.review_status === 'approved_by_user' ? (
                              <Badge tone="success">
                                <CheckCircle2 className="h-3 w-3" />
                                Review Confirmed
                              </Badge>
                            ) : (
                              <Badge tone="warning">
                                <ShieldAlert className="h-3 w-3" />
                                Pending Review
                              </Badge>
                            )}
                          </td>
                          <td className="px-5 py-4 text-xs text-ink-muted">
                            {formatTimestamp(ver.created_at)}
                          </td>
                          <td className="px-5 py-4">
                            <div className="flex flex-wrap items-center justify-end gap-1.5">
                              <Button
                                variant="ghost"
                                size="sm"
                                leftIcon={<Eye className="h-3.5 w-3.5" />}
                                onClick={() => {
                                  void handleViewVersion(ver.id)
                                }}
                              >
                                View
                              </Button>
                              <Button
                                variant="outline"
                                size="sm"
                                leftIcon={<Pencil className="h-3.5 w-3.5" />}
                                onClick={() =>
                                  navigate(
                                    `/resumes/${resumeId}/preview?versionId=${encodeURIComponent(ver.id)}`,
                                  )
                                }
                              >
                                Edit
                              </Button>
                              <Button
                                variant="outline"
                                size="sm"
                                isLoading={downloadingVersionId === ver.id}
                                disabled={Boolean(downloadingVersionId)}
                                leftIcon={<Download className="h-3.5 w-3.5" />}
                                onClick={() => {
                                  void handleDownloadVersionPdf(ver)
                                }}
                              >
                                Download PDF
                              </Button>
                              <Button
                                variant="ghost"
                                size="sm"
                                aria-label={`Delete version v${ver.version_number}`}
                                leftIcon={<Trash2 className="h-3.5 w-3.5 text-error" />}
                                onClick={() => setDeleteTarget(ver)}
                              >
                                Delete
                              </Button>
                            </div>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </Card>

              {/* Version Comparison Controls */}
              {listData.versions.length >= 2 && (
                <Card padding="lg">
                  <CardHeader>
                    <CardTitle>Compare Two Versions</CardTitle>
                    <CardDescription>
                      Select a baseline version and a target version to inspect exact
                      differences across all resume sections.
                    </CardDescription>
                  </CardHeader>
                  <CardContent className="space-y-4">
                    <div className="grid gap-4 sm:grid-cols-3 sm:items-end">
                      <label className="block space-y-1.5 text-xs font-medium text-ink">
                        <span>Baseline Version</span>
                        <select
                          aria-label="Baseline Version"
                          value={leftCompareId}
                          onChange={(e) => setLeftCompareId(e.target.value)}
                          className="h-10 w-full rounded-xl border border-line bg-canvas px-3 text-sm text-ink focus:border-brand focus:outline-none"
                        >
                          {listData.versions.map((v) => (
                            <option key={`left-${v.id}`} value={v.id}>
                              v{v.version_number}
                              {v.job_title ? ` — ${v.job_title}` : ''}
                            </option>
                          ))}
                        </select>
                      </label>

                      <label className="block space-y-1.5 text-xs font-medium text-ink">
                        <span>Target Version</span>
                        <select
                          aria-label="Target Version"
                          value={rightCompareId}
                          onChange={(e) => setRightCompareId(e.target.value)}
                          className="h-10 w-full rounded-xl border border-line bg-canvas px-3 text-sm text-ink focus:border-brand focus:outline-none"
                        >
                          {listData.versions.map((v) => (
                            <option key={`right-${v.id}`} value={v.id}>
                              v{v.version_number}
                              {v.job_title ? ` — ${v.job_title}` : ''}
                            </option>
                          ))}
                        </select>
                      </label>

                      <Button
                        variant="primary"
                        size="md"
                        isLoading={isComparing}
                        leftIcon={<ArrowLeftRight className="h-4 w-4" />}
                        onClick={() => {
                          void handleCompareVersions()
                        }}
                      >
                        Compare Versions
                      </Button>
                    </div>
                  </CardContent>
                </Card>
              )}

              {comparisonPair && (
                <VersionComparisonPanel
                  leftVersion={comparisonPair.left}
                  rightVersion={comparisonPair.right}
                />
              )}
            </>
          )}
        </>
      )}

      {/* Inspect Stored Version Modal */}
      <Modal
        isOpen={Boolean(inspectedVersion) || isInspectLoading}
        onClose={() => setInspectedVersion(null)}
        title={
          inspectedVersion
            ? `Saved Version v${inspectedVersion.version_number}`
            : 'Loading Version...'
        }
        description={
          inspectedVersion
            ? [inspectedVersion.job_title, inspectedVersion.company_name]
                .filter(Boolean)
                .join(' · ') || 'Saved tailored draft snapshot'
            : undefined
        }
        footer={
          inspectedVersion ? (
            <>
              <Button
                variant="outline"
                size="sm"
                onClick={() => setInspectedVersion(null)}
              >
                Close
              </Button>
              <Button
                variant="primary"
                size="sm"
                leftIcon={<Pencil className="h-3.5 w-3.5" />}
                onClick={() =>
                  navigate(
                    `/resumes/${resumeId}/preview?versionId=${encodeURIComponent(inspectedVersion.id)}`,
                  )
                }
              >
                Edit Version v{inspectedVersion.version_number}
              </Button>
            </>
          ) : undefined
        }
      >
        {isInspectLoading || !inspectedVersion ? (
          <Loading size="md" label="Loading saved draft..." />
        ) : (
          <div className="max-h-96 space-y-4 overflow-y-auto pr-1 text-xs text-ink">
            {inspectedVersion.draft.summary && (
              <div>
                <p className="font-semibold uppercase tracking-wider text-ink-muted">
                  Professional Summary
                </p>
                <p className="mt-1 whitespace-pre-line leading-relaxed">
                  {inspectedVersion.draft.summary}
                </p>
              </div>
            )}
            {inspectedVersion.draft.technical_skills.length > 0 && (
              <div>
                <p className="font-semibold uppercase tracking-wider text-ink-muted">
                  Technical Skills
                </p>
                <p className="mt-1">
                  {inspectedVersion.draft.technical_skills.join(', ')}
                </p>
              </div>
            )}
            {inspectedVersion.draft.work_experience.length > 0 && (
              <div className="space-y-2">
                <p className="font-semibold uppercase tracking-wider text-ink-muted">
                  Work Experience
                </p>
                {inspectedVersion.draft.work_experience.map((entry, idx) => (
                  <div key={`exp-modal-${idx}`}>
                    {entry.header && <p className="font-semibold">{entry.header}</p>}
                    <ul className="mt-1 list-disc pl-4 space-y-0.5 text-ink-muted">
                      {entry.bullets.map((b, bIdx) => (
                        <li key={`b-modal-${bIdx}`}>{b}</li>
                      ))}
                    </ul>
                  </div>
                ))}
              </div>
            )}
            {inspectedVersion.draft.projects.length > 0 && (
              <div className="space-y-1.5">
                <p className="font-semibold uppercase tracking-wider text-ink-muted">
                  Projects
                </p>
                {inspectedVersion.draft.projects.map((p, idx) => (
                  <div key={`proj-modal-${idx}`}>
                    <p className="font-semibold">{p.title}</p>
                    {p.description && <p className="text-ink-muted">{p.description}</p>}
                  </div>
                ))}
              </div>
            )}
            {inspectedVersion.draft.education && (
              <div>
                <p className="font-semibold uppercase tracking-wider text-ink-muted">
                  Education
                </p>
                <p className="mt-1 whitespace-pre-line">
                  {inspectedVersion.draft.education}
                </p>
              </div>
            )}
          </div>
        )}
      </Modal>

      {/* Delete Confirmation Modal */}
      <Modal
        isOpen={Boolean(deleteTarget)}
        onClose={() => {
          if (!isDeleting) setDeleteTarget(null)
        }}
        title={
          deleteTarget
            ? `Delete Version v${deleteTarget.version_number}?`
            : 'Delete Version?'
        }
        description="This permanently removes this saved version snapshot. Remaining version numbers will not be renumbered."
        footer={
          <>
            <Button
              variant="outline"
              size="sm"
              disabled={isDeleting}
              onClick={() => setDeleteTarget(null)}
            >
              Cancel
            </Button>
            <Button
              variant="danger"
              size="sm"
              isLoading={isDeleting}
              onClick={() => {
                void handleConfirmDelete()
              }}
            >
              Confirm Delete
            </Button>
          </>
        }
      >
        <div className="flex items-start gap-2.5 rounded-xl border border-error/30 bg-error-soft px-3.5 py-3 text-xs text-ink">
          <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-error" />
          <span>
            {deleteTarget?.job_title
              ? `Version v${deleteTarget.version_number} (${deleteTarget.job_title}) will be deleted permanently.`
              : `Version v${deleteTarget?.version_number ?? ''} will be deleted permanently.`}
          </span>
        </div>
      </Modal>
    </div>
  )
}
