import {
  ArrowRight,
  Award,
  Briefcase,
  CheckCircle2,
  ClipboardList,
  FileText,
  Gauge,
  History,
  ScanSearch,
  Sparkles,
  UploadCloud,
} from 'lucide-react'
import { Link } from 'react-router-dom'
import { getButtonClassName } from '../components/ui/buttonStyles'
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from '../components/ui/Card'
import { EmptyState } from '../components/ui/EmptyState'
import { PageHeader } from '../components/ui/PageHeader'
import { StatCard } from '../components/ui/StatCard'

interface DashboardStats {
  resumesAnalyzed: number
  jobDescriptionsAnalyzed: number
  averageAtsScore: number | null
  highestMatchScore: number | null
}

interface RecentAnalysisItem {
  id: string
  resumeTitle: string
  jobTitle: string
  atsScore: number
  analyzedAt: string
}

const INITIAL_STATS: DashboardStats = {
  resumesAnalyzed: 0,
  jobDescriptionsAnalyzed: 0,
  averageAtsScore: null,
  highestMatchScore: null,
}

const RECENT_ANALYSES: RecentAnalysisItem[] = []

const QUICK_ACTIONS = [
  {
    title: 'Upload Resume',
    description: 'Add a PDF resume to your workspace library.',
    to: '/analyze',
    icon: UploadCloud,
  },
  {
    title: 'Analyze Resume',
    description: 'Compare your resume against a target job description.',
    to: '/analyze',
    icon: ScanSearch,
  },
  {
    title: 'View My Resumes',
    description: 'Manage saved base resumes and tailored versions.',
    to: '/resumes',
    icon: FileText,
  },
] as const

const GETTING_STARTED_STEPS = [
  {
    step: 'Step 1',
    title: 'Upload your existing resume.',
    description:
      'Select your PDF resume so your experience and skills are ready for comparison.',
    icon: UploadCloud,
  },
  {
    step: 'Step 2',
    title: 'Add your target job description.',
    description:
      'Enter the job title, company, and posting details for the role you are targeting.',
    icon: ClipboardList,
  },
  {
    step: 'Step 3',
    title: 'Review your ATS score and recommendations.',
    description:
      'Inspect skill gaps and apply focused updates before exporting a tailored draft.',
    icon: CheckCircle2,
  },
] as const

function formatScore(score: number | null): string {
  return score === null ? '—' : `${score}%`
}

