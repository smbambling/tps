import { useLocation, useNavigate } from 'react-router'

import type { DuplicateDraft } from '@/api/types'

/** Router state passed to editor routes: a duplicate draft and/or a remount nonce. */
export interface EditorNavState {
  duplicate?: DuplicateDraft
  nonce?: number
}

export function useEditorNav() {
  const location = useLocation()
  const navigate = useNavigate()
  const state = (location.state ?? {}) as EditorNavState
  return {
    state,
    /** Remount key: a new nonce (after save, duplicate or reload) starts a fresh draft. */
    key: `${location.pathname}#${state.nonce ?? ''}`,
    open: (path: string, extra: EditorNavState = {}, replace = false) =>
      navigate(path, { replace, state: { ...extra, nonce: Date.now() } }),
  }
}

export function stripMeta<T extends { meta?: unknown }>(record: T): Omit<T, 'meta'> {
  const { meta: _meta, ...rest } = record
  void _meta
  return rest
}
