import { useCallback, useEffect, useMemo, useState, type FormEvent } from 'react'
import {
  AlertCircle,
  ArrowLeft,
  CheckCircle2,
  Download,
  FileWarning,
  History,
  Info,
  RotateCcw,
  Save,
  ShieldAlert,
} from 'lucide-react'
import {
  Link,
  useLocation,
  useNavigate,
  useParams,
  useSearchParams,
} from 'react-router-dom'
import { ChangeExplanationsPanel } from '../components/preview/ChangeExplanationsPanel'
import { MissingSkillsPanel } from '../components/preview/MissingSkillsPanel'
import { ResumeDocumentPreview } from '../components/preview/ResumeDocumentPreview'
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
import { Input, Textarea } from '../components/ui/FormControls'
import { Loading } from '../components/ui/Loading'
import { Modal } from '../components/ui/Modal'
import { PageHeader } from '../components/ui/PageHeader'
import {
  calculateResumeAtsScore,
  exportTailoredResumePdf,
  extractApiErrorMessage,
  extractBlobApiErrorMessage,
  getResumeVersion,
  saveResumeVersion,
  tailorResumeById,
  updateResumeVersion,
} from '../services/api'
import type {
  PreviewLocationState,
  ResumeVersionDetailData,
  ReviewStatus,
  TailoredResumeData,
} from '../types/tailoring'
import {
  buildPdfExportPayload,
  createDraftFromSavedVersion,
  createEditableDraft,
  hasDraftEdits,
  hasSavedDraftEdits,
  type EditableTailoredResume,
} from '../utils/tailoringPreviewState'

