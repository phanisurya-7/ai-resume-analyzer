import { useCallback, useEffect, useState, type FormEvent } from 'react'
import {
  ArrowRight,
  Award,
  CheckCircle2,
  ClipboardList,
  FileText,
  FileWarning,
  History,
  Layers,
  RefreshCw,
  RotateCcw,
  ScanSearch,
  Sparkles,
  UploadCloud,
} from 'lucide-react'
import { Link, useLocation, useSearchParams } from 'react-router-dom'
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
import { Input } from '../components/ui/FormControls'
import { Loading } from '../components/ui/Loading'
import { PageHeader } from '../components/ui/PageHeader'
import { StatCard } from '../components/ui/StatCard'
import {
  type ParsedApiError,
  extractApiErrorMessage,
  getApiErrorHeading,
  listResumeVersions,
} from '../services/api'
import type { ResumeVersionListData } from '../types/tailoring'
import {
  clearActiveResumeId,
  getActiveResumeId,
  setActiveResumeId,
} from '../utils/activeResumeContext'
import { isValidUuid } from '../utils/fileDownload'

interface DashboardLocationState {
  resumeId?: string
}

const GETTING_STARTED_STEPS = [
  {
    step: 'Step 1',
    title: 'Upload your PDF resume.',
    description:
      'Upload a text-based PDF resume (up to 5 MB and 15 pages) for deterministic analysis.',
    icon: UploadCloud,
  },
  {
    step: 'Step 2',
    title: 'Match against a target job description.',
    description:
      'Review ATS alignment, missing JD skills, and fact-preserving tailoring suggestions.',
    icon: ClipboardList,
  },
  {
    step: 'Step 3',
    title: 'Edit, export PDF, or save versions.',
    description:
      'Refine bullets inline, confirm accuracy review, download A4 PDFs, or persist snapshots.',
    icon: CheckCircle2,
  },
] as const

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