export function DashboardPage() {
  const stats = INITIAL_STATS
  const recentAnalyses = RECENT_ANALYSES

  return (
    <div className="space-y-8">
      {/* Welcome Section */}
      <PageHeader
        title="Your Career Dashboard"
        description="Manage your resumes and prepare for your next opportunity."
        actions={
          <Link
            to="/analyze"
            className={getButtonClassName({ variant: 'primary', size: 'md' })}
          >
            <ScanSearch className="h-4 w-4" />
            <span>Analyze Resume</span>
          </Link>
        }
      />

      {/* Statistics Cards */}
      <section aria-label="Career statistics">
        <div className="grid gap-5 sm:grid-cols-2 xl:grid-cols-4">
          <StatCard
            label="Total Resumes Analyzed"
            value={stats.resumesAnalyzed}
            description={
              stats.resumesAnalyzed === 0
                ? 'No resumes analyzed yet'
                : 'Completed evaluations'
            }
            tone="brand"
            icon={<FileText className="h-5 w-5" />}
          />

          <StatCard
            label="Job Descriptions Analyzed"
            value={stats.jobDescriptionsAnalyzed}
            description={
              stats.jobDescriptionsAnalyzed === 0
                ? 'No job descriptions added yet'
                : 'Target roles reviewed'
            }
            tone="brand"
            icon={<Briefcase className="h-5 w-5" />}
          />

          <StatCard
            label="Average ATS Score"
            value={formatScore(stats.averageAtsScore)}
            description={
              stats.averageAtsScore === null
                ? 'Available after first analysis'
                : 'Across analyzed resumes'
            }
            tone="neutral"
            icon={<Gauge className="h-5 w-5" />}
          />

          <StatCard
            label="Highest Match Score"
            value={formatScore(stats.highestMatchScore)}
            description={
              stats.highestMatchScore === null
                ? 'Available after first analysis'
                : 'Top role alignment'
            }
            tone="success"
            icon={<Award className="h-5 w-5" />}
          />
        </div>
      </section>

      {/* Quick Actions */}
      <section aria-labelledby="quick-actions-heading" className="space-y-4">
        <div>
          <h2
            id="quick-actions-heading"
            className="text-[20px] font-semibold tracking-tight text-ink"
          >
            Quick Actions
          </h2>
          <p className="text-sm text-ink-muted">
            Start a new resume review or manage your existing documents.
          </p>
        </div>

        <div className="grid gap-5 md:grid-cols-3">
          {QUICK_ACTIONS.map((action) => {
            const Icon = action.icon
            return (
              <Link
                key={action.title}
                to={action.to}
                className="group block focus:outline-none"
              >
                <Card
                  hoverable
                  padding="md"
                  className="flex h-full flex-col justify-between gap-4 group-focus-visible:ring-2 group-focus-visible:ring-brand"
                >
                  <div className="flex items-start justify-between gap-4">
                    <div className="flex h-11 w-11 shrink-0 items-center justify-center rounded-xl bg-brand-soft text-brand transition-transform duration-200 group-hover:scale-105">
                      <Icon className="h-5 w-5" />
                    </div>
                    <ArrowRight className="h-4 w-4 text-ink-muted transition-all duration-200 group-hover:translate-x-0.5 group-hover:text-brand" />
                  </div>

                  <div>
                    <h3 className="text-[16px] font-semibold text-ink transition-colors group-hover:text-brand">
                      {action.title}
                    </h3>
                    <p className="mt-1 text-sm leading-relaxed text-ink-muted">
                      {action.description}
                    </p>
                  </div>
                </Card>
              </Link>
            )
          })}
        </div>
      </section>

      {/* Getting Started & Recent Activity */}
      <div className="grid gap-6 lg:grid-cols-12">
        <section
          aria-labelledby="getting-started-heading"
          className="lg:col-span-5"
        >
          <Card padding="lg" className="h-full">
            <CardHeader>
              <div className="mb-2 inline-flex w-fit items-center gap-1.5 rounded-full bg-brand-soft px-2.5 py-1 text-xs font-semibold text-brand">
                <Sparkles className="h-3.5 w-3.5" />
                Getting Started
              </div>
              <CardTitle id="getting-started-heading">
                Three steps to a stronger resume
              </CardTitle>
              <CardDescription>
                Follow this workflow to evaluate your fit and prepare targeted
                edits.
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
                  <span>Start Your First Analysis</span>
                  <ArrowRight className="h-4 w-4" />
                </Link>
              </div>
            </CardContent>
          </Card>
        </section>

        <section
          aria-labelledby="recent-activity-heading"
          className="lg:col-span-7"
        >
          <Card padding="lg" className="flex h-full flex-col">
            <CardHeader>
              <div className="flex items-start justify-between gap-4">
                <div>
                  <CardTitle id="recent-activity-heading">
                    Recent Activity
                  </CardTitle>
                  <CardDescription className="mt-1">
                    Your latest resume evaluations and job match summaries.
                  </CardDescription>
                </div>
                <Link
                  to="/history"
                  className="inline-flex shrink-0 items-center gap-1 pt-0.5 text-xs font-semibold text-brand transition-opacity hover:opacity-80"
                >
                  <span>View history</span>
                  <ArrowRight className="h-3.5 w-3.5" />
                </Link>
              </div>
            </CardHeader>

            <CardContent className="flex flex-1 flex-col justify-center">
              {recentAnalyses.length === 0 ? (
                <EmptyState
                  icon={<History className="h-6 w-6" />}
                  title="No analyses completed yet"
                  description="Once you upload a resume and evaluate it against a job description, your ATS scores and tailored recommendations will appear here."
                  action={
                    <Link
                      to="/analyze"
                      className={getButtonClassName({
                        variant: 'primary',
                        size: 'md',
                      })}
                    >
                      <ScanSearch className="h-4 w-4" />
                      <span>Analyze Resume</span>
                    </Link>
                  }
                />
              ) : (
                <ul className="divide-y divide-line">
                  {recentAnalyses.map((entry) => (
                    <li
                      key={entry.id}
                      className="flex items-center justify-between gap-4 py-3.5"
                    >
                      <div>
                        <p className="text-sm font-semibold text-ink">
                          {entry.resumeTitle}
                        </p>
                        <p className="text-xs text-ink-muted">
                          {entry.jobTitle} · {entry.analyzedAt}
                        </p>
                      </div>
                      <span className="rounded-full bg-brand-soft px-2.5 py-1 text-xs font-semibold text-brand">
                        {entry.atsScore}% ATS
                      </span>
                    </li>
                  ))}
                </ul>
              )}
            </CardContent>
          </Card>
        </section>
      </div>
    </div>
  )
}
