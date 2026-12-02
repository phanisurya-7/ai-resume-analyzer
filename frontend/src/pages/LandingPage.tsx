import { useState } from 'react'
import {
  ArrowRight,
  CheckCircle2,
  ClipboardList,
  FileCheck2,
  FileText,
  Lock,
  ScanSearch,
  ShieldCheck,
  Sparkles,
  Target,
  UploadCloud,
} from 'lucide-react'
import { Link } from 'react-router-dom'
import { Badge } from '../components/ui/Badge'
import { getButtonClassName } from '../components/ui/buttonStyles'
import {
  Card,
  CardDescription,
  CardTitle,
} from '../components/ui/Card'
import { ThemeSelector } from '../components/ui/ThemeSelector'

const FEATURES = [
  {
    title: 'ATS Compatibility Analysis',
    description:
      'Review formatting clarity, section hierarchy, and keyword alignment against applicant tracking system expectations.',
    icon: ScanSearch,
  },
  {
    title: 'Intelligent Skill Matching',
    description:
      'Identify matched qualifications alongside missing or under-represented skills from the target role description.',
    icon: Target,
  },
  {
    title: 'AI Resume Recommendations',
    description:
      'Receive actionable, role-specific suggestions for refining bullet points and summaries without altering your true history.',
    icon: Sparkles,
  },
  {
    title: 'Tailored Resume Generation',
    description:
      'Organize role-focused resume revisions and prepare clean, recruiter-ready PDF exports tailored to each opportunity.',
    icon: FileText,
  },
] as const

const WORKFLOW_STEPS = [
  {
    step: '01',
    title: 'Upload Your Resume',
    description:
      'Import your existing PDF resume so your work history, education, and technical skills are structured in your workspace.',
    icon: UploadCloud,
  },
  {
    step: '02',
    title: 'Add Your Target Job Description',
    description:
      'Paste the job title, company, and full role description to establish clear matching criteria.',
    icon: ClipboardList,
  },
  {
    step: '03',
    title: 'Analyze, Improve and Generate',
    description:
      'Inspect skill gaps, apply targeted improvements, and generate a clean tailored resume ready for submission.',
    icon: CheckCircle2,
  },
] as const

const PREVIEW_TABS = [
  {
    id: 'upload',
    label: '1. Resume Intake',
    title: 'Structured PDF Intake & Validation',
    description:
      'Drag and drop your base resume with instant file-type and size checks before pairing it with a target role.',
    items: [
      'PDF format verification and size validation',
      'Clean metadata extraction for sections & dates',
      'Reusable base resume library across applications',
    ],
  },
  {
    id: 'match',
    label: '2. Skill & ATS Review',
    title: 'Side-by-Side Requirement Alignment',
    description:
      'Compare your background against job requirements to spot covered skills, missing terms, and phrasing opportunities.',
    items: [
      'ATS structure and keyword coverage breakdown',
      'Matched vs. missing role competencies',
      'Clear, prioritized improvement recommendations',
    ],
  },
  {
    id: 'tailor',
    label: '3. Tailored Draft',
    title: 'Focused Revision & PDF Export',
    description:
      'Refine bullet points for the specific position while keeping every statement grounded in your real experience.',
    items: [
      'Role-aligned professional summary & bullet edits',
      'Clean minimalist layout built for readability',
      'Consistent PDF output ready for job portals',
    ],
  },
] as const

const WHY_CHOOSE_ITEMS = [
  {
    title: 'Designed for Clarity',
    description:
      'A distraction-free workspace focused on the exact skills and phrasing recruiters and ATS systems look for.',
    icon: CheckCircle2,
  },
  {
    title: 'Built Around Your Facts',
    description:
      'Recommendations help highlight and reframe your genuine achievements—never fabricating skills or experience.',
    icon: ShieldCheck,
  },
  {
    title: 'Private by Default',
    description:
      'Your resumes and job descriptions stay organized inside your personal workspace with clear data control.',
    icon: Lock,
  },
] as const

