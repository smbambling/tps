import { useCallback, useEffect, useRef } from 'react'
import { useBlocker } from 'react-router'

import { LeaveDialog } from '@/components/page/LeaveDialog'

/**
 * Warns before leaving with unsaved changes (D-29): in-app navigation to another page
 * asks to confirm; reload/close uses the browser's prompt. Query-only changes (tab,
 * instance) never ask. Call `allowNext()` before navigating away on purpose (after a
 * save or removal).
 */
export function useUnsavedGuard(dirty: boolean) {
  const bypass = useRef(false)
  const blocker = useBlocker(
    useCallback(
      ({ currentLocation, nextLocation }) => {
        if (bypass.current) {
          bypass.current = false
          return false
        }
        return dirty && currentLocation.pathname !== nextLocation.pathname
      },
      [dirty],
    ),
  )
  useEffect(() => {
    if (!dirty) return
    const warn = (e: BeforeUnloadEvent) => e.preventDefault()
    window.addEventListener('beforeunload', warn)
    return () => window.removeEventListener('beforeunload', warn)
  }, [dirty])
  const allowNext = useCallback(() => {
    bypass.current = true
  }, [])
  const dialog = (
    <LeaveDialog
      open={blocker.state === 'blocked'}
      onStay={() => blocker.reset?.()}
      onLeave={() => blocker.proceed?.()}
    />
  )
  return { allowNext, dialog }
}
