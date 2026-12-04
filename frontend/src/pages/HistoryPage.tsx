import { useMemo, useState } from 'react'
import {
  AlertCircle,
  ArrowRight,
  Download,
  Eye,
  History,
  RotateCcw,
  ScanSearch,
  Search,
  Sparkles,
} from 'lucide-react'
import { Link } from 'react-router-dom'
import { Badge } from '../components/ui/Badge'
import { Button } from '../components/ui/Button'
import { getButtonClassName } from '../components/ui/buttonStyles'
import { Card } from '../components/ui/Card'
import { EmptyState } from '../components/ui/EmptyState'
import { Loading } from '../components/ui/Loading'
import { PageHeader } from '../components/ui/PageHeader'
import {
  WorkspaceErrorCard,
  WorkspaceResumeLookupForm,
} from '../components/workspace/WorkspaceResumeControls'
import {
  exportSavedVersionPdf,
  extractBlobApiErrorMessage,
} from '../services/api'
import type { ResumeVersionSummary } from '../types/tailoring'
import { triggerBlobDownload } from '../utils/fileDownload'
import { useWorkspaceResume } from '../utils/useWorkspaceResume'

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

export function HistoryPage() {
  const {
    activeResumeId,
    listData,
    isLoading,
    effectiveError,
    manualResumeId,
    manualIdError,
    handleManualResumeIdChange,
    handleRetry,
    handleClearResumeContext,
    handleResumeIdSubmit,
  } = useWorkspaceResume()

  const [searchQuery, setSearchQuery] = useState('')
  const [downloadingVersionId, setDownloadingVersionId] = useState<
    string | null
  >(null)
  const [downloadError, setDownloadError] = useState<string | null>(null)

  const filteredVersions = useMemo(() => {
    const versions = listData?.versions ?? []
    const query = searchQuery.trim().toLowerCase()
    if (!query) return versions
    return versions.filter((ver) => {
      const title = (ver.job_title ?? '').toLowerCase()
      const company = (ver.company_name ?? '').toLowerCase()
      const versionLabel = `v${ver.version_number}`
      return (
        title.includes(query) ||
        company.includes(query) ||
        versionLabel.includes(query)
      )
    })
  }, [listData, searchQuery])

  const hasActiveFilter = searchQuery.trim().length > 0

  const handleDownloadVersionPdf = async (version: ResumeVersionSummary) => {
    if (!activeResumeId || downloadingVersionId) return
    setDownloadError(null)
    setDownloadingVersionId(version.id)
    try {
      const pdfBlob = await exportSavedVersionPdf(activeResumeId, version.id)
      triggerBlobDownload(
        pdfBlob,
        `tailored_resume_v${version.version_number}.pdf`,
        'Received an empty PDF document.',
      )
    } catch (err) {
      const parsed = await extractBlobApiErrorMessage(
        err,
        'Unable to export saved version PDF.',
      )
      setDownloadError(parsed.message)
    } finally {
      setDownloadingVersionId(null)
    }
  }

  return (
    <div className="space-y-8">
      <PageHeader
        title="Saved Version History"
        description={
          listData
            ? `Persisted saved snapshots for ${listData.original_filename}.`
            : 'Inspect and export persisted resume versions for an active resume.'
        }
        actions={
          <div className="flex flex-wrap items-center gap-2.5">
            {activeResumeId && (
              <Button
                variant="outline"
                size="md"
                leftIcon={<RotateCcw className="h-4 w-4" />}
                onClick={handleClearResumeContext}
              >
                Switch Resume
              </Button>
            )}
            <Link
              to="/analyze"
              className={getButtonClassName({ variant: 'primary', size: 'md' })}
            >
              <ScanSearch className="h-4 w-4" />
              <span>Analyze Resume</span>
            </Link>
          </div>
        }
      />

      {isLoading && (
        <Card padding="lg">
          <Loading
            fullPage
            size="lg"
            label="Loading persisted resume version history..."
          />
        </Card>
      )}

      {!isLoading && effectiveError && (
        <WorkspaceErrorCard
          error={effectiveError}
          activeResumeId={activeResumeId}
          defaultTitle="Unable to load saved version history"
          onRetry={handleRetry}
          onClear={handleClearResumeContext}
        />
      )}

      {!isLoading && !effectiveError && !listData && (
        <Card padding="lg" className="space-y-6">
          <EmptyState
            icon={<History className="h-6 w-6" />}
            title="No active resume selected"
            description="Persisted history shows saved versions for an uploaded resume. Upload a resume or enter an existing resume UUID below."
            action={
              <Link
                to="/analyze"
                className={getButtonClassName({
                  variant: 'primary',
                  size: 'md',
                })}
              >
                <span>Analyze Your Resume</span>
                <ArrowRight className="h-4 w-4" />
              </Link>
            }
          />
          <WorkspaceResumeLookupForm
            inputId="history-lookup-id"
            value={manualResumeId}
            error={manualIdError}
            onChange={handleManualResumeIdChange}
            onSubmit={handleResumeIdSubmit}
          />
        </Card>
      )}

      {!isLoading && !effectiveError && listData && activeResumeId && (
        <>
          {downloadError && (
            <div
              role="alert"
              className="flex items-start justify-between gap-3 rounded-xl border border-error/30 bg-error-soft px-4 py-3 text-xs text-error"
            >
              <div className="flex items-start gap-2.5">
                <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />
                <span>{downloadError}</span>
              </div>
              <button
                type="button"
                onClick={() => setDownloadError(null)}
                className="font-semibold underline cursor-pointer"
              >
                Dismiss
              </button>
            </div>
          )}

          {listData.versions.length > 0 && (
            <Card padding="md">
              <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
                <div className="relative flex-1">
                  <Search className="pointer-events-none absolute left-3.5 top-1/2 h-4 w-4 -translate-y-1/2 text-ink-muted" />
                  <input
                    type="search"
                    value={searchQuery}
                    onChange={(e) => setSearchQuery(e.target.value)}
                    placeholder="Filter saved versions by job title, company, or v1..."
                    aria-label="Filter saved versions"
                    className="h-10 w-full rounded-xl border border-line bg-canvas pl-10 pr-4 text-sm text-ink placeholder:text-ink-muted/70 transition-colors focus:border-brand focus:outline-none focus:ring-2 focus:ring-brand/20"
                  />
                </div>
                <Link
                  to={`/resumes/${encodeURIComponent(activeResumeId)}/versions`}
                  className={getButtonClassName({
                    variant: 'outline',
                    size: 'md',
                  })}
                >
                  <span>Full Version Comparison</span>
                  <ArrowRight className="h-4 w-4" />
                </Link>
              </div>
            </Card>
          )}

          {listData.versions.length === 0 ? (
            <Card padding="lg">
              <EmptyState
                icon={<History className="h-6 w-6" />}
                title="No saved versions for this resume yet"
                description="Generate a tailored preview and click Save Version to persist snapshots here."
                action={
                  <Link
                    to={`/resumes/${encodeURIComponent(activeResumeId)}/preview`}
                    className={getButtonClassName({
                      variant: 'primary',
                      size: 'md',
                    })}
                  >
                    <Sparkles className="h-4 w-4" />
                    <span>Open Tailored Preview</span>
                  </Link>
                }
              />
            </Card>
          ) : filteredVersions.length === 0 ? (
            <Card padding="lg">
              <EmptyState
                icon={<History className="h-6 w-6" />}
                title="No matching saved versions"
                description="Clear the filter to view all persisted versions for this resume."
                action={
                  hasActiveFilter ? (
                    <Button
                      variant="outline"
                      size="md"
                      onClick={() => setSearchQuery('')}
                    >
                      Clear Filter
                    </Button>
                  ) : undefined
                }
              />
            </Card>
          ) : (
            <Card padding="none" className="overflow-hidden">
              <div className="overflow-x-auto">
                <table className="w-full text-left text-sm">
                  <thead className="border-b border-line bg-surface-secondary/60 text-xs font-semibold uppercase tracking-wider text-ink-muted">
                    <tr>
                      <th className="px-6 py-3.5">Version</th>
                      <th className="px-6 py-3.5">Target Role / Company</th>
                      <th className="px-6 py-3.5">ATS Score</th>
                      <th className="px-6 py-3.5">Review Status</th>
                      <th className="px-6 py-3.5">Created</th>
                      <th className="px-6 py-3.5 text-right">Actions</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-line">
                    {filteredVersions.map((ver) => (
                      <tr
                        key={ver.id}
                        className="transition-colors hover:bg-surface-secondary/40"
                      >
                        <td className="px-6 py-4">
                          <Badge tone="brand">v{ver.version_number}</Badge>
                        </td>
                        <td className="px-6 py-4">
                          <p className="font-medium text-ink">
                            {ver.job_title || 'Tailored Resume Snapshot'}
                          </p>
                          {ver.company_name && (
                            <p className="text-xs text-ink-muted">
                              {ver.company_name}
                            </p>
                          )}
                        </td>
                        <td className="px-6 py-4">
                          {typeof ver.ats_score === 'number' ? (
                            <Badge tone="neutral">{ver.ats_score}%</Badge>
                          ) : (
                            <span className="text-xs text-ink-muted">
                              Not recorded
                            </span>
                          )}
                        </td>
                        <td className="px-6 py-4">
                          <Badge
                            tone={
                              ver.review_status === 'approved_by_user'
                                ? 'success'
                                : 'warning'
                            }
                          >
                            {ver.review_status === 'approved_by_user'
                              ? 'Approved'
                              : 'Pending Review'}
                          </Badge>
                        </td>
                        <td className="px-6 py-4 text-xs text-ink-muted">
                          {formatTimestamp(ver.created_at)}
                        </td>
                        <td className="px-6 py-4 text-right">
                          <div className="inline-flex items-center gap-2">
                            <Link
                              to={`/resumes/${encodeURIComponent(activeResumeId)}/preview?versionId=${encodeURIComponent(ver.id)}`}
                              className={getButtonClassName({
                                variant: 'outline',
                                size: 'sm',
                              })}
                            >
                              <Eye className="h-3.5 w-3.5" />
                              <span>View Version</span>
                            </Link>
                            <Button
                              variant="secondary"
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
                          </div>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </Card>
          )}
        </>
      )}
    </div>
  )
}