export function LandingPage() {
  const [activePreviewId, setActivePreviewId] = useState<
    (typeof PREVIEW_TABS)[number]['id']
  >('upload')

  const activePreview =
    PREVIEW_TABS.find((tab) => tab.id === activePreviewId) ?? PREVIEW_TABS[0]

  return (
    <div className="flex min-h-screen flex-col bg-canvas text-ink">
      {/* Top Navbar */}
      <header className="sticky top-0 z-30 border-b border-line bg-surface/90 backdrop-blur-md">
        <div className="mx-auto flex h-16 max-w-6xl items-center justify-between gap-4 px-4 sm:px-6 lg:px-8">
          <Link to="/" className="flex items-center gap-2.5">
            <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-brand text-white shadow-xs">
              <FileCheck2 className="h-5 w-5" />
            </div>
            <span className="text-base font-semibold tracking-tight text-ink">
              ResumeAI
            </span>
          </Link>

          <nav
            aria-label="Landing navigation"
            className="hidden items-center gap-7 text-sm font-medium text-ink-muted md:flex"
          >
            <a
              href="#features"
              className="transition-colors hover:text-ink"
            >
              Features
            </a>
            <a
              href="#how-it-works"
              className="transition-colors hover:text-ink"
            >
              How It Works
            </a>
            <Link
              to="/dashboard"
              className="transition-colors hover:text-ink"
            >
              Workspace
            </Link>
          </nav>

          <div className="flex items-center gap-2.5 sm:gap-3">
            <ThemeSelector variant="compact" />
            <Link
              to="/dashboard"
              className={getButtonClassName({
                variant: 'primary',
                size: 'sm',
              })}
            >
              <span>Get Started</span>
              <ArrowRight className="h-3.5 w-3.5" />
            </Link>
          </div>
        </div>
      </header>

      <main className="flex-1">
        {/* Hero Section */}
        <section className="border-b border-line bg-surface">
          <div className="mx-auto grid max-w-6xl items-center gap-12 px-4 py-16 sm:px-6 sm:py-24 lg:grid-cols-12 lg:px-8">
            <div className="lg:col-span-6">
              <Badge tone="brand" className="mb-5">
                AI Resume Analyzer &amp; Tailored Resume Generator
              </Badge>

              <h1 className="text-[32px] font-bold leading-[1.15] tracking-tight text-ink sm:text-[42px] lg:text-[48px]">
                Build a Resume That Gets You Noticed
              </h1>

              <p className="mt-5 max-w-xl text-base leading-relaxed text-ink-muted sm:text-[17px]">
                Analyze your resume, uncover skill gaps, improve ATS
                compatibility and create tailored resumes for the jobs you want.
              </p>

              <div className="mt-8 flex flex-wrap items-center gap-3.5">
                <Link
                  to="/analyze"
                  className={getButtonClassName({
                    variant: 'primary',
                    size: 'lg',
                  })}
                >
                  <span>Analyze My Resume</span>
                  <ArrowRight className="h-4 w-4" />
                </Link>

                <a
                  href="#features"
                  className={getButtonClassName({
                    variant: 'outline',
                    size: 'lg',
                  })}
                >
                  Explore Features
                </a>
              </div>

              <div className="mt-8 flex flex-wrap items-center gap-x-6 gap-y-2 text-xs font-medium text-ink-muted">
                <span className="inline-flex items-center gap-1.5">
                  <CheckCircle2 className="h-3.5 w-3.5 text-success" />
                  ATS compatibility checks
                </span>
                <span className="inline-flex items-center gap-1.5">
                  <CheckCircle2 className="h-3.5 w-3.5 text-success" />
                  Grounded in your experience
                </span>
                <span className="inline-flex items-center gap-1.5">
                  <CheckCircle2 className="h-3.5 w-3.5 text-success" />
                  Light &amp; dark workspace
                </span>
              </div>
            </div>

            {/* Visual Resume Analysis Preview (Structural Preview) */}
            <div className="lg:col-span-6">
              <Card
                padding="lg"
                className="border-line bg-canvas shadow-md"
              >
                <div className="flex items-center justify-between border-b border-line pb-4">
                  <div className="flex items-center gap-3">
                    <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-brand-soft text-brand">
                      <ScanSearch className="h-4 w-4" />
                    </div>
                    <div>
                      <p className="text-sm font-semibold text-ink">
                        Resume Analysis Workspace
                      </p>
                      <p className="text-xs text-ink-muted">
                        Interactive preview layout
                      </p>
                    </div>
                  </div>
                  <Badge tone="neutral">Preview</Badge>
                </div>

                <div className="mt-5 grid gap-3 sm:grid-cols-2">
                  <div className="rounded-xl border border-line bg-surface p-3.5">
                    <p className="text-[11px] font-medium uppercase tracking-wider text-ink-muted">
                      Step 1 · Document
                    </p>
                    <p className="mt-1 text-sm font-semibold text-ink">
                      Resume PDF
                    </p>
                    <p className="mt-0.5 text-xs text-ink-muted">
                      Format &amp; structure check
                    </p>
                  </div>

                  <div className="rounded-xl border border-line bg-surface p-3.5">
                    <p className="text-[11px] font-medium uppercase tracking-wider text-ink-muted">
                      Step 2 · Target Role
                    </p>
                    <p className="mt-1 text-sm font-semibold text-ink">
                      Job Description
                    </p>
                    <p className="mt-0.5 text-xs text-ink-muted">
                      Role &amp; keyword benchmark
                    </p>
                  </div>
                </div>

                <div className="mt-4 space-y-2.5 rounded-xl border border-line bg-surface p-4">
                  <p className="text-xs font-semibold uppercase tracking-wider text-ink-muted">
                    Evaluation Checklist
                  </p>
                  {[
                    'ATS section structure & readability',
                    'Required vs. missing technical skills',
                    'Targeted bullet-point recommendations',
                    'Tailored PDF resume export',
                  ].map((item) => (
                    <div
                      key={item}
                      className="flex items-center gap-2.5 text-sm text-ink"
                    >
                      <CheckCircle2 className="h-4 w-4 shrink-0 text-brand" />
                      <span>{item}</span>
                    </div>
                  ))}
                </div>

                <div className="mt-5 flex items-center justify-between gap-3 border-t border-line pt-4">
                  <span className="text-xs text-ink-muted">
                    Ready to evaluate your resume?
                  </span>
                  <Link
                    to="/analyze"
                    className={getButtonClassName({
                      variant: 'secondary',
                      size: 'sm',
                    })}
                  >
                    <span>Open Analyzer</span>
                    <ArrowRight className="h-3.5 w-3.5" />
                  </Link>
                </div>
              </Card>
            </div>
          </div>
        </section>

        {/* Feature Section */}
        <section id="features" className="py-16 sm:py-24">
          <div className="mx-auto max-w-6xl px-4 sm:px-6 lg:px-8">
            <div className="mx-auto max-w-2xl text-center">
              <p className="text-xs font-semibold uppercase tracking-widest text-brand">
                Features
              </p>
              <h2 className="mt-2 text-[22px] font-semibold tracking-tight text-ink sm:text-[28px]">
                Purpose-built tools for job-specific tailoring
              </h2>
              <p className="mt-3 text-[15px] leading-relaxed text-ink-muted">
                Every workflow is structured to help you understand role
                expectations and present your strongest qualifications clearly.
              </p>
            </div>

            <div className="mt-12 grid gap-6 sm:grid-cols-2 lg:grid-cols-4">
              {FEATURES.map((feature) => {
                const Icon = feature.icon
                return (
                  <Card key={feature.title} hoverable padding="md">
                    <div className="mb-4 flex h-11 w-11 items-center justify-center rounded-xl bg-brand-soft text-brand">
                      <Icon className="h-5 w-5" />
                    </div>
                    <CardTitle>{feature.title}</CardTitle>
                    <CardDescription className="mt-2">
                      {feature.description}
                    </CardDescription>
                  </Card>
                )
              })}
            </div>
          </div>
        </section>

        {/* How It Works */}
        <section
          id="how-it-works"
          className="border-y border-line bg-surface py-16 sm:py-24"
        >
          <div className="mx-auto max-w-6xl px-4 sm:px-6 lg:px-8">
            <div className="mx-auto max-w-2xl text-center">
              <p className="text-xs font-semibold uppercase tracking-widest text-brand">
                How It Works
              </p>
              <h2 className="mt-2 text-[22px] font-semibold tracking-tight text-ink sm:text-[28px]">
                From base resume to tailored submission in three steps
              </h2>
            </div>

            <div className="mt-12 grid gap-6 md:grid-cols-3">
              {WORKFLOW_STEPS.map((item) => {
                const Icon = item.icon
                return (
                  <Card key={item.step} padding="lg" className="bg-canvas">
                    <div className="flex items-center justify-between">
                      <span className="inline-flex h-9 w-9 items-center justify-center rounded-xl bg-brand text-xs font-semibold text-white">
                        {item.step}
                      </span>
                      <Icon className="h-5 w-5 text-brand" />
                    </div>
                    <CardTitle className="mt-5">{item.title}</CardTitle>
                    <CardDescription className="mt-2">
                      {item.description}
                    </CardDescription>
                  </Card>
                )
              })}
            </div>
          </div>
        </section>

        {/* Product Preview */}
        <section className="py-16 sm:py-24">
          <div className="mx-auto max-w-6xl px-4 sm:px-6 lg:px-8">
            <div className="grid items-start gap-8 lg:grid-cols-12">
              <div className="lg:col-span-5">
                <p className="text-xs font-semibold uppercase tracking-widest text-brand">
                  Product Preview
                </p>
                <h2 className="mt-2 text-[22px] font-semibold tracking-tight text-ink sm:text-[28px]">
                  Explore the workspace stages
                </h2>
                <p className="mt-3 text-[15px] leading-relaxed text-ink-muted">
                  Switch between stages to preview how ResumeAI organizes your
                  resume upload, job comparison, and tailored output.
                </p>

                <div className="mt-6 space-y-2">
                  {PREVIEW_TABS.map((tab) => {
                    const active = tab.id === activePreview.id
                    return (
                      <button
                        key={tab.id}
                        type="button"
                        aria-pressed={active}
                        onClick={() => setActivePreviewId(tab.id)}
                        className={`flex w-full items-center justify-between rounded-xl border px-4 py-3 text-left text-sm font-medium transition-colors cursor-pointer ${
                          active
                            ? 'border-brand bg-brand-soft text-brand'
                            : 'border-line bg-surface text-ink hover:bg-surface-secondary'
                        }`}
                      >
                        <span>{tab.label}</span>
                        <ArrowRight className="h-4 w-4" />
                      </button>
                    )
                  })}
                </div>
              </div>

              <div className="lg:col-span-7">
                <Card padding="lg" className="shadow-sm">
                  <div className="flex items-center justify-between border-b border-line pb-4">
                    <CardTitle>{activePreview.title}</CardTitle>
                    <Badge tone="brand">{activePreview.label}</Badge>
                  </div>
                  <p className="mt-4 text-sm leading-relaxed text-ink-muted">
                    {activePreview.description}
                  </p>
                  <ul className="mt-6 space-y-3">
                    {activePreview.items.map((point) => (
                      <li
                        key={point}
                        className="flex items-center gap-3 rounded-xl border border-line bg-canvas px-4 py-3 text-sm text-ink"
                      >
                        <CheckCircle2 className="h-4 w-4 shrink-0 text-brand" />
                        <span>{point}</span>
                      </li>
                    ))}
                  </ul>
                </Card>
              </div>
            </div>
          </div>
        </section>

        {/* Why Choose ResumeAI + Privacy & Factual Accuracy */}
        <section className="border-t border-line bg-surface py-16 sm:py-24">
          <div className="mx-auto max-w-6xl space-y-12 px-4 sm:px-6 lg:px-8">
            <div className="mx-auto max-w-2xl text-center">
              <p className="text-xs font-semibold uppercase tracking-widest text-brand">
                Why Choose ResumeAI
              </p>
              <h2 className="mt-2 text-[22px] font-semibold tracking-tight text-ink sm:text-[28px]">
                Built for accuracy, clarity, and trust
              </h2>
            </div>

            <div className="grid gap-6 md:grid-cols-3">
              {WHY_CHOOSE_ITEMS.map((item) => {
                const Icon = item.icon
                return (
                  <Card key={item.title} padding="lg" className="bg-canvas">
                    <div className="mb-4 flex h-10 w-10 items-center justify-center rounded-xl bg-brand-soft text-brand">
                      <Icon className="h-5 w-5" />
                    </div>
                    <CardTitle>{item.title}</CardTitle>
                    <CardDescription className="mt-2">
                      {item.description}
                    </CardDescription>
                  </Card>
                )
              })}
            </div>

            {/* Privacy & Factual Accuracy Callout */}
            <Card padding="lg" className="border-brand/25 bg-brand-soft/60">
              <div className="flex flex-col items-start justify-between gap-6 md:flex-row md:items-center">
                <div className="max-w-2xl">
                  <div className="inline-flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-brand">
                    <ShieldCheck className="h-4 w-4" />
                    Privacy &amp; Factual Accuracy
                  </div>
                  <h3 className="mt-2 text-lg font-semibold text-ink">
                    Your experience stays authentic and under your control
                  </h3>
                  <p className="mt-1.5 text-sm leading-relaxed text-ink-muted">
                    ResumeAI focuses on surfacing genuine alignment between your
                    background and target roles—helping you refine phrasing and
                    structure without inventing credentials or misrepresenting
                    your history.
                  </p>
                </div>

                <Link
                  to="/dashboard"
                  className={getButtonClassName({
                    variant: 'primary',
                    size: 'md',
                  })}
                >
                  <span>Open Career Dashboard</span>
                  <ArrowRight className="h-4 w-4" />
                </Link>
              </div>
            </Card>
          </div>
        </section>

        {/* Final CTA Section */}
        <section className="border-t border-line py-16 sm:py-20">
          <div className="mx-auto max-w-4xl px-4 text-center sm:px-6 lg:px-8">
            <h2 className="text-[24px] font-semibold tracking-tight text-ink sm:text-[32px]">
              Ready to prepare your next application?
            </h2>
            <p className="mx-auto mt-3 max-w-xl text-[15px] leading-relaxed text-ink-muted">
              Enter the workspace to organize your resumes, benchmark job
              descriptions, and prepare tailored drafts.
            </p>
            <div className="mt-8 flex flex-wrap items-center justify-center gap-4">
              <Link
                to="/analyze"
                className={getButtonClassName({
                  variant: 'primary',
                  size: 'lg',
                })}
              >
                <span>Analyze My Resume</span>
                <ArrowRight className="h-4 w-4" />
              </Link>
              <Link
                to="/dashboard"
                className={getButtonClassName({
                  variant: 'outline',
                  size: 'lg',
                })}
              >
                Go to Dashboard
              </Link>
            </div>
          </div>
        </section>
      </main>

      {/* Professional Footer */}
      <footer className="border-t border-line bg-surface py-10">
        <div className="mx-auto flex max-w-6xl flex-col items-center justify-between gap-6 px-4 sm:flex-row sm:px-6 lg:px-8">
          <div className="flex items-center gap-2.5">
            <div className="flex h-8 w-8 items-center justify-center rounded-xl bg-brand text-white">
              <FileCheck2 className="h-4 w-4" />
            </div>
            <div>
              <p className="text-sm font-semibold text-ink">ResumeAI</p>
              <p className="text-xs text-ink-muted">
                AI Resume Analyzer &amp; Tailored Resume Generator
              </p>
            </div>
          </div>

          <div className="flex flex-wrap items-center justify-center gap-5 text-xs font-medium text-ink-muted">
            <a href="#features" className="hover:text-ink">
              Features
            </a>
            <a href="#how-it-works" className="hover:text-ink">
              How It Works
            </a>
            <Link to="/dashboard" className="hover:text-ink">
              Dashboard
            </Link>
            <Link to="/analyze" className="hover:text-ink">
              Analyze Resume
            </Link>
            <Link to="/resumes" className="hover:text-ink">
              My Resumes
            </Link>
            <Link to="/history" className="hover:text-ink">
              History
            </Link>
            <Link to="/settings" className="hover:text-ink">
              Settings
            </Link>
          </div>
        </div>
      </footer>
    </div>
  )
}
