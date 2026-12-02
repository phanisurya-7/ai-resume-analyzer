import { useEffect, useRef, useState } from 'react'
import { Palette, ShieldCheck, SlidersHorizontal } from 'lucide-react'
import { Badge } from '../components/ui/Badge'
import { Button } from '../components/ui/Button'
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from '../components/ui/Card'
import { Input } from '../components/ui/FormControls'
import { PageHeader } from '../components/ui/PageHeader'
import { ThemeSelector } from '../components/ui/ThemeSelector'
import { useTheme } from '../context/theme'

export function SettingsPage() {
  const { theme, resolvedTheme, setTheme } = useTheme()
  const [targetRole, setTargetRole] = useState('')
  const [preserveFactualAccuracy, setPreserveFactualAccuracy] = useState(true)
  const [savedFeedback, setSavedFeedback] = useState(false)
  const feedbackTimerRef = useRef<number | null>(null)

  useEffect(() => {
    return () => {
      if (feedbackTimerRef.current !== null) {
        window.clearTimeout(feedbackTimerRef.current)
      }
    }
  }, [])

  const handleSavePreferences = () => {
    if (feedbackTimerRef.current !== null) {
      window.clearTimeout(feedbackTimerRef.current)
    }
    setSavedFeedback(true)
    feedbackTimerRef.current = window.setTimeout(() => {
      feedbackTimerRef.current = null
      setSavedFeedback(false)
    }, 2500)
  }

  return (
    <div className="space-y-8">
      <PageHeader
        title="Settings"
        description="Customize your workspace appearance, tailoring preferences, and privacy defaults."
      />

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
                    Choose Light, Dark, or follow your system preference.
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
          </CardContent>
        </Card>

        {/* Workspace Preferences */}
        <Card padding="lg">
          <CardHeader>
            <div className="flex items-center gap-2.5">
              <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-brand-soft text-brand">
                <SlidersHorizontal className="h-4 w-4" />
              </div>
              <div>
                <CardTitle>Career Preferences</CardTitle>
                <CardDescription>
                  Set default context for future resume evaluations.
                </CardDescription>
              </div>
            </div>
          </CardHeader>

          <CardContent className="space-y-5">
            <div className="max-w-md">
              <Input
                id="default-target-role"
                label="Default Target Role"
                placeholder="e.g. Full-Stack Software Engineer"
                value={targetRole}
                hint="Optional default role used to pre-fill new analysis forms."
                onChange={(e) => setTargetRole(e.target.value)}
              />
            </div>

            <div className="flex items-center justify-between gap-4 border-t border-line pt-4">
              {savedFeedback ? (
                <p className="text-xs font-medium text-success">
                  Preferences noted for this session.
                </p>
              ) : (
                <p className="text-xs text-ink-muted">
                  Account-level synchronization will be available once user
                  profiles are enabled.
                </p>
              )}

              <Button
                variant="primary"
                size="sm"
                onClick={handleSavePreferences}
              >
                Save Preferences
              </Button>
            </div>
          </CardContent>
        </Card>

        {/* Privacy & Factual Accuracy */}
        <Card padding="lg">
          <CardHeader>
            <div className="flex items-center gap-2.5">
              <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-brand-soft text-brand">
                <ShieldCheck className="h-4 w-4" />
              </div>
              <div>
                <CardTitle>Privacy &amp; Factual Accuracy</CardTitle>
                <CardDescription>
                  Control how tailored resume recommendations handle your
                  history.
                </CardDescription>
              </div>
            </div>
          </CardHeader>

          <CardContent className="space-y-4">
            <label className="flex items-start justify-between gap-4 rounded-xl border border-line bg-canvas p-4 cursor-pointer">
              <div>
                <p className="text-sm font-medium text-ink">
                  Strict factual grounding
                </p>
                <p className="mt-0.5 text-xs text-ink-muted">
                  Only suggest edits and phrasing improvements supported by your
                  uploaded resume content.
                </p>
              </div>
              <input
                type="checkbox"
                checked={preserveFactualAccuracy}
                onChange={(e) => setPreserveFactualAccuracy(e.target.checked)}
                className="mt-1 h-4 w-4 rounded accent-brand cursor-pointer"
              />
            </label>

            <div className="flex items-center justify-between gap-4 border-t border-line pt-4">
              <p className="text-xs text-ink-muted">
                Reset appearance back to your operating system preference.
              </p>
              <Button
                variant="outline"
                size="sm"
                onClick={() => setTheme('system')}
              >
                Use System Theme
              </Button>
            </div>
          </CardContent>
        </Card>
      </div>
    </div>
  )
}
