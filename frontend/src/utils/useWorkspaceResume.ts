import { useCallback, useEffect, useState, type FormEvent } from 'react'
import { useLocation, useSearchParams } from 'react-router-dom'
import {
  type ParsedApiError,
  extractApiErrorMessage,
  listResumeVersions,
} from '../services/api'
import type { ResumeVersionListData } from '../types/tailoring'
import {
  clearActiveResumeId,
  getActiveResumeId,
  setActiveResumeId,
} from './activeResumeContext'
import { isValidUuid } from './fileDownload'

interface WorkspaceLocationState {
  resumeId?: string
}

export function useWorkspaceResume() {
  const [searchParams, setSearchParams] = useSearchParams()
  const location = useLocation()
  const locationState = (location.state as WorkspaceLocationState | null) ?? null

  const queryResumeId = searchParams.get('resumeId')?.trim() ?? ''
  const stateResumeId = locationState?.resumeId?.trim() ?? ''
  const sessionResumeId = getActiveResumeId() ?? ''

  const candidateResumeId = queryResumeId || stateResumeId || sessionResumeId
  const hasInvalidQueryResumeId =
    Boolean(queryResumeId) && !isValidUuid(queryResumeId)
  const activeResumeId = isValidUuid(candidateResumeId)
    ? candidateResumeId
    : ''

  const [listData, setListData] = useState<ResumeVersionListData | null>(null)
  const [isLoading, setIsLoading] = useState<boolean>(Boolean(activeResumeId))
  const [errorState, setErrorState] = useState<ParsedApiError | null>(null)

  const [manualResumeId, setManualResumeId] = useState('')
  const [manualIdError, setManualIdError] = useState('')

  const loadWorkspaceResume = useCallback(
    (targetId: string, isStillMounted: () => boolean = () => true) => {
      return listResumeVersions(targetId)
        .then((response) => {
          if (!isStillMounted()) return
          setListData(response.data)
          setErrorState(null)
          setActiveResumeId(targetId)
        })
        .catch((err) => {
          if (!isStillMounted()) return
          setListData(null)
          setErrorState(
            extractApiErrorMessage(
              err,
              'Unable to load saved workspace versions for this resume.',
            ),
          )
        })
        .finally(() => {
          if (isStillMounted()) {
            setIsLoading(false)
          }
        })
    },
    [],
  )

  useEffect(() => {
    if (!activeResumeId) {
      return
    }
    let active = true
    void loadWorkspaceResume(activeResumeId, () => active)
    return () => {
      active = false
    }
  }, [activeResumeId, loadWorkspaceResume])

  const handleRetry = useCallback(() => {
    if (!activeResumeId || isLoading) return
    setIsLoading(true)
    setErrorState(null)
    void loadWorkspaceResume(activeResumeId)
  }, [activeResumeId, isLoading, loadWorkspaceResume])

  const handleClearResumeContext = useCallback(() => {
    clearActiveResumeId()
    setListData(null)
    setErrorState(null)
    setIsLoading(false)
    setManualIdError('')
    if (queryResumeId) {
      const next = new URLSearchParams(searchParams)
      next.delete('resumeId')
      setSearchParams(next, { replace: true })
    }
  }, [queryResumeId, searchParams, setSearchParams])

  const handleManualResumeIdChange = useCallback(
    (value: string) => {
      setManualResumeId(value)
      if (manualIdError) setManualIdError('')
    },
    [manualIdError],
  )

  const handleResumeIdSubmit = useCallback(
    (event: FormEvent<HTMLFormElement>) => {
      event.preventDefault()
      const cleaned = manualResumeId.trim()
      if (!cleaned) {
        setManualIdError('Enter an existing resume UUID to load its workspace.')
        return
      }
      if (!isValidUuid(cleaned)) {
        setManualIdError('Please enter a valid resume UUID.')
        return
      }
      setManualIdError('')
      setIsLoading(true)
      setErrorState(null)
      setListData(null)
      setActiveResumeId(cleaned)
      setSearchParams({ resumeId: cleaned }, { replace: true })
      setManualResumeId('')
    },
    [manualResumeId, setSearchParams],
  )

  const effectiveError: ParsedApiError | null = hasInvalidQueryResumeId
    ? {
        message: 'The provided resumeId query parameter is not a valid UUID.',
        statusCode: 422,
      }
    : errorState

  return {
    activeResumeId,
    listData,
    isLoading,
    effectiveError,
    manualResumeId,
    manualIdError,
    handleManualResumeIdChange,
    handleRetry,
    handleClearResumeContext,
    handleResumeIdSubmit,
  }
}
