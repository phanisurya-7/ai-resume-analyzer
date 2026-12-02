import { Monitor, Moon, Sun } from 'lucide-react'
import { useTheme, type ThemePreference } from '../../context/theme'

export interface ThemeSelectorProps {
  variant?: 'compact' | 'cards'
}

const THEME_OPTIONS: Array<{
  value: ThemePreference
  label: string
  description: string
  icon: typeof Sun
}> = [
  {
    value: 'light',
    label: 'Light',
    description: 'Clean light workspace canvas',
    icon: Sun,
  },
  {
    value: 'dark',
    label: 'Dark',
    description: 'Low-glare dark workspace',
    icon: Moon,
  },
  {
    value: 'system',
    label: 'System',
    description: 'Follow OS appearance setting',
    icon: Monitor,
  },
]

export function ThemeSelector({ variant = 'compact' }: ThemeSelectorProps) {
  const { theme, setTheme } = useTheme()

  if (variant === 'cards') {
    return (
      <div
        role="radiogroup"
        aria-label="Theme preference"
        className="grid gap-3 sm:grid-cols-3"
      >
        {THEME_OPTIONS.map((option) => {
          const Icon = option.icon
          const selected = theme === option.value
          return (
            <button
              key={option.value}
              type="button"
              role="radio"
              aria-checked={selected}
              onClick={() => setTheme(option.value)}
              className={`flex flex-col items-start gap-2 rounded-2xl border p-4 text-left transition-all duration-150 cursor-pointer ${
                selected
                  ? 'border-brand bg-brand-soft ring-1 ring-brand/30'
                  : 'border-line bg-surface hover:border-brand/40 hover:bg-surface-secondary/60'
              }`}
            >
              <div
                className={`flex h-9 w-9 items-center justify-center rounded-xl ${
                  selected
                    ? 'bg-brand text-white'
                    : 'bg-surface-secondary text-ink-muted'
                }`}
              >
                <Icon className="h-4 w-4" />
              </div>
              <div>
                <p className="text-sm font-semibold text-ink">{option.label}</p>
                <p className="mt-0.5 text-xs text-ink-muted">
                  {option.description}
                </p>
              </div>
            </button>
          )
        })}
      </div>
    )
  }

  return (
    <div
      role="group"
      aria-label="Select color theme"
      className="inline-flex items-center rounded-xl border border-line bg-surface-secondary p-0.5"
    >
      {THEME_OPTIONS.map((option) => {
        const Icon = option.icon
        const selected = theme === option.value
        return (
          <button
            key={option.value}
            type="button"
            onClick={() => setTheme(option.value)}
            aria-pressed={selected}
            aria-label={`${option.label} theme`}
            title={`${option.label} theme`}
            className={`inline-flex items-center gap-1.5 rounded-lg px-2.5 py-1.5 text-xs font-medium transition-all duration-150 cursor-pointer ${
              selected
                ? 'bg-surface text-ink shadow-xs'
                : 'text-ink-muted hover:text-ink'
            }`}
          >
            <Icon className="h-3.5 w-3.5" aria-hidden="true" />
            <span className="hidden sm:inline">{option.label}</span>
          </button>
        )
      })}
    </div>
  )
}
