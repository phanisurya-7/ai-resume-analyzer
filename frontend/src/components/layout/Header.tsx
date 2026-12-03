import { useEffect, useRef, useState } from 'react'
import {
  Bell,
  ChevronDown,
  ChevronRight,
  Home,
  Menu,
  Settings,
  User,
} from 'lucide-react'
import { Link, useLocation } from 'react-router-dom'
import { ThemeSelector } from '../ui/ThemeSelector'
import { SIDEBAR_NAV_ITEMS } from './navigation'

export interface HeaderProps {
  onOpenMobileMenu: () => void
}

export function Header({ onOpenMobileMenu }: HeaderProps) {
  const location = useLocation()
  const [notificationsOpen, setNotificationsOpen] = useState(false)
  const [profileOpen, setProfileOpen] = useState(false)

  const notificationsRef = useRef<HTMLDivElement>(null)
  const profileRef = useRef<HTMLDivElement>(null)

  const isPreviewRoute =
    location.pathname.startsWith('/resumes/') &&
    location.pathname.endsWith('/preview')
  const isVersionsRoute =
    location.pathname.startsWith('/resumes/') &&
    location.pathname.endsWith('/versions')

  const currentNavItem = SIDEBAR_NAV_ITEMS.find(
    (item) => item.path === location.pathname,
  )

  const headerTitle = isPreviewRoute
    ? 'Tailored Resume Preview'
    : isVersionsRoute
      ? 'Version History'
      : (currentNavItem?.label ?? 'Overview')
  const headerSubtitle = isPreviewRoute
    ? 'Review and refine your tailored resume draft'
    : isVersionsRoute
      ? 'Manage, compare, and export saved resume versions'
      : (currentNavItem?.subtitle ?? 'Manage your career materials')

  useEffect(() => {
    const handleClickOutside = (event: MouseEvent) => {
      const target = event.target as Node
      if (
        notificationsRef.current &&
        !notificationsRef.current.contains(target)
      ) {
        setNotificationsOpen(false)
      }
      if (profileRef.current && !profileRef.current.contains(target)) {
        setProfileOpen(false)
      }
    }

    document.addEventListener('mousedown', handleClickOutside)
    return () => document.removeEventListener('mousedown', handleClickOutside)
  }, [])

  return (
    <header className="sticky top-0 z-30 flex h-16 items-center justify-between gap-4 border-b border-line bg-surface/90 px-4 backdrop-blur-md sm:px-6 lg:px-8">
      <div className="flex min-w-0 items-center gap-3">
        <button
          type="button"
          onClick={onOpenMobileMenu}
          aria-label="Open navigation menu"
          className="inline-flex h-9 w-9 shrink-0 items-center justify-center rounded-xl border border-line bg-surface text-ink-muted transition-colors hover:bg-surface-secondary hover:text-ink lg:hidden cursor-pointer"
        >
          <Menu className="h-5 w-5" />
        </button>

        <div className="min-w-0">
          <div className="flex items-center gap-1.5 text-xs text-ink-muted">
            <span>Workspace</span>
            <ChevronRight className="h-3 w-3 shrink-0" />
            <span className="truncate font-medium text-ink">
              {headerTitle}
            </span>
          </div>
          <p className="hidden truncate text-xs text-ink-muted sm:block">
            {headerSubtitle}
          </p>
        </div>
      </div>

      <div className="flex shrink-0 items-center gap-2.5 sm:gap-3">
        <ThemeSelector variant="compact" />

        {/* Notifications Menu */}
        <div className="relative" ref={notificationsRef}>
          <button
            type="button"
            onClick={() => {
              setNotificationsOpen((prev) => !prev)
              setProfileOpen(false)
            }}
            aria-label="Notifications"
            aria-expanded={notificationsOpen}
            className="inline-flex h-9 w-9 items-center justify-center rounded-xl border border-line bg-surface text-ink-muted transition-colors hover:bg-surface-secondary hover:text-ink cursor-pointer"
          >
            <Bell className="h-4 w-4" />
          </button>

          {notificationsOpen && (
            <div className="absolute right-0 mt-2 w-72 rounded-2xl border border-line bg-surface p-4 shadow-lg">
              <p className="text-xs font-semibold uppercase tracking-wider text-ink-muted">
                Notifications
              </p>
              <div className="mt-3 rounded-xl border border-dashed border-line bg-surface-secondary/60 px-4 py-6 text-center">
                <p className="text-sm font-medium text-ink">
                  You&apos;re all caught up
                </p>
                <p className="mt-1 text-xs text-ink-muted">
                  Analysis updates and reminders will appear here.
                </p>
              </div>
            </div>
          )}
        </div>

        {/* User Profile Menu */}
        <div className="relative" ref={profileRef}>
          <button
            type="button"
            onClick={() => {
              setProfileOpen((prev) => !prev)
              setNotificationsOpen(false)
            }}
            aria-label="User profile menu"
            aria-expanded={profileOpen}
            className="inline-flex h-9 items-center gap-2 rounded-xl border border-line bg-surface px-2.5 text-xs font-medium text-ink transition-colors hover:bg-surface-secondary cursor-pointer"
          >
            <span className="flex h-6 w-6 items-center justify-center rounded-full bg-brand-soft text-brand">
              <User className="h-3.5 w-3.5" />
            </span>
            <span className="hidden sm:inline">Workspace</span>
            <ChevronDown className="h-3.5 w-3.5 text-ink-muted" />
          </button>

          {profileOpen && (
            <div className="absolute right-0 mt-2 w-56 rounded-2xl border border-line bg-surface p-2 shadow-lg">
              <div className="border-b border-line px-3 py-2.5">
                <p className="text-xs font-semibold text-ink">
                  Career Workspace
                </p>
                <p className="text-[11px] text-ink-muted">
                  Personal Resume Studio
                </p>
              </div>
              <div className="mt-1 space-y-0.5">
                <Link
                  to="/settings"
                  onClick={() => setProfileOpen(false)}
                  className="flex items-center gap-2.5 rounded-xl px-3 py-2 text-xs font-medium text-ink-muted transition-colors hover:bg-surface-secondary hover:text-ink"
                >
                  <Settings className="h-3.5 w-3.5" />
                  <span>Preferences &amp; Theme</span>
                </Link>
                <Link
                  to="/"
                  onClick={() => setProfileOpen(false)}
                  className="flex items-center gap-2.5 rounded-xl px-3 py-2 text-xs font-medium text-ink-muted transition-colors hover:bg-surface-secondary hover:text-ink"
                >
                  <Home className="h-3.5 w-3.5" />
                  <span>Back to Landing Page</span>
                </Link>
              </div>
            </div>
          )}
        </div>
      </div>
    </header>
  )
}
