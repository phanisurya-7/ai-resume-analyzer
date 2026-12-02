import type { LucideIcon } from 'lucide-react'
import {
  FileText,
  History,
  LayoutDashboard,
  ScanSearch,
  Settings,
} from 'lucide-react'

export interface NavItem {
  label: string
  path: string
  icon: LucideIcon
  subtitle: string
  group: 'WORKSPACE' | 'PREFERENCES'
}

export const SIDEBAR_NAV_ITEMS: NavItem[] = [
  {
    label: 'Dashboard',
    path: '/dashboard',
    icon: LayoutDashboard,
    subtitle: 'Career workspace overview',
    group: 'WORKSPACE',
  },
  {
    label: 'Analyze Resume',
    path: '/analyze',
    icon: ScanSearch,
    subtitle: 'Evaluate resume & job alignment',
    group: 'WORKSPACE',
  },
  {
    label: 'My Resumes',
    path: '/resumes',
    icon: FileText,
    subtitle: 'Manage uploaded & tailored resumes',
    group: 'WORKSPACE',
  },
  {
    label: 'Analysis History',
    path: '/history',
    icon: History,
    subtitle: 'Review past evaluations',
    group: 'WORKSPACE',
  },
  {
    label: 'Settings',
    path: '/settings',
    icon: Settings,
    subtitle: 'Theme & workspace preferences',
    group: 'PREFERENCES',
  },
]
