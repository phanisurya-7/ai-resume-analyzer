import {
  useRef,
  useState,
  type ChangeEvent,
  type DragEvent,
  type FormEvent,
} from 'react'
import {
  AlertCircle,
  ArrowRight,
  CheckCircle2,
  FileText,
  RotateCcw,
  ScanSearch,
  Trash2,
  UploadCloud,
} from 'lucide-react'
import { useNavigate } from 'react-router-dom'
import { Badge } from '../components/ui/Badge'
import { Button } from '../components/ui/Button'
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from '../components/ui/Card'
import { Input, Textarea } from '../components/ui/FormControls'
import { Loading } from '../components/ui/Loading'
import { PageHeader } from '../components/ui/PageHeader'
import { extractApiErrorMessage, uploadResumePdf } from '../services/api'
import { setActiveResumeId } from '../utils/activeResumeContext'

const MAX_FILE_SIZE_BYTES = 5 * 1024 * 1024 // 5 MB limit
const MAX_JOB_DESCRIPTION_CHARS = 20000

function formatBytes(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`
}

export function AnalyzePage() {
  const navigate = useNavigate()
  const fileInputRef = useRef<HTMLInputElement>(null)

  const [selectedFile, setSelectedFile] = useState<File | null>(null)
  const [isDragging, setIsDragging] = useState(false)
  const [fileError, setFileError] = useState<string>('')

  const [jobTitle, setJobTitle] = useState('')
  const [companyName, setCompanyName] = useState('')
  const [jobDescription, setJobDescription] = useState('')

  const [jobTitleError, setJobTitleError] = useState('')
  const [jobDescriptionError, setJobDescriptionError] = useState('')

  const [isSubmitting, setIsSubmitting] = useState(false)
  const [submitError, setSubmitError] = useState<string>('')

  const validateAndSetFile = (file: File | undefined) => {
    setSubmitError('')
    if (!file) return

    const isPdf =
      file.type === 'application/pdf' ||
      file.name.toLowerCase().endsWith('.pdf')

    if (!isPdf) {
      setSelectedFile(null)
      setFileError('Please select a valid PDF document (.pdf).')
      return
    }

    if (file.size === 0) {
      setSelectedFile(null)
      setFileError(
        'The selected file is empty. Please choose a valid PDF resume.',
      )
      return
    }

    if (file.size > MAX_FILE_SIZE_BYTES) {
      setSelectedFile(null)
      setFileError(
        'File exceeds the 5 MB size limit. Please choose a smaller PDF.',
      )
      return
    }

    setFileError('')
    setSelectedFile(file)
  }

  const handleFileChange = (event: ChangeEvent<HTMLInputElement>) => {
    validateAndSetFile(event.target.files?.[0])
    event.target.value = ''
  }

  const handleDragOver = (event: DragEvent<HTMLDivElement>) => {
    event.preventDefault()
    setIsDragging(true)
  }

  const handleDragLeave = (event: DragEvent<HTMLDivElement>) => {
    event.preventDefault()
    setIsDragging(false)
  }

  const handleDrop = (event: DragEvent<HTMLDivElement>) => {
    event.preventDefault()
    setIsDragging(false)
    validateAndSetFile(event.dataTransfer.files?.[0])
  }

  const handleRemoveFile = () => {
    setSelectedFile(null)
    setFileError('')
    setSubmitError('')
  }

  const handleClearForm = () => {
    setSelectedFile(null)
    setFileError('')
    setJobTitle('')
    setCompanyName('')
    setJobDescription('')
    setJobTitleError('')
    setJobDescriptionError('')
    setSubmitError('')
    setIsSubmitting(false)
  }

  const handleAnalyzeSubmit = async (event?: FormEvent<HTMLFormElement>) => {
    event?.preventDefault()
    if (isSubmitting) return
    let hasError = false
    setSubmitError('')

    if (!selectedFile) {
      setFileError('Please upload a PDF resume before continuing.')
      hasError = true
    } else {
      setFileError('')
    }

    if (!jobTitle.trim()) {
      setJobTitleError('Please enter the target job title.')
      hasError = true
    } else {
      setJobTitleError('')
    }

    if (jobDescription.trim().length < 50) {
      setJobDescriptionError(
        'Please paste at least 50 characters from the job description.',
      )
      hasError = true
    } else {
      setJobDescriptionError('')
    }

    if (hasError || !selectedFile) return

    setIsSubmitting(true)
    try {
      const uploadResponse = await uploadResumePdf(selectedFile)
      const resumeId = uploadResponse.data.resume_id
      setActiveResumeId(resumeId)
      navigate(`/resumes/${resumeId}/preview`, {
        state: {
          jobDescriptionText: jobDescription,
          jobTitle: jobTitle.trim(),
          companyName: companyName.trim(),
        },
      })
    } catch (err) {
      const parsed = extractApiErrorMessage(
        err,
        'Failed to upload resume. Please try again.',
      )
      setSubmitError(parsed.message)
    } finally {
      setIsSubmitting(false)
    }
  }

  return (
    <div className="space-y-8">
      <PageHeader
        title="Analyze Resume"
        description="Upload your resume and add a target job description to generate a tailored, evidence-based resume preview."
        actions={
          <Button
            variant="outline"
            size="md"
            leftIcon={<RotateCcw className="h-4 w-4" />}
            onClick={handleClearForm}
          >
            Clear Form
          </Button>
        }
      />

      {/* Two-Step Workspace */}
      <form
        onSubmit={(e) => {
          void handleAnalyzeSubmit(e)
        }}
        noValidate
        className="grid gap-6 lg:grid-cols-12"
      >
        {/* Step 1: Resume Upload */}
        <Card
          padding="lg"
          className="flex flex-col justify-between lg:col-span-5"
        >
          <div>
            <CardHeader>
              <div className="mb-2 flex items-center justify-between gap-2">
                <Badge tone="brand">Step 1 of 2</Badge>
                <Badge tone="neutral">PDF · Max 5 MB</Badge>
              </div>
              <CardTitle>Upload Your Resume</CardTitle>
              <CardDescription>
                Drag and drop your PDF resume or browse from your device.
              </CardDescription>
            </CardHeader>

            <CardContent className="space-y-4">
              <input
                ref={fileInputRef}
                type="file"
                accept=".pdf,application/pdf"
                onChange={handleFileChange}
                className="hidden"
                aria-label="Upload PDF resume"
              />

              <div
                onDragOver={handleDragOver}
                onDragLeave={handleDragLeave}
                onDrop={handleDrop}
                className={`flex flex-col items-center justify-center rounded-2xl border-2 border-dashed px-6 py-10 text-center transition-colors duration-150 ${
                  isDragging
                    ? 'border-brand bg-brand-soft'
                    : fileError
                      ? 'border-error/60 bg-error-soft/40'
                      : 'border-line bg-canvas hover:border-brand/50'
                }`}
              >
                <div className="flex h-12 w-12 items-center justify-center rounded-2xl bg-brand-soft text-brand">
                  <UploadCloud className="h-6 w-6" />
                </div>

                <p className="mt-4 text-sm font-semibold text-ink">
                  Drop your PDF resume here
                </p>
                <p className="mt-1 text-xs text-ink-muted">
                  Supported format: PDF up to 5 MB
                </p>

                <div className="mt-5">
                  <Button
                    variant="outline"
                    size="sm"
                    onClick={() => fileInputRef.current?.click()}
                  >
                    Browse Files
                  </Button>
                </div>
              </div>

              {fileError && (
                <div
                  role="alert"
                  className="flex items-start gap-2.5 rounded-xl border border-error/30 bg-error-soft px-3.5 py-3 text-xs text-error"
                >
                  <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />
                  <span>{fileError}</span>
                </div>
              )}

              {selectedFile && (
                <div className="flex items-center justify-between gap-3 rounded-xl border border-line bg-canvas p-3.5">
                  <div className="flex min-w-0 items-center gap-3">
                    <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-success-soft text-success">
                      <FileText className="h-4 w-4" />
                    </div>
                    <div className="min-w-0">
                      <p className="truncate text-sm font-medium text-ink">
                        {selectedFile.name}
                      </p>
                      <p className="text-xs text-ink-muted">
                        PDF · {formatBytes(selectedFile.size)}
                      </p>
                    </div>
                  </div>

                  <button
                    type="button"
                    onClick={handleRemoveFile}
                    aria-label="Remove selected file"
                    className="inline-flex h-8 w-8 shrink-0 items-center justify-center rounded-lg text-ink-muted transition-colors hover:bg-error-soft hover:text-error cursor-pointer"
                  >
                    <Trash2 className="h-4 w-4" />
                  </button>
                </div>
              )}
            </CardContent>
          </div>

          <div className="mt-6 flex items-start gap-2.5 rounded-xl border border-line bg-surface-secondary/50 px-3.5 py-3 text-xs text-ink-muted">
            <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-brand" />
            <span>
              Use a text-based PDF rather than a scanned image for the clearest
              ATS keyword extraction.
            </span>
          </div>
        </Card>

        {/* Step 2: Job Description */}
        <Card padding="lg" className="lg:col-span-7">
          <CardHeader>
            <div className="mb-2 flex items-center justify-between gap-2">
              <Badge tone="brand">Step 2 of 2</Badge>
              <span className="text-xs text-ink-muted">
                {jobDescription.length} / {MAX_JOB_DESCRIPTION_CHARS} characters
              </span>
            </div>
            <CardTitle>Target Job Description</CardTitle>
            <CardDescription>
              Provide the role details you want to benchmark your resume
              against.
            </CardDescription>
          </CardHeader>

          <CardContent className="space-y-5">
            <div className="grid gap-4 sm:grid-cols-2">
              <Input
                id="job-title"
                label="Job Title"
                placeholder="e.g. Senior Frontend Engineer"
                value={jobTitle}
                error={jobTitleError}
                onChange={(e) => {
                  setJobTitle(e.target.value)
                  if (jobTitleError) setJobTitleError('')
                  setSubmitError('')
                }}
              />

              <Input
                id="company-name"
                label="Company Name (Optional)"
                placeholder="e.g. Acme Corp"
                value={companyName}
                onChange={(e) => {
                  setCompanyName(e.target.value)
                  setSubmitError('')
                }}
              />
            </div>

            <Textarea
              id="job-description"
              label="Job Description"
              rows={9}
              maxLength={MAX_JOB_DESCRIPTION_CHARS}
              placeholder="Paste the responsibilities, required skills, and preferred qualifications from the job posting..."
              value={jobDescription}
              error={jobDescriptionError}
              hint="Include technical skills, tools, and role responsibilities for the most accurate matching."
              onChange={(e) => {
                setJobDescription(e.target.value)
                if (jobDescriptionError) setJobDescriptionError('')
                setSubmitError('')
              }}
            />

            {submitError && (
              <div
                role="alert"
                className="flex items-start gap-2.5 rounded-xl border border-error/30 bg-error-soft px-4 py-3.5 text-xs leading-relaxed text-error"
              >
                <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />
                <span>{submitError}</span>
              </div>
            )}

            <div className="flex flex-col-reverse gap-3 border-t border-line pt-5 sm:flex-row sm:items-center sm:justify-between">
              <Button
                variant="ghost"
                size="md"
                leftIcon={<RotateCcw className="h-4 w-4" />}
                onClick={handleClearForm}
              >
                Clear Form
              </Button>

              <Button
                type="submit"
                variant="primary"
                size="md"
                isLoading={isSubmitting}
                leftIcon={<ScanSearch className="h-4 w-4" />}
                rightIcon={<ArrowRight className="h-4 w-4" />}
              >
                {isSubmitting
                  ? 'Uploading Resume...'
                  : 'Generate Tailored Preview'}
              </Button>
            </div>

            {isSubmitting && (
              <div className="rounded-xl border border-line bg-canvas p-3">
                <Loading
                  size="sm"
                  label="Uploading PDF and preparing tailored preview..."
                />
              </div>
            )}
          </CardContent>
        </Card>
      </form>
    </div>
  )
}
