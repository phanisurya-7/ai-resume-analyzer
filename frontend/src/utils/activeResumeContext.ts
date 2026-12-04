import { isValidUuid } from './fileDownload'

const ACTIVE_RESUME_STORAGE_KEY = 'resumeai-active-resume-id'

/**
 * Retrieve the most recent valid resume UUID from session-scoped browser storage.
 * Stores only the identifier — never resume contents, scores, or version payloads.
 */
export function getActiveResumeId(): string | null {
  try {
    const raw = window.sessionStorage.getItem(ACTIVE_RESUME_STORAGE_KEY)?.trim()
    if (!raw || !isValidUuid(raw)) {
      return null
    }
    return raw
  } catch {
    return null
  }
}

export function setActiveResumeId(resumeId: string): void {
  const cleaned = resumeId.trim()
  if (!isValidUuid(cleaned)) return
  try {
    window.sessionStorage.setItem(ACTIVE_RESUME_STORAGE_KEY, cleaned)
  } catch {
    // Ignore storage quota / privacy-mode failures cleanly.
  }
}

export function clearActiveResumeId(): void {
  try {
    window.sessionStorage.removeItem(ACTIVE_RESUME_STORAGE_KEY)
  } catch {
    // Ignore storage failures cleanly.
  }
}
