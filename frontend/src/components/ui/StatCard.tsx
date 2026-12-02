import type { ReactNode } from 'react'
import { Card } from './Card'

export interface StatCardProps {
  label: string
  value: string | number
  description?: string
  icon?: ReactNode
  badge?: string
  tone?: 'brand' | 'success' | 'warning' | 'neutral'
}

const toneIconClasses: Record<NonNullable<StatCardProps['tone']>, string> = {
  brand: 'bg-brand-soft text-brand',
  success: 'bg-success-soft text-success',
  warning: 'bg-warning-soft text-warning',
  neutral: 'bg-surface-secondary text-ink-muted',
}

export function StatCard({
  label,
  value,
  description,
  icon,
  badge,
  tone = 'brand',
}: StatCardProps) {
  return (
    <Card hoverable padding="md" className="flex flex-col justify-between gap-4">
      <div className="flex items-start justify-between gap-3">
        <div className="space-y-1.5">
          <p className="text-xs font-medium uppercase tracking-wider text-ink-muted">
            {label}
          </p>
          <p className="text-2xl font-semibold tracking-tight text-ink sm:text-[26px]">
            {value}
          </p>
        </div>
        {icon && (
          <div
            className={`flex h-10 w-10 shrink-0 items-center justify-center rounded-xl ${toneIconClasses[tone]}`}
          >
            {icon}
          </div>
        )}
      </div>

      {(description || badge) && (
        <div className="flex items-center justify-between gap-2 border-t border-line pt-3">
          {description ? (
            <p className="text-xs text-ink-muted">{description}</p>
          ) : (
            <span />
          )}
          {badge && (
            <span className="inline-flex shrink-0 items-center rounded-full bg-brand-soft px-2.5 py-0.5 text-xs font-medium text-brand">
              {badge}
            </span>
          )}
        </div>
      )}
    </Card>
  )
}
