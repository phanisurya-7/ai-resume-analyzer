import { AlertTriangle, CheckCircle2 } from 'lucide-react'
import { Badge } from '../ui/Badge'
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from '../ui/Card'

export interface MissingSkillsPanelProps {
  missingSkills: string[]
}

export function MissingSkillsPanel({ missingSkills }: MissingSkillsPanelProps) {
  return (
    <section aria-labelledby="missing-skills-heading">
      <Card padding="md">
      <CardHeader className="mb-3">
        <div className="flex items-center justify-between gap-2">
          <CardTitle id="missing-skills-heading">
            Missing Job Description Skills
          </CardTitle>
          <Badge tone={missingSkills.length > 0 ? 'warning' : 'success'}>
            {missingSkills.length}
          </Badge>
        </div>
        <CardDescription>
          Skills requested in the job description that were not detected in your
          uploaded resume.
        </CardDescription>
      </CardHeader>

      <CardContent className="space-y-3">
        {missingSkills.length > 0 ? (
          <>
            <div
              role="note"
              className="flex items-start gap-2.5 rounded-xl border border-warning/30 bg-warning-soft px-3.5 py-3 text-xs leading-relaxed text-ink"
            >
              <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-warning" />
              <span>
                These skills were identified in the job description but were not
                found in your resume. Add them only if you genuinely have these
                skills.
              </span>
            </div>

            <div className="flex flex-wrap gap-2">
              {missingSkills.map((skill) => (
                <span
                  key={skill}
                  className="inline-flex items-center rounded-lg border border-line bg-surface-secondary px-2.5 py-1 text-xs font-medium text-ink"
                >
                  {skill}
                </span>
              ))}
            </div>
          </>
        ) : (
          <div className="flex items-start gap-2.5 rounded-xl border border-success/30 bg-success-soft px-3.5 py-3 text-xs text-ink">
            <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-success" />
            <span>
              All recognized job description skills are already represented in
              your resume.
            </span>
          </div>
        )}
      </CardContent>
      </Card>
    </section>
  )
}
