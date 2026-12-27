import { useLocation, useSearchParams } from 'react-router'

/**
 * The active editor tab, kept in `?tab=` (alongside `?instance=`). Changing it keeps the
 * router state: a duplicate's draft and the editor's remount nonce live there, and losing
 * them remounted the editor with a blank draft.
 */
export function useEditorTab(tabs: readonly { value: string }[]) {
  const [params, setParams] = useSearchParams()
  const location = useLocation()
  const raw = params.get('tab')
  const tab = tabs.some((t) => t.value === raw) ? raw! : tabs[0].value
  const setTab = (next: string) => {
    const p = new URLSearchParams(params)
    if (next === tabs[0].value) p.delete('tab')
    else p.set('tab', next)
    setParams(p, { replace: true, state: location.state })
  }
  return [tab, setTab] as const
}