export function DashboardPage() {
  const [searchParams, setSearchParams] = useSearchParams()
  const location = useLocation()
  const locationState = (location.state as DashboardLocationState | null) ?? null

  const queryResumeId = searchParams.get('resumeId')?.trim() ?? ''
  const stateResumeId = locationState?.resumeId?.trim() ?? ''
  const sessionResumeId = getActiveResumeId() ?? ''

  const candidateResumeId = queryResumeId || stateResumeId || sessionResumeId
  const hasInvalidQueryResumeId =
    Boolean(queryResumeId) && !isValidUuid(queryResumeId)
  const activeResumeId = isValidUuid(candidateResumeId)
    ? candidateResumeId
    : ''

  const [listData, setListData] = useState<ResumeVersionListData | null>(null)
  const [isLoading, setIsLoading] = useState<boolean>(Boolean(activeResumeId))
  const [errorState, setErrorState] = useState<ParsedApiError | null>(null)

  const [manualResumeId, setManualResumeId] = useState('')
  const [manualIdError, setManualIdError] = useState('')

  const loadWorkspaceResume = useCallback(
    (targetId: string, isStillMounted: () => boolean = () => true) => {
      return listResumeVersions(targetId)
        .then((response) => {
          if (!isStillMounted()) return
          setListData(response.data)
          setErrorState(null)
          setActiveResumeId(targetId)
        })
        .catch((err) => {
          if (!isStillMounted()) return
          setListData(null)
          setErrorState(
            extractApiErrorMessage(
              err,
              'Unable to load saved workspace versions for this resume.',
            ),
          )
        })
        .finally(() => {
          if (isStillMounted()) {
            setIsLoading(false)
          }
        })
    },
    [],
  )

  useEffect(() => {
    if (!activeResumeId) {
      return
    }
    let active = true
    void loadWorkspaceResume(activeResumeId, () => active)
    return () => {
      active = false
    }
  }, [activeResumeId, loadWorkspaceResume])

  const handleRetry = () => {
    if (!activeResumeId || isLoading) return
    setIsLoading(true)
    setErrorState(null)
    void loadWorkspaceResume(activeResumeId)
  }

  const handleClearResumeContext = () => {
    clearActiveResumeId()
    setListData(null)
    setErrorState(null)
    setIsLoading(false)
    setManualIdError('')
    if (queryResumeId) {
      const next = new URLSearchParams(searchParams)
      next.delete('resumeId')
      setSearchParams(next, { replace: true })
    }
  }

  const handleResumeIdSubmit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault()
    const cleaned = manualResumeId.trim()
    if (!cleaned) {
      setManualIdError('Enter an existing resume UUID to load its workspace.')
      return
    }
    if (!isValidUuid(cleaned)) {
      setManualIdError('Please enter a valid resume UUID.')
      return
    }
    setManualIdError('')
    setIsLoading(true)
    setErrorState(null)
    setListData(null)
    setActiveResumeId(cleaned)
    setSearchParams({ resumeId: cleaned }, { replace: true })
    setManualResumeId('')
  }

  const effectiveError: ParsedApiError | null = hasInvalidQueryResumeId
    ? {
        message: 'The provided resumeId query parameter is not a valid UUID.',
        statusCode: 422,
      }
    : errorState

  const latestVersion = listData?.versions[0] ?? null
  const latestAtsScore =
    typeof latestVersion?.ats_score === 'number'
      ? `${latestVersion.ats_score}%`
      : 'Not recorded'
  const latestReviewLabel = latestVersion
    ? latestVersion.review_status === 'approved_by_user'
      ? 'Approved by User'
      : 'Pending Review'
    : 'No saved versions'

  return (
    <div className="space-y-8">
      <PageHeader
        title="Workspace Dashboard"
        description="Analyze PDF resumes, tailor drafts against job descriptions, and continue active workflows without requiring login."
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

      {/* Loading Active Resume */}
      {isLoading && (
        <Card padding="lg">
          <Loading
            fullPage
            size="lg"
            label="Loading workspace status and saved versions..."
          />
        </Card>
      )}

      {/* Error State when loading resume context */}
      {!isLoading && effectiveError && (
        <Card padding="lg">
          <div className="flex flex-col items-start gap-4 sm:flex-row sm:items-center sm:justify-between">
            <div className="flex items-start gap-3.5">
              <div className="flex h-11 w-11 shrink-0 items-center justify-center rounded-2xl bg-error-soft text-error">
                <FileWarning className="h-5 w-5" />
              </div>
              <div>
                <h2 className="text-base font-semibold text-ink">
                  {getApiErrorHeading(effectiveError, {
                    defaultTitle: 'Unable to load resume workspace',
                    notFoundTitle: 'Resume not found or expired',
                    validationTitle: 'Invalid resume identifier',
                  })}
                </h2>
                <p className="mt-1 text-sm text-ink-muted">
                  {effectiveError.message}
                </p>
              </div>
            </div>

            <div className="flex flex-wrap items-center gap-2.5">
              {activeResumeId && (
                <Button
                  variant="outline"
                  size="sm"
                  leftIcon={<RefreshCw className="h-3.5 w-3.5" />}
                  onClick={handleRetry}
                >
                  Retry
                </Button>
              )}
              <Button
                variant="ghost"
                size="sm"
                onClick={handleClearResumeContext}
              >
                Clear Selection
              </Button>
              <Link
                to="/analyze"
                className={getButtonClassName({ variant: 'primary', size: 'sm' })}
              >
                Upload New Resume
              </Link>
            </div>
          </div>
        </Card>
      )}

      {/* Real Workspace Overview when an active resume was retrieved cleanly */}
      {!isLoading && !effectiveError && listData && activeResumeId && (
        <>
          <section aria-label="Active resume summary">
            <div className="grid gap-5 sm:grid-cols-2 xl:grid-cols-4">
              <StatCard
                label="Active Resume"
                value={listData.original_filename}
                description={
                  listData.source_file_available
                    ? 'Source PDF available on server'
                    : 'Source PDF unavailable; saved versions remain intact'
                }
                tone="brand"
                icon={<FileText className="h-5 w-5" />}
              />

              <StatCard
                label="Saved Versions"
                value={listData.total_versions}
                description={
                  listData.total_versions === 1
                    ? '1 persisted snapshot'
                    : `${listData.total_versions} persisted snapshots`
                }
                tone="brand"
                icon={<Layers className="h-5 w-5" />}
              />

              <StatCard
                label="Latest Review Status"
                value={latestReviewLabel}
                description={
                  latestVersion
                    ? `Version v${latestVersion.version_number}`
                    : 'Save a version after reviewing preview'
                }
                tone={
                  latestVersion?.review_status === 'approved_by_user'
                    ? 'success'
                    : 'neutral'
                }
                icon={<CheckCircle2 className="h-5 w-5" />}
              />

              <StatCard
                label="Latest Saved ATS Score"
                value={latestAtsScore}
                description={
                  latestVersion?.ats_score !== null &&
                  latestVersion?.ats_score !== undefined
                    ? `Recorded on v${latestVersion.version_number}`
                    : 'Recorded when ATS scoring completes before saving'
                }
                tone={
                  typeof latestVersion?.ats_score === 'number'
                    ? 'success'
                    : 'neutral'
                }
                icon={<Award className="h-5 w-5" />}
              />
            </div>
          </section>

          <section aria-labelledby="quick-actions-heading" className="space-y-4">
            <div>
              <h2
                id="quick-actions-heading"
                className="text-[20px] font-semibold tracking-tight text-ink"
              >
                Continue Your Workflow
              </h2>
              <p className="text-sm text-ink-muted">
                Resume ID <code className="text-xs">{activeResumeId}</code> is
                active in this session.
              </p>
            </div>

            <div className="grid gap-5 md:grid-cols-3">
              <Link
                to={`/resumes/${encodeURIComponent(activeResumeId)}/preview`}
                className="group block focus:outline-none"
              >
                <Card
                  hoverable
                  padding="md"
                  className="flex h-full flex-col justify-between gap-4 group-focus-visible:ring-2 group-focus-visible:ring-brand"
                >
                  <div className="flex items-start justify-between gap-4">
                    <div className="flex h-11 w-11 shrink-0 items-center justify-center rounded-xl bg-brand-soft text-brand transition-transform duration-200 group-hover:scale-105">
                      <Sparkles className="h-5 w-5" />
                    </div>
                    <ArrowRight className="h-4 w-4 text-ink-muted transition-all duration-200 group-hover:translate-x-0.5 group-hover:text-brand" />
                  </div>
                  <div>
                    <h3 className="text-[16px] font-semibold text-ink transition-colors group-hover:text-brand">
                      Tailored Preview
                    </h3>
                    <p className="mt-1 text-sm leading-relaxed text-ink-muted">
                      Tailor against a job description, edit sections inline, and
                      export an A4 PDF.
                    </p>
                  </div>
                </Card>
              </Link>

              <Link
                to={`/resumes/${encodeURIComponent(activeResumeId)}/versions`}
                className="group block focus:outline-none"
              >
                <Card
                  hoverable
                  padding="md"
                  className="flex h-full flex-col justify-between gap-4 group-focus-visible:ring-2 group-focus-visible:ring-brand"
                >
                  <div className="flex items-start justify-between gap-4">
                    <div className="flex h-11 w-11 shrink-0 items-center justify-center rounded-xl bg-brand-soft text-brand transition-transform duration-200 group-hover:scale-105">
                      <History className="h-5 w-5" />
                    </div>
                    <ArrowRight className="h-4 w-4 text-ink-muted transition-all duration-200 group-hover:translate-x-0.5 group-hover:text-brand" />
                  </div>
                  <div>
                    <h3 className="text-[16px] font-semibold text-ink transition-colors group-hover:text-brand">
                      Version History ({listData.total_versions})
                    </h3>
                    <p className="mt-1 text-sm leading-relaxed text-ink-muted">
                      Inspect, compare, re-edit, or export saved resume
                      snapshots.
                    </p>
                  </div>
                </Card>
              </Link>

              <Link to="/analyze" className="group block focus:outline-none">
                <Card
                  hoverable
                  padding="md"
                  className="flex h-full flex-col justify-between gap-4 group-focus-visible:ring-2 group-focus-visible:ring-brand"
                >
                  <div className="flex items-start justify-between gap-4">
                    <div className="flex h-11 w-11 shrink-0 items-center justify-center rounded-xl bg-brand-soft text-brand transition-transform duration-200 group-hover:scale-105">
                      <UploadCloud className="h-5 w-5" />
                    </div>
                    <ArrowRight className="h-4 w-4 text-ink-muted transition-all duration-200 group-hover:translate-x-0.5 group-hover:text-brand" />
                  </div>
                  <div>
                    <h3 className="text-[16px] font-semibold text-ink transition-colors group-hover:text-brand">
                      Upload New Resume
                    </h3>
                    <p className="mt-1 text-sm leading-relaxed text-ink-muted">
                      Start a fresh upload and evaluation with a different PDF
                      resume.
                    </p>
                  </div>
                </Card>
              </Link>
            </div>
          </section>
        </>
      )}

      {/* Main Two-Column Section: Workflow Steps + Real Saved Versions or Honest Empty State */}
      {!isLoading && !effectiveError && (
        <div className="grid gap-6 lg:grid-cols-12">
          <section
            aria-labelledby="getting-started-heading"
            className="lg:col-span-5"
          >
            <Card padding="lg" className="h-full">
              <CardHeader>
                <div className="mb-2 inline-flex w-fit items-center gap-1.5 rounded-full bg-brand-soft px-2.5 py-1 text-xs font-semibold text-brand">
                  <Sparkles className="h-3.5 w-3.5" />
                  No-Login Workspace
                </div>
                <CardTitle id="getting-started-heading">
                  How your workspace works
                </CardTitle>
                <CardDescription>
                  Resumes and saved versions are addressed by server-generated
                  resume UUIDs without accounts or logins.
                </CardDescription>
              </CardHeader>

              <CardContent className="space-y-3.5">
                {GETTING_STARTED_STEPS.map((item) => {
                  const Icon = item.icon
                  return (
                    <div
                      key={item.step}
                      className="flex items-start gap-3.5 rounded-xl border border-line bg-canvas p-3.5 transition-colors hover:border-brand/40"
                    >
                      <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-surface text-brand shadow-xs ring-1 ring-line">
                        <Icon className="h-4 w-4" />
                      </div>
                      <div className="min-w-0">
                        <p className="text-[11px] font-semibold uppercase tracking-wider text-brand">
                          {item.step}
                        </p>
                        <p className="mt-0.5 text-sm font-semibold text-ink">
                          {item.title}
                        </p>
                        <p className="mt-1 text-xs leading-relaxed text-ink-muted">
                          {item.description}
                        </p>
                      </div>
                    </div>
                  )
                })}

                <div className="pt-2">
                  <Link
                    to="/analyze"
                    className={getButtonClassName({
                      variant: 'secondary',
                      size: 'md',
                      fullWidth: true,
                    })}
                  >
                    <span>Upload &amp; Analyze Resume</span>
                    <ArrowRight className="h-4 w-4" />
                  </Link>
                </div>
              </CardContent>
            </Card>
          </section>

          <section
            aria-labelledby="workspace-versions-heading"
            className="lg:col-span-7"
          >
            <Card padding="lg" className="flex h-full flex-col">
              <CardHeader>
                <div className="flex items-start justify-between gap-4">
                  <div>
                    <CardTitle id="workspace-versions-heading">
                      {listData
                        ? `Saved Versions for ${listData.original_filename}`
                        : 'Active Resume & Saved Versions'}
                    </CardTitle>
                    <CardDescription className="mt-1">
                      {listData
                        ? 'Persisted snapshots retrieved from your workspace database.'
                        : 'Upload a new resume or load an existing resume ID to view saved versions.'}
                    </CardDescription>
                  </div>
                  {listData && activeResumeId && (
                    <Link
                      to={`/resumes/${encodeURIComponent(activeResumeId)}/versions`}
                      className="inline-flex shrink-0 items-center gap-1 pt-0.5 text-xs font-semibold text-brand transition-opacity hover:opacity-80"
                    >
                      <span>Manage versions</span>
                      <ArrowRight className="h-3.5 w-3.5" />
                    </Link>
                  )}
                </div>
              </CardHeader>

              <CardContent className="flex flex-1 flex-col justify-between gap-6">
                {!listData ? (
                  <EmptyState
                    icon={<FileText className="h-6 w-6" />}
                    title="No active resume in this session"
                    description="Upload a PDF resume to inspect ATS compatibility and generate a tailored preview, or load an existing resume by its UUID below."
                    action={
                      <Link
                        to="/analyze"
                        className={getButtonClassName({
                          variant: 'primary',
                          size: 'md',
                        })}
                      >
                        <UploadCloud className="h-4 w-4" />
                        <span>Upload &amp; Analyze Resume</span>
                      </Link>
                    }
                  />
                ) : listData.versions.length === 0 ? (
                  <EmptyState
                    icon={<Layers className="h-6 w-6" />}
                    title="No saved versions for this resume yet"
                    description="Open the tailored preview to align this resume against a job description and click Save Version to persist a snapshot."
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
                ) : (
                  <ul className="divide-y divide-line">
                    {listData.versions.slice(0, 5).map((ver) => (
                      <li
                        key={ver.id}
                        className="flex flex-col gap-3 py-3.5 sm:flex-row sm:items-center sm:justify-between"
                      >
                        <div className="min-w-0 space-y-1">
                          <div className="flex flex-wrap items-center gap-2">
                            <Badge tone="brand">v{ver.version_number}</Badge>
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
                            {typeof ver.ats_score === 'number' && (
                              <Badge tone="neutral">
                                {ver.ats_score}% ATS
                              </Badge>
                            )}
                          </div>
                          <p className="truncate text-sm font-semibold text-ink">
                            {ver.job_title || 'Tailored Resume Snapshot'}
                            {ver.company_name ? ` · ${ver.company_name}` : ''}
                          </p>
                          <p className="text-xs text-ink-muted">
                            Updated {formatTimestamp(ver.updated_at)}
                          </p>
                        </div>

                        <div className="flex shrink-0 items-center gap-2">
                          <Link
                            to={`/resumes/${encodeURIComponent(activeResumeId)}/preview?versionId=${encodeURIComponent(ver.id)}`}
                            className={getButtonClassName({
                              variant: 'outline',
                              size: 'sm',
                            })}
                          >
                            <span>Open in Preview</span>
                            <ArrowRight className="h-3.5 w-3.5" />
                          </Link>
                        </div>
                      </li>
                    ))}
                  </ul>
                )}

                {!listData && (
                  <form
                    onSubmit={handleResumeIdSubmit}
                    noValidate
                    className="rounded-xl border border-line bg-canvas p-4"
                  >
                    <p className="text-xs font-semibold uppercase tracking-wider text-ink-muted">
                      Continue With Existing Resume ID
                    </p>
                    <div className="mt-2.5 flex flex-col gap-2.5 sm:flex-row sm:items-start">
                      <div className="flex-1">
                        <Input
                          id="dashboard-resume-id"
                          aria-label="Resume ID"
                          placeholder="Paste resume UUID (e.g. 11111111-1111-4111-8111-111111111111)"
                          value={manualResumeId}
                          onChange={(e) => {
                            setManualResumeId(e.target.value)
                            if (manualIdError) setManualIdError('')
                          }}
                          error={manualIdError || undefined}
                        />
                      </div>
                      <Button type="submit" variant="secondary" size="md">
                        Load Resume
                      </Button>
                    </div>
                  </form>
                )}
              </CardContent>
            </Card>
          </section>
        </div>
      )}
    </div>
  )
}
