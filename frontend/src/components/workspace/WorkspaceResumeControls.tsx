import type { FormEvent } from 'react'
import { FileWarning, RefreshCw } from 'lucide-react'
import { Link } from 'react-router-dom'
import { type ParsedApiError, getApiErrorHeading } from '../../services/api'
import { Button } from '../ui/Button'
import { getButtonClassName } from '../ui/buttonStyles'
import { Card } from '../ui/Card'
import { Input } from '../ui/FormControls'

interface WorkspaceErrorCardProps {
  error: ParsedApiError
  activeResumeId: string
  defaultTitle: string
  onRetry: () => void
  onClear: () => void
}

export function WorkspaceErrorCard({
  error,
  activeResumeId,
  defaultTitle,
  onRetry,
  onClear,
}: WorkspaceErrorCardProps) {
  return (
    <Card padding="lg">
      <div className="flex flex-col items-start gap-4 sm:flex-row sm:items-center sm:justify-between">
        <div className="flex items-start gap-3.5">
          <div className="flex h-11 w-11 shrink-0 items-center justify-center rounded-2xl bg-error-soft text-error">
            <FileWarning className="h-5 w-5" />
          </div>
          <div>
            <h2 className="text-base font-semibold text-ink">
              {getApiErrorHeading(error, {
                defaultTitle,
                notFoundTitle: 'Resume not found or expired',
                validationTitle: 'Invalid resume identifier',
              })}
            </h2>
            <p className="mt-1 text-sm text-ink-muted">{error.message}</p>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2.5">
          {activeResumeId && (
            <Button
              variant="outline"
              size="sm"
              leftIcon={<RefreshCw className="h-3.5 w-3.5" />}
              onClick={onRetry}
            >
              Retry
            </Button>
          )}
          <Button variant="ghost" size="sm" onClick={onClear}>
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
  )
}

interface WorkspaceResumeLookupFormProps {
  inputId: string
  value: string
  error: string
  onChange: (value: string) => void
  onSubmit: (event: FormEvent<HTMLFormElement>) => void
}

export function WorkspaceResumeLookupForm({
  inputId,
  value,
  error,
  onChange,
  onSubmit,
}: WorkspaceResumeLookupFormProps) {
  return (
    <form
      onSubmit={onSubmit}
      noValidate
      className="rounded-xl border border-line bg-canvas p-4"
    >
      <p className="text-xs font-semibold uppercase tracking-wider text-ink-muted">
        Continue With Existing Resume ID
      </p>
      <div className="mt-2.5 flex flex-col gap-2.5 sm:flex-row sm:items-start">
        <div className="flex-1">
          <Input
            id={inputId}
            aria-label="Resume ID"
            placeholder="Paste resume UUID (e.g. 11111111-1111-4111-8111-111111111111)"
            value={value}
            onChange={(e) => onChange(e.target.value)}
            error={error || undefined}
          />
        </div>
        <Button type="submit" variant="secondary" size="md">
          Load Resume
        </Button>
      </div>
    </form>
  )
}
