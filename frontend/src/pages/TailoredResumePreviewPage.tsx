import { useCallback, useEffect, useMemo, useState, type FormEvent } from 'react'
import {
  AlertCircle,
  ArrowLeft,
  CheckCircle2,
  FileWarning,
  Info,
  RotateCcw,
  ShieldAlert,
} from 'lucide-react'
import { Link, useLocation, useNavigate, useParams } from 'react-router-dom'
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
import { extractApiErrorMessage, tailorResumeById } from '../services/api'
import type {
  PreviewLocationState,
  TailoredResumeData,
} from '../types/tailoring'
import {
  createEditableDraft,
  hasDraftEdits,
  type EditableTailoredResume,
} from '../utils/tailoringPreviewState'

const UUID_RE =
  /^[0-9a-f]{8}-[0-9a-f]{4}-[1-5][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/i

export function TailoredResumePreviewPage() {
  const { resumeId = '' } = useParams<{ resumeId: string }>()
  const location = useLocation()
  const navigate = useNavigate()
  const locationState = (location.state as PreviewLocationState | null) ?? null

  const [jobTitle, setJobTitle] = useState(locationState?.jobTitle ?? '')
  const [companyName, setCompanyName] = useState(
    locationState?.companyName ?? '',
  )
  const [jdInput, setJdInput] = useState(
    locationState?.jobDescriptionText ?? '',
  )
  const [jdInputError, setJdInputError] = useState('')

  const [originalTailoring, setOriginalTailoring] =
    useState<TailoredResumeData | null>(locationState?.initialTailoring ?? null)
  const [draft, setDraft] = useState<EditableTailoredResume | null>(() =>
    locationState?.initialTailoring
      ? createEditableDraft(locationState.initialTailoring)
      : null,
  )

  const [isLoading, setIsLoading] = useState<boolean>(
    Boolean(
      resumeId &&
        UUID_RE.test(resumeId) &&
        locationState?.jobDescriptionText &&
        !locationState?.initialTailoring,
    ),
  )
  const [errorState, setErrorState] = useState<{
    message: string
    statusCode?: number
  } | null>(null)

  const [isResetModalOpen, setIsResetModalOpen] = useState(false)
  const [isLeaveModalOpen, setIsLeaveModalOpen] = useState(false)

  const isResumeIdValid = UUID_RE.test(resumeId)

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
        setOriginalTailoring(response.data)
        setDraft(createEditableDraft(response.data))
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
    if (!isResumeIdValid || locationState?.initialTailoring) {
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
        setOriginalTailoring(response.data)
        setDraft(createEditableDraft(response.data))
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
    locationState?.initialTailoring,
    locationState?.jobDescriptionText,
  ])

  const effectiveErrorState = !isResumeIdValid
    ? {
        message: 'The provided resume ID is not a valid UUID.',
        statusCode: 422,
      }
    : errorState

  const hasUnsavedChanges = useMemo(() => {
    if (!originalTailoring || !draft) return false
    return hasDraftEdits(originalTailoring, draft)
  }, [originalTailoring, draft])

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

  const headerContext = [jobTitle, companyName].filter(Boolean).join(' · ')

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

            {draft && originalTailoring && (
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
                      : 'primary'
                  }
                  size="md"
                  leftIcon={<CheckCircle2 className="h-4 w-4" />}
                  onClick={handleToggleReviewConfirmed}
                >
                  {draft.reviewStatus === 'approved_by_user'
                    ? 'Review Confirmed'
                    : 'Confirm Review'}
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
