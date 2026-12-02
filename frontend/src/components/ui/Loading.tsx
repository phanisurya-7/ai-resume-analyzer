import { Loader2 } from 'lucide-react'

export interface LoadingProps {
  label?: string
  size?: 'sm' | 'md' | 'lg'
  fullPage?: boolean
  className?: string
}

const iconSizeClasses: Record<NonNullable<LoadingProps['size']>, string> = {
  sm: 'h-4 w-4',
  md: 'h-6 w-6',
  lg: 'h-8 w-8',
}

const textSizeClasses: Record<NonNullable<LoadingProps['size']>, string> = {
  sm: 'text-xs',
  md: 'text-sm',
  lg: 'text-base',
}

export function Loading({
  label = 'Loading...',
  size = 'md',
  fullPage = false,
  className = '',
}: LoadingProps) {
  const content = (
    <div
      role="status"
      aria-live="polite"
      className={`inline-flex items-center gap-2.5 text-ink-muted ${className}`.trim()}
    >
      <Loader2
        className={`${iconSizeClasses[size]} animate-spin text-brand`}
        aria-hidden="true"
      />
      {label && (
        <span className={`${textSizeClasses[size]} font-medium`}>{label}</span>
      )}
    </div>
  )

  if (fullPage) {
    return (
      <div className="flex min-h-[60vh] w-full items-center justify-center">
        {content}
      </div>
    )
  }

  return content
}
