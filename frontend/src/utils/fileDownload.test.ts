import { afterEach, describe, expect, it, vi } from 'vitest'
import { isValidUuid, triggerBlobDownload } from './fileDownload'

describe('isValidUuid', () => {
  it('accepts valid v1-v5 UUIDs case-insensitively and rejects invalid IDs', () => {
    expect(isValidUuid('11111111-1111-4111-8111-111111111111')).toBe(true)
    expect(isValidUuid('AAAAAAAA-AAAA-4AAA-9AAA-AAAAAAAAAAAA')).toBe(true)
    expect(isValidUuid('not-a-uuid')).toBe(false)
    expect(isValidUuid('')).toBe(false)
  })
})

describe('triggerBlobDownload', () => {
  afterEach(() => {
    vi.restoreAllMocks()
  })

  it('throws on empty or non-Blob values with the provided error message', () => {
    expect(() =>
      triggerBlobDownload(new Blob([]), 'empty.pdf', 'Empty file error'),
    ).toThrow('Empty file error')

    expect(() =>
      triggerBlobDownload('bad' as unknown as Blob, 'bad.pdf'),
    ).toThrow('Received an empty document from the server.')
  })

  it('creates an anchor, clicks it, removes it, and always revokes the object URL', () => {
    const createObjectURL = vi
      .spyOn(URL, 'createObjectURL')
      .mockReturnValue('blob:http://localhost/test-id')
    const revokeObjectURL = vi
      .spyOn(URL, 'revokeObjectURL')
      .mockImplementation(() => undefined)
    const clickSpy = vi
      .spyOn(HTMLAnchorElement.prototype, 'click')
      .mockImplementation(() => undefined)

    const blob = new Blob(['%PDF-1.4'], { type: 'application/pdf' })
    triggerBlobDownload(blob, 'tailored_resume.pdf')

    expect(createObjectURL).toHaveBeenCalledWith(blob)
    expect(clickSpy).toHaveBeenCalledTimes(1)
    expect(revokeObjectURL).toHaveBeenCalledWith('blob:http://localhost/test-id')
    expect(document.body.querySelectorAll('a')).toHaveLength(0)
  })
})
