import {
  ChevronLeft,
  ChevronRight,
  FileCheck2,
  User,
  X,
} from 'lucide-react'
import { Link, NavLink } from 'react-router-dom'
import { SIDEBAR_NAV_ITEMS, type NavItem } from './navigation'

export interface SidebarProps {
  isCollapsed: boolean
  onToggleCollapse: () => void
  isMobileOpen: boolean
  onCloseMobile: () => void
}

const GROUPS: Array<NavItem['group']> = ['WORKSPACE', 'PREFERENCES']

export function Sidebar({
  isCollapsed,
  onToggleCollapse,
  isMobileOpen,
  onCloseMobile,
}: SidebarProps) {
  const renderNavContent = (collapsed: boolean) => (
    <div className="flex h-full flex-col justify-between bg-surface">
      <div>
        {/* Brand Header */}
        <div
          className={`flex h-16 items-center border-b border-line px-4 ${
            collapsed ? 'justify-center' : 'justify-between'
          }`}
        >
          <Link
            to="/"
            onClick={onCloseMobile}
            className="flex items-center gap-2.5 overflow-hidden focus:outline-none"
            title="ResumeAI Home"
          >
            <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-brand text-white shadow-xs">
              <FileCheck2 className="h-5 w-5" />
            </div>
            {!collapsed && (
              <div className="flex flex-col leading-tight">
                <span className="truncate text-sm font-semibold tracking-tight text-ink">
                  ResumeAI
                </span>
                <span className="truncate text-[11px] font-medium text-ink-muted">
                  Analyzer &amp; Tailor
                </span>
              </div>
            )}
          </Link>

          {!collapsed && (
            <button
              type="button"
              onClick={onToggleCollapse}
              aria-label="Collapse sidebar"
              className="hidden h-7 w-7 items-center justify-center rounded-lg text-ink-muted transition-colors hover:bg-surface-secondary hover:text-ink lg:inline-flex cursor-pointer"
            >
              <ChevronLeft className="h-4 w-4" />
            </button>
          )}

          <button
            type="button"
            onClick={onCloseMobile}
            aria-label="Close navigation menu"
            className="inline-flex h-8 w-8 items-center justify-center rounded-lg text-ink-muted transition-colors hover:bg-surface-secondary hover:text-ink lg:hidden cursor-pointer"
          >
            <X className="h-5 w-5" />
          </button>
        </div>

        {/* Expand button when collapsed */}
        {collapsed && (
          <div className="hidden justify-center pt-3 lg:flex">
            <button
              type="button"
              onClick={onToggleCollapse}
              aria-label="Expand sidebar"
              title="Expand sidebar"
              className="inline-flex h-8 w-8 items-center justify-center rounded-lg text-ink-muted transition-colors hover:bg-surface-secondary hover:text-ink cursor-pointer"
            >
              <ChevronRight className="h-4 w-4" />
            </button>
          </div>
        )}

        {/* Grouped Navigation Links */}
        <nav aria-label="Main Navigation" className="mt-4 space-y-6 px-3">
          {GROUPS.map((group) => {
            const items = SIDEBAR_NAV_ITEMS.filter(
              (item) => item.group === group,
            )
            return (
              <div key={group}>
                {!collapsed ? (
                  <p className="mb-2 px-3 text-[11px] font-semibold uppercase tracking-wider text-ink-muted">
                    {group}
                  </p>
                ) : (
                  <div className="mx-auto mb-2 h-px w-6 bg-line" />
                )}

                <div className="space-y-1">
                  {items.map((item) => {
                    const Icon = item.icon
                    return (
                      <NavLink
                        key={item.path}
                        to={item.path}
                        onClick={onCloseMobile}
                        aria-label={item.label}
                        className={({ isActive }) =>
                          [
                            'group relative flex items-center gap-3 rounded-xl px-3 py-2.5 text-sm font-medium transition-all duration-150',
                            collapsed ? 'justify-center px-2' : '',
                            isActive
                              ? 'bg-brand-soft text-brand'
                              : 'text-ink-muted hover:bg-surface-secondary hover:text-ink',
                          ]
                            .filter(Boolean)
                            .join(' ')
                        }
                      >
                        {({ isActive }) => (
                          <>
                            {isActive && !collapsed && (
                              <span
                                aria-hidden="true"
                                className="absolute left-0 top-2 bottom-2 w-0.5 rounded-full bg-brand"
                              />
                            )}
                            <Icon
                              className={`h-[18px] w-[18px] shrink-0 transition-colors ${
                                isActive
                                  ? 'text-brand'
                                  : 'text-ink-muted group-hover:text-ink'
                              }`}
                            />
                            {!collapsed && (
                              <span className="truncate">{item.label}</span>
                            )}

                            {/* Tooltip when collapsed */}
                            {collapsed && (
                              <span
                                role="tooltip"
                                className="pointer-events-none absolute left-full z-50 ml-3 hidden whitespace-nowrap rounded-lg border border-line bg-surface px-2.5 py-1.5 text-xs font-medium text-ink shadow-md opacity-0 transition-opacity duration-150 group-hover:block group-hover:opacity-100 group-focus-visible:block group-focus-visible:opacity-100"
                              >
                                {item.label}
                              </span>
                            )}
                          </>
                        )}
                      </NavLink>
                    )
                  })}
                </div>
              </div>
            )
          })}
        </nav>
      </div>

      {/* User Summary Footer */}
      <div className="border-t border-line p-3">
        <Link
          to="/settings"
          onClick={onCloseMobile}
          title={collapsed ? 'Workspace Profile' : undefined}
          className={`flex items-center gap-3 rounded-xl border border-line bg-surface-secondary/60 p-2.5 transition-colors hover:border-brand/40 ${
            collapsed ? 'justify-center' : ''
          }`}
        >
          <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-brand-soft text-brand">
            <User className="h-4 w-4" />
          </div>
          {!collapsed && (
            <div className="min-w-0 flex-1">
              <p className="truncate text-xs font-semibold text-ink">
                Career Workspace
              </p>
              <p className="truncate text-[11px] text-ink-muted">
                Personal Session
              </p>
            </div>
          )}
        </Link>
      </div>
    </div>
  )

  return (
    <>
      {/* Desktop / Tablet Sticky Sidebar */}
      <aside
        className={`hidden shrink-0 border-r border-line bg-surface transition-[width] duration-200 lg:block ${
          isCollapsed ? 'w-20' : 'w-64'
        }`}
      >
        <div className="sticky top-0 h-screen">
          {renderNavContent(isCollapsed)}
        </div>
      </aside>

      {/* Mobile Drawer Backdrop */}
      {isMobileOpen && (
        <div
          className="fixed inset-0 z-40 bg-black/50 backdrop-blur-xs lg:hidden"
          onClick={onCloseMobile}
          aria-hidden="true"
        />
      )}

      {/* Mobile Drawer */}
      <aside
        aria-label="Mobile Navigation"
        aria-hidden={!isMobileOpen}
        className={`fixed inset-y-0 left-0 z-50 w-72 border-r border-line bg-surface shadow-xl transition-all duration-200 ease-out lg:hidden ${
          isMobileOpen
            ? 'translate-x-0 visible'
            : '-translate-x-full invisible pointer-events-none'
        }`}
      >
        {renderNavContent(false)}
      </aside>
    </>
  )
}
