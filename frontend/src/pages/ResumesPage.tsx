import {
  ArrowRight,
  FileText,
  FolderOpen,
  History,
  Layers,
  RotateCcw,
  Sparkles,
  UploadCloud,
} from 'lucide-react'
import { Link } from 'react-router-dom'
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
import { PageHeader } from '../components/ui/PageHeader'
import {
  WorkspaceErrorCard,
  WorkspaceResumeLookupForm,
} from '../components/workspace/WorkspaceResumeControls'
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

export function ResumesPage() {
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

  const latestVersion = listData?.versions[0] ?? null

  return (
    <div className="space-y-8">
      <PageHeader
        title="Active Resume Workspace"
        description="Inspect the active resume in this session, check saved versions, or load another resume by UUID."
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
              <UploadCloud className="h-4 w-4" />
              <span>Upload &amp; Analyze Resume</span>
            </Link>
          </div>
        }
      />

      {isLoading && (
        <Card padding="lg">
          <Loading
            fullPage
            size="lg"
            label="Loading active resume metadata and saved versions..."
          />
        </Card>
      )}

      {!isLoading && effectiveError && (
        <WorkspaceErrorCard
          error={effectiveError}
          activeResumeId={activeResumeId}
          defaultTitle="Unable to load resume workspace"
          onRetry={handleRetry}
          onClear={handleClearResumeContext}
        />
      )}

      {!isLoading && !effectiveError && !listData && (
        <Card padding="lg" className="space-y-6">
          <EmptyState
            icon={<FolderOpen className="h-6 w-6" />}
            title="No active resume selected"
            description="ResumeAI operates without login or a global resume directory. Upload a new PDF resume or enter an existing resume UUID below to continue."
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
          <WorkspaceResumeLookupForm
            inputId="resumes-lookup-id"
            value={manualResumeId}
            error={manualIdError}
            onChange={handleManualResumeIdChange}
            onSubmit={handleResumeIdSubmit}
          />
        </Card>
      )}

      {!isLoading && !effectiveError && listData && activeResumeId && (
        <Card padding="lg">
          <CardHeader>
            <div className="flex flex-col gap-4 sm:flex-row sm:items-start sm:justify-between">
              <div className="flex items-start gap-3.5">
                <div className="flex h-11 w-11 shrink-0 items-center justify-center rounded-2xl bg-brand-soft text-brand">
                  <FileText className="h-5 w-5" />
                </div>
                <div className="min-w-0">
                  <CardTitle className="break-words">
                    {listData.original_filename}
                  </CardTitle>
                  <CardDescription className="mt-1">
                    Resume ID:{' '}
                    <code className="text-xs text-ink">{listData.resume_id}</code>
                  </CardDescription>
                  <div className="mt-2.5 flex flex-wrap items-center gap-2">
                    <Badge
                      tone={
                        listData.source_file_available ? 'success' : 'warning'
                      }
                    >
                      {listData.source_file_available
                        ? 'Source PDF Available'
                        : 'Source PDF Unavailable (Versions Intact)'}
                    </Badge>
                    <Badge tone="brand">
                      {listData.total_versions}{' '}
                      {listData.total_versions === 1
                        ? 'Saved Version'
                        : 'Saved Versions'}
                    </Badge>
                  </div>
                </div>
              </div>

              <div className="flex flex-wrap items-center gap-2.5">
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
                <Link
                  to={`/resumes/${encodeURIComponent(activeResumeId)}/versions`}
                  className={getButtonClassName({
                    variant: 'outline',
                    size: 'md',
                  })}
                >
                  <History className="h-4 w-4" />
                  <span>View Version History</span>
                </Link>
              </div>
            </div>
          </CardHeader>

          <CardContent className="space-y-4">
            {latestVersion ? (
              <div className="flex flex-col gap-3 rounded-xl border border-line bg-canvas p-4 sm:flex-row sm:items-center sm:justify-between">
                <div className="space-y-1">
                  <p className="text-xs font-semibold uppercase tracking-wider text-ink-muted">
                    Latest Saved Snapshot
                  </p>
                  <div className="flex flex-wrap items-center gap-2">
                    <Badge tone="brand">v{latestVersion.version_number}</Badge>
                    <span className="text-sm font-semibold text-ink">
                      {latestVersion.job_title || 'Tailored Resume Snapshot'}
                      {latestVersion.company_name
                        ? ` · ${latestVersion.company_name}`
                        : ''}
                    </span>
                    {typeof latestVersion.ats_score === 'number' && (
                      <Badge tone="neutral">
                        {latestVersion.ats_score}% ATS
                      </Badge>
                    )}
                  </div>
                  <p className="text-xs text-ink-muted">
                    Updated {formatTimestamp(latestVersion.updated_at)}
                  </p>
                </div>

                <Link
                  to={`/resumes/${encodeURIComponent(activeResumeId)}/preview?versionId=${encodeURIComponent(latestVersion.id)}`}
                  className={getButtonClassName({
                    variant: 'secondary',
                    size: 'sm',
                  })}
                >
                  <span>Edit v{latestVersion.version_number}</span>
                  <ArrowRight className="h-3.5 w-3.5" />
                </Link>
              </div>
            ) : (
              <div className="flex items-start gap-3 rounded-xl border border-dashed border-line bg-canvas p-4 text-sm text-ink-muted">
                <Layers className="mt-0.5 h-4 w-4 shrink-0 text-brand" />
                <p>
                  No tailored versions have been saved for this resume yet.
                  Open Tailored Preview to align it with a target job
                  description and save your first snapshot.
                </p>
              </div>
            )}
          </CardContent>
        </Card>
      )}
    </div>
  )
}