const UUID_RE =
  /^[0-9a-f]{8}-[0-9a-f]{4}-[1-5][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/i

export function TailoredResumePreviewPage() {
  const { resumeId = '' } = useParams<{ resumeId: string }>()
  const [searchParams, setSearchParams] = useSearchParams()
  const location = useLocation()
  const navigate = useNavigate()
  const locationState = (location.state as PreviewLocationState | null) ?? null
  const versionIdParam =
    searchParams.get('versionId') || locationState?.versionId || ''

  const [jobTitle, setJobTitle] = useState(locationState?.jobTitle ?? '')
  const [companyName, setCompanyName] = useState(
    locationState?.companyName ?? '',
  )
  const [jdInput, setJdInput] = useState(
    locationState?.jobDescriptionText ?? '',
  )
  const [atsScore, setAtsScore] = useState<number | null>(
    locationState?.atsScore ?? null,
  )
  const [jdInputError, setJdInputError] = useState('')

  const [originalTailoring, setOriginalTailoring] =
    useState<TailoredResumeData | null>(locationState?.initialTailoring ?? null)
  const [loadedSavedVersion, setLoadedSavedVersion] =
    useState<ResumeVersionDetailData | null>(null)
  const [draft, setDraft] = useState<EditableTailoredResume | null>(() =>
    locationState?.initialTailoring
      ? createEditableDraft(locationState.initialTailoring)
      : null,
  )

  const isResumeIdValid = UUID_RE.test(resumeId)
  const isVersionIdValid = !versionIdParam || UUID_RE.test(versionIdParam)

  const [isLoading, setIsLoading] = useState<boolean>(
    Boolean(
      resumeId &&
        isResumeIdValid &&
        isVersionIdValid &&
        ((versionIdParam && !locationState?.initialTailoring) ||
          (locationState?.jobDescriptionText && !locationState?.initialTailoring)),
    ),
  )
  const [errorState, setErrorState] = useState<{
    message: string
    statusCode?: number
  } | null>(null)

  const [isResetModalOpen, setIsResetModalOpen] = useState(false)
  const [isLeaveModalOpen, setIsLeaveModalOpen] = useState(false)
  const [isExportingPdf, setIsExportingPdf] = useState(false)
  const [exportError, setExportError] = useState<string | null>(null)

  const [isSavingVersion, setIsSavingVersion] = useState(false)
  const [saveError, setSaveError] = useState<string | null>(null)
  const [saveSuccess, setSaveSuccess] = useState<{
    versionNumber: number
    reviewStatus: ReviewStatus
    isUpdate: boolean
  } | null>(null)

  const runTailorRequest = useCallback(
    async (
      targetId: string,
      jobDescriptionText: string,
      isStillMounted: () => boolean = () => true,
    ) => {
      try {
        const response = await tailorResumeById(targetId, jobDescriptionText)
        if (!isStillMounted()) return
        if (
          !response?.success ||
          !response?.data?.summary ||
          !response?.data?.skills
        ) {
          throw new Error('Received an unexpected tailoring response format.')
        }
        setErrorState(null)
        setLoadedSavedVersion(null)
        setOriginalTailoring(response.data)
        setDraft(createEditableDraft(response.data))
        if (typeof calculateResumeAtsScore === 'function') {
          void calculateResumeAtsScore(targetId, jobDescriptionText)
            .then((score) => {
              if (isStillMounted() && score !== null) {
                setAtsScore(score)
              }
            })
            .catch(() => undefined)
        }
      } catch (err) {
        if (!isStillMounted()) return
        const parsed = extractApiErrorMessage(
          err,
          'Unable to generate tailored resume preview.',
        )
        setErrorState(parsed)
      } finally {
        if (isStillMounted()) {
          setIsLoading(false)
        }
      }
    },
    [],
  )

  const triggerManualTailor = useCallback(
    (targetId: string, jobDescriptionText: string) => {
      setIsLoading(true)
      setErrorState(null)
      void runTailorRequest(targetId, jobDescriptionText)
    },
    [runTailorRequest],
  )

  useEffect(() => {
    if (!isResumeIdValid || !isVersionIdValid) {
      return
    }

    if (versionIdParam) {
      let active = true
      getResumeVersion(resumeId, versionIdParam)
        .then((response) => {
          if (!active) return
          const ver = response.data
          setErrorState(null)
          setOriginalTailoring(null)
          setLoadedSavedVersion(ver)
          setJobTitle(ver.job_title ?? '')
          setCompanyName(ver.company_name ?? '')
          setJdInput(ver.job_description_snapshot ?? '')
          setAtsScore(ver.ats_score ?? null)
          setDraft(
            createDraftFromSavedVersion(
              resumeId,
              `tailored_resume_v${ver.version_number}.pdf`,
              ver,
            ),
          )
        })
        .catch((err) => {
          if (!active) return
          const parsed = extractApiErrorMessage(
            err,
            'Unable to load saved resume version.',
          )
          setErrorState(parsed)
        })
        .finally(() => {
          if (active) {
            setIsLoading(false)
          }
        })

      return () => {
        active = false
      }
    }

    if (locationState?.initialTailoring) {
      return
    }

    const jdText = locationState?.jobDescriptionText?.trim()
    if (!jdText) {
      return
    }

    let active = true
    tailorResumeById(resumeId, locationState?.jobDescriptionText ?? jdText)
      .then((response) => {
        if (!active) return
        if (
          !response?.success ||
          !response?.data?.summary ||
          !response?.data?.skills
        ) {
          throw new Error('Received an unexpected tailoring response format.')
        }
        setErrorState(null)
        setLoadedSavedVersion(null)
        setOriginalTailoring(response.data)
        setDraft(createEditableDraft(response.data))
        if (typeof calculateResumeAtsScore === 'function') {
          void calculateResumeAtsScore(
            resumeId,
            locationState?.jobDescriptionText ?? jdText,
          )
            .then((score) => {
              if (active && score !== null) {
                setAtsScore(score)
              }
            })
            .catch(() => undefined)
        }
      })
      .catch((err) => {
        if (!active) return
        const parsed = extractApiErrorMessage(
          err,
          'Unable to generate tailored resume preview.',
        )
        setErrorState(parsed)
      })
      .finally(() => {
        if (active) {
          setIsLoading(false)
        }
      })

    return () => {
      active = false
    }
  }, [
    resumeId,
    isResumeIdValid,
    isVersionIdValid,
    versionIdParam,
    locationState?.initialTailoring,
    locationState?.jobDescriptionText,
  ])

  const effectiveErrorState = !isResumeIdValid
    ? {
        message: 'The provided resume ID is not a valid UUID.',
        statusCode: 422,
      }
    : !isVersionIdValid
      ? {
          message: 'The provided version ID is not a valid UUID.',
          statusCode: 422,
        }
      : errorState

  const hasUnsavedChanges = useMemo(() => {
    if (!draft) return false
    if (loadedSavedVersion) {
      return hasSavedDraftEdits(loadedSavedVersion, draft)
    }
    if (!originalTailoring) return false
    return hasDraftEdits(originalTailoring, draft)
  }, [originalTailoring, loadedSavedVersion, draft])

  useEffect(() => {
    if (!hasUnsavedChanges) return
    const handleBeforeUnload = (event: BeforeUnloadEvent) => {
      event.preventDefault()
      event.returnValue = ''
    }
    window.addEventListener('beforeunload', handleBeforeUnload)
    return () => window.removeEventListener('beforeunload', handleBeforeUnload)
  }, [hasUnsavedChanges])

  const handleConfirmReset = () => {
    if (loadedSavedVersion) {
      setDraft(
        createDraftFromSavedVersion(
          resumeId,
          `tailored_resume_v${loadedSavedVersion.version_number}.pdf`,
          loadedSavedVersion,
        ),
      )
      setIsResetModalOpen(false)
      return
    }
    if (!originalTailoring) return
    setDraft(createEditableDraft(originalTailoring))
    setIsResetModalOpen(false)
  }

  const handleToggleReviewConfirmed = () => {
    setDraft((prev) => {
      if (!prev) return prev
      return {
        ...prev,
        reviewStatus:
          prev.reviewStatus === 'approved_by_user'
            ? 'pending_user_review'
            : 'approved_by_user',
      }
    })
  }

  const handleDownloadPdf = async () => {
    if (!draft || !isResumeIdValid || isExportingPdf) return

    const payload = buildPdfExportPayload(draft)
    const hasRenderableContent = Boolean(
      payload.summary ||
        payload.technical_skills.length ||
        payload.soft_skills.length ||
        payload.work_experience.length ||
        payload.internships.length ||
        payload.projects.length ||
        payload.education ||
        payload.certifications,
    )

    if (!hasRenderableContent) {
      setExportError(
        'Cannot export an empty resume. Keep or add at least one populated section.',
      )
      return
    }

    setExportError(null)
    setIsExportingPdf(true)

    try {
      const pdfBlob = await exportTailoredResumePdf(resumeId, payload)
      if (!(pdfBlob instanceof Blob) || pdfBlob.size === 0) {
        throw new Error('Received an empty PDF document from the server.')
      }

      const objectUrl = URL.createObjectURL(pdfBlob)
      try {
        const anchor = document.createElement('a')
        anchor.href = objectUrl
        anchor.download = 'tailored_resume.pdf'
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
        'Unable to export tailored resume PDF. Please try again.',
      )
      setExportError(parsed.message)
    } finally {
      setIsExportingPdf(false)
    }
  }

  const handlePersistVersion = async (mode: 'new' | 'update') => {
    if (!draft || !isResumeIdValid || isSavingVersion) return

    const exportDraft = buildPdfExportPayload(draft)
    const hasRenderableContent = Boolean(
      exportDraft.summary ||
        exportDraft.technical_skills.length ||
        exportDraft.soft_skills.length ||
        exportDraft.work_experience.length ||
        exportDraft.internships.length ||
        exportDraft.projects.length ||
        exportDraft.education ||
        exportDraft.certifications,
    )
    if (!hasRenderableContent) {
      setSaveError(
        'Cannot save an empty resume version. Keep or add at least one populated section.',
      )
      return
    }

    setSaveError(null)
    setSaveSuccess(null)
    setIsSavingVersion(true)

    const versionPayload = {
      draft: exportDraft,
      job_title: jobTitle.trim() || null,
      company_name: companyName.trim() || null,
      job_description_snapshot: jdInput.trim() || null,
      ats_score: atsScore,
      review_status: draft.reviewStatus,
    }

    try {
      if (mode === 'update' && loadedSavedVersion) {
        const res = await updateResumeVersion(
          resumeId,
          loadedSavedVersion.id,
          versionPayload,
        )
        setLoadedSavedVersion(res.data)
        setSaveSuccess({
          versionNumber: res.data.version_number,
          reviewStatus: res.data.review_status,
          isUpdate: true,
        })
      } else {
        const res = await saveResumeVersion(resumeId, versionPayload)
        setSaveSuccess({
          versionNumber: res.data.version_number,
          reviewStatus: res.data.review_status,
          isUpdate: false,
        })
        if (loadedSavedVersion) {
          setLoadedSavedVersion(res.data)
          setSearchParams({ versionId: res.data.id }, { replace: true })
        }
      }
    } catch (err) {
      const parsed = extractApiErrorMessage(
        err,
        'Unable to save resume version. Please try again.',
      )
      setSaveError(parsed.message)
    } finally {
      setIsSavingVersion(false)
    }
  }

  const handleBackNavigation = () => {
    if (hasUnsavedChanges) {
      setIsLeaveModalOpen(true)
      return
    }
    navigate('/analyze')
  }

  const handleManualJdSubmit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault()
    if (!jdInput.trim()) {
      setJdInputError(
        'Please paste a target job description to generate the tailored preview.',
      )
      return
    }
    setJdInputError('')
    triggerManualTailor(resumeId, jdInput)
  }

  const headerContext = [
    loadedSavedVersion ? `Version v${loadedSavedVersion.version_number}` : null,
    jobTitle,
    companyName,
  ]
    .filter(Boolean)
    .join(' · ')

  return (
    <div className="space-y-6">
      <PageHeader
        title="Tailored Resume Preview"
        badge={
          draft
            ? draft.reviewStatus === 'approved_by_user'
              ? 'Review Confirmed'
              : 'Pending User Review'
            : undefined
        }
        description={
          headerContext
            ? `Review and refine tailored content for ${headerContext}.`
            : 'Review, edit, and verify tailored resume content before finalizing.'
        }
        actions={
          <div className="flex flex-wrap items-center gap-2.5">
            <Button
              variant="outline"
              size="md"
              leftIcon={<ArrowLeft className="h-4 w-4" />}
              onClick={handleBackNavigation}
            >
              Back to Analyze
            </Button>

            {isResumeIdValid && (
              <Link
                to={`/resumes/${resumeId}/versions`}
                className={getButtonClassName({
                  variant: 'outline',
                  size: 'md',
                })}
              >
                <History className="h-4 w-4" />
                <span>Version History</span>
              </Link>
            )}

            {draft && (originalTailoring || loadedSavedVersion) && (
              <>
                <Button
                  variant="outline"
                  size="md"
                  disabled={!hasUnsavedChanges}
                  leftIcon={<RotateCcw className="h-4 w-4" />}
                  onClick={() => setIsResetModalOpen(true)}
                >
                  Reset Changes
                </Button>

                <Button
                  variant={
                    draft.reviewStatus === 'approved_by_user'
                      ? 'secondary'
                      : 'outline'
                  }
                  size="md"
                  leftIcon={<CheckCircle2 className="h-4 w-4" />}
                  onClick={handleToggleReviewConfirmed}
                >
                  {draft.reviewStatus === 'approved_by_user'
                    ? 'Review Confirmed'
                    : 'Confirm Review'}
                </Button>

                {loadedSavedVersion ? (
                  <>
                    <Button
                      variant="secondary"
                      size="md"
                      isLoading={isSavingVersion}
                      disabled={isSavingVersion}
                      leftIcon={<Save className="h-4 w-4" />}
                      onClick={() => {
                        void handlePersistVersion('update')
                      }}
                    >
                      {isSavingVersion
                        ? 'Updating Version...'
                        : `Update Version v${loadedSavedVersion.version_number}`}
                    </Button>
                    <Button
                      variant="outline"
                      size="md"
                      disabled={isSavingVersion}
                      leftIcon={<Save className="h-4 w-4" />}
                      onClick={() => {
                        void handlePersistVersion('new')
                      }}
                    >
                      Save as New Version
                    </Button>
                  </>
                ) : (
                  <Button
                    variant="secondary"
                    size="md"
                    isLoading={isSavingVersion}
                    disabled={isSavingVersion}
                    leftIcon={<Save className="h-4 w-4" />}
                    onClick={() => {
                      void handlePersistVersion('new')
                    }}
                  >
                    {isSavingVersion ? 'Saving Version...' : 'Save Version'}
                  </Button>
                )}

                <Button
                  variant="primary"
                  size="md"
                  isLoading={isExportingPdf}
                  disabled={isExportingPdf}
                  leftIcon={<Download className="h-4 w-4" />}
                  onClick={() => {
                    void handleDownloadPdf()
                  }}
                >
                  {isExportingPdf ? 'Generating PDF...' : 'Download PDF'}
                </Button>
              </>
            )}
          </div>
        }
      />

      {/* Loading State */}
      {isLoading && (
        <Card padding="lg">
          <Loading
            fullPage
            size="lg"
            label="Generating tailored resume preview from verified resume data..."
          />
        </Card>
      )}

      {/* Error State (Invalid UUID, Not Found/Expired, Backend Failure) */}
      {!isLoading && effectiveErrorState && (
        <Card padding="lg">
          <div className="flex flex-col items-start gap-4 sm:flex-row sm:items-center sm:justify-between">
            <div className="flex items-start gap-3.5">
              <div className="flex h-11 w-11 shrink-0 items-center justify-center rounded-2xl bg-error-soft text-error">
                <FileWarning className="h-5 w-5" />
              </div>
              <div>
                <h2 className="text-base font-semibold text-ink">
                  {effectiveErrorState.statusCode === 404
                    ? 'Resume not found or session expired'
                    : effectiveErrorState.statusCode === 422
                      ? 'Invalid preview request'
                      : 'Unable to load tailored resume preview'}
                </h2>
                <p className="mt-1 text-sm text-ink-muted">
                  {effectiveErrorState.message}
                  {effectiveErrorState.statusCode === 404 &&
                    ' Uploaded resumes are held in temporary in-memory storage and clear if the backend restarts.'}
                </p>
              </div>
            </div>

            <div className="flex shrink-0 items-center gap-2.5">
              {isResumeIdValid && jdInput.trim() && (
                <Button
                  variant="outline"
                  size="sm"
                  onClick={() => triggerManualTailor(resumeId, jdInput)}
                >
                  Retry
                </Button>
              )}
              <Link
                to="/analyze"
                className={getButtonClassName({
                  variant: 'primary',
                  size: 'sm',
                })}
              >
                Upload &amp; Analyze Again
              </Link>
            </div>
          </div>
        </Card>
      )}

      {/* Direct Visit Without JD Context */}
      {!isLoading && !effectiveErrorState && !draft && isResumeIdValid && (
        <Card padding="lg">
          <CardHeader>
            <CardTitle>Provide Target Job Description</CardTitle>
            <CardDescription>
              Enter the job description for resume{' '}
              <code className="rounded bg-surface-secondary px-1.5 py-0.5 text-xs text-ink">
                {resumeId}
              </code>{' '}
              to generate an editable tailored preview.
            </CardDescription>
          </CardHeader>
          <CardContent>
            <form
              onSubmit={handleManualJdSubmit}
              noValidate
              className="space-y-4"
            >
              <div className="grid gap-4 sm:grid-cols-2">
                <Input
                  id="preview-job-title"
                  label="Job Title (Optional)"
                  placeholder="e.g. Backend Engineer"
                  value={jobTitle}
                  onChange={(e) => setJobTitle(e.target.value)}
                />
                <Input
                  id="preview-company-name"
                  label="Company Name (Optional)"
                  placeholder="e.g. Acme Corp"
                  value={companyName}
                  onChange={(e) => setCompanyName(e.target.value)}
                />
              </div>

              <Textarea
                id="preview-jd-text"
                label="Job Description"
                rows={6}
                placeholder="Paste the job description requirements and responsibilities..."
                value={jdInput}
                error={jdInputError}
                onChange={(e) => {
                  setJdInput(e.target.value)
                  if (jdInputError) setJdInputError('')
                }}
              />

              <div className="flex justify-end gap-3">
                <Link
                  to="/analyze"
                  className={getButtonClassName({
                    variant: 'outline',
                    size: 'md',
                  })}
                >
                  Back to Analyze
                </Link>
                <Button type="submit" variant="primary" size="md">
                  Generate Tailored Preview
                </Button>
              </div>
            </form>
          </CardContent>
        </Card>
      )}

      {/* Main Tailored Resume Preview & Panels */}
      {!isLoading && !effectiveErrorState && draft && (
        <>
          {/* Visible Review Verification Reminder */}
          <div
            role="status"
            className={`flex flex-col gap-3 rounded-2xl border px-4 py-3.5 sm:flex-row sm:items-center sm:justify-between ${
              draft.reviewStatus === 'approved_by_user'
                ? 'border-success/30 bg-success-soft/70'
                : 'border-warning/30 bg-warning-soft/70'
            }`}
          >
            <div className="flex items-start gap-2.5">
              {draft.reviewStatus === 'approved_by_user' ? (
                <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-success" />
              ) : (
                <ShieldAlert className="mt-0.5 h-4 w-4 shrink-0 text-warning" />
              )}
              <div className="text-xs leading-relaxed text-ink">
                <p className="font-semibold">
                  Review all generated content carefully before using this
                  resume.
                </p>
                <p className="mt-0.5 text-ink-muted">
                  {draft.reviewStatus === 'approved_by_user'
                    ? 'You have confirmed your review for this session. Edits remain in memory only and are not permanently saved.'
                    : 'Status remains pending until you explicitly confirm your review. Edits are held in memory for this session only.'}
                </p>
              </div>
            </div>

            <Badge
              tone={
                draft.reviewStatus === 'approved_by_user'
                  ? 'success'
                  : 'warning'
              }
            >
              {draft.reviewStatus === 'approved_by_user'
                ? 'Confirmed by You'
                : 'Pending Review'}
            </Badge>
          </div>

          {/* Unsaved Session Edits Notice */}
          {hasUnsavedChanges && (
            <div
              role="note"
              className="flex items-start gap-2.5 rounded-xl border border-brand/30 bg-brand-soft px-4 py-3 text-xs text-ink"
            >
              <Info className="mt-0.5 h-4 w-4 shrink-0 text-brand" />
              <span>
                You have unsaved edits in this preview session. Changes are not
                permanently saved yet and will be lost if you leave or refresh.
              </span>
            </div>
          )}

          {/* Version Save Success Banner */}
          {saveSuccess && (
            <div
              role="status"
              className="flex flex-col gap-2 rounded-xl border border-success/30 bg-success-soft/80 px-4 py-3 text-xs text-ink sm:flex-row sm:items-center sm:justify-between"
            >
              <div className="flex items-start gap-2.5">
                <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-success" />
                <div>
                  <p className="font-semibold">
                    {saveSuccess.isUpdate
                      ? `Updated Version v${saveSuccess.versionNumber} successfully.`
                      : `Saved as Version v${saveSuccess.versionNumber}.`}
                  </p>
                  {saveSuccess.reviewStatus === 'pending_user_review' && (
                    <p className="mt-0.5 text-ink-muted">
                      Reminder: Review status remains Pending User Review until you
                      explicitly confirm your edits.
                    </p>
                  )}
                </div>
              </div>
              <Link
                to={`/resumes/${resumeId}/versions`}
                className={getButtonClassName({ variant: 'outline', size: 'sm' })}
              >
                View Version History
              </Link>
            </div>
          )}

          {/* Version Save Error Banner */}
          {saveError && (
            <div
              role="alert"
              className="flex items-start justify-between gap-3 rounded-xl border border-error/30 bg-error-soft px-4 py-3 text-xs text-ink"
            >
              <div className="flex items-start gap-2.5">
                <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-error" />
                <span>{saveError}</span>
              </div>
              <button
                type="button"
                onClick={() => setSaveError(null)}
                aria-label="Dismiss save version error"
                className="shrink-0 font-medium text-ink-muted hover:text-ink cursor-pointer"
              >
                Dismiss
              </button>
            </div>
          )}

          {/* PDF Export Error Banner */}
          {exportError && (
            <div
              role="alert"
              className="flex items-start justify-between gap-3 rounded-xl border border-error/30 bg-error-soft px-4 py-3 text-xs text-ink"
            >
              <div className="flex items-start gap-2.5">
                <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-error" />
                <span>{exportError}</span>
              </div>
              <button
                type="button"
                onClick={() => setExportError(null)}
                aria-label="Dismiss PDF export error"
                className="shrink-0 font-medium text-ink-muted hover:text-ink cursor-pointer"
              >
                Dismiss
              </button>
            </div>
          )}

          <div className="grid items-start gap-6 xl:grid-cols-12">
            {/* Left: Readable & Editable Resume Sheet */}
            <div className="xl:col-span-7">
              <ResumeDocumentPreview
                draft={draft}
                setDraft={setDraft}
                jobTitle={jobTitle || undefined}
                companyName={companyName || undefined}
              />
            </div>

            {/* Right: Missing Skills & Change Explanations Panels */}
            <aside className="space-y-6 xl:col-span-5">
              <MissingSkillsPanel missingSkills={draft.excludedMissingJdSkills} />
              <ChangeExplanationsPanel draft={draft} />
            </aside>
          </div>
        </>
      )}

      {/* Confirmation Modal for Reset Changes */}
      <Modal
        isOpen={isResetModalOpen}
        onClose={() => setIsResetModalOpen(false)}
        title="Reset all changes?"
        description="This will discard all edits made during this session and restore the original tailored output."
        footer={
          <>
            <Button
              variant="outline"
              size="sm"
              onClick={() => setIsResetModalOpen(false)}
            >
              Cancel
            </Button>
            <Button
              variant="danger"
              size="sm"
              onClick={handleConfirmReset}
            >
              Confirm Reset
            </Button>
          </>
        }
      >
        <div className="flex items-start gap-2.5 rounded-xl border border-warning/30 bg-warning-soft px-3.5 py-3 text-xs text-ink">
          <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-warning" />
          <span>
            Any added skills, edited bullets, or modified summary text will be
            reverted to the original generated draft.
          </span>
        </div>
      </Modal>

      {/* Confirmation Modal when Leaving with Unsaved Edits */}
      <Modal
        isOpen={isLeaveModalOpen}
        onClose={() => setIsLeaveModalOpen(false)}
        title="Leave with unsaved edits?"
        description="Edits in this preview are not permanently saved and will be lost if you navigate away."
        footer={
          <>
            <Button
              variant="outline"
              size="sm"
              onClick={() => setIsLeaveModalOpen(false)}
            >
              Stay on Preview
            </Button>
            <Button
              variant="danger"
              size="sm"
              onClick={() => {
                setIsLeaveModalOpen(false)
                navigate('/analyze')
              }}
            >
              Discard Edits &amp; Leave
            </Button>
          </>
        }
      >
        <p className="text-xs leading-relaxed text-ink-muted">
          You can remain on this page to continue reviewing or reset changes
          before leaving.
        </p>
      </Modal>
    </div>
  )
}
