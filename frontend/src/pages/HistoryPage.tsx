import { useMemo, useState } from 'react'
import {
  ArrowRight,
  Eye,
  Filter,
  History,
  ScanSearch,
  Search,
} from 'lucide-react'
import { Link } from 'react-router-dom'
import { Badge } from '../components/ui/Badge'
import { Button } from '../components/ui/Button'
import { getButtonClassName } from '../components/ui/buttonStyles'
import { Card } from '../components/ui/Card'
import { EmptyState } from '../components/ui/EmptyState'
import { PageHeader } from '../components/ui/PageHeader'

export interface AnalysisHistoryItem {
  id: string
  jobTitle: string
  companyName: string
  matchScore: number
  atsScore: number
  analyzedAt: string
}

type ScoreFilter = 'all' | 'high' | 'medium' | 'low'

const INITIAL_HISTORY: AnalysisHistoryItem[] = []

function getScoreTone(score: number): 'success' | 'warning' | 'error' {
  if (score >= 80) return 'success'
  if (score >= 60) return 'warning'
  return 'error'
}

export function HistoryPage() {
  const [searchQuery, setSearchQuery] = useState('')
  const [scoreFilter, setScoreFilter] = useState<ScoreFilter>('all')

  const filteredHistory = useMemo(() => {
    return INITIAL_HISTORY.filter((item) => {
      const query = searchQuery.trim().toLowerCase()
      const matchesQuery =
        !query ||
        item.jobTitle.toLowerCase().includes(query) ||
        item.companyName.toLowerCase().includes(query)

      const matchesScore =
        scoreFilter === 'all' ||
        (scoreFilter === 'high' && item.matchScore >= 80) ||
        (scoreFilter === 'medium' &&
          item.matchScore >= 60 &&
          item.matchScore < 80) ||
        (scoreFilter === 'low' && item.matchScore < 60)

      return matchesQuery && matchesScore
    })
  }, [searchQuery, scoreFilter])

  const hasActiveFilters = searchQuery.trim().length > 0 || scoreFilter !== 'all'

  return (
    <div className="space-y-8">
      <PageHeader
        title="Analysis History"
        description="Search and revisit past resume evaluations, match scores, and ATS readiness reports."
        actions={
          <Link
            to="/analyze"
            className={getButtonClassName({ variant: 'primary', size: 'md' })}
          >
            <ScanSearch className="h-4 w-4" />
            <span>New Analysis</span>
          </Link>
        }
      />

      {/* Search & Filter Controls */}
      <Card padding="md">
        <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
          <div className="relative flex-1">
            <Search className="pointer-events-none absolute left-3.5 top-1/2 h-4 w-4 -translate-y-1/2 text-ink-muted" />
            <input
              type="search"
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              placeholder="Search by job title or company name..."
              aria-label="Search analysis history"
              className="h-10 w-full rounded-xl border border-line bg-canvas pl-10 pr-4 text-sm text-ink placeholder:text-ink-muted/70 transition-colors focus:border-brand focus:outline-none focus:ring-2 focus:ring-brand/20"
            />
          </div>

          <div className="flex w-full items-center gap-2.5 sm:w-auto">
            <div className="relative flex flex-1 items-center sm:flex-initial">
              <Filter className="pointer-events-none absolute left-3 h-4 w-4 text-ink-muted" />
              <select
                value={scoreFilter}
                onChange={(e) => setScoreFilter(e.target.value as ScoreFilter)}
                aria-label="Filter by match score"
                className="h-10 w-full rounded-xl border border-line bg-canvas pl-9 pr-8 text-sm text-ink transition-colors focus:border-brand focus:outline-none focus:ring-2 focus:ring-brand/20 sm:w-auto cursor-pointer"
              >
                <option value="all">All match scores</option>
                <option value="high">80%+ Strong match</option>
                <option value="medium">60%–79% Moderate</option>
                <option value="low">Under 60%</option>
              </select>
            </div>

            {hasActiveFilters && (
              <Button
                variant="ghost"
                size="md"
                onClick={() => {
                  setSearchQuery('')
                  setScoreFilter('all')
                }}
              >
                Reset
              </Button>
            )}
          </div>
        </div>
      </Card>

      {/* History List or Empty State */}
      {filteredHistory.length === 0 ? (
        <Card padding="lg">
          <EmptyState
            icon={<History className="h-6 w-6" />}
            title={
              hasActiveFilters
                ? 'No matching analyses found'
                : 'No analysis history yet'
            }
            description={
              hasActiveFilters
                ? 'Try clearing your search query or adjusting the score filter.'
                : 'Completed resume-to-job evaluations will appear here with match scores, ATS scores, and detailed recommendations.'
            }
            action={
              hasActiveFilters ? (
                <Button
                  variant="outline"
                  size="md"
                  onClick={() => {
                    setSearchQuery('')
                    setScoreFilter('all')
                  }}
                >
                  Clear Filters
                </Button>
              ) : (
                <Link
                  to="/analyze"
                  className={getButtonClassName({
                    variant: 'primary',
                    size: 'md',
                  })}
                >
                  <span>Analyze Your First Resume</span>
                  <ArrowRight className="h-4 w-4" />
                </Link>
              )
            }
          />
        </Card>
      ) : (
        <Card padding="none" className="overflow-hidden">
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="border-b border-line bg-surface-secondary/60 text-xs font-semibold uppercase tracking-wider text-ink-muted">
                <tr>
                  <th className="px-6 py-3.5">Job Title</th>
                  <th className="px-6 py-3.5">Company</th>
                  <th className="px-6 py-3.5">Match Score</th>
                  <th className="px-6 py-3.5">ATS Score</th>
                  <th className="px-6 py-3.5">Analysis Date</th>
                  <th className="px-6 py-3.5 text-right">Action</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-line">
                {filteredHistory.map((item) => (
                  <tr
                    key={item.id}
                    className="transition-colors hover:bg-surface-secondary/40"
                  >
                    <td className="px-6 py-4 font-medium text-ink">
                      {item.jobTitle}
                    </td>
                    <td className="px-6 py-4 text-ink-muted">
                      {item.companyName}
                    </td>
                    <td className="px-6 py-4">
                      <Badge tone={getScoreTone(item.matchScore)}>
                        {item.matchScore}%
                      </Badge>
                    </td>
                    <td className="px-6 py-4">
                      <Badge tone={getScoreTone(item.atsScore)}>
                        {item.atsScore}%
                      </Badge>
                    </td>
                    <td className="px-6 py-4 text-ink-muted">
                      {item.analyzedAt}
                    </td>
                    <td className="px-6 py-4 text-right">
                      <Button
                        variant="outline"
                        size="sm"
                        leftIcon={<Eye className="h-3.5 w-3.5" />}
                      >
                        View Analysis
                      </Button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Card>
      )}
    </div>
  )
}
