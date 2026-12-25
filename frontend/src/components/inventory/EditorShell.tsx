import type { ReactNode } from 'react'

import { BackLink, PageHeader } from '@/components/page/Page'
import { Tabs, TabsList, TabsTrigger } from '@/components/ui/tabs'

export interface EditorTab {
  value: string
  label: string
  /** Holds unsaved changes or fields flagged for review. */
  changed?: boolean
}

/**
 * Editor page layout (D-29, D-30): back link, header (Previous/Next and View in report at
 * the top right), tabs with a dot on a tab with changes (or, while creating, the step
 * bar), the active tab's content, then the sticky Save bar (or step bar).
 */
export function EditorShell({
  title,
  description,
  back,
  tabs,
  tab,
  onTab,
  stepBar,
  actions,
  saveBar,
  children,
}: {
  title: ReactNode
  description?: ReactNode
  back: { to: string; label: string }
  tabs: EditorTab[]
  tab: string
  onTab: (t: string) => void
  /** Replaces the tabs while creating (D-30: steps become tabs after saving). */
  stepBar?: ReactNode
  actions?: ReactNode
  saveBar: ReactNode
  children: ReactNode
}) {
  return (
    <div className="flex min-h-[calc(100vh-3rem)] max-w-6xl flex-col">
      <div className="space-y-3">
        <BackLink to={back.to}>{back.label}</BackLink>
        <PageHeader title={title} description={description} actions={actions} />
        {stepBar ?? (
          <Tabs value={tab} onValueChange={(v) => onTab(String(v))}>
            <TabsList>
              {tabs.map((t) => (
                <TabsTrigger key={t.value} value={t.value}>
                  {t.label}
                  {t.changed && <span aria-label="has changes" className="ml-1 inline-block size-1.5 rounded-sm bg-warning" />}
                </TabsTrigger>
              ))}
            </TabsList>
          </Tabs>
        )}
      </div>
      <div className="flex-1 py-4">{children}</div>
      {saveBar}
    </div>
  )
}
