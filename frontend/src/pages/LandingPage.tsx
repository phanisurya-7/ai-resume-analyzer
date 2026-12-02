import { useEffect, useState } from 'react'
import { FileText, Sparkles, Target, CheckCircle2, AlertCircle } from 'lucide-react'
import { getHealthStatus, type HealthStatus } from '../services/api'

export function LandingPage() {
  const [health, setHealth] = useState<HealthStatus | null>(null)
  const [healthError, setHealthError] = useState<boolean>(false)

  useEffect(() => {
    let isMounted = true

    getHealthStatus()
      .then((data) => {
        if (isMounted) {
          setHealth(data)
          setHealthError(false)
        }
      })
      .catch(() => {
        if (isMounted) {
          setHealthError(true)
        }
      })

    return () => {
      isMounted = false
    }
  }, [])

  return (
    <div className="min-h-screen bg-slate-950 text-slate-100 flex flex-col">
      <header className="border-b border-slate-800/80 bg-slate-950/80 backdrop-blur">
        <div className="mx-auto flex max-w-6xl items-center justify-between px-6 py-4">
          <div className="flex items-center gap-2.5">
            <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-indigo-500/15 text-indigo-400 ring-1 ring-indigo-500/30">
              <FileText className="h-5 w-5" />
            </div>
            <span className="text-lg font-semibold tracking-tight text-white">
              AI Resume Analyzer
            </span>
          </div>

          <div className="flex items-center gap-2 text-xs font-medium">
            {health ? (
              <span className="inline-flex items-center gap-1.5 rounded-full bg-emerald-500/10 px-3 py-1 text-emerald-400 ring-1 ring-emerald-500/30">
                <CheckCircle2 className="h-3.5 w-3.5" />
                API {health.status} (v{health.version})
              </span>
            ) : healthError ? (
              <span className="inline-flex items-center gap-1.5 rounded-full bg-slate-800 px-3 py-1 text-slate-400 ring-1 ring-slate-700">
                <AlertCircle className="h-3.5 w-3.5" />
                Backend offline
              </span>
            ) : (
              <span className="inline-flex items-center gap-1.5 rounded-full bg-slate-800 px-3 py-1 text-slate-400">
                Checking API...
              </span>
            )}
          </div>
        </div>
      </header>

      <main className="mx-auto flex w-full max-w-6xl flex-1 flex-col justify-center px-6 py-16">
        <div className="max-w-3xl">
          <div className="mb-4 inline-flex items-center gap-2 rounded-full border border-indigo-500/30 bg-indigo-500/10 px-3 py-1 text-xs font-medium text-indigo-300">
            <Sparkles className="h-3.5 w-3.5" />
            Phase 1 Foundation Ready
          </div>

          <h1 className="text-4xl font-bold tracking-tight text-white sm:text-5xl">
            AI Resume Analyzer &amp; Tailored Resume Generator
          </h1>

          <p className="mt-5 text-lg leading-relaxed text-slate-400">
            A modular full-stack workspace for analyzing resumes against job
            descriptions, uncovering skill gaps, and generating tailored,
            ATS-ready resumes.
          </p>
        </div>

        <div className="mt-12 grid gap-6 sm:grid-cols-3">
          <div className="rounded-xl border border-slate-800 bg-slate-900/50 p-6">
            <FileText className="h-6 w-6 text-indigo-400" />
            <h2 className="mt-4 text-base font-semibold text-white">
              Resume Parsing
            </h2>
            <p className="mt-2 text-sm text-slate-400">
              Structured extraction of skills, experience, and education from
              uploaded resumes.
            </p>
          </div>

          <div className="rounded-xl border border-slate-800 bg-slate-900/50 p-6">
            <Target className="h-6 w-6 text-indigo-400" />
            <h2 className="mt-4 text-base font-semibold text-white">
              Job Matching
            </h2>
            <p className="mt-2 text-sm text-slate-400">
              Objective alignment scoring against target job descriptions and
              required competencies.
            </p>
          </div>

          <div className="rounded-xl border border-slate-800 bg-slate-900/50 p-6">
            <Sparkles className="h-6 w-6 text-indigo-400" />
            <h2 className="mt-4 text-base font-semibold text-white">
              Tailored Generation
            </h2>
            <p className="mt-2 text-sm text-slate-400">
              Provider-independent AI workflows for crafting targeted resume
              revisions and PDF exports.
            </p>
          </div>
        </div>
      </main>

      <footer className="border-t border-slate-800/80 py-6 text-center text-xs text-slate-500">
        AI Resume Analyzer &amp; Tailored Resume Generator — Phase 1 Initialization
      </footer>
    </div>
  )
}
