import { useState } from 'react'
import {
  CheckCircle2,
  FileText,
  Info,
  Palette,
  RotateCcw,
  ShieldCheck,
  Sparkles,
  Trash2,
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
import { PageHeader } from '../components/ui/PageHeader'
import { ThemeSelector } from '../components/ui/ThemeSelector'
import { useTheme } from '../context/theme'
import {
  clearActiveResumeId,
  getActiveResumeId,
} from '../utils/activeResumeContext'

export function SettingsPage() {
  const { theme, resolvedTheme, setTheme } = useTheme()
  const [activeResumeId, setActiveResumeIdState] = useState<string | null>(
    () => getActiveResumeId(),
  )
  const [statusMessage, setStatusMessage] = useState<string | null>(null)

  const configuredApiUrl =
    import.meta.env.VITE_API_BASE_URL || 'http://localhost:8000/api/v1'

  const handleUseSystemTheme = () => {
    setTheme('system')
    setStatusMessage(
      'Appearance reset to follow your operating system theme preference.',
    )
  }

  const handleClearActiveResume = () => {
    clearActiveResumeId()
    setActiveResumeIdState(null)
    setStatusMessage(
      'Cleared the active resume selection from this browser session. Saved resumes and versions in the database were not deleted.',
    )
  }

  return (
    <div className="space-y-8">
      <PageHeader
        title="Settings"
        description="Manage your browser appearance preference, active session shortcut, and workspace information."
      />

      {statusMessage && (
        <div
          role="status"
          className="flex items-start justify-between gap-3 rounded-xl border border-success/30 bg-success-soft px-4 py-3 text-xs text-success"
        >
          <div className="flex items-start gap-2.5">
            <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0" />
            <span>{statusMessage}</span>
          </div>
          <button
            type="button"
            onClick={() => setStatusMessage(null)}
            className="font-semibold underline cursor-pointer"
          >
            Dismiss
          </button>
        </div>
      )}

      <div className="space-y-6">
        {/* Theme Preferences */}
        <Card padding="lg">
          <CardHeader>
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-center gap-2.5">
                <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-brand-soft text-brand">
                  <Palette className="h-4 w-4" />
                </div>
                <div>
                  <CardTitle>Appearance</CardTitle>
                  <CardDescription>
                    Choose Light, Dark, or System preference. Changes apply
                    immediately and persist in this browser.
                  </CardDescription>
                </div>
              </div>
              <Badge tone="neutral">
                Active: {theme === 'system' ? `System (${resolvedTheme})` : theme}
              </Badge>
            </div>
          </CardHeader>

          <CardContent className="space-y-4">
            <ThemeSelector variant="cards" />

            <div className="flex flex-wrap items-center justify-between gap-4 border-t border-line pt-4">
              <p className="text-xs text-ink-muted">
                Stored locally under browser appearance preferences; does not
                sync across devices.
              </p>
              <Button
                variant="outline"
                size="sm"
                disabled={theme === 'system'}
                leftIcon={<RotateCcw className="h-3.5 w-3.5" />}
                onClick={handleUseSystemTheme}
              >
                Use System Theme
              </Button>
            </div>
          </CardContent>
        </Card>

        {/* Active Session Resume Context */}
        <Card padding="lg">
          <CardHeader>
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-center gap-2.5">
                <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-brand-soft text-brand">
                  <FileText className="h-4 w-4" />
                </div>
                <div>
                  <CardTitle>Active Resume Session</CardTitle>
                  <CardDescription>
                    View or clear the resume UUID remembered for quick workspace
                    navigation in this browser tab.
                  </CardDescription>
                </div>
              </div>
              <Badge tone={activeResumeId ? 'brand' : 'neutral'}>
                {activeResumeId ? 'Resume Selected' : 'No Active Resume'}
              </Badge>
            </div>
          </CardHeader>

          <CardContent className="space-y-4">
            {activeResumeId ? (
              <div className="flex flex-col gap-3 rounded-xl border border-line bg-canvas p-4 sm:flex-row sm:items-center sm:justify-between">
                <div className="min-w-0 space-y-1">
                  <p className="text-xs font-medium uppercase tracking-wider text-ink-muted">
                    Current Session Resume ID
                  </p>
                  <p className="break-all font-mono text-xs text-ink">
                    {activeResumeId}
                  </p>
                </div>

                <div className="flex flex-wrap items-center gap-2">
                  <Link
                    to={`/resumes/${encodeURIComponent(activeResumeId)}/preview`}
                    className={getButtonClassName({
                      variant: 'outline',
                      size: 'sm',
                    })}
                  >
                    <Sparkles className="h-3.5 w-3.5" />
                    <span>Open Preview</span>
                  </Link>
                  <Link
                    to={`/resumes/${encodeURIComponent(activeResumeId)}/versions`}
                    className={getButtonClassName({
                      variant: 'outline',
                      size: 'sm',
                    })}
                  >
                    <span>Saved Versions</span>
                  </Link>
                </div>
              </div>
            ) : (
              <div className="rounded-xl border border-dashed border-line bg-canvas p-4 text-sm text-ink-muted">
                No resume ID is currently stored in this browser session. Upload
                a PDF in Analyze Resume or load an existing resume ID from the
                Dashboard.
              </div>
            )}

            <div className="flex flex-wrap items-center justify-between gap-4 border-t border-line pt-4">
              <p className="text-xs text-ink-muted">
                Clearing your session selection removes only the local browser
                reference; uploaded files and saved versions on the server are
                not deleted.
              </p>
              <Button
                variant="outline"
                size="sm"
                disabled={!activeResumeId}
                leftIcon={<Trash2 className="h-3.5 w-3.5" />}
                onClick={handleClearActiveResume}
              >
                Clear Active Resume Selection
              </Button>
            </div>
          </CardContent>
        </Card>

        {/* No-Login Workspace & Application Info */}
        <Card padding="lg">
          <CardHeader>
            <div className="flex items-center gap-2.5">
              <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-brand-soft text-brand">
                <Info className="h-4 w-4" />
              </div>
              <div>
                <CardTitle>Workspace &amp; Application Info</CardTitle>
                <CardDescription>
                  No-login architecture, accuracy guarantees, and configured
                  client environment.
                </CardDescription>
              </div>
            </div>
          </CardHeader>

          <CardContent className="space-y-4">
            <div className="flex items-start gap-3 rounded-xl border border-line bg-canvas p-4">
              <ShieldCheck className="mt-0.5 h-5 w-5 shrink-0 text-success" />
              <div className="space-y-1 text-xs leading-relaxed text-ink-muted">
                <p className="text-sm font-semibold text-ink">
                  No-Login Workspace with Built-In Anti-Fabrication Guards
                </p>
                <p>
                  ResumeAI requires no login, account, or cross-device profile.
                  ATS scoring, skill matching, and qualification verification run
                  deterministically on the backend, and optional AI phrasing
                  always enforces anti-fabrication checks and user review.
                </p>
              </div>
            </div>

            <dl className="grid gap-3 text-xs sm:grid-cols-2">
              <div className="rounded-xl border border-line bg-canvas p-3.5">
                <dt className="font-medium uppercase tracking-wider text-ink-muted">
                  Application
                </dt>
                <dd className="mt-1 font-semibold text-ink">
                  ResumeAI — AI Resume Analyzer
                </dd>
              </div>
              <div className="rounded-xl border border-line bg-canvas p-3.5">
                <dt className="font-medium uppercase tracking-wider text-ink-muted">
                  Configured API Endpoint
                </dt>
                <dd className="mt-1 break-all font-mono text-ink">
                  {configuredApiUrl}
                </dd>
              </div>
            </dl>
          </CardContent>
        </Card>
      </div>
    </div>
  )
}
