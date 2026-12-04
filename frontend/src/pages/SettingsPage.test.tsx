import { fireEvent, render, screen } from '@testing-library/react'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { beforeEach, describe, expect, it } from 'vitest'
import { ThemeProvider } from '../context/ThemeContext'
import {
  getActiveResumeId,
  setActiveResumeId,
} from '../utils/activeResumeContext'
import { SettingsPage } from './SettingsPage'

const RESUME_ID = '11111111-1111-4111-8111-111111111111'

function renderSettings() {
  return render(
    <ThemeProvider>
      <MemoryRouter initialEntries={['/settings']}>
        <Routes>
          <Route path="/settings" element={<SettingsPage />} />
          <Route
            path="/resumes/:resumeId/preview"
            element={<div>Preview Route</div>}
          />
          <Route
            path="/resumes/:resumeId/versions"
            element={<div>Versions Route</div>}
          />
        </Routes>
      </MemoryRouter>
    </ThemeProvider>,
  )
}

describe('SettingsPage', () => {
  beforeEach(() => {
    window.localStorage.clear()
    window.sessionStorage.clear()
    document.documentElement.classList.remove('dark')
    delete document.documentElement.dataset.theme
  })

  it('renders supported settings without fake account or non-functional profile controls', () => {
    renderSettings()

    expect(screen.getByText('Settings')).toBeInTheDocument()
    expect(screen.getByText('Appearance')).toBeInTheDocument()
    expect(screen.getByText('Active Resume Session')).toBeInTheDocument()
    expect(
      screen.getByText('Workspace & Application Info'),
    ).toBeInTheDocument()
    expect(screen.getByText('ResumeAI — AI Resume Analyzer')).toBeInTheDocument()

    // Ensure removed decorative/fake preferences do not exist
    expect(
      screen.queryByLabelText('Default Target Role'),
    ).not.toBeInTheDocument()
    expect(
      screen.queryByRole('button', { name: 'Save Preferences' }),
    ).not.toBeInTheDocument()
    expect(
      screen.queryByLabelText(/Strict factual grounding/i),
    ).not.toBeInTheDocument()
  })

  it('applies theme changes immediately, persists to localStorage, and resets to system', () => {
    renderSettings()

    const darkRadio = screen.getByRole('radio', { name: /Dark/i })
    fireEvent.click(darkRadio)

    expect(window.localStorage.getItem('resumeai-theme')).toBe('dark')
    expect(document.documentElement.classList.contains('dark')).toBe(true)
    expect(document.documentElement.dataset.theme).toBe('dark')
    expect(screen.getByText('Active: dark')).toBeInTheDocument()

    const systemBtn = screen.getByRole('button', { name: 'Use System Theme' })
    expect(systemBtn).toBeEnabled()
    fireEvent.click(systemBtn)

    expect(window.localStorage.getItem('resumeai-theme')).toBe('system')
    expect(
      screen.getByText(
        'Appearance reset to follow your operating system theme preference.',
      ),
    ).toBeInTheDocument()
    expect(systemBtn).toBeDisabled()
  })

  it('displays active resume status and clears only session selection with confirmation', () => {
    // 1. No active resume state
    renderSettings()
    expect(screen.getByText('No Active Resume')).toBeInTheDocument()
    const clearBtnWhenEmpty = screen.getByRole('button', {
      name: 'Clear Active Resume Selection',
    })
    expect(clearBtnWhenEmpty).toBeDisabled()

    // 2. With active resume stored in sessionStorage
    setActiveResumeId(RESUME_ID)
    renderSettings()

    expect(screen.getByText('Resume Selected')).toBeInTheDocument()
    expect(screen.getByText(RESUME_ID)).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Open Preview' })).toHaveAttribute(
      'href',
      `/resumes/${RESUME_ID}/preview`,
    )
    expect(
      screen.getByRole('link', { name: 'Saved Versions' }),
    ).toHaveAttribute('href', `/resumes/${RESUME_ID}/versions`)

    const clearBtns = screen.getAllByRole('button', {
      name: 'Clear Active Resume Selection',
    })
    const activeClearBtn = clearBtns[clearBtns.length - 1]
    expect(activeClearBtn).toBeEnabled()
    fireEvent.click(activeClearBtn)

    expect(getActiveResumeId()).toBeNull()
    expect(
      screen.getByText(
        /Cleared the active resume selection from this browser session\. Saved resumes and versions in the database were not deleted\./i,
      ),
    ).toBeInTheDocument()
    expect(activeClearBtn).toBeDisabled()
  })
})
