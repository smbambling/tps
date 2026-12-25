import { useSearchParams } from 'react-router'

/** The active editor tab, kept in `?tab=` (alongside `?instance=`). */
export function useEditorTab(tabs: readonly { value: string }[]) {
  const [params, setParams] = useSearchParams()
  const raw = params.get('tab')
  const tab = tabs.some((t) => t.value === raw) ? raw! : tabs[0].value
  const setTab = (next: string) => {
    const p = new URLSearchParams(params)
    if (next === tabs[0].value) p.delete('tab')
    else p.set('tab', next)
    setParams(p, { replace: true })
  }
  return [tab, setTab] as const
}
